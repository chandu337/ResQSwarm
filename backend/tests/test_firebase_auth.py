"""Dedicated tests for Firebase Admin ID token verification and RBAC endpoints."""

from unittest.mock import MagicMock, patch

import httpx
from app.clients import OpenMeteoClient
from app.core.config import Settings, get_settings
from app.core.firebase_auth import AuthenticatedOperator, FirebaseTokenVerifier
from app.main import create_app
from app.repositories import create_seeded_repositories
from fastapi.testclient import TestClient
from firebase_admin import auth as fb_auth


def _mock_weather() -> OpenMeteoClient:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "latitude": 14.25,
                "longitude": 76.22,
                "current": {
                    "time": "2026-12-08T06:00",
                    "temperature_2m": 24.0,
                    "precipitation": 1.0,
                    "rain": 1.0,
                    "wind_speed_10m": 12.0,
                    "weather_code": 2,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


def _make_app_client(*, allow_demo_reset: bool = False) -> TestClient:
    settings = Settings(
        APP_MODE="demonstration",
        FIREBASE_PROJECT_ID="resqswarm",
        ALLOW_DEMO_RESET=allow_demo_reset,
    )
    repos = create_seeded_repositories()
    app = create_app(settings=settings, repositories=repos, weather_client=_mock_weather())
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app, raise_server_exceptions=False)


def test_firebase_token_verifier_extracts_operator_and_admin_claims() -> None:
    """Verifier validates claims via firebase_admin.auth.verify_id_token(check_revoked=True)."""
    fake_app = MagicMock()
    verifier = FirebaseTokenVerifier(project_id="resqswarm", check_revoked=True)

    with (
        patch("app.core.firebase_auth._get_or_init_firebase_app", return_value=fake_app),
        patch("app.core.firebase_auth.auth.verify_id_token") as verify_mock,
    ):
        verify_mock.return_value = {
            "uid": "firebase-uid-op-1",
            "email": "operator@resqswarm.org",
            "email_verified": True,
            "firebase": {"sign_in_provider": "password"},
        }
        operator = verifier.verify_id_token("valid-operator-jwt")
        assert isinstance(operator, AuthenticatedOperator)
        assert operator.uid == "firebase-uid-op-1"
        assert operator.email == "operator@resqswarm.org"
        assert operator.email_verified is True
        assert operator.role == "operator"
        assert operator.auth_provider == "password"
        verify_mock.assert_called_once_with(
            "valid-operator-jwt",
            app=fake_app,
            check_revoked=True,
        )

        verify_mock.return_value = {
            "uid": "firebase-uid-admin-1",
            "email": "admin@resqswarm.org",
            "email_verified": True,
            "admin": True,
        }
        admin = verifier.verify_id_token("valid-admin-jwt")
        assert admin.role == "admin"


