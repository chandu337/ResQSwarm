"""Regional supplier, item catalog, and inventory stock models."""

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


class ItemCategory(str, Enum):
    """Canonical relief supply categories."""

    WATER = "water"
    FOOD = "food"
    MEDICAL = "medical"
    SHELTER = "shelter"


class SupplierStatus(str, Enum):
    """Operational status of a regional depot or supplier."""

    OPERATIONAL = "operational"
    LIMITED = "limited"
    CLOSED = "closed"


class InventoryItem(BaseModel):
    """Catalog definition for a standardized relief supply item."""

    id: UUID = Field(default_factory=uuid4, description="Unique inventory item identifier.")
    sku: str = Field(..., min_length=2, max_length=40, description="Unique stock keeping unit code.")
    name: str = Field(..., min_length=2, max_length=120, description="Human-readable item name.")
    category: ItemCategory = Field(..., description="Supply category.")
    unit: str = Field(..., min_length=1, max_length=40, description="Measurement unit (e.g., pack, kit).")
    unit_weight_kg: Decimal = Field(
        ...,
        gt=Decimal(0),
        description="Single unit weight in kilograms.",
    )
    unit_volume_m3: Decimal = Field(
        ...,
        gt=Decimal(0),
        description="Single unit volume in cubic meters.",
    )
    description: str = Field(default="", max_length=300, description="Item specification summary.")


class InventoryStock(BaseModel):
    """Per-supplier stock balance for a specific inventory item."""

    id: UUID = Field(default_factory=uuid4, description="Unique stock record identifier.")
    supplier_id: UUID = Field(..., description="Owner Supplier ID.")
    item_id: UUID = Field(..., description="Referenced InventoryItem ID.")
    sku: str = Field(..., min_length=2, max_length=40, description="Canonical item SKU.")
    quantity_available: int = Field(..., ge=0, description="Unreserved units available for allocation.")
    quantity_reserved: int = Field(default=0, ge=0, description="Units currently reserved for orders.")
    safety_buffer: int = Field(default=0, ge=0, description="Minimum local emergency reserve threshold.")
    is_demonstration: bool = Field(default=True, description="Explicit demonstration flag.")
    updated_at: datetime = Field(default_factory=utc_now, description="Last UTC stock update timestamp.")

    @field_validator("updated_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamp carries timezone information."""
        return ensure_timezone_aware(value)

    @property
    def total_quantity(self) -> int:
        """Total physical stock (available plus reserved)."""
        return self.quantity_available + self.quantity_reserved


class Supplier(BaseModel):
    """Regional warehouse or relief supply hub."""

    id: UUID = Field(default_factory=uuid4, description="Unique supplier identifier.")
    name: str = Field(..., min_length=2, max_length=120, description="Supplier depot name.")
    region: str = Field(..., min_length=2, max_length=100, description="Regional zone name.")
    location: GeographicLocation = Field(..., description="Warehouse geographic location.")
    node_id: str = Field(..., min_length=2, max_length=40, description="Road graph node identifier.")
    status: SupplierStatus = Field(default=SupplierStatus.OPERATIONAL, description="Depot operational status.")
    contact_code: str = Field(..., min_length=2, max_length=40, description="Simulated radio/dispatch callsign.")
    is_demonstration: bool = Field(default=True, description="Explicit demonstration flag.")
    provenance: DataSourceType = Field(
        default=DataSourceType.SIMULATED_DEMO_DATA,
        description="Origin classification of supplier data.",
    )
    updated_at: datetime = Field(default_factory=utc_now, description="Last UTC update timestamp.")

    @field_validator("updated_at")
    @classmethod
    def validate_utc(cls, value: datetime) -> datetime:
        """Ensure timestamp carries timezone information."""
        return ensure_timezone_aware(value)
