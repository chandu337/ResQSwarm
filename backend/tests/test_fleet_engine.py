"""Unit tests for deterministic fleet matching engine."""

from decimal import Decimal

from app.engines import match_fleet_vehicle
from app.models import GeographicLocation, VehicleStatus
from app.repositories import create_seeded_repositories


def test_fleet_selects_closest_eligible_vehicle_and_excludes_maintenance() -> None:
    """Selects RESQ-4X4-01 near Northridge and always rejects maintenance truck."""
    repos = create_seeded_repositories()
    vehicles = repos.vehicles.list_vehicles()
    northridge = next(
        s.location for s in repos.suppliers.list_suppliers() if s.node_id == "S-NORTH"
    )

    result = match_fleet_vehicle(
        vehicles,
        required_weight_kg=Decimal("670.0"),
        required_volume_m3=Decimal("1.305"),
        origin_location=northridge,
        requires_flood_capable=False,
    )

    assert result.feasible is True
    assert result.selected_vehicle is not None
    assert result.selected_vehicle.callsign == "RESQ-4X4-01"
    assert len(result.eligible_candidates) == 2

    rejected_callsigns = {c.callsign: c.rejection_reasons for c in result.rejected_candidates}
    assert "RESQ-TRK-03" in rejected_callsigns
    assert any("maintenance" in r for r in rejected_callsigns["RESQ-TRK-03"])


def test_fleet_enforces_flood_capability_constraint() -> None:
    """When flood capability is required, non-flood-capable cargo van is rejected."""
    repos = create_seeded_repositories()
    vehicles = repos.vehicles.list_vehicles()
    westgate = next(
        s.location for s in repos.suppliers.list_suppliers() if s.node_id == "S-WEST"
    )

    result = match_fleet_vehicle(
        vehicles,
        required_weight_kg=Decimal("400.0"),
        required_volume_m3=Decimal("1.0"),
        origin_location=westgate,
        requires_flood_capable=True,
    )

    assert result.feasible is True
    assert result.selected_vehicle is not None
    assert result.selected_vehicle.callsign == "RESQ-4X4-01"
    rejected_map = {c.callsign: c.rejection_reasons for c in result.rejected_candidates}
    assert "RESQ-VAN-02" in rejected_map
    assert any("flood-capable" in r for r in rejected_map["RESQ-VAN-02"])


def test_fleet_enforces_weight_and_volume_capacity_constraints() -> None:
    """Oversized cargo rejects vehicles and returns feasible=False when none fit."""
    repos = create_seeded_repositories()
    vehicles = repos.vehicles.list_vehicles()
    origin = GeographicLocation(latitude=14.42, longitude=76.22)

    # 2000 kg exceeds RESQ-VAN-02 (1500 kg) but fits RESQ-4X4-01 (2500 kg)
    mid_load = match_fleet_vehicle(
        vehicles,
        required_weight_kg=Decimal("2000.0"),
        required_volume_m3=Decimal("5.0"),
        origin_location=origin,
    )
    assert mid_load.feasible is True
    assert mid_load.selected_vehicle is not None
    assert mid_load.selected_vehicle.callsign == "RESQ-4X4-01"

    # 3000 kg exceeds both available vehicles (only maintenance truck holds 5000 kg)
    heavy_load = match_fleet_vehicle(
        vehicles,
        required_weight_kg=Decimal("3000.0"),
        required_volume_m3=Decimal("5.0"),
        origin_location=origin,
    )
    assert heavy_load.feasible is False
    assert heavy_load.selected_vehicle is None
    assert len(heavy_load.rejected_candidates) == 3

    # Verify vehicles were never mutated by matching
    assert all(
        v.status in {VehicleStatus.AVAILABLE, VehicleStatus.MAINTENANCE}
        for v in repos.vehicles.list_vehicles()
    )
