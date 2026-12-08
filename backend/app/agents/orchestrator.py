"""Central Orchestrator coordinating the six specialised ResQSwarm agents."""

import asyncio
from decimal import Decimal
from uuid import UUID, uuid4

from app.agents.contracts import (
    AgentExecutionOutcome,
    CoordinatedReliefPlan,
    CoordinationInput,
    CoordinationRunRequest,
    CoordinationRunResult,
    DeliveryTrackingStage,
    DisasterAssessment,
    FleetAssessment,
    FleetInput,
    MonitoringInput,
    RoutingAssessment,
    RoutingInput,
    SupplyAssessment,
    SupplyInput,
    TrackingInput,
    TrackingSummary,
)
from app.agents.coordination_agent import ReliefCoordinationAgent
from app.agents.fleet_agent import FleetManagementAgent
from app.agents.monitoring_agent import DisasterMonitoringAgent
from app.agents.registry import AgentRegistry
from app.agents.routing_agent import RouteOptimisationAgent
from app.agents.supply_agent import SupplyInventoryAgent
from app.agents.tracking_agent import TrackingReportingAgent
from app.agents.workflow import WorkflowStateMachine
from app.clients import (
    GeminiAdvisoryClient,
    OpenMeteoClient,
    OperationalSummaryInput,
)
from app.models import (
    ActivityStatus,
    AgentActivity,
    CoordinationRunRecord,
    DataSourceType,
    DeliveryOrder,
    DeliveryStatus,
    ReliefRequestStatus,
    VehicleStatus,
    WorkflowState,
    utc_now,
)
from app.repositories import RecordNotFoundError, RepositoryContainer


def _outcome_to_activity(
    *,
    run_id: UUID,
    sequence: int,
    emergency_id: UUID,
    request_id: UUID,
    action: str,
    outcome: AgentExecutionOutcome,
) -> AgentActivity:
    return AgentActivity(
        run_id=run_id,
        emergency_id=emergency_id,
        request_id=request_id,
        agent_id=outcome.agent_id,
        agent_name=outcome.agent_name,
        agent_role=outcome.agent_role,
        sequence=sequence,
        action=action,
        input_summary=outcome.input_summary,
        output_summary=outcome.output_summary,
        decision_summary=outcome.decision_explanation,
        status=outcome.status,
        error_message=outcome.error_message,
        used_external_ai=outcome.used_external_ai,
        started_at=outcome.started_at,
        completed_at=outcome.completed_at,
        duration_ms=outcome.duration_ms,
        provenance_tags=outcome.provenance_tags or [DataSourceType.SIMULATED_DEMO_DATA],
        details=outcome.details,
        is_demonstration=True,
        created_at=outcome.completed_at,
    )


