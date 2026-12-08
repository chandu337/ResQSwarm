"""Tests for restricted public-demo read API and production data isolation."""

from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx
from app.clients import OpenMeteoClient
from app.core.config import Settings, get_settings
from app.core.firebase_auth import (
    AuthenticatedOperator,
    FirebaseAuthVerificationError,
    get_firebase_token_verifier,
)
from app.main import create_app
from app.models import (
    DataSourceType,
    DisasterType,
    Emergency,
    EmergencyStatus,
    GeographicLocation,
    UrgencyLevel,
)
from app.repositories import (
    create_seeded_repositories,
)
from fastapi.testclient import TestClient


class _FakeFirebaseVerifier:
    def verify_id_token(self, id_token: str) -> AuthenticatedOperator:
        if id_token == "valid-operator-jwt":
            return AuthenticatedOperator(
                uid="op-uid-prod-1",
                email="operator@resqswarm.org",
                email_verified=True,
                role="operator",
            )
        raise FirebaseAuthVerificationError(401, "Invalid Firebase ID token.")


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
                    "precipitation": 2.0,
                    "rain": 2.0,
                    "wind_speed_10m": 15.0,
                    "weather_code": 3,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


def _build_prod_test_app() -> tuple[TestClient, object]:
    repos = create_seeded_repositories()
    settings = Settings(
        APP_MODE="production",
        PERSISTENCE_BACKEND="memory",
        FIREBASE_PROJECT_ID="resqswarm",
        FIREBASE_CHECK_REVOKED=True,
        ALLOW_DEMO_RESET=False,
        GEMINI_ENABLED=False,
        SERVE_STATIC_FRONTEND=False,
        ADMIN_API_KEY="adm-secret-test",
    )
    app = create_app(
        settings=settings,
        repositories=repos,
        weather_client=_mock_weather(),
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_firebase_token_verifier] = lambda: _FakeFirebaseVerifier()
    return TestClient(app), repos


def test_public_demo_snapshot_returns_seeded_scenario_without_auth() -> None:
    """Guest caller gets 200 on /public-demo/snapshot with Riverbend Valley demo records."""
    client, _repos = _build_prod_test_app()

    resp = client.get("/api/v1/public-demo/snapshot")
    assert resp.status_code == 200
    payload = resp.json()

    assert payload["read_only"] is True
    assert payload["health"]["status"] == "operational"
    assert payload["health"]["app_mode"] == "production"
    assert len(payload["emergencies"]) == 1
    assert "Riverbend Valley" in payload["emergencies"][0]["title"]
    assert len(payload["relief_requests"]) == 3
    assert len(payload["suppliers"]) == 3
    assert len(payload["inventory"]["items"]) == 4
    assert len(payload["inventory"]["stocks"]) == 12
    assert len(payload["vehicles"]) == 3
    assert len(payload["roads"]) == 12
    assert len(payload["deliveries"]) == 1
    assert len(payload["agent_activities"]) == 1
    assert len(payload["agent_descriptors"]) == 6
    assert "adm-secret-test" not in resp.text


