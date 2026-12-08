"""Tests for Central Orchestrator workflow, idempotency, and saga compensation."""

import httpx
from app.agents import CentralOrchestrator, CoordinationRunRequest
from app.clients import OpenMeteoClient
from app.models import (
    AgentRole,
    DeliveryStatus,
    ReliefRequestStatus,
    RoadStatus,
    UrgencyLevel,
    VehicleStatus,
    WorkflowState,
)
from app.repositories import create_seeded_repositories


def _offline_weather_client() -> OpenMeteoClient:
    def fail_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("Offline test", request=request)

    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=httpx.MockTransport(fail_handler)))


async def test_orchestrator_full_seeded_workflow_and_ordered_traces() -> None:
    """Full 6-agent workflow succeeds, reserves stock, assigns vehicle, and records 6 traces."""
    repos = create_seeded_repositories()
    orchestrator = CentralOrchestrator(repos, weather_client=_offline_weather_client())
    critical_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )

    result = await orchestrator.coordinate(
        CoordinationRunRequest(
            request_id=critical_req.id,
            idempotency_key="run-alderbrook-001",
        )
    )

    assert result.success is True
    assert result.reused_from_idempotency is False
    assert result.workflow_state == WorkflowState.COMPLETED
    assert result.state_history == [
        WorkflowState.CREATED,
        WorkflowState.MONITORING,
        WorkflowState.PLANNING,
        WorkflowState.VALIDATING,
        WorkflowState.RESERVING,
        WorkflowState.DISPATCHING,
        WorkflowState.COMPLETED,
    ]
    assert result.delivery_order is not None
    assert result.delivery_order.status == DeliveryStatus.SCHEDULED
    assert len(result.traces) == 6
    assert [t.sequence for t in result.traces] == [1, 2, 3, 4, 5, 6]
    assert [t.agent_role for t in result.traces] == [
        AgentRole.DISASTER_MONITORING,
        AgentRole.SUPPLY_INVENTORY,
        AgentRole.ROUTE_OPTIMISATION,
        AgentRole.FLEET_MANAGEMENT,
        AgentRole.RELIEF_COORDINATION,
        AgentRole.TRACKING_REPORTING,
    ]
    assert all(t.used_external_ai is False for t in result.traces)

    # Stock reserved accurately and vehicle assigned
    updated_req = repos.emergencies.get_relief_request(critical_req.id)
    assert updated_req is not None and updated_req.status == ReliefRequestStatus.ALLOCATED
    assigned_veh = repos.vehicles.get_vehicle(result.delivery_order.vehicle_id)
    assert assigned_veh is not None and assigned_veh.status == VehicleStatus.ASSIGNED
    assert all(s.quantity_available >= 0 for s in repos.inventory.list_stocks())


async def test_orchestrator_idempotency_prevents_duplicate_orders_and_reservations() -> None:
    """Reusing the same idempotency key replays result without mutating stock or deliveries."""
    repos = create_seeded_repositories()
    orchestrator = CentralOrchestrator(repos, weather_client=_offline_weather_client())
    critical_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )
    high_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.HIGH
    )

    first = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=critical_req.id, idempotency_key="same-key-001")
    )
    deliveries_after_first = len(repos.deliveries.list_deliveries())
    stocks_after_first = {s.id: s.quantity_available for s in repos.inventory.list_stocks()}

    replay = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=critical_req.id, idempotency_key="same-key-001")
    )
    assert replay.run_id == first.run_id
    assert replay.reused_from_idempotency is True
    assert len(repos.deliveries.list_deliveries()) == deliveries_after_first
    assert {s.id: s.quantity_available for s in repos.inventory.list_stocks()} == stocks_after_first

    # Different key runs a separate workflow for the high-priority request
    second = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=high_req.id, idempotency_key="distinct-key-002")
    )
    assert second.run_id != first.run_id
    assert second.success is True
    assert len(repos.deliveries.list_deliveries()) == deliveries_after_first + 1


async def test_orchestrator_handles_blocked_routes_and_unavailable_fleet_without_reserving() -> None:
    """When route or fleet is infeasible, stock is untouched and failure traces are stored."""
    # Case 1: All roads blocked
    repos_blocked = create_seeded_repositories()
    for seg in repos_blocked.roads.list_segments():
        repos_blocked.roads.update_segment(seg.model_copy(update={"status": RoadStatus.BLOCKED}))
    orch_blocked = CentralOrchestrator(repos_blocked, weather_client=_offline_weather_client())
    req = next(
        r for r in repos_blocked.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )
    res_blocked = await orch_blocked.coordinate(
        CoordinationRunRequest(request_id=req.id, idempotency_key="blocked-roads-run")
    )
    assert res_blocked.success is False
    assert res_blocked.workflow_state == WorkflowState.FAILED
    assert res_blocked.delivery_order is None
    assert all(s.quantity_reserved == 0 for s in repos_blocked.inventory.list_stocks())
    assert len(res_blocked.traces) >= 4

    # Case 2: All vehicles in maintenance
    repos_no_fleet = create_seeded_repositories()
    for veh in repos_no_fleet.vehicles.list_vehicles():
        repos_no_fleet.vehicles.update_vehicle(
            veh.model_copy(update={"status": VehicleStatus.MAINTENANCE})
        )
    orch_no_fleet = CentralOrchestrator(repos_no_fleet, weather_client=_offline_weather_client())
    req2 = next(
        r for r in repos_no_fleet.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )
    res_no_fleet = await orch_no_fleet.coordinate(
        CoordinationRunRequest(request_id=req2.id, idempotency_key="no-fleet-run")
    )
    assert res_no_fleet.success is False
    assert res_no_fleet.workflow_state == WorkflowState.FAILED
    assert all(s.quantity_reserved == 0 for s in repos_no_fleet.inventory.list_stocks())


async def test_orchestrator_compensates_stock_and_vehicle_when_delivery_creation_fails() -> None:
    """If delivery persistence fails after reservation, stock and vehicle state roll back cleanly."""
    repos = create_seeded_repositories()
    stocks_before = {s.id: s.quantity_available for s in repos.inventory.list_stocks()}
    vehicles_before = {v.id: v.status for v in repos.vehicles.list_vehicles()}
    deliveries_before = len(repos.deliveries.list_deliveries())

    # Inject a delivery creation failure after reservation & vehicle assignment
    def failing_create_delivery(delivery):
        raise RuntimeError("Simulated Firestore write failure")

    repos.deliveries.create_delivery = failing_create_delivery  # type: ignore[method-assign]

    orchestrator = CentralOrchestrator(repos, weather_client=_offline_weather_client())
    critical_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )

    result = await orchestrator.coordinate(
        CoordinationRunRequest(request_id=critical_req.id, idempotency_key="comp-fail-001")
    )

    assert result.success is False
    assert result.workflow_state == WorkflowState.COMPENSATED
    assert result.compensation_performed is True
    assert result.compensation_succeeded is True
    assert result.delivery_order is None
    assert "Simulated Firestore write failure" in (result.failure_reason or "")
    assert WorkflowState.COMPENSATING in result.state_history

    # Verify full rollback of stock and vehicle availability
    assert {s.id: s.quantity_available for s in repos.inventory.list_stocks()} == stocks_before
    assert all(s.quantity_reserved == 0 for s in repos.inventory.list_stocks())
    assert {v.id: v.status for v in repos.vehicles.list_vehicles()} == vehicles_before
    assert len(repos.deliveries.list_deliveries()) == deliveries_before
    assert len(result.traces) == 6