class CentralOrchestrator:
    """Coordinates Agents 1-6 with idempotency, structured contracts, and saga compensation."""

    def __init__(
        self,
        repositories: RepositoryContainer,
        weather_client: OpenMeteoClient | None = None,
        gemini_client: GeminiAdvisoryClient | None = None,
    ) -> None:
        self._repos = repositories
        self._idempotency_lock = asyncio.Lock()
        self._gemini_client = gemini_client or GeminiAdvisoryClient(enabled=False)

        self.monitoring_agent = DisasterMonitoringAgent(
            road_repo=repositories.roads,
            weather_client=weather_client,
        )
        self.supply_agent = SupplyInventoryAgent(
            supplier_repo=repositories.suppliers,
            inventory_repo=repositories.inventory,
        )
        self.routing_agent = RouteOptimisationAgent(road_repo=repositories.roads)
        self.fleet_agent = FleetManagementAgent(vehicle_repo=repositories.vehicles)
        self.coordination_agent = ReliefCoordinationAgent(road_repo=repositories.roads)
        self.tracking_agent = TrackingReportingAgent(
            activity_repo=repositories.agent_activities,
            delivery_repo=repositories.deliveries,
        )
        self.registry = AgentRegistry(
            [
                self.monitoring_agent,
                self.supply_agent,
                self.routing_agent,
                self.fleet_agent,
                self.coordination_agent,
                self.tracking_agent,
            ]
        )

    async def coordinate(
        self, request_payload: CoordinationRunRequest
    ) -> CoordinationRunResult:
        """Execute or replay an idempotent 6-agent emergency relief workflow."""
        async with self._idempotency_lock:
            existing = self._repos.coordination.claim_idempotency_key(
                request_payload.idempotency_key,
                request_payload.request_id,
            )
            if existing is not None:
                result = CoordinationRunResult.model_validate(existing.payload)
                traces = self._repos.agent_activities.list_activities_by_run(existing.run_id)
                return result.model_copy(
                    update={"reused_from_idempotency": True, "traces": traces}
                )

            try:
                result = await self._execute_workflow(request_payload)
                record = CoordinationRunRecord(
                    run_id=result.run_id,
                    idempotency_key=result.idempotency_key,
                    request_id=result.request_id,
                    emergency_id=result.emergency_id,
                    workflow_state=result.workflow_state,
                    state_history=result.state_history,
                    success=result.success,
                    delivery_order_id=(
                        result.delivery_order.id if result.delivery_order else None
                    ),
                    compensation_performed=result.compensation_performed,
                    compensation_succeeded=result.compensation_succeeded,
                    failure_reason=result.failure_reason,
                    operational_summary=(
                        result.tracking_summary.operational_summary
                        if result.tracking_summary
                        else ""
                    ),
                    payload=result.model_dump(mode="json"),
                    created_at=result.created_at,
                    completed_at=result.completed_at,
                )
                self._repos.coordination.save_run(record)
                return result
            except Exception:
                self._repos.coordination.release_idempotency_claim(
                    request_payload.idempotency_key
                )
                raise

    async def _execute_workflow(
        self, request_payload: CoordinationRunRequest
    ) -> CoordinationRunResult:
        relief_request = self._repos.emergencies.get_relief_request(request_payload.request_id)
        if relief_request is None:
            raise RecordNotFoundError(
                f"ReliefRequest {request_payload.request_id} not found."
            )

        emergency = self._repos.emergencies.get_emergency(relief_request.emergency_id)
        if emergency is None:
            raise RecordNotFoundError(
                f"Emergency {relief_request.emergency_id} not found."
            )

        run_id = uuid4()
        created_at = utc_now()
        fsm = WorkflowStateMachine()
        activities: list[AgentActivity] = []
        seq = 0

        # Stage 1: Independent Disaster Monitoring (Agent 1) & Supply Planning (Agent 2)
        fsm.transition(WorkflowState.MONITORING)
        monitoring_outcome, supply_outcome = await asyncio.gather(
            self.monitoring_agent.execute(MonitoringInput(emergency=emergency)),
            self.supply_agent.execute(SupplyInput(request=relief_request)),
        )
        seq += 1
        activities.append(
            _outcome_to_activity(
                run_id=run_id,
                sequence=seq,
                emergency_id=emergency.id,
                request_id=relief_request.id,
                action="assess_disaster_and_weather",
                outcome=monitoring_outcome,
            )
        )
        seq += 1
        activities.append(
            _outcome_to_activity(
                run_id=run_id,
                sequence=seq,
                emergency_id=emergency.id,
                request_id=relief_request.id,
                action="plan_supply_allocation",
                outcome=supply_outcome,
            )
        )

        monitoring_out: DisasterAssessment | None = monitoring_outcome.output
        supply_out: SupplyAssessment | None = supply_outcome.output

        # Stage 2: Route Optimisation (Agent 3) & Fleet Matching (Agent 4)
        fsm.transition(WorkflowState.PLANNING)
        routing_out: RoutingAssessment | None = None
        fleet_out: FleetAssessment | None = None

        if (
            supply_out is not None
            and supply_out.feasible
            and supply_out.selected_supplier_node_id is not None
        ):
            routing_outcome = await self.routing_agent.execute(
                RoutingInput(
                    origin_node_id=supply_out.selected_supplier_node_id,
                    destination_node_id=relief_request.destination_node_id,
                )
            )
            seq += 1
            activities.append(
                _outcome_to_activity(
                    run_id=run_id,
                    sequence=seq,
                    emergency_id=emergency.id,
                    request_id=relief_request.id,
                    action="optimise_hazard_aware_route",
                    outcome=routing_outcome,
                )
            )
            routing_out = routing_outcome.output

            if (
                supply_out.selected_supplier_location is not None
                and supply_out.allocated_weight_kg > Decimal(0)
                and supply_out.allocated_volume_m3 > Decimal(0)
            ):
                fleet_outcome = await self.fleet_agent.execute(
                    FleetInput(
                        required_weight_kg=supply_out.allocated_weight_kg,
                        required_volume_m3=supply_out.allocated_volume_m3,
                        origin_location=supply_out.selected_supplier_location,
                        requires_flood_capable=(
                            routing_out.requires_flood_capable if routing_out else False
                        ),
                    )
                )
                seq += 1
                activities.append(
                    _outcome_to_activity(
                        run_id=run_id,
                        sequence=seq,
                        emergency_id=emergency.id,
                        request_id=relief_request.id,
                        action="match_fleet_vehicle",
                        outcome=fleet_outcome,
                    )
                )
                fleet_out = fleet_outcome.output

        # Stage 3: Relief Coordination Validation (Agent 5)
        fsm.transition(WorkflowState.VALIDATING)
        coord_outcome = await self.coordination_agent.execute(
            CoordinationInput(
                request=relief_request,
                monitoring=monitoring_out,
                supply=supply_out,
                routing=routing_out,
                fleet=fleet_out,
            )
        )
        seq += 1
        activities.append(
            _outcome_to_activity(
                run_id=run_id,
                sequence=seq,
                emergency_id=emergency.id,
                request_id=relief_request.id,
                action="validate_coordinated_plan",
                outcome=coord_outcome,
            )
        )
        coord_plan: CoordinatedReliefPlan | None = coord_outcome.output

        if coord_plan is None or not coord_plan.executable:
            failure_reason = (
                coord_plan.rationale
                if coord_plan is not None
                else coord_outcome.error_message or "Coordination plan invalid."
            )
            fsm.transition(WorkflowState.FAILED)
            return await self._finalize_with_tracking(
                run_id=run_id,
                idempotency_key=request_payload.idempotency_key,
                request_id=relief_request.id,
                emergency_id=emergency.id,
                fsm=fsm,
                activities=activities,
                next_seq=seq + 1,
                created_at=created_at,
                success=False,
                monitoring=monitoring_out,
                supply=supply_out,
                routing=routing_out,
                fleet=fleet_out,
                coordination_plan=coord_plan,
                delivery_order=None,
                tracking_stage=DeliveryTrackingStage.FAILED,
                failure_reason=failure_reason,
                compensation_performed=False,
                compensation_succeeded=None,
            )

        # Stage 4: Explicit Reservation & Saga Dispatch
        fsm.transition(WorkflowState.RESERVING)
        assert supply_out is not None
        res_result = self.supply_agent.reserve_plan(supply_out.allocation_plan)
        supply_out = supply_out.model_copy(update={"reservation_result": res_result})

        if not res_result.success:
            failure_reason = res_result.failed_reason or "Inventory reservation failed."
            fsm.transition(WorkflowState.FAILED)
            return await self._finalize_with_tracking(
                run_id=run_id,
                idempotency_key=request_payload.idempotency_key,
                request_id=relief_request.id,
                emergency_id=emergency.id,
                fsm=fsm,
                activities=activities,
                next_seq=seq + 1,
                created_at=created_at,
                success=False,
                monitoring=monitoring_out,
                supply=supply_out,
                routing=routing_out,
                fleet=fleet_out,
                coordination_plan=coord_plan,
                delivery_order=None,
                tracking_stage=DeliveryTrackingStage.FAILED,
                failure_reason=failure_reason,
                compensation_performed=False,
                compensation_succeeded=None,
            )

        # Dispatching phase with explicit saga compensation on failure
        fsm.transition(WorkflowState.DISPATCHING)
        assert coord_plan.primary_supplier_id is not None
        assert coord_plan.selected_vehicle_id is not None
        assert coord_plan.selected_route is not None

        new_delivery_id = uuid4()
        vehicle_assigned = False
        original_vehicle = None
        delivery_created = False

        try:
            vehicle = self._repos.vehicles.get_vehicle(coord_plan.selected_vehicle_id)
            if vehicle is None or vehicle.status != VehicleStatus.AVAILABLE:
                raise RuntimeError("Selected vehicle is no longer available for dispatch.")
            original_vehicle = vehicle.model_copy(deep=True)

            updated_vehicle = vehicle.model_copy(
                update={
                    "status": VehicleStatus.ASSIGNED,
                    "assigned_delivery_id": new_delivery_id,
                    "updated_at": utc_now(),
                }
            )
            self._repos.vehicles.update_vehicle(updated_vehicle)
            vehicle_assigned = True

            new_delivery = DeliveryOrder(
                id=new_delivery_id,
                request_id=relief_request.id,
                emergency_id=emergency.id,
                supplier_id=coord_plan.primary_supplier_id,
                vehicle_id=vehicle.id,
                items=coord_plan.delivery_items,
                route_segment_ids=coord_plan.selected_route.segment_ids,
                total_distance_km=coord_plan.selected_route.total_distance_km,
                estimated_minutes=coord_plan.selected_route.estimated_travel_minutes,
                status=DeliveryStatus.SCHEDULED,
                progress_pct=Decimal("0.0"),
                is_demonstration=True,
                provenance=DataSourceType.SIMULATED_DEMO_DATA,
            )
            created_delivery = self._repos.deliveries.create_delivery(new_delivery)
            delivery_created = True

            updated_req = relief_request.model_copy(
                update={
                    "status": ReliefRequestStatus.ALLOCATED,
                    "updated_at": utc_now(),
                }
            )
            self._repos.emergencies.update_relief_request(updated_req)
        except Exception as exc:  # noqa: BLE001 - Explicit saga compensation boundary
            fsm.transition(WorkflowState.COMPENSATING)
            comp_errors = self.supply_agent.release_reserved_lines(
                list(res_result.reserved_lines)
            )
            if vehicle_assigned and original_vehicle is not None:
                try:
                    self._repos.vehicles.update_vehicle(original_vehicle)
                except Exception as veh_exc:  # noqa: BLE001
                    comp_errors.append(f"Vehicle rollback error: {veh_exc}")
            if delivery_created:
                try:
                    existing_del = self._repos.deliveries.get_delivery(new_delivery_id)
                    if existing_del is not None:
                        self._repos.deliveries.update_delivery(
                            existing_del.model_copy(
                                update={"status": DeliveryStatus.CANCELLED, "updated_at": utc_now()}
                            )
                        )
                except Exception as del_exc:  # noqa: BLE001
                    comp_errors.append(f"Delivery cancellation error: {del_exc}")

            comp_succeeded = len(comp_errors) == 0
            if comp_succeeded:
                fsm.transition(WorkflowState.COMPENSATED)
            else:
                fsm.transition(WorkflowState.FAILED)

            failure_reason = f"Dispatch failed ({exc})."
            if comp_errors:
                failure_reason += f" Compensation errors: {'; '.join(comp_errors)}"

            return await self._finalize_with_tracking(
                run_id=run_id,
                idempotency_key=request_payload.idempotency_key,
                request_id=relief_request.id,
                emergency_id=emergency.id,
                fsm=fsm,
                activities=activities,
                next_seq=seq + 1,
                created_at=created_at,
                success=False,
                monitoring=monitoring_out,
                supply=supply_out,
                routing=routing_out,
                fleet=fleet_out,
                coordination_plan=coord_plan,
                delivery_order=None,
                tracking_stage=DeliveryTrackingStage.FAILED,
                failure_reason=failure_reason,
                compensation_performed=True,
                compensation_succeeded=comp_succeeded,
            )

        fsm.transition(WorkflowState.COMPLETED)
        return await self._finalize_with_tracking(
            run_id=run_id,
            idempotency_key=request_payload.idempotency_key,
            request_id=relief_request.id,
            emergency_id=emergency.id,
            fsm=fsm,
            activities=activities,
            next_seq=seq + 1,
            created_at=created_at,
            success=True,
            monitoring=monitoring_out,
            supply=supply_out,
            routing=routing_out,
            fleet=fleet_out,
            coordination_plan=coord_plan,
            delivery_order=created_delivery,
            tracking_stage=DeliveryTrackingStage.ORDER_CREATED,
            failure_reason=None,
            compensation_performed=False,
            compensation_succeeded=None,
        )

    async def _finalize_with_tracking(
        self,
        *,
        run_id: UUID,
        idempotency_key: str,
        request_id: UUID,
        emergency_id: UUID,
        fsm: WorkflowStateMachine,
        activities: list[AgentActivity],
        next_seq: int,
        created_at,
        success: bool,
        monitoring: DisasterAssessment | None,
        supply: SupplyAssessment | None,
        routing: RoutingAssessment | None,
        fleet: FleetAssessment | None,
        coordination_plan: CoordinatedReliefPlan | None,
        delivery_order: DeliveryOrder | None,
        tracking_stage: DeliveryTrackingStage,
        failure_reason: str | None,
        compensation_performed: bool,
        compensation_succeeded: bool | None,
    ) -> CoordinationRunResult:
        tracking_outcome = await self.tracking_agent.execute(
            TrackingInput(
                run_id=run_id,
                request_id=request_id,
                emergency_id=emergency_id,
                workflow_state=fsm.current_state,
                tracking_stage=tracking_stage,
                delivery_order=delivery_order,
                failure_reason=failure_reason,
                compensation_performed=compensation_performed,
                compensation_succeeded=compensation_succeeded,
            )
        )
        activities.append(
            _outcome_to_activity(
                run_id=run_id,
                sequence=next_seq,
                emergency_id=emergency_id,
                request_id=request_id,
                action="record_tracking_and_summary",
                outcome=tracking_outcome,
            )
        )
        tracking_summary: TrackingSummary | None = tracking_outcome.output
        if self._gemini_client.is_enabled and tracking_summary is not None:
            relief_req = self._repos.emergencies.get_relief_request(request_id)
            narrative = await self._gemini_client.summarize_operational_run(
                OperationalSummaryInput(
                    destination_name=relief_req.destination_name if relief_req else str(request_id),
                    workflow_state=fsm.current_state.value,
                    supplier_name=supply.selected_supplier_name if supply else None,
                    vehicle_callsign=fleet.selected_callsign if fleet else None,
                    route_codes=(
                        routing.selected_route.segment_codes
                        if routing and routing.selected_route
                        else []
                    ),
                    distance_km=(
                        str(routing.distance_km)
                        if routing and routing.distance_km is not None
                        else None
                    ),
                    blocked_roads_avoided=(
                        routing.blocked_roads_avoided if routing else 0
                    ),
                    failure_reason=failure_reason,
                )
            )
            if narrative.used_external_ai:
                tracking_summary = tracking_summary.model_copy(
                    update={"operational_summary": narrative.executive_summary}
                )
                activities[-1] = activities[-1].model_copy(
                    update={
                        "used_external_ai": True,
                        "decision_summary": narrative.executive_summary,
                    }
                )

        saved_traces = self.tracking_agent.persist_activities(activities)
        completed_at = utc_now()

        return CoordinationRunResult(
            run_id=run_id,
            idempotency_key=idempotency_key,
            request_id=request_id,
            emergency_id=emergency_id,
            workflow_state=fsm.current_state,
            state_history=fsm.history,
            success=success,
            reused_from_idempotency=False,
            monitoring=monitoring,
            supply=supply,
            routing=routing,
            fleet=fleet,
            coordination_plan=coordination_plan,
            delivery_order=delivery_order,
            tracking_summary=tracking_summary,
            compensation_performed=compensation_performed,
            compensation_succeeded=compensation_succeeded,
            failure_reason=failure_reason,
            traces=saved_traces,
            created_at=created_at,
            completed_at=completed_at,
        )


def ensure_activity_status_is_safe(status: ActivityStatus) -> bool:
    """Helper used to classify non-blocking statuses."""
    return status in {ActivityStatus.COMPLETED, ActivityStatus.WARNING}
