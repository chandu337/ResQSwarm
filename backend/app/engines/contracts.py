"""Pydantic integration contracts for all Phase 2 deterministic engines."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models import DataSourceType, GeographicLocation, RoadStatus, VehicleType

# ---------------------------------------------------------------------------
# Route Optimisation Contracts
# ---------------------------------------------------------------------------


class RoutePenaltyConfig(BaseModel):
    """Configurable multiplicative risk penalties for A* edge traversal."""

    open_multiplier: Decimal = Field(default=Decimal("1.00"), ge=Decimal(1))
    caution_multiplier: Decimal = Field(default=Decimal("1.35"), ge=Decimal(1))
    high_risk_multiplier: Decimal = Field(default=Decimal("2.20"), ge=Decimal(1))
    alternative_overlap_penalty: Decimal = Field(default=Decimal("1.75"), gt=Decimal(1))
    max_alternatives: int = Field(default=2, ge=0, le=5)


class RouteOption(BaseModel):
    """Single feasible path computed over the road network."""

    origin_node_id: str
    destination_node_id: str
    segment_ids: list[UUID]
    segment_codes: list[str]
    coordinates: list[GeographicLocation]
    total_distance_km: Decimal = Field(ge=Decimal(0))
    estimated_travel_minutes: Decimal = Field(ge=Decimal(0))
    aggregate_risk_score: Decimal = Field(ge=Decimal(0))
    contains_high_risk: bool
    requires_flood_capable: bool
    risk_labels: list[str] = Field(default_factory=list)
    segment_statuses: list[RoadStatus] = Field(default_factory=list)
    selection_reason: str


class RoutePlanResult(BaseModel):
    """Structured output returned by the hazard-aware A* route engine."""

    origin_node_id: str
    destination_node_id: str
    feasible: bool
    selected_route: RouteOption | None = None
    alternative_routes: list[RouteOption] = Field(default_factory=list)
    blocked_roads_avoided: int = Field(default=0, ge=0)
    blocked_segment_codes: list[str] = Field(default_factory=list)
    safety_disclaimer: str = Field(
        default=(
            "Route computed over seeded road network excluding verified blocked segments. "
            "Algorithmic selection does NOT confirm physical road safety; verify official "
            "emergency authority advisories before dispatch."
        )
    )
    selection_reason: str
    failure_reason: str | None = None


# ---------------------------------------------------------------------------
# Inventory Allocation Contracts
# ---------------------------------------------------------------------------


class FulfilmentStatus(str, Enum):
    """Overall stock fulfilment outcome for a relief request."""

    FULL = "full"
    PARTIAL = "partial"
    UNFULFILLED = "unfulfilled"


class ReservationStatus(str, Enum):
    """Lifecycle state of stock reservation."""

    NOT_RESERVED = "not_reserved"
    RESERVED = "reserved"
    ROLLED_BACK = "rolled_back"
    NOTHING_TO_RESERVE = "nothing_to_reserve"


class AllocatedLineItem(BaseModel):
    """Quantity of one item allocated from a specific supplier."""

    item_id: UUID
    sku: str
    name: str
    requested_quantity: int = Field(gt=0)
    allocated_quantity: int = Field(gt=0)
    unit_weight_kg: Decimal = Field(gt=Decimal(0))
    unit_volume_m3: Decimal = Field(gt=Decimal(0))
    line_weight_kg: Decimal = Field(gt=Decimal(0))
    line_volume_m3: Decimal = Field(gt=Decimal(0))


class SupplierAllocation(BaseModel):
    """Per-supplier allocation breakdown inside an AllocationPlan."""

    supplier_id: UUID
    supplier_name: str
    supplier_node_id: str
    distance_to_destination_km: Decimal = Field(ge=Decimal(0))
    score: Decimal
    items: list[AllocatedLineItem]
    total_weight_kg: Decimal = Field(ge=Decimal(0))
    total_volume_m3: Decimal = Field(ge=Decimal(0))


class UnfulfilledItemSummary(BaseModel):
    """Reports any requested item quantity that could not be allocated."""

    item_id: UUID
    sku: str
    requested_quantity: int = Field(gt=0)
    allocated_quantity: int = Field(ge=0)
    unfulfilled_quantity: int = Field(gt=0)


class ItemAvailabilitySummary(BaseModel):
    """Total network availability vs requested/allocated quantity for one item."""

    item_id: UUID
    sku: str
    requested_quantity: int = Field(gt=0)
    total_network_available: int = Field(ge=0)
    allocated_quantity: int = Field(ge=0)
    unfulfilled_quantity: int = Field(ge=0)


class AllocationPlan(BaseModel):
    """Deterministic supply allocation plan separated from repository mutation."""

    request_id: UUID
    fulfilment_status: FulfilmentStatus
    reservation_status: ReservationStatus = ReservationStatus.NOT_RESERVED
    requested_quantities: dict[str, int]
    allocated_quantities: dict[str, int]
    unfulfilled_quantities: dict[str, int]
    supplier_breakdown: list[SupplierAllocation] = Field(default_factory=list)
    stock_availability: list[ItemAvailabilitySummary] = Field(default_factory=list)
    unfulfilled_items: list[UnfulfilledItemSummary] = Field(default_factory=list)
    excluded_suppliers: dict[str, str] = Field(default_factory=dict)
    total_weight_kg: Decimal = Field(default=Decimal(0), ge=Decimal(0))
    total_volume_m3: Decimal = Field(default=Decimal(0), ge=Decimal(0))
    explanation: str


class ReservationResult(BaseModel):
    """Result of applying an AllocationPlan against InventoryRepository."""

    request_id: UUID
    success: bool
    reservation_status: ReservationStatus
    reserved_lines: list[tuple[UUID, UUID, int]] = Field(default_factory=list)
    failed_reason: str | None = None
    atomicity_note: str = Field(
        default=(
            "Executed sequential per-record atomic reservations with best-effort "
            "compensating release on failure (not a distributed multi-document transaction)."
        )
    )


# ---------------------------------------------------------------------------
# Fleet Matching Contracts
# ---------------------------------------------------------------------------


class VehicleCandidateEvaluation(BaseModel):
    """Evaluation breakdown for a single vehicle candidate."""

    vehicle_id: UUID
    callsign: str
    vehicle_type: VehicleType
    current_node_id: str
    eligible: bool
    dispatch_distance_km: Decimal = Field(ge=Decimal(0))
    weight_utilization_pct: Decimal = Field(ge=Decimal(0))
    volume_utilization_pct: Decimal = Field(ge=Decimal(0))
    flood_capable: bool
    rejection_reasons: list[str] = Field(default_factory=list)
    rank_score: Decimal | None = None


class FleetMatchResult(BaseModel):
    """Structured outcome of deterministic fleet vehicle selection."""

    feasible: bool
    selected_vehicle: VehicleCandidateEvaluation | None = None
    eligible_candidates: list[VehicleCandidateEvaluation] = Field(default_factory=list)
    rejected_candidates: list[VehicleCandidateEvaluation] = Field(default_factory=list)
    capacity_utilization_pct: Decimal | None = None
    selection_explanation: str


# ---------------------------------------------------------------------------
# Weather & Weather-Derived Risk Contracts
# ---------------------------------------------------------------------------


class WeatherObservation(BaseModel):
    """Current observed weather metrics."""

    temperature_c: Decimal | None = None
    precipitation_mm: Decimal | None = None
    rain_mm: Decimal | None = None
    wind_speed_kmh: Decimal | None = None
    weather_code: int | None = None
    observed_at: datetime | None = None
    provenance: DataSourceType = DataSourceType.ACTUAL_WEATHER_OBSERVATION


class WeatherForecastPoint(BaseModel):
    """Single hourly forecast point."""

    timestamp: datetime
    temperature_c: Decimal | None = None
    precipitation_mm: Decimal | None = None
    rain_mm: Decimal | None = None
    wind_speed_kmh: Decimal | None = None
    weather_code: int | None = None
    provenance: DataSourceType = DataSourceType.WEATHER_FORECAST


class WeatherSnapshot(BaseModel):
    """Validated weather telemetry with explicit source and fallback labeling."""

    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    region_name: str = "Monitored Zone"
    observation: WeatherObservation
    forecast_points: list[WeatherForecastPoint] = Field(default_factory=list)
    is_fallback: bool = False
    cache_hit: bool = False
    source_label: str
    fetched_at: datetime


class WeatherRiskThresholds(BaseModel):
    """Configurable thresholds for weather-derived risk estimation."""

    moderate_rain_mm: Decimal = Field(default=Decimal("5.0"), ge=Decimal(0))
    high_rain_mm: Decimal = Field(default=Decimal("20.0"), ge=Decimal(0))
    moderate_wind_kmh: Decimal = Field(default=Decimal("35.0"), ge=Decimal(0))
    high_wind_kmh: Decimal = Field(default=Decimal("60.0"), ge=Decimal(0))
    severe_weather_codes: set[int] = Field(
        default_factory=lambda: {65, 67, 75, 82, 86, 95, 96, 99}
    )


class WeatherRiskAssessment(BaseModel):
    """Weather-derived risk indicator (explicitly NOT verified flood or road status)."""

    region_name: str
    risk_level: Literal["low", "moderate", "high", "unknown"]
    risk_score: Decimal = Field(ge=Decimal(0), le=Decimal(1))
    contributing_factors: list[str] = Field(default_factory=list)
    observed_metrics: dict[str, str | int | None] = Field(default_factory=dict)
    forecast_peak_rain_mm: Decimal | None = None
    provenance: DataSourceType = DataSourceType.WEATHER_DERIVED_RISK
    is_verified_flood_detection: Literal[False] = False
    is_verified_road_closure: Literal[False] = False
    advisory_note: str = Field(
        default=(
            "WEATHER-DERIVED RISK ESTIMATE ONLY: Derived from meteorological observations "
            "and forecasts. Does not constitute verified flooding or verified road closure."
        )
    )
