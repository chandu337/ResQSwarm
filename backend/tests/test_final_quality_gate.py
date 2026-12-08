"""Final quality-gate verification tests across seeded scenario, inventory, fleet, and deliveries."""

from decimal import Decimal

import httpx
from app.agents import (
    CentralOrchestrator,
    CoordinationRunRequest,
    DeliveryTrackingStage,
    DeliveryTrackingUpdateRequest,
)
from app.clients import OpenMeteoClient
from app.models import (
    AgentRole,
    DeliveryStatus,
    UrgencyLevel,
    VehicleStatus,
    WorkflowState,
)
from app.repositories import create_seeded_repositories


def _mock_cached_weather_client() -> OpenMeteoClient:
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
                    "wind_speed_10m": 22.0,
                    "weather_code": 61,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport), ttl_seconds=300.0)


async def test_full_seeded_three_village_coordination_conservation_and_lifecycles() -> None:
    """Verify Alderbrook + Cedarford coordination preserves stock math, fleet rules, and delivery stages."""
    repos = create_seeded_repositories()
    initial_stocks = {s.id: s.quantity_available for s in repos.inventory.list_stocks()}
    initial_total_units = sum(initial_stocks.values())
    assert initial_total_units == 800

    weather_client = _mock_cached_weather_client()
    orchestrator = CentralOrchestrator(repos, weather_client=weather_client)

    requests = repos.emergencies.list_relief_requests()
    alderbrook_req = next(r for r in requests if r.urgency == UrgencyLevel.CRITICAL)
    cedarford_req = next(r for r in requests if r.urgency == UrgencyLevel.HIGH)

    # 1. Coordinate Alderbrook (critical)
    run1 = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=alderbrook_req.id, idempotency_key="gate-alderbrook-1")
    )
    assert run1.success is True
    assert run1.workflow_state == WorkflowState.COMPLETED
    assert run1.monitoring is not None and run1.monitoring.weather_snapshot.cache_hit is False
    assert run1.delivery_order is not None
    assert run1.delivery_order.status == DeliveryStatus.SCHEDULED
    assert run1.delivery_order.progress_pct == Decimal("0.0")
    assert [t.sequence for t in run1.traces] == [1, 2, 3, 4, 5, 6]

    # 2. Coordinate Cedarford (high) -> hits Open-Meteo TTL cache
    run2 = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=cedarford_req.id, idempotency_key="gate-cedarford-2")
    )
    assert run2.success is True
    assert run2.workflow_state == WorkflowState.COMPLETED
    assert run2.monitoring is not None
    assert run2.monitoring.weather_snapshot.cache_hit is True
    assert run2.monitoring.weather_snapshot.source_label == "CACHED: Open-Meteo API"
    assert run2.supply is not None and "Westgate" in (run2.supply.selected_supplier_name or "")
    assert run2.fleet is not None and run2.fleet.selected_callsign == "RESQ-VAN-02"
    assert run2.routing is not None and run2.routing.selected_route is not None
    assert run2.routing.selected_route.origin_node_id == "S-WEST"
    assert run2.routing.selected_route.destination_node_id == "V-CEDAR"
    assert "RS-04" not in run2.routing.selected_route.segment_codes
    assert "RS-09" not in run2.routing.selected_route.segment_codes
    assert run2.delivery_order is not None
    assert run2.delivery_order.status == DeliveryStatus.SCHEDULED
    assert [t.agent_role for t in run2.traces] == [
        AgentRole.DISASTER_MONITORING,
        AgentRole.SUPPLY_INVENTORY,
        AgentRole.ROUTE_OPTIMISATION,
        AgentRole.FLEET_MANAGEMENT,
        AgentRole.RELIEF_COORDINATION,
        AgentRole.TRACKING_REPORTING,
    ]

    # 3. Verify exact stock conservation (available + reserved == total == 800)
    final_stocks = repos.inventory.list_stocks()
    total_avail = sum(s.quantity_available for s in final_stocks)
    total_res = sum(s.quantity_reserved for s in final_stocks)
    assert total_avail + total_res == initial_total_units
    assert total_avail == 640
    assert total_res == 160
    for stock in final_stocks:
        assert stock.quantity_available + stock.quantity_reserved == initial_stocks[stock.id]

    # 4. Verify fleet consistency (0 available, 2 assigned, 1 maintenance never selected)
    vehicles = repos.vehicles.list_vehicles()
    assert sum(1 for v in vehicles if v.status == VehicleStatus.AVAILABLE) == 0
    assert sum(1 for v in vehicles if v.status == VehicleStatus.ASSIGNED) == 2
    maint = next(v for v in vehicles if v.status == VehicleStatus.MAINTENANCE)
    assert maint.callsign == "RESQ-TRK-03"
    assert maint.assigned_delivery_id is None

    # 5. Verify deliveries & agent trace counts (3 deliveries, 13 total activities)
    deliveries = repos.deliveries.list_deliveries()
    assert len(deliveries) == 3
    statuses_by_req = {d.request_id: d.status for d in deliveries}
    assert statuses_by_req[alderbrook_req.id] == DeliveryStatus.SCHEDULED
    assert statuses_by_req[cedarford_req.id] == DeliveryStatus.SCHEDULED
    pinehaven_req = next(r for r in requests if r.urgency == UrgencyLevel.MEDIUM)
    assert statuses_by_req[pinehaven_req.id] == DeliveryStatus.DELIVERED
    assert len(repos.agent_activities.list_activities()) == 13

    # 6. Confirm physical completion still requires verified_completion=True
    assert (
        orchestrator.tracking_agent.advance_delivery_stage(
            run2.delivery_order.id,
            DeliveryTrackingUpdateRequest(
                target_stage=DeliveryTrackingStage.COMPLETED,
                verified_completion=True,
            ),
        ).status
        == DeliveryStatus.DELIVERED
    )
