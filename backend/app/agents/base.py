"""Reusable BaseAgent abstraction with standardized execution and tracing."""

from abc import ABC, abstractmethod
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from app.agents.contracts import AgentDescriptor, AgentExecutionOutcome
from app.models import ActivityStatus, AgentRole, DataSourceType, utc_now

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)


class AgentExecutionStepResult(BaseModel, Generic[OutputT]):
    """Internal payload returned by concrete _run implementations."""

    output: OutputT | None = None
    status: ActivityStatus = ActivityStatus.COMPLETED
    input_summary: str
    output_summary: str
    decision_explanation: str
    provenance_tags: list[DataSourceType] = []
    details: dict[str, Any] = {}
    error_message: str | None = None
    used_external_ai: bool = False


class BaseAgent(ABC, Generic[InputT, OutputT]):
    """Base contract for all ResQSwarm specialised agents."""

    agent_id: str
    agent_name: str
    agent_role: AgentRole
    description: str
    input_model: type[InputT]
    output_model: type[OutputT]

    def describe(self) -> AgentDescriptor:
        """Return public metadata describing this agent and its schemas."""
        return AgentDescriptor(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            agent_role=self.agent_role,
            description=self.description,
            input_contract=self.input_model.__name__,
            output_contract=self.output_model.__name__,
        )

    async def execute(self, agent_input: InputT | dict[str, Any]) -> AgentExecutionOutcome[OutputT]:
        """Validate input, run agent logic, time execution, and capture errors."""
        started_at = utc_now()
        try:
            validated_input = (
                agent_input
                if isinstance(agent_input, self.input_model)
                else self.input_model.model_validate(agent_input)
            )
        except (ValidationError, TypeError, ValueError) as exc:
            completed_at = utc_now()
            duration_ms = max(0, int((completed_at - started_at).total_seconds() * 1000))
            return AgentExecutionOutcome[OutputT](
                agent_id=self.agent_id,
                agent_name=self.agent_name,
                agent_role=self.agent_role,
                status=ActivityStatus.FAILED,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                input_summary=f"Invalid input for {self.input_model.__name__}",
                output_summary="Execution aborted due to input validation error.",
                decision_explanation=f"Input validation failed: {exc}",
                error_message=str(exc),
                used_external_ai=False,
                provenance_tags=[],
                output=None,
            )

        try:
            step_result = await self._run(validated_input)
        except Exception as exc:  # noqa: BLE001 - Explicit agent failure boundary
            completed_at = utc_now()
            duration_ms = max(0, int((completed_at - started_at).total_seconds() * 1000))
            return AgentExecutionOutcome[OutputT](
                agent_id=self.agent_id,
                agent_name=self.agent_name,
                agent_role=self.agent_role,
                status=ActivityStatus.FAILED,
                started_at=started_at,
                completed_at=completed_at,
                duration_ms=duration_ms,
                input_summary=self._summarize_input(validated_input),
                output_summary="Agent raised an unexpected runtime error.",
                decision_explanation=f"{self.agent_name} failed during execution: {exc}",
                error_message=str(exc),
                used_external_ai=False,
                provenance_tags=[],
                output=None,
            )

        completed_at = utc_now()
        duration_ms = max(0, int((completed_at - started_at).total_seconds() * 1000))
        return AgentExecutionOutcome[OutputT](
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            agent_role=self.agent_role,
            status=step_result.status,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=duration_ms,
            input_summary=step_result.input_summary,
            output_summary=step_result.output_summary,
            decision_explanation=step_result.decision_explanation,
            error_message=step_result.error_message,
            used_external_ai=step_result.used_external_ai,
            provenance_tags=step_result.provenance_tags,
            details=step_result.details,
            output=step_result.output,
        )

    def _summarize_input(self, agent_input: InputT) -> str:
        return f"{self.input_model.__name__} received"

    @abstractmethod
    async def _run(self, agent_input: InputT) -> AgentExecutionStepResult[OutputT]:
        """Implement domain-specific deterministic or AI-assisted agent logic."""
