"""Emergency incident and relief request domain models."""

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


class DisasterType(str, Enum):
    """Supported disaster event categories."""

    FLOOD = "flood"
    STORM = "storm"
    LANDSLIDE = "landslide"
    SUPPLY_DISRUPTION = "supply_disruption"


class EmergencyStatus(str, Enum):
    """Operational lifecycle of a disaster event."""

    ACTIVE = "active"
    MONITORING = "monitoring"
    RESOLVED = "resolved"


class UrgencyLevel(str, Enum):
    """Priority tier for emergency relief requests."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReliefRequestStatus(str, Enum):
    """Lifecycle states of an emergency supply request."""

    PENDING = "pending"
    COORDINATING = "coordinating"
    ALLOCATED = "allocated"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    BLOCKED = "blocked"


class Emergency(BaseModel):
    """Represents a monitored or demonstration disaster incident."""

    id: UUID = Field(default_factory=uuid4, description="Unique emergency identifier.")
    title: str = Field(..., min_length=3, max_length=160, description="Incident title.")
    disaster_type: DisasterType = Field(..., description="Category of emergency.")
    severity: int = Field(..., ge=1, le=5, description="Severity rating from 1 (low) to 5 (catastrophic).")
    status: EmergencyStatus = Field(default=EmergencyStatus.ACTIVE, description="Current incident status.")
    epicenter: GeographicLocation = Field(..., description="Primary geographic center of the emergency.")
    affected_radius_km: Decimal = Field(
        ...,
        gt=Decimal(0),
        description="Estimated radius of the affected zone in kilometers.",
    )
    affected_locations: list[GeographicLocation] = Field(
        default_factory=list,
        description="Affected villages or settlements within the impact zone.",
    )
    description: str = Field(..., min_length=5, max_length=1000, description="Situational description.")
    is_demonstration: bool = Field(
        default=True,
        description="Explicitly marks whether this record belongs to demonstration data.",
    )
    provenance: DataSourceType = Field(
        default=DataSourceType.SIMULATED_DEMO_DATA,
        description="Origin classification of the emergency record.",
    )
    reported_at: datetime = Field(default_factory=utc_now, description="UTC report timestamp.")
    updated_at: datetime = Field(default_factory=utc_now, description="Last UTC update timestamp.")

    @field_validator("reported_at", "updated_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamps carry timezone information."""
        return ensure_timezone_aware(value)


class ReliefRequestItem(BaseModel):
    """Individual item line requested by an affected settlement."""

    item_id: UUID = Field(..., description="Referenced InventoryItem ID.")
    sku: str = Field(..., min_length=2, max_length=40, description="Canonical item SKU.")
    quantity: int = Field(..., gt=0, description="Requested positive unit quantity.")


class ReliefRequest(BaseModel):
    """Emergency supply request from an affected location."""

    id: UUID = Field(default_factory=uuid4, description="Unique relief request identifier.")
    emergency_id: UUID = Field(..., description="Parent Emergency ID.")
    requester_name: str = Field(..., min_length=2, max_length=120, description="Submitting coordinator or outpost.")
    destination_name: str = Field(..., min_length=2, max_length=120, description="Target village or shelter name.")
    destination: GeographicLocation = Field(..., description="Destination coordinates.")
    destination_node_id: str = Field(..., min_length=2, max_length=40, description="Road graph node identifier.")
    urgency: UrgencyLevel = Field(..., description="Operational urgency tier.")
    items: list[ReliefRequestItem] = Field(
        ...,
        min_length=1,
        description="One or more requested relief items.",
    )
    notes: str = Field(default="", max_length=500, description="Additional context or access notes.")
    status: ReliefRequestStatus = Field(
        default=ReliefRequestStatus.PENDING,
        description="Current request coordination status.",
    )
    is_demonstration: bool = Field(
        default=True,
        description="Explicitly marks demonstration records.",
    )
    provenance: DataSourceType = Field(
        default=DataSourceType.SIMULATED_DEMO_DATA,
        description="Origin classification of the request.",
    )
    created_at: datetime = Field(default_factory=utc_now, description="UTC creation timestamp.")
    updated_at: datetime = Field(default_factory=utc_now, description="Last UTC update timestamp.")

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamps carry timezone information."""
        return ensure_timezone_aware(value)
