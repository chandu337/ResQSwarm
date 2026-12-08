"""Unit tests for the six individual specialised agents and BaseAgent contract."""

from decimal import Decimal

import httpx
from app.agents import (
    CoordinationInput,
    DisasterMonitoringAgent,
    FleetInput,
    FleetManagementAgent,
    MonitoringInput,
    ReliefCoordinationAgent,
    RouteOptimisationAgent,
    RoutingInput,
    SupplyInput,
    SupplyInventoryAgent,
)
from app.clients import OpenMeteoClient
from app.models import (
    ActivityStatus,
    AgentRole,
    DataSourceType,
    GeographicLocation,
    UrgencyLevel,
    VehicleStatus,
)
from app.repositories import create_seeded_repositories


def _mock_weather_client() -> OpenMeteoClient:
    payload = {
        "latitude": 14.25,
        "longitude": 76.22,
        "current": {
            "time": "2026-12-08T06:00",
            "temperature_2m": 24.0,
            "precipitation": 12.0,
            "rain": 12.0,
            "wind_speed_10m": 30.0,
            "weather_code": 63,
        },
        "hourly": {
            "time": ["2026-12-08T07:00"],
            "temperature_2m": [23.8],
            "precipitation": [10.0],
            "rain": [10.0],
            "wind_speed_10m": [28.0],
            "weather_code": [63],
        },
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


async def test_individual_agents_happy_paths() -> None:
    """Each specialised agent executes its domain engine cleanly."""
    repos = create_seeded_repositories()
    emergency = repos.emergencies.list_emergencies()[0]
    critical_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )

    monitoring_agent = DisasterMonitoringAgent(repos.roads, _mock_weather_client())
    mon_res = await monitoring_agent.execute(MonitoringInput(emergency=emergency))
    assert mon_res.output is not None
    assert mon_res.agent_role == AgentRole.DISASTER_MONITORING
    assert mon_res.used_external_ai is False
    assert mon_res.output.weather_risk.is_verified_flood_detection is False
    assert DataSourceType.WEATHER_DERIVED_RISK in mon_res.output.data_provenance
    assert "RS-04" in mon_res.output.blocked_segment_codes

    supply_agent = SupplyInventoryAgent(repos.suppliers, repos.inventory)
    sup_res = await supply_agent.execute(SupplyInput(request=critical_req))
    assert sup_res.status == ActivityStatus.COMPLETED
    assert sup_res.output is not None and sup_res.output.feasible is True
    assert sup_res.output.selected_supplier_node_id is not None
    # Planning must NOT mutate stock before orchestrator reserves
    assert all(s.quantity_reserved == 0 for s in repos.inventory.list_stocks())

    routing_agent = RouteOptimisationAgent(repos.roads)
    rte_res = await routing_agent.execute(
        RoutingInput(
            origin_node_id=sup_res.output.selected_supplier_node_id,
            destination_node_id=critical_req.destination_node_id,
        )
    )
    assert rte_res.status == ActivityStatus.COMPLETED
    assert rte_res.output is not None and rte_res.output.feasible is True
    assert rte_res.output.selected_route is not None
    assert "RS-04" not in rte_res.output.selected_route.segment_codes

    fleet_agent = FleetManagementAgent(repos.vehicles)
    assert sup_res.output.selected_supplier_location is not None
    flt_res = await fleet_agent.execute(
        FleetInput(
            required_weight_kg=sup_res.output.allocated_weight_kg,
            required_volume_m3=sup_res.output.allocated_volume_m3,
            origin_location=sup_res.output.selected_supplier_location,
            requires_flood_capable=rte_res.output.requires_flood_capable,
        )
    )
    assert flt_res.status == ActivityStatus.COMPLETED
    assert flt_res.output is not None and flt_res.output.feasible is True
    assert flt_res.output.selected_callsign == "RESQ-4X4-01"
    # Matching must NOT mutate vehicle status
    assert all(
        v.status in {VehicleStatus.AVAILABLE, VehicleStatus.MAINTENANCE}
        for v in repos.vehicles.list_vehicles()
    )

    coord_agent = ReliefCoordinationAgent(repos.roads)
    crd_res = await coord_agent.execute(
        CoordinationInput(
            request=critical_req,
            monitoring=mon_res.output,
            supply=sup_res.output,
            routing=rte_res.output,
            fleet=flt_res.output,
        )
    )
    assert crd_res.status == ActivityStatus.COMPLETED
    assert crd_res.output is not None and crd_res.output.executable is True


async def test_agent_invalid_input_missing_data_and_runtime_error_handling() -> None:
    """BaseAgent catches validation errors, missing data, and engine failures cleanly."""
    repos = create_seeded_repositories()
    routing_agent = RouteOptimisationAgent(repos.roads)

    # Invalid input dictionary caught by BaseAgent
    bad_input_outcome = await routing_agent.execute({"origin_node_id": "X"})
    assert bad_input_outcome.status == ActivityStatus.FAILED
    assert bad_input_outcome.error_message is not None
    assert bad_input_outcome.output is None

    # Unknown route node produces BLOCKED
    missing_node_outcome = await routing_agent.execute(
        RoutingInput(origin_node_id="S-NORTH", destination_node_id="MISSING-NODE")
    )
    assert missing_node_outcome.status == ActivityStatus.BLOCKED
    assert missing_node_outcome.output is not None and missing_node_outcome.output.feasible is False

    # Coordination agent with missing upstream outputs returns BLOCKED + missing_information
    coord_agent = ReliefCoordinationAgent(repos.roads)
    req = repos.emergencies.list_relief_requests()[0]
    incomplete_coord = await coord_agent.execute(CoordinationInput(request=req))
    assert incomplete_coord.status == ActivityStatus.BLOCKED
    assert incomplete_coord.output is not None
    assert incomplete_coord.output.executable is False
    assert len(incomplete_coord.output.missing_information) == 4

    # Unexpected exception from repository is caught safely by BaseAgent
    class FailingVehicleRepo:
        def list_vehicles(self):
            raise RuntimeError("Simulated repository outage")

    failing_fleet_agent = FleetManagementAgent(FailingVehicleRepo())  # type: ignore[arg-type]
    err_outcome = await failing_fleet_agent.execute(
        FleetInput(
            required_weight_kg=Decimal("10.0"),
            required_volume_m3=Decimal("1.0"),
            origin_location=GeographicLocation(latitude=14.0, longitude=76.0),
        )
    )
    assert err_outcome.status == ActivityStatus.FAILED
    assert "Simulated repository outage" in (err_outcome.error_message or "")
