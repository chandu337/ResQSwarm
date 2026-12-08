"""Structured Pydantic input, output, and trace contracts for ResQSwarm agents."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, Field

from app.engines.contracts import (
    AllocationPlan,
    FleetMatchResult,
    ReservationResult,
    RouteOption,
    RoutePlanResult,
    WeatherRiskAssessment,
    WeatherSnapshot,
)
from app.models import (
    ActivityStatus,
    AgentActivity,
    AgentRole,
    DataSourceType,
    DeliveryItem,
    DeliveryOrder,
    Emergency,
    GeographicLocation,
    ReliefRequest,
    RoadStatus,
    WorkflowState,
)

OutputT = TypeVar("OutputT", bound=BaseModel)


class DeliveryTrackingStage(str, Enum):
    """Explicit lifecycle milestones distinguished by the Tracking Agent."""

    PLANNED = "planned"
    ORDER_CREATED = "order_created"
    VEHICLE_DISPATCHED = "vehicle_dispatched"
    IN_TRANSIT = "in_transit"
    COMPLETED = "completed"
    FAILED = "failed"


class AgentDescriptor(BaseModel):
    """Metadata describing a registered specialised agent."""

    agent_id: str
    agent_name: str
    agent_role: AgentRole
    description: str
    input_contract: str
    output_contract: str


class AgentExecutionOutcome(BaseModel, Generic[OutputT]):
    """Standardized execution envelope returned by BaseAgent.execute()."""

    agent_id: str
    agent_name: str
    agent_role: AgentRole
    status: ActivityStatus
    started_at: datetime
    completed_at: datetime
    duration_ms: int = Field(ge=0)
    input_summary: str
    output_summary: str
    decision_explanation: str
    error_message: str | None = None
    used_external_ai: bool = False
    provenance_tags: list[DataSourceType] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    output: OutputT | None = None


# ---------------------------------------------------------------------------
# Agent 1: Disaster Monitoring
# ---------------------------------------------------------------------------


class RoadHazardNotice(BaseModel):
    """Summary of a known road hazard or verified closure."""

    segment_id: UUID
    code: str
    name: str
    status: RoadStatus
    closure_verified: bool
    reason: str | None = None
    provenance: DataSourceType


class MonitoringInput(BaseModel):
    """Input contract for the Disaster Monitoring Agent."""

    emergency: Emergency
    force_weather_refresh: bool = False


class DisasterAssessment(BaseModel):
    """Structured output contract from the Disaster Monitoring Agent."""

    emergency_id: UUID
    emergency_title: str
    severity: int = Field(ge=1, le=5)
    weather_snapshot: WeatherSnapshot
    weather_risk: WeatherRiskAssessment
    data_provenance: list[DataSourceType]
    known_road_hazards: list[RoadHazardNotice] = Field(default_factory=list)
    blocked_segment_codes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    operational_precautions: list[str] = Field(default_factory=list)
    summary: str


# ---------------------------------------------------------------------------
# Agent 2: Supply & Inventory
# ---------------------------------------------------------------------------


class SupplyInput(BaseModel):
    """Input contract for the Supply and Inventory Agent."""

    request: ReliefRequest


class SupplyAssessment(BaseModel):
    """Structured output contract from the Supply and Inventory Agent."""

    request_id: UUID
    allocation_plan: AllocationPlan
    reservation_result: ReservationResult | None = None
    selected_supplier_id: UUID | None = None
    selected_supplier_name: str | None = None
    selected_supplier_node_id: str | None = None
    selected_supplier_location: GeographicLocation | None = None
    allocated_weight_kg: Decimal = Field(default=Decimal(0), ge=Decimal(0))
    allocated_volume_m3: Decimal = Field(default=Decimal(0), ge=Decimal(0))
    feasible: bool
    summary: str


# ---------------------------------------------------------------------------
# Agent 3: Route Optimisation
# ---------------------------------------------------------------------------


class RoutingInput(BaseModel):
    """Input contract for the Route Optimisation Agent."""

    origin_node_id: str = Field(min_length=2)
    destination_node_id: str = Field(min_length=2)
    exclude_high_risk: bool = False


class RoutingAssessment(BaseModel):
    """Structured output contract from the Route Optimisation Agent."""

    origin_node_id: str
    destination_node_id: str
    feasible: bool
    route_plan: RoutePlanResult
    selected_route: RouteOption | None = None
    alternative_routes: list[RouteOption] = Field(default_factory=list)
    distance_km: Decimal | None = None
    estimated_travel_minutes: Decimal | None = None
    risk_level: Literal["low", "caution", "high", "infeasible"]
    requires_flood_capable: bool = False
    blocked_roads_avoided: int = Field(default=0, ge=0)
    safety_disclaimer: str


# ---------------------------------------------------------------------------
# Agent 4: Fleet Management
# ---------------------------------------------------------------------------


class FleetInput(BaseModel):
    """Input contract for the Fleet Management Agent."""

    required_weight_kg: Decimal = Field(gt=Decimal(0))
    required_volume_m3: Decimal = Field(gt=Decimal(0))
    origin_location: GeographicLocation
    requires_flood_capable: bool = False


class FleetAssessment(BaseModel):
    """Structured output contract from the Fleet Management Agent."""

    feasible: bool
    fleet_match: FleetMatchResult
    selected_vehicle_id: UUID | None = None
    selected_callsign: str | None = None
    capacity_utilization_pct: Decimal | None = None
    summary: str


# ---------------------------------------------------------------------------
# Agent 5: Relief Coordination
# ---------------------------------------------------------------------------


class CoordinationInput(BaseModel):
    """Input contract for the Relief Coordination Agent."""

    request: ReliefRequest
    monitoring: DisasterAssessment | None = None
    supply: SupplyAssessment | None = None
    routing: RoutingAssessment | None = None
    fleet: FleetAssessment | None = None


class CoordinatedReliefPlan(BaseModel):
    """Validated coordination plan ready (or blocked) for execution."""

    request_id: UUID
    emergency_id: UUID
    executable: bool
    conflicts: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    primary_supplier_id: UUID | None = None
    selected_vehicle_id: UUID | None = None
    selected_route: RouteOption | None = None
    delivery_items: list[DeliveryItem] = Field(default_factory=list)
    rationale: str


# ---------------------------------------------------------------------------
# Agent 6: Tracking & Reporting
# ---------------------------------------------------------------------------


class TrackingInput(BaseModel):
    """Input contract for the Tracking and Reporting Agent."""

    run_id: UUID
    request_id: UUID
    emergency_id: UUID
    workflow_state: WorkflowState
    tracking_stage: DeliveryTrackingStage
    delivery_order: DeliveryOrder | None = None
    failure_reason: str | None = None
    compensation_performed: bool = False
    compensation_succeeded: bool | None = None


class TrackingSummary(BaseModel):
    """Structured operational summary produced by the Tracking Agent."""

    run_id: UUID
    delivery_id: UUID | None = None
    tracking_stage: DeliveryTrackingStage
    workflow_state: WorkflowState
    incomplete_or_failed: bool
    operational_summary: str


class DeliveryTrackingUpdateRequest(BaseModel):
    """Explicit lifecycle update event for an existing delivery order."""

    target_stage: DeliveryTrackingStage
    verified_completion: bool = False
    reason: str | None = Field(default=None, max_length=300)


# ---------------------------------------------------------------------------
# Orchestrator Run Contracts
# ---------------------------------------------------------------------------


class CoordinationRunRequest(BaseModel):
    """API/orchestrator input payload to trigger a coordinated relief workflow."""

    request_id: UUID
    idempotency_key: str = Field(min_length=4, max_length=128)


class CoordinationRunResult(BaseModel):
    """Complete result of a 6-agent emergency coordination workflow run."""

    run_id: UUID
    idempotency_key: str
    request_id: UUID
    emergency_id: UUID
    workflow_state: WorkflowState
    state_history: list[WorkflowState] = Field(default_factory=list)
    success: bool
    reused_from_idempotency: bool = False
    monitoring: DisasterAssessment | None = None
    supply: SupplyAssessment | None = None
    routing: RoutingAssessment | None = None
    fleet: FleetAssessment | None = None
    coordination_plan: CoordinatedReliefPlan | None = None
    delivery_order: DeliveryOrder | None = None
    tracking_summary: TrackingSummary | None = None
    compensation_performed: bool = False
    compensation_succeeded: bool | None = None
    failure_reason: str | None = None
    traces: list[AgentActivity] = Field(default_factory=list)
    created_at: datetime
    completed_at: datetime
