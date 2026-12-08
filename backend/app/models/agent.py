"""Agent decision trace and activity log domain models."""

from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from app.models.common import DataSourceType, ensure_timezone_aware, utc_now


class AgentRole(str, Enum):
    """Identifiers for the six specialised agents and central orchestrator."""

    DISASTER_MONITORING = "disaster_monitoring"
    SUPPLY_INVENTORY = "supply_inventory"
    ROUTE_OPTIMISATION = "route_optimisation"
    FLEET_MANAGEMENT = "fleet_management"
    RELIEF_COORDINATION = "relief_coordination"
    TRACKING_REPORTING = "tracking_reporting"
    CENTRAL_ORCHESTRATOR = "central_orchestrator"


class ActivityStatus(str, Enum):
    """Execution outcome status for an agent trace entry."""

    STARTED = "started"
    COMPLETED = "completed"
    WARNING = "warning"
    BLOCKED = "blocked"
    FAILED = "failed"


class AgentActivity(BaseModel):
    """Structured audit log entry recording a single agent decision step."""

    id: UUID = Field(default_factory=uuid4, description="Unique activity trace identifier.")
    run_id: UUID = Field(..., description="Workflow run ID grouping collaborative agent steps.")
    emergency_id: UUID | None = Field(default=None, description="Related Emergency ID, if applicable.")
    request_id: UUID | None = Field(default=None, description="Related ReliefRequest ID, if applicable.")
    agent_id: str = Field(
        default="agent-unassigned",
        min_length=2,
        max_length=80,
        description="Stable identifier of the agent instance.",
    )
    agent_name: str = Field(
        default="ResQSwarm Agent",
        min_length=2,
        max_length=120,
        description="Human-readable name of the agent.",
    )
    agent_role: AgentRole = Field(..., description="Specialised agent that produced this activity.")
    sequence: int = Field(
        default=0,
        ge=0,
        description="1-based execution order within a workflow run (0 for baseline records).",
    )
    action: str = Field(..., min_length=2, max_length=120, description="Action or step name.")
    input_summary: str = Field(
        default="",
        max_length=500,
        description="Concise non-sensitive summary of agent inputs.",
    )
    output_summary: str = Field(
        default="",
        max_length=500,
        description="Concise summary of agent outputs.",
    )
    decision_summary: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Concise explanation of the decision made.",
    )
    status: ActivityStatus = Field(default=ActivityStatus.COMPLETED, description="Outcome status.")
    error_message: str | None = Field(
        default=None,
        max_length=500,
        description="Error detail if the agent failed or was blocked.",
    )
    used_external_ai: bool = Field(
        default=False,
        description="True only when an external generative AI service contributed to this step.",
    )
    started_at: datetime = Field(default_factory=utc_now, description="UTC step start timestamp.")
    completed_at: datetime = Field(
        default_factory=utc_now,
        description="UTC step completion timestamp.",
    )
    duration_ms: int = Field(default=0, ge=0, description="Execution duration in milliseconds.")
    provenance_tags: list[DataSourceType] = Field(
        default_factory=lambda: [DataSourceType.SIMULATED_DEMO_DATA],
        description="Provenance labels of datasets consulted in this step.",
    )
    details: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured decision metadata for UI inspection.",
    )
    is_demonstration: bool = Field(default=True, description="Explicit demonstration flag.")
    created_at: datetime = Field(default_factory=utc_now, description="UTC event timestamp.")

    @field_validator("started_at", "completed_at", "created_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamps carry timezone information."""
        return ensure_timezone_aware(value)
