"""Coordination run persistence models shared across agents and repositories."""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from app.models.common import ensure_timezone_aware, utc_now


class WorkflowState(str, Enum):
    """Explicit state machine stages for central coordination."""

    CREATED = "created"
    MONITORING = "monitoring"
    PLANNING = "planning"
    VALIDATING = "validating"
    RESERVING = "reserving"
    DISPATCHING = "dispatching"
    COMPLETED = "completed"
    COMPENSATING = "compensating"
    COMPENSATED = "compensated"
    FAILED = "failed"


class CoordinationRunRecord(BaseModel):
    """Persisted snapshot of an orchestration run and its idempotency key."""

    run_id: UUID = Field(default_factory=uuid4)
    idempotency_key: str = Field(..., min_length=1, max_length=128)
    request_id: UUID
    emergency_id: UUID
    workflow_state: WorkflowState
    state_history: list[WorkflowState] = Field(default_factory=list)
    success: bool
    delivery_order_id: UUID | None = None
    compensation_performed: bool = False
    compensation_succeeded: bool | None = None
    failure_reason: str | None = None
    operational_summary: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    is_demonstration: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at", "completed_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamps carry timezone information."""
        return ensure_timezone_aware(value)
