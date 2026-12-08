"""Tests for TrackingReportingAgent lifecycle stages and completion guard."""

from decimal import Decimal

import httpx
import pytest
from app.agents import (
    CentralOrchestrator,
    CoordinationRunRequest,
    DeliveryTrackingStage,
    DeliveryTrackingUpdateRequest,
)
from app.clients import OpenMeteoClient
from app.core.config import Settings, get_settings
from app.core.firebase_auth import AuthenticatedOperator, get_firebase_token_verifier
from app.main import create_app
from app.models import DeliveryStatus, UrgencyLevel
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
                    "precipitation": 2.0,
                    "rain": 2.0,
                    "wind_speed_10m": 15.0,
                    "weather_code": 3,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


async def test_tracking_lifecycle_and_explicit_completion_guard() -> None:
    """Deliveries cannot be marked completed without verified_completion=True."""
    repos = create_seeded_repositories()
    orchestrator = CentralOrchestrator(repos, weather_client=_offline_weather_client())
    critical_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )

    run = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=critical_req.id, idempotency_key="track-life-001")
    )
    assert run.delivery_order is not None
    delivery_id = run.delivery_order.id
    assert run.delivery_order.status == DeliveryStatus.SCHEDULED

    # Dispatched -> In transit
    dispatched = orchestrator.tracking_agent.advance_delivery_stage(
        delivery_id,
        DeliveryTrackingUpdateRequest(target_stage=DeliveryTrackingStage.VEHICLE_DISPATCHED),
    )
    assert dispatched.status == DeliveryStatus.SCHEDULED
    assert dispatched.progress_pct == Decimal("15.0")

    in_transit = orchestrator.tracking_agent.advance_delivery_stage(
        delivery_id,
        DeliveryTrackingUpdateRequest(target_stage=DeliveryTrackingStage.IN_TRANSIT),
    )
    assert in_transit.status == DeliveryStatus.EN_ROUTE
    assert in_transit.progress_pct == Decimal("55.0")

    # Unverified completion must fail
    with pytest.raises(ValueError, match="verified_completion=True"):
        orchestrator.tracking_agent.advance_delivery_stage(
            delivery_id,
            DeliveryTrackingUpdateRequest(
                target_stage=DeliveryTrackingStage.COMPLETED,
                verified_completion=False,
            ),
        )

    # Verified completion succeeds
    completed = orchestrator.tracking_agent.advance_delivery_stage(
        delivery_id,
        DeliveryTrackingUpdateRequest(
            target_stage=DeliveryTrackingStage.COMPLETED,
            verified_completion=True,
        ),
    )
    assert completed.status == DeliveryStatus.DELIVERED
    assert completed.progress_pct == Decimal("100.0")


def test_tracking_failed_stage_via_api() -> None:
    """PATCH /api/v1/deliveries/{id}/tracking enforces completion guard and supports failed state."""
    settings = Settings(APP_MODE="demonstration")
    repos = create_seeded_repositories()
    app = create_app(
        settings=settings,
        repositories=repos,
        weather_client=_offline_weather_client(),
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_firebase_token_verifier] = lambda: type(
        "_StubVerifier",
        (),
        {
            "verify_id_token": staticmethod(
                lambda _tok: AuthenticatedOperator(
                    uid="op-track-1",
                    email="dispatcher@resqswarm.org",
                    email_verified=True,
                    role="operator",
                )
            )
        },
    )()
    client = TestClient(app)
    headers = {"Authorization": "Bearer test-firebase-token"}

    critical_req_id = next(
        r["id"]
        for r in client.get("/api/v1/relief-requests").json()
        if r["urgency"] == "critical"
    )
    run = client.post(
        "/api/v1/coordination/runs",
        headers={**headers, "Idempotency-Key": "api-track-001"},
        json={"request_id": critical_req_id},
    ).json()
    delivery_id = run["delivery_order"]["id"]

    # Unverified completion -> 422
    unverified = client.patch(
        f"/api/v1/deliveries/{delivery_id}/tracking",
        headers=headers,
        json={"target_stage": "completed", "verified_completion": False},
    )
    assert unverified.status_code == 422

    # Failed delivery -> 200 cancelled
    failed = client.patch(
        f"/api/v1/deliveries/{delivery_id}/tracking",
        headers=headers,
        json={"target_stage": "failed", "reason": "Landslide blocked final approach"},
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "cancelled"
