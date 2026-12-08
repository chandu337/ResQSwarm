"""Unit tests for deterministic inventory allocation and reservation rollback."""

from decimal import Decimal
from uuid import uuid4

from app.engines import (
    FulfilmentStatus,
    ReservationStatus,
    plan_allocation,
    reserve_allocation_plan,
)
from app.models import (
    GeographicLocation,
    InventoryStock,
    ReliefRequest,
    ReliefRequestItem,
    SupplierStatus,
    UrgencyLevel,
)
from app.repositories import create_seeded_repositories


def test_full_fulfilment_and_reservation_on_seeded_request() -> None:
    """Critical seeded request plans full fulfilment and reserves stock without negative balances."""
    repos = create_seeded_repositories()
    requests = repos.emergencies.list_relief_requests()
    critical_req = next(r for r in requests if r.urgency == UrgencyLevel.CRITICAL)

    plan = plan_allocation(
        critical_req,
        repos.suppliers.list_suppliers(),
        repos.inventory.list_items(),
        repos.inventory.list_stocks(),
    )

    assert plan.fulfilment_status == FulfilmentStatus.FULL
    assert plan.reservation_status == ReservationStatus.NOT_RESERVED
    assert plan.unfulfilled_items == []
    assert plan.total_weight_kg == Decimal("670.000")
    assert plan.total_volume_m3 == Decimal("1.305")

    res_result = reserve_allocation_plan(plan, repos.inventory)
    assert res_result.success is True
    assert res_result.reservation_status == ReservationStatus.RESERVED
    assert len(res_result.reserved_lines) == 3

    for supplier_id, item_id, qty in res_result.reserved_lines:
        stock = repos.inventory.get_stock_by_supplier_and_item(supplier_id, item_id)
        assert stock is not None
        assert stock.quantity_available >= 0
        assert stock.quantity_reserved == qty


def test_multi_supplier_split_and_partial_fulfilment() -> None:
    """Engine splits across multiple operational suppliers and reports unfulfilled shortfall."""
    repos = create_seeded_repositories()
    water_item = next(i for i in repos.inventory.list_items() if i.sku == "WATER-10L")
    emergency = repos.emergencies.list_emergencies()[0]

    # Seeded water available: Northridge(120) + Westgate(100) + Southbank(25) = 245 total
    huge_request = ReliefRequest(
        emergency_id=emergency.id,
        requester_name="Regional Hub",
        destination_name="Alderbrook Village",
        destination=GeographicLocation(latitude=14.29, longitude=76.27),
        destination_node_id="V-ALDER",
        urgency=UrgencyLevel.HIGH,
        items=[ReliefRequestItem(item_id=water_item.id, sku=water_item.sku, quantity=300)],
    )

    plan = plan_allocation(
        huge_request,
        repos.suppliers.list_suppliers(),
        repos.inventory.list_items(),
        repos.inventory.list_stocks(),
    )

    assert plan.fulfilment_status == FulfilmentStatus.PARTIAL
    assert len(plan.supplier_breakdown) == 3
    assert plan.allocated_quantities["WATER-10L"] == 245
    assert plan.unfulfilled_quantities["WATER-10L"] == 55
    assert len(plan.unfulfilled_items) == 1
    assert plan.unfulfilled_items[0].unfulfilled_quantity == 55


def test_closed_supplier_excluded_and_insufficient_stock_unfulfilled() -> None:
    """Closed suppliers are never allocated from; zero stock returns UNFULFILLED."""
    repos = create_seeded_repositories()
    suppliers = repos.suppliers.list_suppliers()
    for sup in suppliers:
        sup.status = SupplierStatus.CLOSED
        repos.suppliers.update_supplier(sup)

    req = repos.emergencies.list_relief_requests()[0]
    plan = plan_allocation(
        req,
        repos.suppliers.list_suppliers(),
        repos.inventory.list_items(),
        repos.inventory.list_stocks(),
    )

    assert plan.fulfilment_status == FulfilmentStatus.UNFULFILLED
    assert plan.supplier_breakdown == []
    assert len(plan.excluded_suppliers) == 3
    res_result = reserve_allocation_plan(plan, repos.inventory)
    assert res_result.success is False
    assert res_result.reservation_status == ReservationStatus.NOTHING_TO_RESERVE


def test_reservation_failure_rolls_back_prior_lines_cleanly() -> None:
    """If the second stock line fails during reservation, the first line is rolled back."""
    repos = create_seeded_repositories()
    critical_req = next(
        r for r in repos.emergencies.list_relief_requests() if r.urgency == UrgencyLevel.CRITICAL
    )
    plan = plan_allocation(
        critical_req,
        repos.suppliers.list_suppliers(),
        repos.inventory.list_items(),
        repos.inventory.list_stocks(),
    )
    assert len(plan.supplier_breakdown[0].items) >= 2

    # Simulate concurrent depletion of the 2nd planned line right before reservation runs
    sup_id = plan.supplier_breakdown[0].supplier_id
    first_item_id = plan.supplier_breakdown[0].items[0].item_id
    second_item_id = plan.supplier_breakdown[0].items[1].item_id

    first_before = repos.inventory.get_stock_by_supplier_and_item(sup_id, first_item_id)
    second_stock = repos.inventory.get_stock_by_supplier_and_item(sup_id, second_item_id)
    assert first_before is not None and second_stock is not None

    repos.inventory.upsert_stock(
        InventoryStock(
            id=second_stock.id,
            supplier_id=sup_id,
            item_id=second_item_id,
            sku=second_stock.sku,
            quantity_available=0,
            quantity_reserved=0,
        )
    )

    res_result = reserve_allocation_plan(plan, repos.inventory)
    assert res_result.success is False
    assert res_result.reservation_status == ReservationStatus.ROLLED_BACK
    assert res_result.reserved_lines == []

    # Verify first line was released back to its exact original balance
    first_after = repos.inventory.get_stock_by_supplier_and_item(sup_id, first_item_id)
    assert first_after is not None
    assert first_after.quantity_available == first_before.quantity_available
    assert first_after.quantity_reserved == 0
    assert uuid4() != sup_id
