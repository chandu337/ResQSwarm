"""API integration tests for Phase 3 coordination, auth, and idempotency."""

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
from app.models import UrgencyLevel
from app.repositories import create_seeded_repositories
from fastapi.testclient import TestClient


def _offline_weather_client() -> OpenMeteoClient:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "latitude": 14.25,
                "longitude": 76.22,
                "current": {
                    "time": "2026-12-08T06:00",
                    "temperature_2m": 25.0,
                    "precipitation": 8.0,
                    "rain": 8.0,
                    "wind_speed_10m": 25.0,
                    "weather_code": 61,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


class _FakeTokenVerifier:
    """Deterministic unit-test stand-in for FirebaseTokenVerifier."""

    def __init__(self, *, require_config: bool = False) -> None:
        self._require_config = require_config

    def verify_id_token(self, id_token: str) -> AuthenticatedOperator:
        if self._require_config:
            raise FirebaseAuthVerificationError(
                503,
                "FIREBASE_PROJECT_ID must be configured for Firebase authentication.",
            )
        if id_token == "valid-firebase-operator-token":
            return AuthenticatedOperator(
                uid="test-operator-uid",
                email="operator@resqswarm.org",
                email_verified=True,
                role="operator",
            )
        raise FirebaseAuthVerificationError(401, "Invalid Firebase ID token.")


def _make_client(
    *,
    app_mode: str = "demonstration",
    firebase_project_id: str | None = "resqswarm",
) -> TestClient:
    settings = Settings(
        APP_MODE=app_mode,
        FIREBASE_PROJECT_ID=firebase_project_id,
    )
    repos = create_seeded_repositories()
    app = create_app(
        settings=settings,
        repositories=repos,
        weather_client=_offline_weather_client(),
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_firebase_token_verifier] = lambda: _FakeTokenVerifier(
        require_config=firebase_project_id is None
    )
    return TestClient(app)


def test_list_coordination_agents_endpoint() -> None:
    """GET /api/v1/coordination/agents exposes all six specialised agents."""
    client = _make_client()
    response = client.get("/api/v1/coordination/agents")
    assert response.status_code == 200
    agents = response.json()
    assert len(agents) == 6
    assert agents[0]["agent_role"] == "disaster_monitoring"
    assert agents[-1]["agent_role"] == "tracking_reporting"


def test_create_relief_request_and_coordinate_end_to_end() -> None:
    """Creating a relief request and running coordination produces delivery and 6 traces."""
    client = _make_client()
    headers = {"Authorization": "Bearer valid-firebase-operator-token"}

    emergency_id = client.get("/api/v1/emergencies").json()[0]["id"]
    create_resp = client.post(
        "/api/v1/relief-requests",
        headers=headers,
        json={
            "emergency_id": emergency_id,
            "requester_name": "Alderbrook Medical Post",
            "destination_name": "Alderbrook Village",
            "destination": {"latitude": 14.29, "longitude": 76.27},
            "destination_node_id": "V-ALDER",
            "urgency": UrgencyLevel.HIGH.value,
            "items": [{"sku": "WATER-10L", "quantity": 10}],
            "notes": "Urgent potable water replenishment",
        },
    )
    assert create_resp.status_code == 201
    new_req_id = create_resp.json()["id"]

    # Trigger coordination run
    run_resp = client.post(
        "/api/v1/coordination/runs",
        headers={**headers, "Idempotency-Key": "api-run-key-001"},
        json={"request_id": new_req_id},
    )
    assert run_resp.status_code == 201
    run_data = run_resp.json()
    assert run_data["success"] is True
    assert run_data["reused_from_idempotency"] is False
    assert run_data["delivery_order"] is not None
    assert len(run_data["traces"]) == 6

    run_id = run_data["run_id"]

    # Idempotent replay returns 200 and same run_id
    replay_resp = client.post(
        "/api/v1/coordination/runs",
        headers={**headers, "Idempotency-Key": "api-run-key-001"},
        json={"request_id": new_req_id},
    )
    assert replay_resp.status_code == 200
    assert replay_resp.json()["run_id"] == run_id
    assert replay_resp.json()["reused_from_idempotency"] is True

    # Retrieve run & ordered activities
    get_run = client.get(f"/api/v1/coordination/runs/{run_id}")
    assert get_run.status_code == 200
    assert get_run.json()["run_id"] == run_id

    get_acts = client.get(f"/api/v1/coordination/runs/{run_id}/activities")
    assert get_acts.status_code == 200
    acts = get_acts.json()
    assert [a["sequence"] for a in acts] == [1, 2, 3, 4, 5, 6]


def test_authentication_failures_and_invalid_coordination_requests() -> None:
    """Mutation endpoints reject unauthenticated callers, spoofed headers, and invalid tokens."""
    demo_client = _make_client()
    unauth = demo_client.post(
        "/api/v1/coordination/runs",
        json={"request_id": str(uuid4()), "idempotency_key": "unauth-key"},
    )
    assert unauth.status_code == 401

    # Spoofed X-Operator-Id header is never treated as authentication
    spoofed = demo_client.post(
        "/api/v1/coordination/runs",
        headers={"X-Operator-Id": "spoof", "Idempotency-Key": "spoof-key-test"},
        json={"request_id": str(uuid4())},
    )
    assert spoofed.status_code == 401

    # Invalid Firebase token returns 401
    wrong_key = demo_client.post(
        "/api/v1/coordination/runs",
        headers={"Authorization": "Bearer wrong-token", "X-Operator-Id": "spoof"},
        json={"request_id": str(uuid4()), "idempotency_key": "bad-key-test"},
    )
    assert wrong_key.status_code == 401

    # Missing FIREBASE_PROJECT_ID fails closed with 503
    misconfigured = _make_client(app_mode="demonstration", firebase_project_id=None)
    assert (
        misconfigured.post(
            "/api/v1/coordination/runs",
            headers={"Authorization": "Bearer valid-firebase-operator-token", "Idempotency-Key": "cfg-01"},
            json={"request_id": str(uuid4())},
        ).status_code
        == 503
    )

    # Missing request returns 404 when authenticated
    missing_req = demo_client.post(
        "/api/v1/coordination/runs",
        headers={
            "Authorization": "Bearer valid-firebase-operator-token",
            "Idempotency-Key": "missing-req-01",
        },
        json={"request_id": str(uuid4())},
    )
    assert missing_req.status_code == 404

    # Missing idempotency key returns 422
    missing_idem = demo_client.post(
        "/api/v1/coordination/runs",
        headers={"Authorization": "Bearer valid-firebase-operator-token"},
        json={"request_id": str(uuid4())},
    )
    assert missing_idem.status_code == 422

    # Missing run ID returns 404
    assert demo_client.get(f"/api/v1/coordination/runs/{uuid4()}").status_code == 404
    assert demo_client.get(f"/api/v1/coordination/runs/{uuid4()}/activities").status_code == 404
