"""Agent 3: Route Optimisation Agent."""

from app.agents.base import AgentExecutionStepResult, BaseAgent
from app.agents.contracts import RoutingAssessment, RoutingInput
from app.engines import find_hazard_aware_routes
from app.models import ActivityStatus, AgentRole, DataSourceType
from app.repositories import RoadRepository


class RouteOptimisationAgent(BaseAgent[RoutingInput, RoutingAssessment]):
    """Computes hazard-aware delivery routes using the Phase 2 A* Route Engine."""

    agent_id = "agent-3-route-optimisation"
    agent_name = "Route Optimisation Agent"
    agent_role = AgentRole.ROUTE_OPTIMISATION
    description = (
        "Computes hazard-aware A* routes from supplier origin to emergency destination, "
        "excluding blocked roads and surfacing feasible alternatives."
    )
    input_model = RoutingInput
    output_model = RoutingAssessment

    def __init__(self, road_repo: RoadRepository) -> None:
        self._road_repo = road_repo

    def _summarize_input(self, agent_input: RoutingInput) -> str:
        return f"Route {agent_input.origin_node_id} -> {agent_input.destination_node_id}"

    async def _run(
        self, agent_input: RoutingInput
    ) -> AgentExecutionStepResult[RoutingAssessment]:
        segments = self._road_repo.list_segments()
        route_plan = find_hazard_aware_routes(
            agent_input.origin_node_id,
            agent_input.destination_node_id,
            segments,
            exclude_high_risk=agent_input.exclude_high_risk,
        )

        if not route_plan.feasible or route_plan.selected_route is None:
            assessment = RoutingAssessment(
                origin_node_id=agent_input.origin_node_id,
                destination_node_id=agent_input.destination_node_id,
                feasible=False,
                route_plan=route_plan,
                risk_level="infeasible",
                blocked_roads_avoided=route_plan.blocked_roads_avoided,
                safety_disclaimer=route_plan.safety_disclaimer,
            )
            reason = route_plan.failure_reason or route_plan.selection_reason
            return AgentExecutionStepResult(
                output=assessment,
                status=ActivityStatus.BLOCKED,
                input_summary=self._summarize_input(agent_input),
                output_summary=reason,
                decision_explanation=reason,
                provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA, DataSourceType.VERIFIED_ROAD_CLOSURE],
                error_message=route_plan.failure_reason,
                details={
                    "feasible": False,
                    "blocked_roads_avoided": route_plan.blocked_roads_avoided,
                },
            )

        selected = route_plan.selected_route
        if selected.contains_high_risk:
            risk_level = "high"
        elif "CONTAINS_CAUTION_ROAD" in selected.risk_labels:
            risk_level = "caution"
        else:
            risk_level = "low"

        assessment = RoutingAssessment(
            origin_node_id=agent_input.origin_node_id,
            destination_node_id=agent_input.destination_node_id,
            feasible=True,
            route_plan=route_plan,
            selected_route=selected,
            alternative_routes=route_plan.alternative_routes,
            distance_km=selected.total_distance_km,
            estimated_travel_minutes=selected.estimated_travel_minutes,
            risk_level=risk_level,
            requires_flood_capable=selected.requires_flood_capable,
            blocked_roads_avoided=route_plan.blocked_roads_avoided,
            safety_disclaimer=route_plan.safety_disclaimer,
        )
        status = ActivityStatus.WARNING if risk_level == "high" else ActivityStatus.COMPLETED
        return AgentExecutionStepResult(
            output=assessment,
            status=status,
            input_summary=self._summarize_input(agent_input),
            output_summary=(
                f"Selected {' -> '.join(selected.segment_codes)} "
                f"({selected.total_distance_km} km, ~{selected.estimated_travel_minutes} min, "
                f"risk={risk_level}; {len(route_plan.alternative_routes)} alternative(s))."
            ),
            decision_explanation=route_plan.selection_reason,
            provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA, DataSourceType.VERIFIED_ROAD_CLOSURE],
            details={
                "segment_codes": selected.segment_codes,
                "distance_km": str(selected.total_distance_km),
                "estimated_travel_minutes": str(selected.estimated_travel_minutes),
                "risk_level": risk_level,
                "alternative_count": len(route_plan.alternative_routes),
                "blocked_roads_avoided": route_plan.blocked_roads_avoided,
            },
        )
