"""Agent 6: Tracking and Reporting Agent."""

from decimal import Decimal
from uuid import UUID

from app.agents.base import AgentExecutionStepResult, BaseAgent
from app.agents.contracts import (
    DeliveryTrackingStage,
    DeliveryTrackingUpdateRequest,
    TrackingInput,
    TrackingSummary,
)
from app.models import (
    ActivityStatus,
    AgentActivity,
    AgentRole,
    DataSourceType,
    DeliveryOrder,
    DeliveryStatus,
    WorkflowState,
    utc_now,
)
from app.repositories import (
    AgentActivityRepository,
    DeliveryRepository,
    RecordNotFoundError,
)


class TrackingReportingAgent(BaseAgent[TrackingInput, TrackingSummary]):
    """Records ordered agent traces, compiles summaries, and guards delivery transitions."""

    agent_id = "agent-6-tracking-reporting"
    agent_name = "Tracking and Reporting Agent"
    agent_role = AgentRole.TRACKING_REPORTING
    description = (
        "Records ordered execution traces, distinguishes delivery lifecycle stages, "
        "flags incomplete/failed workflows, and prevents unverified completion."
    )
    input_model = TrackingInput
    output_model = TrackingSummary

    def __init__(
        self,
        activity_repo: AgentActivityRepository,
        delivery_repo: DeliveryRepository,
    ) -> None:
        self._activity_repo = activity_repo
        self._delivery_repo = delivery_repo

    def _summarize_input(self, agent_input: TrackingInput) -> str:
        return (
            f"Run {agent_input.run_id} state={agent_input.workflow_state.value}, "
            f"stage={agent_input.tracking_stage.value}"
        )

    async def _run(
        self, agent_input: TrackingInput
    ) -> AgentExecutionStepResult[TrackingSummary]:
        incomplete_or_failed = agent_input.workflow_state in {
            WorkflowState.FAILED,
            WorkflowState.COMPENSATED,
            WorkflowState.COMPENSATING,
        } or agent_input.tracking_stage == DeliveryTrackingStage.FAILED

        if agent_input.delivery_order is not None and not incomplete_or_failed:
            summary_text = (
                f"Tracking stage '{agent_input.tracking_stage.value}' recorded for delivery "
                f"{agent_input.delivery_order.id} ({agent_input.delivery_order.total_distance_km} km)."
            )
            status = ActivityStatus.COMPLETED
        else:
            comp_note = ""
            if agent_input.compensation_performed:
                comp_note = (
                    " Compensation succeeded."
                    if agent_input.compensation_succeeded
                    else " Compensation encountered errors."
                )
            summary_text = (
                f"Workflow {agent_input.workflow_state.value} "
                f"(stage={agent_input.tracking_stage.value}): "
                f"{agent_input.failure_reason or 'Incomplete coordination'}.{comp_note}"
            )
            status = ActivityStatus.WARNING if agent_input.compensation_succeeded else ActivityStatus.FAILED

        summary = TrackingSummary(
            run_id=agent_input.run_id,
            delivery_id=(
                agent_input.delivery_order.id if agent_input.delivery_order else None
            ),
            tracking_stage=agent_input.tracking_stage,
            workflow_state=agent_input.workflow_state,
            incomplete_or_failed=incomplete_or_failed,
            operational_summary=summary_text,
        )
        return AgentExecutionStepResult(
            output=summary,
            status=status,
            input_summary=self._summarize_input(agent_input),
            output_summary=summary_text,
            decision_explanation=summary_text,
            provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA],
            details={
                "workflow_state": agent_input.workflow_state.value,
                "tracking_stage": agent_input.tracking_stage.value,
                "incomplete_or_failed": incomplete_or_failed,
            },
        )

    def persist_activities(self, activities: list[AgentActivity]) -> list[AgentActivity]:
        """Persist ordered agent activities for a coordination run."""
        saved: list[AgentActivity] = []
        for activity in activities:
            saved.append(self._activity_repo.create_activity(activity))
        return saved

    def advance_delivery_stage(
        self,
        delivery_id: UUID,
        update: DeliveryTrackingUpdateRequest,
    ) -> DeliveryOrder:
        """Transition a delivery order lifecycle stage with strict completion guard."""
        delivery = self._delivery_repo.get_delivery(delivery_id)
        if delivery is None:
            raise RecordNotFoundError(f"DeliveryOrder {delivery_id} not found.")

        if (
            update.target_stage == DeliveryTrackingStage.COMPLETED
            and not update.verified_completion
        ):
            raise ValueError(
                "Delivery cannot be marked completed without verified_completion=True."
            )

        # Enforce valid state transitions (prevent backward or post-terminal mutations)
        allowed_by_status: dict[DeliveryStatus, set[DeliveryTrackingStage]] = {
            DeliveryStatus.SCHEDULED: {
                DeliveryTrackingStage.VEHICLE_DISPATCHED,
                DeliveryTrackingStage.IN_TRANSIT,
                DeliveryTrackingStage.COMPLETED,
                DeliveryTrackingStage.FAILED,
            },
            DeliveryStatus.EN_ROUTE: {
                DeliveryTrackingStage.IN_TRANSIT,
                DeliveryTrackingStage.COMPLETED,
                DeliveryTrackingStage.FAILED,
            },
            DeliveryStatus.DELAYED: {
                DeliveryTrackingStage.IN_TRANSIT,
                DeliveryTrackingStage.COMPLETED,
                DeliveryTrackingStage.FAILED,
            },
            DeliveryStatus.DELIVERED: set(),
            DeliveryStatus.CANCELLED: set(),
        }
        allowed_targets = allowed_by_status.get(delivery.status, set())
        if update.target_stage not in allowed_targets:
            raise ValueError(
                f"Invalid delivery lifecycle transition from '{delivery.status.value}' "
                f"to '{update.target_stage.value}'."
            )

        stage_to_status_and_progress = {
            DeliveryTrackingStage.PLANNED: (DeliveryStatus.SCHEDULED, Decimal("0.0")),
            DeliveryTrackingStage.ORDER_CREATED: (DeliveryStatus.SCHEDULED, Decimal("0.0")),
            DeliveryTrackingStage.VEHICLE_DISPATCHED: (DeliveryStatus.SCHEDULED, Decimal("15.0")),
            DeliveryTrackingStage.IN_TRANSIT: (DeliveryStatus.EN_ROUTE, Decimal("55.0")),
            DeliveryTrackingStage.COMPLETED: (DeliveryStatus.DELIVERED, Decimal("100.0")),
            DeliveryTrackingStage.FAILED: (DeliveryStatus.CANCELLED, delivery.progress_pct),
        }
        new_status, new_progress = stage_to_status_and_progress[update.target_stage]
        updated = delivery.model_copy(
            update={
                "status": new_status,
                "progress_pct": new_progress,
                "updated_at": utc_now(),
            }
        )
        return self._delivery_repo.update_delivery(updated)
