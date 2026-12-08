"""Unit tests for seeded demonstration scenario and repository behavior."""

from decimal import Decimal
from uuid import uuid4

import pytest
from app.models import (
    ActivityStatus,
    AgentActivity,
    AgentRole,
    DataSourceType,
    DeliveryStatus,
    DisasterType,
    Emergency,
    EmergencyStatus,
    GeographicLocation,
    RoadStatus,
    UrgencyLevel,
    VehicleStatus,
)
from app.repositories import (
    InsufficientStockError,
    InvalidOperationError,
    RecordNotFoundError,
    create_in_memory_repositories,
    create_seeded_repositories,
    seed_repositories,
)


def test_seed_data_internal_consistency() -> None:
    """Seeded flood scenario has expected counts, labels, and valid references."""
    repos = create_seeded_repositories()

    emergencies = repos.emergencies.list_emergencies()
    requests = repos.emergencies.list_relief_requests()
    suppliers = repos.suppliers.list_suppliers()
    items = repos.inventory.list_items()
    stocks = repos.inventory.list_stocks()
    vehicles = repos.vehicles.list_vehicles()
    roads = repos.roads.list_segments()
    deliveries = repos.deliveries.list_deliveries()
    activities = repos.agent_activities.list_activities()

    assert len(emergencies) == 1
    emergency = emergencies[0]
    assert emergency.disaster_type == DisasterType.FLOOD
    assert emergency.is_demonstration is True
    assert "DEMONSTRATION DATA" in emergency.title
    assert len(emergency.affected_locations) == 3

    assert len(requests) == 3
    urgencies = {req.urgency for req in requests}
    assert {UrgencyLevel.CRITICAL, UrgencyLevel.HIGH, UrgencyLevel.MEDIUM}.issubset(urgencies)

    assert len(suppliers) == 3
    assert len(items) == 4
    skus = {item.sku for item in items}
    assert skus == {"WATER-10L", "FOOD-KIT", "MED-KIT", "BLANKET-TH"}
    assert len(stocks) == 12
    assert all(stock.quantity_available >= 0 and stock.quantity_reserved == 0 for stock in stocks)

    # Verify all relief request items and emergency references exist
    item_ids = {item.id for item in items}
    for req in requests:
        assert req.emergency_id == emergency.id
        assert req.is_demonstration is True
        for line in req.items:
            assert line.item_id in item_ids

    # Vehicles: 2 available, 1 unavailable
    assert len(vehicles) == 3
    available_vehicles = [v for v in vehicles if v.status == VehicleStatus.AVAILABLE]
    unavailable_vehicles = [v for v in vehicles if v.status != VehicleStatus.AVAILABLE]
    assert len(available_vehicles) == 2
    assert len(unavailable_vehicles) == 1

    # Road network: blocked and high-risk segments present
    assert len(roads) >= 10
    assert any(r.status == RoadStatus.BLOCKED and r.closure_verified for r in roads)
    assert any(r.status == RoadStatus.HIGH_RISK for r in roads)

    # Initial delivery order references valid supplier, vehicle, request, and road segments
    assert len(deliveries) == 1
    delivery = deliveries[0]
    assert delivery.status == DeliveryStatus.DELIVERED
    assert repos.suppliers.get_supplier(delivery.supplier_id) is not None
    assert repos.vehicles.get_vehicle(delivery.vehicle_id) is not None
    assert repos.emergencies.get_relief_request(delivery.request_id) is not None
    for seg_id in delivery.route_segment_ids:
        assert repos.roads.get_segment(seg_id) is not None

    assert len(activities) >= 1


def test_repeated_seed_initialisation_does_not_create_duplicates() -> None:
    """Calling seed_repositories multiple times is strictly idempotent."""
    repos = create_in_memory_repositories()
    first_counts = seed_repositories(repos)
    second_counts = seed_repositories(repos)

    assert first_counts["emergencies"] == 1
    assert first_counts["suppliers"] == 3
    assert first_counts["stocks"] == 12
    assert all(count == 0 for count in second_counts.values())
    assert len(repos.emergencies.list_emergencies()) == 1
    assert len(repos.suppliers.list_suppliers()) == 3
    assert len(repos.inventory.list_stocks()) == 12


