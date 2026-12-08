"""Fleet vehicle, road network segment, and delivery order domain models."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from app.models.common import (
    DataSourceType,
    GeographicLocation,
    ensure_timezone_aware,
    utc_now,
)


class VehicleType(str, Enum):
    """Supported relief transport vehicle classes."""

    FOUR_BY_FOUR_TRUCK = "4x4_truck"
    CARGO_VAN = "cargo_van"
    HEAVY_TRUCK = "heavy_truck"
    UTILITY_BOAT = "utility_boat"


class VehicleStatus(str, Enum):
    """Operational availability of a fleet vehicle."""

    AVAILABLE = "available"
    ASSIGNED = "assigned"
    EN_ROUTE = "en_route"
    DELAYED = "delayed"
    MAINTENANCE = "maintenance"


class RoadStatus(str, Enum):
    """Passability and hazard state of a road segment."""

    OPEN = "open"
    CAUTION = "caution"
    HIGH_RISK = "high_risk"
    BLOCKED = "blocked"


class DeliveryStatus(str, Enum):
    """Execution status of a relief delivery order."""

    SCHEDULED = "scheduled"
    EN_ROUTE = "en_route"
    DELAYED = "delayed"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class Vehicle(BaseModel):
    """Fleet transport asset with payload and hazard capabilities."""

    id: UUID = Field(default_factory=uuid4, description="Unique vehicle identifier.")
    callsign: str = Field(..., min_length=2, max_length=40, description="Unique dispatch callsign.")
    vehicle_type: VehicleType = Field(..., description="Vehicle class.")
    status: VehicleStatus = Field(default=VehicleStatus.AVAILABLE, description="Current availability status.")
    current_location: GeographicLocation = Field(..., description="Current vehicle coordinates.")
    current_node_id: str = Field(..., min_length=2, max_length=40, description="Current road graph node ID.")
    home_region: str = Field(..., min_length=2, max_length=100, description="Assigned base region.")
    max_weight_kg: Decimal = Field(
        ...,
        gt=Decimal(0),
        description="Maximum cargo payload weight in kilograms.",
    )
    max_volume_m3: Decimal = Field(
        ...,
        gt=Decimal(0),
        description="Maximum cargo volume in cubic meters.",
    )
    flood_capable: bool = Field(
        default=False,
        description="Whether the vehicle can safely traverse shallow flood-caution corridors.",
    )
    assigned_delivery_id: UUID | None = Field(
        default=None,
        description="Active DeliveryOrder ID if currently assigned.",
    )
    is_demonstration: bool = Field(default=True, description="Explicit demonstration flag.")
    provenance: DataSourceType = Field(
        default=DataSourceType.SIMULATED_DEMO_DATA,
        description="Origin classification (never labeled as live GPS hardware).",
    )
    updated_at: datetime = Field(default_factory=utc_now, description="Last UTC status update.")

    @field_validator("updated_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamp carries timezone information."""
        return ensure_timezone_aware(value)


class RoadSegment(BaseModel):
    """Directed or bidirectional road link in the regional network graph."""

    id: UUID = Field(default_factory=uuid4, description="Unique road segment identifier.")
    code: str = Field(..., min_length=2, max_length=20, description="Short segment code (e.g., RS-01).")
    name: str = Field(..., min_length=2, max_length=120, description="Road or crossing name.")
    from_node_id: str = Field(..., min_length=2, max_length=40, description="Start graph node ID.")
    to_node_id: str = Field(..., min_length=2, max_length=40, description="End graph node ID.")
    from_location: GeographicLocation = Field(..., description="Start node coordinates.")
    to_location: GeographicLocation = Field(..., description="End node coordinates.")
    distance_km: Decimal = Field(..., gt=Decimal(0), description="Segment length in kilometers.")
    base_speed_kmh: Decimal = Field(..., gt=Decimal(0), description="Nominal safe speed in km/h.")
    flood_prone: bool = Field(default=False, description="Marks low-lying flood-susceptible corridors.")
    status: RoadStatus = Field(default=RoadStatus.OPEN, description="Current hazard/passability status.")
    closure_verified: bool = Field(
        default=False,
        description="True only when closure is explicitly verified rather than weather-estimated.",
    )
    hazard_reason: str | None = Field(default=None, max_length=240, description="Reason for hazard or closure.")
    bidirectional: bool = Field(default=True, description="Whether traffic can traverse both directions.")
    is_demonstration: bool = Field(default=True, description="Explicit demonstration flag.")
    provenance: DataSourceType = Field(
        default=DataSourceType.SIMULATED_DEMO_DATA,
        description="Origin classification of road condition.",
    )
    updated_at: datetime = Field(default_factory=utc_now, description="Last UTC condition update.")

    @field_validator("updated_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamp carries timezone information."""
        return ensure_timezone_aware(value)


class DeliveryItem(BaseModel):
    """Allocated line item included in a relief delivery order."""

    item_id: UUID = Field(..., description="Referenced InventoryItem ID.")
    sku: str = Field(..., min_length=2, max_length=40, description="Canonical item SKU.")
    name: str = Field(..., min_length=2, max_length=120, description="Item display name.")
    quantity: int = Field(..., gt=0, description="Allocated positive unit count.")
    total_weight_kg: Decimal = Field(..., gt=Decimal(0), description="Line weight in kilograms.")
    total_volume_m3: Decimal = Field(..., gt=Decimal(0), description="Line volume in cubic meters.")


class DeliveryOrder(BaseModel):
    """Coordinated relief delivery dispatch connecting a request, supplier, vehicle, and route."""

    id: UUID = Field(default_factory=uuid4, description="Unique delivery order identifier.")
    request_id: UUID = Field(..., description="Fulfilled ReliefRequest ID.")
    emergency_id: UUID = Field(..., description="Associated Emergency ID.")
    supplier_id: UUID = Field(..., description="Origin Supplier ID.")
    vehicle_id: UUID = Field(..., description="Assigned Vehicle ID.")
    items: list[DeliveryItem] = Field(..., min_length=1, description="Manifest of allocated items.")
    route_segment_ids: list[UUID] = Field(
        default_factory=list,
        description="Ordered list of RoadSegment IDs forming the planned route.",
    )
    total_distance_km: Decimal = Field(..., ge=Decimal(0), description="Planned route distance in km.")
    estimated_minutes: Decimal = Field(..., ge=Decimal(0), description="Estimated transit duration in minutes.")
    status: DeliveryStatus = Field(default=DeliveryStatus.SCHEDULED, description="Current delivery status.")
    progress_pct: Decimal = Field(
        default=Decimal(0),
        ge=Decimal(0),
        le=Decimal(100),
        description="Completion percentage (0 to 100).",
    )
    safety_disclaimer: str = Field(
        default=(
            "DEMONSTRATION DATA: Route estimate based on seeded network and reported hazards. "
            "Verify official emergency authority advisories before dispatch."
        ),
        max_length=400,
        description="Mandatory operational safety disclaimer.",
    )
    is_demonstration: bool = Field(default=True, description="Explicit demonstration flag.")
    provenance: DataSourceType = Field(
        default=DataSourceType.SIMULATED_DEMO_DATA,
        description="Origin classification of the delivery record.",
    )
    created_at: datetime = Field(default_factory=utc_now, description="UTC creation timestamp.")
    updated_at: datetime = Field(default_factory=utc_now, description="Last UTC update timestamp.")

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamp carries timezone information."""
        return ensure_timezone_aware(value)
