"""Comprehensive security, auth, CORS, rate-limit, logging, and demo-reset tests."""

import logging
from pathlib import Path

import httpx
import pytest
from app.clients import OpenMeteoClient
from app.core.config import Settings, get_settings
from app.core.firebase_auth import (
    AuthenticatedOperator,
    FirebaseAuthVerificationError,
    get_firebase_token_verifier,
)
from app.core.logging import SecretRedactingFilter, redact_secrets
from app.main import create_app
from app.models import UrgencyLevel
from app.repositories import create_seeded_repositories
from fastapi.testclient import TestClient
from pydantic import ValidationError


def _mock_weather() -> OpenMeteoClient:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "latitude": 14.25,
                "longitude": 76.22,
                "current": {
                    "time": "2026-12-08T06:00",
                    "temperature_2m": 25.0,
                    "precipitation": 1.0,
                    "rain": 1.0,
                    "wind_speed_10m": 12.0,
                    "weather_code": 2,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


class _StubFirebaseVerifier:
    def verify_id_token(self, id_token: str) -> AuthenticatedOperator:
        if id_token == "demo-op-jwt":
            return AuthenticatedOperator(
                uid="op-uid-1",
                email="dispatcher@resqswarm.org",
                email_verified=True,
                role="operator",
            )
        if id_token == "demo-admin-jwt":
            return AuthenticatedOperator(
                uid="admin-uid-1",
                email="admin@resqswarm.org",
                email_verified=True,
                role="admin",
            )
        raise FirebaseAuthVerificationError(401, "Invalid Firebase ID token.")


def _client_with_settings(settings: Settings, *, override_verifier: bool = True) -> TestClient:
    repos = create_seeded_repositories()
    app = create_app(
        settings=settings,
        repositories=repos,
        weather_client=_mock_weather(),
    )
    app.dependency_overrides[get_settings] = lambda: settings
    if override_verifier:
        app.dependency_overrides[get_firebase_token_verifier] = lambda: _StubFirebaseVerifier()
    return TestClient(app, raise_server_exceptions=False)


def test_settings_reject_wildcard_cors_and_production_demo_reset() -> None:
    """Wildcard CORS origins, disabled revocation check, and prod demo-reset fail validation."""
    with pytest.raises(ValidationError, match="Wildcard"):
        Settings(CORS_ORIGINS="*")

    with pytest.raises(ValidationError, match="ALLOW_DEMO_RESET"):
        Settings(APP_MODE="production", ALLOW_DEMO_RESET=True)

    with pytest.raises(ValidationError, match="FIREBASE_CHECK_REVOKED"):
        Settings(APP_MODE="production", FIREBASE_CHECK_REVOKED=False)

    csv_settings = Settings(CORS_ORIGINS="https://ops.example.com/, http://localhost:5173")
    assert csv_settings.cors_origins == ["https://ops.example.com", "http://localhost:5173"]


def test_settings_load_root_env_regardless_of_cwd_and_respect_env_precedence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Backend loads root .env from any CWD while OS env vars still take precedence."""
    backend_dir = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(backend_dir)
    loaded = Settings()
    assert loaded.app_mode == "demonstration"
    assert loaded.persistence_backend == "memory"
    assert loaded.firebase_project_id == "resqswarm"
    assert loaded.firebase_check_revoked is True
    assert loaded.gemini_enabled is False

    monkeypatch.setenv("PERSISTENCE_BACKEND", "firestore")
    overridden = Settings()
    assert overridden.persistence_backend == "firestore"


def test_real_verifier_fails_closed_without_firebase_project_id() -> None:
    """Unoverridden Firebase verifier fails closed with 503 when FIREBASE_PROJECT_ID is unset."""
    demo_no_proj = Settings(APP_MODE="demonstration", FIREBASE_PROJECT_ID=None)
    client = _client_with_settings(demo_no_proj, override_verifier=False)
    req_id = client.get("/api/v1/relief-requests").json()[0]["id"]

    resp = client.post(
        "/api/v1/coordination/runs",
        headers={
            "Authorization": "Bearer any-token",
            "X-Operator-Id": "spoof-operator",
            "Idempotency-Key": "proj-fail-01",
        },
        json={"request_id": req_id},
    )
    assert resp.status_code == 503


def test_spoofed_operator_header_never_authenticates() -> None:
    """X-Operator-Id alone is ignored and never authenticates mutation endpoints."""
    settings = Settings(APP_MODE="demonstration", FIREBASE_PROJECT_ID="resqswarm")
    client = _client_with_settings(settings)
    req_id = client.get("/api/v1/relief-requests").json()[0]["id"]

    resp = client.post(
        "/api/v1/coordination/runs",
        headers={"X-Operator-Id": "demo-dispatcher", "Idempotency-Key": "spoof-demo-01"},
        json={"request_id": req_id},
    )
    assert resp.status_code == 401


def test_cors_allows_configured_origin_and_blocks_disallowed_origin() -> None:
    """CORS headers are emitted only for configured explicit origins."""
    settings = Settings(
        APP_MODE="demonstration",
        CORS_ORIGINS=["https://command.resqswarm.local"],
    )
    client = _client_with_settings(settings)

    allowed = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://command.resqswarm.local",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://command.resqswarm.local"
    assert allowed.headers.get("access-control-allow-credentials") != "true"

    blocked = client.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil.example.org",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None


def test_rate_limiter_enforces_429_on_excessive_mutations() -> None:
    """Sliding-window rate limiter blocks bursts exceeding configured limit."""
    settings = Settings(
        APP_MODE="demonstration",
        RATE_LIMIT_ENABLED=True,
        RATE_LIMIT_MUTATIONS_PER_MINUTE=2,
        RATE_LIMIT_WINDOW_SECONDS=60,
    )
    client = _client_with_settings(settings)
    critical_id = next(
        r["id"]
        for r in client.get("/api/v1/relief-requests").json()
        if r["urgency"] == UrgencyLevel.CRITICAL.value
    )
    headers = {"Authorization": "Bearer demo-op-jwt"}

    r1 = client.post(
        "/api/v1/coordination/runs",
        headers={**headers, "Idempotency-Key": "rate-1"},
        json={"request_id": critical_id},
    )
    r2 = client.post(
        "/api/v1/coordination/runs",
        headers={**headers, "Idempotency-Key": "rate-1"},
        json={"request_id": critical_id},
    )
    r3 = client.post(
        "/api/v1/coordination/runs",
        headers={**headers, "Idempotency-Key": "rate-1"},
        json={"request_id": critical_id},
    )

    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r3.status_code == 429
    assert int(r3.headers["Retry-After"]) >= 1


def test_demo_reset_endpoint_guards_and_execution() -> None:
    """Demo reset is disabled by default, requires admin auth, and restores seed state."""
    # Disabled by default even with admin key
    default_client = _client_with_settings(
        Settings(APP_MODE="demonstration", ADMIN_API_KEY="adm-secret")
    )
    disabled_resp = default_client.post(
        "/api/v1/demo/reset",
        headers={"X-API-Key": "adm-secret"},
    )
    assert disabled_resp.status_code == 403

    # Production rejects reset
    prod_client = _client_with_settings(
        Settings(APP_MODE="production", ADMIN_API_KEY="adm-secret", ALLOW_DEMO_RESET=False)
    )
    assert (
        prod_client.post("/api/v1/demo/reset", headers={"X-API-Key": "adm-secret"}).status_code
        == 403
    )

    # Enabled in demonstration mode requires valid admin key
    enabled_client = _client_with_settings(
        Settings(
            APP_MODE="demonstration",
            ALLOW_DEMO_RESET=True,
            ADMIN_API_KEY="adm-secret",
        )
    )
    assert enabled_client.post("/api/v1/demo/reset").status_code == 401
    assert (
        enabled_client.post("/api/v1/demo/reset", headers={"X-API-Key": "wrong"}).status_code
        == 403
    )

    # Mutate state via coordination, then reset back to 1 baseline delivery
    crit_id = next(
        r["id"]
        for r in enabled_client.get("/api/v1/relief-requests").json()
        if r["urgency"] == "critical"
    )
    enabled_client.post(
        "/api/v1/coordination/runs",
        headers={
            "Authorization": "Bearer demo-op-jwt",
            "Idempotency-Key": "before-reset-01",
        },
        json={"request_id": crit_id},
    )
    assert len(enabled_client.get("/api/v1/deliveries").json()) == 2

    # Non-admin Firebase token rejected with 403
    assert (
        enabled_client.post(
            "/api/v1/demo/reset",
            headers={"Authorization": "Bearer demo-op-jwt"},
        ).status_code
        == 403
    )

    # Admin Firebase claim succeeds
    reset_ok = enabled_client.post(
        "/api/v1/demo/reset",
        headers={"Authorization": "Bearer demo-admin-jwt"},
    )
    assert reset_ok.status_code == 200
    assert reset_ok.json()["status"] == "reset_complete"
    assert len(enabled_client.get("/api/v1/deliveries").json()) == 1


def test_secret_redacting_filter_and_safe_error_responses() -> None:
    """Log filter scrubs tokens/keys and unhandled exceptions never leak internals."""
    raw = "Authorization: Bearer super-secret-jwt X-API-Key=my-op-secret GEMINI_API_KEY=AIzaSyDummySecret123456"
    scrubbed = redact_secrets(raw)
    assert "super-secret-jwt" not in scrubbed
    assert "my-op-secret" not in scrubbed
    assert "AIzaSyDummySecret123456" not in scrubbed

    log_filter = SecretRedactingFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Failed using Bearer %s",
        args=("secret-token-value",),
        exc_info=None,
    )
    assert log_filter.filter(record) is True
    assert "secret-token-value" not in str(record.msg)

    # Unhandled exception returns generic 500 without leaking secret strings
    repos = create_seeded_repositories()
    repos.emergencies.list_emergencies = lambda: (_ for _ in ()).throw(
        RuntimeError("Sensitive internal DB DSN secret-leak-check")
    )
    app = create_app(settings=Settings(APP_MODE="demonstration"), repositories=repos)
    client = TestClient(app, raise_server_exceptions=False)
    err_resp = client.get("/api/v1/emergencies")
    assert err_resp.status_code == 500
    assert err_resp.json() == {"detail": "Internal server error."}
    assert "secret-leak-check" not in err_resp.text
