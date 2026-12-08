"""Agent 5: Relief Coordination Agent."""

from app.agents.base import AgentExecutionStepResult, BaseAgent
from app.agents.contracts import CoordinatedReliefPlan, CoordinationInput
from app.models import (
    ActivityStatus,
    AgentRole,
    DataSourceType,
    DeliveryItem,
    RoadStatus,
)
from app.repositories import RoadRepository


class ReliefCoordinationAgent(BaseAgent[CoordinationInput, CoordinatedReliefPlan]):
    """Cross-validates monitoring, supply, route, and fleet decisions before execution."""

    agent_id = "agent-5-relief-coordination"
    agent_name = "Relief Coordination Agent"
    agent_role = AgentRole.RELIEF_COORDINATION
    description = (
        "Validates outputs from monitoring, supply, routing, and fleet agents to "
        "verify safety constraints and produce an executable relief dispatch plan."
    )
    input_model = CoordinationInput
    output_model = CoordinatedReliefPlan

    def __init__(self, road_repo: RoadRepository) -> None:
        self._road_repo = road_repo

    def _summarize_input(self, agent_input: CoordinationInput) -> str:
        return f"Cross-check plan for relief request {agent_input.request.id}"

    async def _run(
        self, agent_input: CoordinationInput
    ) -> AgentExecutionStepResult[CoordinatedReliefPlan]:
        req = agent_input.request
        missing: list[str] = []
        conflicts: list[str] = []

        if agent_input.monitoring is None:
            missing.append("Disaster Monitoring assessment is missing.")
        if agent_input.supply is None:
            missing.append("Supply and Inventory assessment is missing.")
        if agent_input.routing is None:
            missing.append("Route Optimisation assessment is missing.")
        if agent_input.fleet is None:
            missing.append("Fleet Management assessment is missing.")

        if agent_input.supply is not None and not agent_input.supply.feasible:
            conflicts.append("No eligible supplier stock could satisfy requested supplies.")
        if agent_input.routing is not None and (
            not agent_input.routing.feasible or agent_input.routing.selected_route is None
        ):
            conflicts.append("No feasible unblocked route exists to the destination.")
        if agent_input.fleet is not None and (
            not agent_input.fleet.feasible or agent_input.fleet.selected_vehicle_id is None
        ):
            conflicts.append("No eligible vehicle satisfies payload and hazard requirements.")

        # Re-verify no segment on the selected route became blocked/closed
        if agent_input.routing is not None and agent_input.routing.selected_route is not None:
            current_roads = {seg.id: seg for seg in self._road_repo.list_segments()}
            for seg_id in agent_input.routing.selected_route.segment_ids:
                seg = current_roads.get(seg_id)
                if seg is None or seg.status == RoadStatus.BLOCKED or seg.closure_verified:
                    conflicts.append(
                        f"Selected route includes blocked or missing segment {seg_id}."
                    )

        # Verify flood-capability alignment if route requires it
        if (
            agent_input.routing is not None
            and agent_input.routing.requires_flood_capable
            and agent_input.fleet is not None
            and agent_input.fleet.fleet_match.selected_vehicle is not None
            and not agent_input.fleet.fleet_match.selected_vehicle.flood_capable
        ):
            conflicts.append(
                "Safety constraint violated: route requires flood-capable vehicle."
            )

        if missing or conflicts:
            rationale = "Coordination blocked: " + "; ".join([*missing, *conflicts])
            plan = CoordinatedReliefPlan(
                request_id=req.id,
                emergency_id=req.emergency_id,
                executable=False,
                conflicts=conflicts,
                missing_information=missing,
                rationale=rationale,
            )
            return AgentExecutionStepResult(
                output=plan,
                status=ActivityStatus.BLOCKED,
                input_summary=self._summarize_input(agent_input),
                output_summary=rationale,
                decision_explanation=rationale,
                provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA],
                details={"executable": False, "conflicts": conflicts, "missing": missing},
            )

        assert agent_input.supply is not None
        assert agent_input.routing is not None and agent_input.routing.selected_route is not None
        assert agent_input.fleet is not None and agent_input.fleet.selected_vehicle_id is not None

        primary_sup = agent_input.supply.allocation_plan.supplier_breakdown[0]
        delivery_items = [
            DeliveryItem(
                item_id=line.item_id,
                sku=line.sku,
                name=line.name,
                quantity=line.allocated_quantity,
                total_weight_kg=line.line_weight_kg,
                total_volume_m3=line.line_volume_m3,
            )
            for line in primary_sup.items
        ]
        if len(agent_input.supply.allocation_plan.supplier_breakdown) > 1:
            conflicts_note = (
                " Multi-supplier split detected; primary supplier dispatched in this order."
            )
        else:
            conflicts_note = ""

        rationale = (
            f"Plan validated for execution: supplier={primary_sup.supplier_name}, "
            f"vehicle={agent_input.fleet.selected_callsign}, "
            f"route={' -> '.join(agent_input.routing.selected_route.segment_codes)} "
            f"({agent_input.routing.distance_km} km).{conflicts_note}"
        )
        plan = CoordinatedReliefPlan(
            request_id=req.id,
            emergency_id=req.emergency_id,
            executable=True,
            conflicts=[],
            missing_information=[],
            primary_supplier_id=primary_sup.supplier_id,
            selected_vehicle_id=agent_input.fleet.selected_vehicle_id,
            selected_route=agent_input.routing.selected_route,
            delivery_items=delivery_items,
            rationale=rationale,
        )
        return AgentExecutionStepResult(
            output=plan,
            status=ActivityStatus.COMPLETED,
            input_summary=self._summarize_input(agent_input),
            output_summary=rationale,
            decision_explanation=rationale,
            provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA],
            details={
                "executable": True,
                "primary_supplier_id": str(primary_sup.supplier_id),
                "selected_vehicle_id": str(agent_input.fleet.selected_vehicle_id),
            },
        )
