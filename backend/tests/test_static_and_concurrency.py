"""Tests for concurrent idempotency, delivery lifecycle transitions, and safe SPA serving."""

import asyncio
from pathlib import Path

import httpx
from app.agents import CentralOrchestrator, CoordinationRunRequest
from app.clients import OpenMeteoClient
from app.core.config import Settings, get_settings
from app.core.firebase_auth import AuthenticatedOperator, get_firebase_token_verifier
from app.main import create_app
from app.models import UrgencyLevel
from app.repositories import create_seeded_repositories
from fastapi.testclient import TestClient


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
                    "precipitation": 2.0,
                    "rain": 2.0,
                    "wind_speed_10m": 15.0,
                    "weather_code": 3,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


async def test_concurrent_coordination_requests_share_idempotency_safely() -> None:
    """Concurrent submissions with the same idempotency key create only one delivery."""
    repos = create_seeded_repositories()
    orchestrator = CentralOrchestrator(repos, weather_client=_mock_weather())
    critical_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )
    initial_deliveries = len(repos.deliveries.list_deliveries())

    results = await asyncio.gather(
        *[
            orchestrator.coordinate(
                CoordinationRunRequest(
                    request_id=critical_req.id,
                    idempotency_key="concurrent-burst-001",
                )
            )
            for _ in range(5)
        ]
    )

    assert len({res.run_id for res in results}) == 1
    assert sum(1 for res in results if not res.reused_from_idempotency) == 1
    assert sum(1 for res in results if res.reused_from_idempotency) == 4
    assert len(repos.deliveries.list_deliveries()) == initial_deliveries + 1


def test_invalid_delivery_lifecycle_transitions_rejected() -> None:
    """Terminal and backward delivery lifecycle transitions return HTTP 422."""
    settings = Settings(APP_MODE="demonstration")
    repos = create_seeded_repositories()
    app = create_app(
        settings=settings,
        repositories=repos,
        weather_client=_mock_weather(),
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_firebase_token_verifier] = lambda: type(
        "_StubVerifier",
        (),
        {
            "verify_id_token": staticmethod(
                lambda _tok: AuthenticatedOperator(
                    uid="op-lifecycle-1",
                    email="dispatcher@resqswarm.org",
                    email_verified=True,
                    role="operator",
                )
            )
        },
    )()
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-firebase-token"}

    # Seeded baseline delivery is already DELIVERED (terminal)
    baseline_id = client.get("/api/v1/deliveries").json()[0]["id"]
    from_terminal = client.patch(
        f"/api/v1/deliveries/{baseline_id}/tracking",
        headers=headers,
        json={"target_stage": "in_transit"},
    )
    assert from_terminal.status_code == 422
    assert "Invalid delivery lifecycle transition" in from_terminal.json()["detail"]

    # Create a new scheduled delivery and test backward transition
    crit_id = next(
        r["id"]
        for r in client.get("/api/v1/relief-requests").json()
        if r["urgency"] == "critical"
    )
    run = client.post(
        "/api/v1/coordination/runs",
        headers={**headers, "Idempotency-Key": "lifecycle-check-01"},
        json={"request_id": crit_id},
    ).json()
    del_id = run["delivery_order"]["id"]

    # Move to in_transit -> backward to vehicle_dispatched must be rejected
    assert (
        client.patch(
            f"/api/v1/deliveries/{del_id}/tracking",
            headers=headers,
            json={"target_stage": "in_transit"},
        ).status_code
        == 200
    )
    backward = client.patch(
        f"/api/v1/deliveries/{del_id}/tracking",
        headers=headers,
        json={"target_stage": "vehicle_dispatched"},
    )
    assert backward.status_code == 422


def test_safe_spa_static_serving_and_path_traversal_protection(tmp_path: Path) -> None:
    """Static SPA serving preserves API 404s and blocks dotfiles and traversal."""
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>ResQSwarm SPA</body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")
    (tmp_path / ".env").write_text("GEMINI_API_KEY=do-not-expose", encoding="utf-8")

    settings = Settings(
        APP_MODE="demonstration",
        SERVE_STATIC_FRONTEND=True,
        STATIC_FRONTEND_DIR=str(dist_dir),
    )
    app = create_app(settings=settings, repositories=create_seeded_repositories())
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)

    # Root and SPA sub-route serve index.html
    assert client.get("/").status_code == 200
    assert "ResQSwarm SPA" in client.get("/").text
    assert "ResQSwarm SPA" in client.get("/disaster-map").text

    # Built asset loads cleanly
    asset = client.get("/assets/app.js")
    assert asset.status_code == 200
    assert "console.log('ok')" in asset.text

    # API 404 is never swallowed by SPA fallback
    api_404 = client.get("/api/v1/nonexistent-endpoint")
    assert api_404.status_code == 404
    assert api_404.json()["detail"] == "API endpoint not found."

    # Missing asset returns 404, not index.html
    assert client.get("/assets/missing.js").status_code == 404

    # Dotfiles and traversal attempts never expose secrets
    assert client.get("/.env").status_code == 404
    traversal = client.get("/../.env")
    assert traversal.status_code == 404
    assert "do-not-expose" not in traversal.text
