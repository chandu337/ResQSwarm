"""Agent 4: Fleet Management Agent."""

from app.agents.base import AgentExecutionStepResult, BaseAgent
from app.agents.contracts import FleetAssessment, FleetInput
from app.engines import match_fleet_vehicle
from app.models import ActivityStatus, AgentRole, DataSourceType
from app.repositories import VehicleRepository


class FleetManagementAgent(BaseAgent[FleetInput, FleetAssessment]):
    """Evaluates fleet availability, capacity, and flood suitability via Fleet Engine."""

    agent_id = "agent-4-fleet-management"
    agent_name = "Fleet Management Agent"
    agent_role = AgentRole.FLEET_MANAGEMENT
    description = (
        "Matches available transport vehicles to cargo weight, cargo volume, and "
        "flood-clearance constraints without prematurely mutating dispatch status."
    )
    input_model = FleetInput
    output_model = FleetAssessment

    def __init__(self, vehicle_repo: VehicleRepository) -> None:
        self._vehicle_repo = vehicle_repo

    def _summarize_input(self, agent_input: FleetInput) -> str:
        return (
            f"Cargo {agent_input.required_weight_kg} kg / {agent_input.required_volume_m3} m3 "
            f"(flood_capable={agent_input.requires_flood_capable})"
        )

    async def _run(
        self, agent_input: FleetInput
    ) -> AgentExecutionStepResult[FleetAssessment]:
        vehicles = self._vehicle_repo.list_vehicles()
        match_result = match_fleet_vehicle(
            vehicles,
            required_weight_kg=agent_input.required_weight_kg,
            required_volume_m3=agent_input.required_volume_m3,
            origin_location=agent_input.origin_location,
            requires_flood_capable=agent_input.requires_flood_capable,
        )

        if not match_result.feasible or match_result.selected_vehicle is None:
            assessment = FleetAssessment(
                feasible=False,
                fleet_match=match_result,
                summary=match_result.selection_explanation,
            )
            return AgentExecutionStepResult(
                output=assessment,
                status=ActivityStatus.BLOCKED,
                input_summary=self._summarize_input(agent_input),
                output_summary=match_result.selection_explanation,
                decision_explanation=match_result.selection_explanation,
                provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA],
                details={
                    "feasible": False,
                    "rejected_count": len(match_result.rejected_candidates),
                },
            )

        selected = match_result.selected_vehicle
        assessment = FleetAssessment(
            feasible=True,
            fleet_match=match_result,
            selected_vehicle_id=selected.vehicle_id,
            selected_callsign=selected.callsign,
            capacity_utilization_pct=match_result.capacity_utilization_pct,
            summary=match_result.selection_explanation,
        )
        return AgentExecutionStepResult(
            output=assessment,
            status=ActivityStatus.COMPLETED,
            input_summary=self._summarize_input(agent_input),
            output_summary=match_result.selection_explanation,
            decision_explanation=match_result.selection_explanation,
            provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA],
            details={
                "selected_callsign": selected.callsign,
                "eligible_count": len(match_result.eligible_candidates),
                "rejected_count": len(match_result.rejected_candidates),
                "capacity_utilization_pct": str(match_result.capacity_utilization_pct),
            },
        )