def test_repository_crud_isolation_and_missing_records() -> None:
    """Repositories support CRUD, isolate internal state, and report missing records."""
    repos = create_in_memory_repositories()

    new_emergency = Emergency(
        title="DEMONSTRATION DATA: Isolated Test Storm",
        disaster_type=DisasterType.STORM,
        severity=3,
        epicenter=GeographicLocation(latitude=15.0, longitude=75.0, name="Oakridge"),
        affected_radius_km=Decimal("8.0"),
        description="Isolated repository CRUD test.",
    )
    created = repos.emergencies.create_emergency(new_emergency)
    assert created.id == new_emergency.id

    # Mutating returned copy must not alter internal repository state
    created.status = EmergencyStatus.RESOLVED
    fetched = repos.emergencies.get_emergency(new_emergency.id)
    assert fetched is not None
    assert fetched.status == EmergencyStatus.ACTIVE

    # Proper update persists changes
    fetched.status = EmergencyStatus.MONITORING
    updated = repos.emergencies.update_emergency(fetched)
    assert updated.status == EmergencyStatus.MONITORING

    # Missing record behavior
    missing_id = uuid4()
    assert repos.emergencies.get_emergency(missing_id) is None
    with pytest.raises(RecordNotFoundError):
        repos.emergencies.update_emergency(
            new_emergency.model_copy(update={"id": missing_id})
        )

    # Agent activity creation and retrieval
    activity = AgentActivity(
        run_id=uuid4(),
        emergency_id=new_emergency.id,
        agent_role=AgentRole.DISASTER_MONITORING,
        action="assess_storm",
        decision_summary="Severity assessed at level 3 (demo).",
        status=ActivityStatus.COMPLETED,
        provenance_tags=[DataSourceType.SIMULATED_DEMO_DATA],
    )
    saved_activity = repos.agent_activities.create_activity(activity)
    assert repos.agent_activities.get_activity(saved_activity.id) is not None


def test_inventory_reservation_prevents_negative_stock() -> None:
    """Reserving stock updates balances safely and blocks over-reservation."""
    repos = create_seeded_repositories()
    stock = repos.inventory.list_stocks()[0]
    initial_available = stock.quantity_available

    # Partial valid reservation
    reserved = repos.inventory.reserve_stock(stock.supplier_id, stock.item_id, 5)
    assert reserved.quantity_available == initial_available - 5
    assert reserved.quantity_reserved == 5

    # Exceeding available stock fails without mutating state
    with pytest.raises(InsufficientStockError):
        repos.inventory.reserve_stock(stock.supplier_id, stock.item_id, initial_available)

    after_failed = repos.inventory.get_stock(stock.id)
    assert after_failed is not None
    assert after_failed.quantity_available == initial_available - 5
    assert after_failed.quantity_reserved == 5

    # Zero or negative reservation rejected
    with pytest.raises(InvalidOperationError):
        repos.inventory.reserve_stock(stock.supplier_id, stock.item_id, 0)

    # Release restores available stock
    released = repos.inventory.release_stock(stock.supplier_id, stock.item_id, 5)
    assert released.quantity_available == initial_available
    assert released.quantity_reserved == 0

    # Missing supplier/item raises RecordNotFoundError
    with pytest.raises(RecordNotFoundError):
        repos.inventory.reserve_stock(uuid4(), stock.item_id, 1)


def test_isolated_repositories_do_not_share_mutable_state() -> None:
    """Two seeded repository containers operate completely independently."""
    repos_a = create_seeded_repositories()
    repos_b = create_seeded_repositories()

    stock_a = repos_a.inventory.list_stocks()[0]
    repos_a.inventory.reserve_stock(stock_a.supplier_id, stock_a.item_id, 10)

    stock_b = repos_b.inventory.get_stock(stock_a.id)
    assert stock_b is not None
    assert stock_b.quantity_available == stock_a.quantity_available
    assert stock_b.quantity_reserved == 0