def test_all_mutation_endpoints_require_valid_firebase_bearer_token() -> None:
    """Unauthenticated, spoofed X-Operator-Id, expired, and revoked requests fail with 401/403."""
    client = _make_app_client()
    crit_req_id = client.get("/api/v1/relief-requests").json()[0]["id"]
    delivery_id = client.get("/api/v1/deliveries").json()[0]["id"]

    # Health check stays public for Cloud Run readiness probes
    assert client.get("/api/v1/health").status_code == 200

    # Spoofed X-Operator-Id without Firebase Bearer token must fail 401 everywhere
    spoof_headers = {"X-Operator-Id": "spoofed-operator"}
    assert client.post("/api/v1/relief-requests", headers=spoof_headers, json={}).status_code == 401
    assert (
        client.post(
            "/api/v1/coordination/runs",
            headers={**spoof_headers, "Idempotency-Key": "spoof-key-01"},
            json={"request_id": crit_req_id},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/coordination/interpret-notes",
            headers=spoof_headers,
            json={"notes": "Need drinking water"},
        ).status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/v1/deliveries/{delivery_id}/tracking",
            headers=spoof_headers,
            json={"target_stage": "in_transit"},
        ).status_code
        == 401
    )

    # Expired / revoked / invalid tokens mapped via mocked Firebase SDK exceptions
    with (
        patch("app.core.firebase_auth._get_or_init_firebase_app", return_value=MagicMock()),
        patch("app.core.firebase_auth.auth.verify_id_token") as verify_mock,
    ):
        verify_mock.side_effect = fb_auth.ExpiredIdTokenError("expired", None)
        expired_resp = client.post(
            "/api/v1/coordination/interpret-notes",
            headers={"Authorization": "Bearer expired-token"},
            json={"notes": "Water needed"},
        )
        assert expired_resp.status_code == 401
        assert "expired" in expired_resp.json()["detail"].lower()

        verify_mock.side_effect = fb_auth.RevokedIdTokenError("revoked")
        revoked_resp = client.post(
            "/api/v1/coordination/interpret-notes",
            headers={"Authorization": "Bearer revoked-token"},
            json={"notes": "Water needed"},
        )
        assert revoked_resp.status_code == 401
        assert "revoked" in revoked_resp.json()["detail"].lower()

        verify_mock.side_effect = fb_auth.UserDisabledError("disabled")
        disabled_resp = client.post(
            "/api/v1/coordination/interpret-notes",
            headers={"Authorization": "Bearer disabled-token"},
            json={"notes": "Water needed"},
        )
        assert disabled_resp.status_code == 403

        verify_mock.side_effect = fb_auth.InvalidIdTokenError("bad signature")
        invalid_resp = client.post(
            "/api/v1/coordination/interpret-notes",
            headers={"Authorization": "Bearer tampered-token"},
            json={"notes": "Water needed"},
        )
        assert invalid_resp.status_code == 401


def test_authenticated_operator_coordination_and_admin_rbac() -> None:
    """Verified operator runs coordination; non-admin gets 403 on admin reset; admin claim gets 200."""
    client = _make_app_client(allow_demo_reset=True)
    req_id = next(
        r["id"] for r in client.get("/api/v1/relief-requests").json() if r["urgency"] == "critical"
    )

    def _fake_verify(token: str, *, app: object, check_revoked: bool = True) -> dict[str, object]:
        if token == "op-jwt":
            return {
                "uid": "uid-operator-1",
                "email": "dispatcher@resqswarm.org",
                "email_verified": True,
                "firebase": {"sign_in_provider": "password"},
            }
        if token == "admin-jwt":
            return {
                "uid": "uid-admin-1",
                "email": "commander@resqswarm.org",
                "email_verified": True,
                "admin": True,
                "firebase": {"sign_in_provider": "password"},
            }
        raise fb_auth.InvalidIdTokenError("invalid")

    with (
        patch("app.core.firebase_auth._get_or_init_firebase_app", return_value=MagicMock()),
        patch("app.core.firebase_auth.auth.verify_id_token", side_effect=_fake_verify),
    ):
        # Standard operator runs 6-agent coordination workflow
        coord_resp = client.post(
            "/api/v1/coordination/runs",
            headers={"Authorization": "Bearer op-jwt", "Idempotency-Key": "fb-auth-run-01"},
            json={"request_id": req_id},
        )
        assert coord_resp.status_code == 201
        assert len(coord_resp.json()["traces"]) == 6

        # Standard operator is forbidden from admin demo reset
        non_admin_reset = client.post(
            "/api/v1/demo/reset",
            headers={"Authorization": "Bearer op-jwt"},
        )
        assert non_admin_reset.status_code == 403

        # Admin operator with `admin: true` custom claim succeeds
        admin_reset = client.post(
            "/api/v1/demo/reset",
            headers={"Authorization": "Bearer admin-jwt"},
        )
        assert admin_reset.status_code == 200
        assert admin_reset.json()["status"] == "reset_complete"