def test_public_demo_excludes_non_demo_and_new_operator_records() -> None:
    """Public demo never reveals non-demo records or newly created operator dispatches."""
    client, repos = _build_prod_test_app()
    op_headers = {"Authorization": "Bearer valid-operator-jwt"}

    # Add a non-demo emergency directly to repository
    private_emergency = Emergency(
        id=uuid4(),
        title="CONFIDENTIAL LIVE INCIDENT 2026",
        disaster_type=DisasterType.LANDSLIDE,
        severity=5,
        status=EmergencyStatus.ACTIVE,
        epicenter=GeographicLocation(latitude=15.0, longitude=77.0, name="Restricted Sector"),
        affected_radius_km=Decimal("10.0"),
        affected_locations=[],
        description="Confidential operational emergency not for public demo.",
        is_demonstration=False,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
    )
    repos.emergencies.create_emergency(private_emergency)

    # Authenticated operator creates a new relief request and runs coordination (creates delivery + traces)
    demo_emergency_id = client.get("/api/v1/emergencies", headers=op_headers).json()[0]["id"]
    create_resp = client.post(
        "/api/v1/relief-requests",
        headers=op_headers,
        json={
            "emergency_id": demo_emergency_id,
            "requester_name": "Internal Operator Test Request",
            "destination_name": "Alderbrook Village",
            "destination": {"latitude": 14.29, "longitude": 76.27},
            "destination_node_id": "V-ALDER",
            "urgency": UrgencyLevel.HIGH.value,
            "items": [{"sku": "WATER-10L", "quantity": 5}],
            "notes": "Private operator note that must not leak to public demo.",
        },
    )
    assert create_resp.status_code == 201
    new_req_id = create_resp.json()["id"]

    run_resp = client.post(
        "/api/v1/coordination/runs",
        headers={**op_headers, "Idempotency-Key": "op-prod-run-01"},
        json={"request_id": new_req_id},
    )
    assert run_resp.status_code == 201
    new_delivery_id = run_resp.json()["delivery_order"]["id"]

    # Public demo snapshot still returns ONLY the seeded demo records (no leak!)
    demo_resp = client.get("/api/v1/public-demo/snapshot")
    assert demo_resp.status_code == 200
    assert "CONFIDENTIAL LIVE INCIDENT 2026" not in demo_resp.text
    assert "Internal Operator Test Request" not in demo_resp.text
    assert "Private operator note" not in demo_resp.text
    assert new_req_id not in {r["id"] for r in demo_resp.json()["relief_requests"]}
    assert new_delivery_id not in {d["id"] for d in demo_resp.json()["deliveries"]}
    assert len(demo_resp.json()["emergencies"]) == 1
    assert len(demo_resp.json()["relief_requests"]) == 3
    assert len(demo_resp.json()["deliveries"]) == 1
    assert len(demo_resp.json()["agent_activities"]) == 1

    # In production mode, unauthenticated callers are blocked from operational read endpoints too
    for path in (
        "/api/v1/emergencies",
        "/api/v1/relief-requests",
        "/api/v1/suppliers",
        "/api/v1/inventory",
        "/api/v1/vehicles",
        "/api/v1/roads",
        "/api/v1/deliveries",
        "/api/v1/agent-activities",
        "/api/v1/coordination/agents",
        f"/api/v1/coordination/runs/{run_resp.json()['run_id']}",
        f"/api/v1/coordination/runs/{run_resp.json()['run_id']}/activities",
    ):
        assert client.get(path).status_code == 401

    # Authenticated operators retain full operational access
    auth_reqs = client.get("/api/v1/relief-requests", headers=op_headers)
    assert auth_reqs.status_code == 200
    assert len(auth_reqs.json()) == 4
    assert any(r["id"] == new_req_id for r in auth_reqs.json())


def test_guest_cannot_perform_any_mutation_directly() -> None:
    """Unauthenticated guest requests fail with 401 across every mutation/admin endpoint."""
    client, _repos = _build_prod_test_app()
    demo_snapshot = client.get("/api/v1/public-demo/snapshot").json()
    req_id = demo_snapshot["relief_requests"][0]["id"]
    delivery_id = demo_snapshot["deliveries"][0]["id"]

    assert client.post("/api/v1/relief-requests", json={}).status_code == 401
    assert (
        client.post(
            "/api/v1/coordination/runs",
            headers={"Idempotency-Key": "guest-try-01"},
            json={"request_id": req_id},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/coordination/interpret-notes",
            json={"notes": "Need supplies"},
        ).status_code
        == 401
    )
    assert (
        client.patch(
            f"/api/v1/deliveries/{delivery_id}/tracking",
            json={"target_stage": "in_transit"},
        ).status_code
        == 401
    )
    assert client.post("/api/v1/demo/reset").status_code == 401


def test_firestore_production_path_wires_public_demo_safely() -> None:
    """Public demo works cleanly when create_app uses production Firestore wiring."""
    with (
        patch("app.repositories.firestore_repo.firestore.Client") as client_cls,
        patch(
            "app.core.firebase_credentials.service_account.Credentials.from_service_account_info",
            return_value=MagicMock(),
        ),
    ):
        fake_client = MagicMock()
        fake_client.collection.return_value.stream.return_value = []
        client_cls.return_value = fake_client
        prod_settings = Settings(
            APP_MODE="production",
            PERSISTENCE_BACKEND="firestore",
            FIREBASE_PROJECT_ID="resqswarm",
            FIREBASE_CHECK_REVOKED=True,
            ALLOW_DEMO_RESET=False,
            GEMINI_ENABLED=False,
            SERVE_STATIC_FRONTEND=False,
            FIREBASE_SERVICE_ACCOUNT_JSON=(
                '{"type":"service_account","project_id":"resqswarm",'
                '"private_key":"k","client_email":"sa@resqswarm.iam.gserviceaccount.com"}'
            ),
        )
        app = create_app(settings=prod_settings, weather_client=_mock_weather())
        app.dependency_overrides[get_settings] = lambda: prod_settings
        client = TestClient(app)

        snap = client.get("/api/v1/public-demo/snapshot")
        assert snap.status_code == 200
        assert snap.json()["read_only"] is True
        assert client.get("/api/v1/emergencies").status_code == 401
        assert client.post("/api/v1/relief-requests", json={}).status_code == 401
