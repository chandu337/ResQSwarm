"""Smoke tests for the ResQSwarm Phase 0 API foundation."""

from app.core.config import Settings, get_settings
from app.main import create_app
from fastapi.testclient import TestClient


def test_health_endpoint_returns_operational() -> None:
    """GET /api/v1/health returns expected metadata and hides secrets."""
    test_settings = Settings(
        APP_MODE="demonstration",
        GEMINI_API_KEY="secret-test-key",
        ADMIN_API_KEY="secret-admin-key",
    )
    app = create_app(settings=test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings

    client = TestClient(app)
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "status": "operational",
        "service": "ResQSwarm API",
        "version": "0.1.0",
        "app_mode": "demonstration",
    }
    serialized = str(payload)
    assert "secret-test-key" not in serialized
    assert "secret-admin-key" not in serialized
