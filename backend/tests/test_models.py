"""Unit tests for Phase 1 Pydantic domain model validation."""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from app.models import (
    DataSourceType,
    DisasterType,
    Emergency,
    GeographicLocation,
    InventoryItem,
    InventoryStock,
    ItemCategory,
    ReliefRequestItem,
    Vehicle,
    VehicleStatus,
    VehicleType,
    utc_now,
)
from pydantic import ValidationError


def test_valid_domain_models_and_decimal_precision() -> None:
    """Valid models instantiate with timezone-aware datetimes and Decimal precision."""
    location = GeographicLocation(latitude=14.25, longitude=76.22, name="Test Village")
    emergency = Emergency(
        title="DEMONSTRATION DATA: Test Flood",
        disaster_type=DisasterType.FLOOD,
        severity=4,
        epicenter=location,
        affected_radius_km=Decimal("12.75"),
        description="Test flood event for validation.",
    )
    item = InventoryItem(
        sku="WATER-10L",
        name="Drinking Water Pack",
        category=ItemCategory.WATER,
        unit="pack",
        unit_weight_kg=Decimal("10.50"),
        unit_volume_m3=Decimal("0.012"),
    )

    assert emergency.reported_at.tzinfo is not None
    assert emergency.affected_radius_km == Decimal("12.75")
    assert emergency.is_demonstration is True
    assert emergency.provenance == DataSourceType.SIMULATED_DEMO_DATA
    assert item.unit_weight_kg == Decimal("10.50")


@pytest.mark.parametrize(
    ("lat", "lng"),
    [
        (-90.1, 0.0),
        (90.1, 0.0),
        (0.0, -180.1),
        (0.0, 180.1),
        (float("nan"), 10.0),
        (10.0, float("inf")),
    ],
)
def test_invalid_geographic_coordinates_rejected(lat: float, lng: float) -> None:
    """Out-of-range or non-finite coordinates fail validation."""
    with pytest.raises(ValidationError):
        GeographicLocation(latitude=lat, longitude=lng)


def test_naive_datetime_rejected() -> None:
    """Timestamps without timezone information are rejected."""
    with pytest.raises(ValidationError):
        Emergency(
            title="Naive Timestamp Test",
            disaster_type=DisasterType.STORM,
            severity=2,
            epicenter=GeographicLocation(latitude=10.0, longitude=20.0),
            affected_radius_km=Decimal("5.0"),
            description="Testing naive datetime rejection.",
            reported_at=datetime(2026, 12, 8, 12, 0, 0),
        )


def test_invalid_inventory_quantities_and_measurements_rejected() -> None:
    """Negative stock balances or non-positive item weights/quantities fail."""
    with pytest.raises(ValidationError):
        InventoryStock(
            supplier_id=uuid4(),
            item_id=uuid4(),
            sku="WATER-10L",
            quantity_available=-1,
            quantity_reserved=0,
        )

    with pytest.raises(ValidationError):
        InventoryStock(
            supplier_id=uuid4(),
            item_id=uuid4(),
            sku="WATER-10L",
            quantity_available=5,
            quantity_reserved=-2,
        )

    with pytest.raises(ValidationError):
        InventoryItem(
            sku="WATER-10L",
            name="Drinking Water Pack",
            category=ItemCategory.WATER,
            unit="pack",
            unit_weight_kg=Decimal(0),
            unit_volume_m3=Decimal("0.012"),
        )

    with pytest.raises(ValidationError):
        ReliefRequestItem(item_id=uuid4(), sku="WATER-10L", quantity=0)


@pytest.mark.parametrize(
    ("max_weight", "max_volume"),
    [
        (Decimal(0), Decimal("10.0")),
        (Decimal(-100), Decimal("10.0")),
        (Decimal(1000), Decimal(0)),
        (Decimal(1000), Decimal("-2.5")),
    ],
)
def test_invalid_vehicle_capacities_rejected(
    max_weight: Decimal, max_volume: Decimal
) -> None:
    """Zero or negative vehicle payload weight/volume capacities fail."""
    with pytest.raises(ValidationError):
        Vehicle(
            callsign="RESQ-BAD-01",
            vehicle_type=VehicleType.CARGO_VAN,
            status=VehicleStatus.AVAILABLE,
            current_location=GeographicLocation(latitude=14.0, longitude=76.0),
            current_node_id="S-NORTH",
            home_region="Test Region",
            max_weight_kg=max_weight,
            max_volume_m3=max_volume,
            updated_at=utc_now(),
        )
