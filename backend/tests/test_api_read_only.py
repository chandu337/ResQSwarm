"""Integration tests for Phase 1 read-only API endpoints."""

from uuid import uuid4

from app.core.config import Settings, get_settings
from app.main import create_app
from app.repositories import create_in_memory_repositories, create_seeded_repositories
from fastapi.testclient import TestClient


def _build_test_client(*, seeded: bool = True) -> TestClient:
    test_settings = Settings(
        APP_MODE="demonstration",
        GEMINI_API_KEY="do-not-leak-gemini-key",
        ADMIN_API_KEY="do-not-leak-admin-key",
    )
    repositories = (
        create_seeded_repositories() if seeded else create_in_memory_repositories()
    )
    app = create_app(settings=test_settings, repositories=repositories)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app)


def test_read_only_endpoints_return_expected_seeded_structures() -> None:
    """All Phase 1 GET endpoints return 200 and accurate seeded counts."""
    client = _build_test_client(seeded=True)

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "operational"

    emergencies = client.get("/api/v1/emergencies")
    assert emergencies.status_code == 200
    emergencies_data = emergencies.json()
    assert len(emergencies_data) == 1
    emergency_id = emergencies_data[0]["id"]

    single_emergency = client.get(f"/api/v1/emergencies/{emergency_id}")
    assert single_emergency.status_code == 200
    assert single_emergency.json()["id"] == emergency_id

    relief_requests = client.get("/api/v1/relief-requests")
    assert relief_requests.status_code == 200
    assert len(relief_requests.json()) == 3

    suppliers = client.get("/api/v1/suppliers")
    assert suppliers.status_code == 200
    assert len(suppliers.json()) == 3

    inventory = client.get("/api/v1/inventory")
    assert inventory.status_code == 200
    inventory_data = inventory.json()
    assert len(inventory_data["items"]) == 4
    assert len(inventory_data["stocks"]) == 12

    vehicles = client.get("/api/v1/vehicles")
    assert vehicles.status_code == 200
    assert len(vehicles.json()) == 3

    roads = client.get("/api/v1/roads")
    assert roads.status_code == 200
    assert len(roads.json()) >= 10

    deliveries = client.get("/api/v1/deliveries")
    assert deliveries.status_code == 200
    assert len(deliveries.json()) == 1

    activities = client.get("/api/v1/agent-activities")
    assert activities.status_code == 200
    assert len(activities.json()) == 1

    # Ensure secrets are never present in any endpoint payload
    combined = (
        emergencies.text
        + suppliers.text
        + inventory.text
        + vehicles.text
        + roads.text
        + deliveries.text
        + activities.text
    )
    assert "do-not-leak-gemini-key" not in combined
    assert "do-not-leak-admin-key" not in combined


def test_missing_emergency_returns_404() -> None:
    """Requesting a nonexistent emergency ID returns HTTP 404."""
    client = _build_test_client(seeded=True)
    response = client.get(f"/api/v1/emergencies/{uuid4()}")
    assert response.status_code == 404


def test_isolated_empty_repository_injection() -> None:
    """Injecting an unseeded RepositoryContainer yields empty lists cleanly."""
    client = _build_test_client(seeded=False)
    assert client.get("/api/v1/emergencies").json() == []
    assert client.get("/api/v1/suppliers").json() == []
    assert client.get("/api/v1/vehicles").json() == []
