"""Deterministic inventory allocation planning and compensating reservation engine."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from app.engines.contracts import (
    AllocatedLineItem,
    AllocationPlan,
    FulfilmentStatus,
    ItemAvailabilitySummary,
    ReservationResult,
    ReservationStatus,
    SupplierAllocation,
    UnfulfilledItemSummary,
)
from app.engines.geo import haversine_km
from app.models import (
    InventoryItem,
    InventoryStock,
    ReliefRequest,
    Supplier,
    SupplierStatus,
    UrgencyLevel,
)
from app.repositories import InventoryRepository, RepositoryError

URGENCY_PRIORITY_WEIGHT = {
    UrgencyLevel.CRITICAL: Decimal("1.25"),
    UrgencyLevel.HIGH: Decimal("1.15"),
    UrgencyLevel.MEDIUM: Decimal("1.05"),
    UrgencyLevel.LOW: Decimal("1.00"),
}


def plan_allocation(
    request: ReliefRequest,
    suppliers: Sequence[Supplier],
    items: Sequence[InventoryItem],
    stocks: Sequence[InventoryStock],
) -> AllocationPlan:
    """Create a deterministic supply allocation plan without mutating stock.

    Scoring strategy per eligible supplier (operational or limited):
      score = (fulfilment_ratio * 100 * urgency_weight)
              + status_bonus (20 for operational, 5 for limited)
              + buffer_preservation_bonus (5 if all supplied lines keep >= safety_buffer)
              - distance_to_destination_km
    """
    item_by_id: dict[UUID, InventoryItem] = {item.id: item for item in items}
    stock_lookup: dict[tuple[UUID, UUID], int] = {}
    buffer_lookup: dict[tuple[UUID, UUID], int] = {}

    for stock in stocks:
        key = (stock.supplier_id, stock.item_id)
        stock_lookup[key] = max(0, stock.quantity_available)
        buffer_lookup[key] = max(0, stock.safety_buffer)

    excluded_suppliers: dict[str, str] = {}
    eligible_suppliers: list[Supplier] = []
    for supplier in suppliers:
        if supplier.status == SupplierStatus.CLOSED:
            excluded_suppliers[supplier.name] = "Supplier operational status is closed."
        else:
            eligible_suppliers.append(supplier)

    requested_quantities: dict[str, int] = {line.sku: line.quantity for line in request.items}
    total_requested_units = sum(line.quantity for line in request.items)
    urgency_weight = URGENCY_PRIORITY_WEIGHT[request.urgency]

    # Rank eligible suppliers deterministically
    scored_suppliers: list[tuple[Decimal, Decimal, str, Supplier]] = []
    for supplier in eligible_suppliers:
        distance_km = haversine_km(supplier.location, request.destination)
        can_supply_units = 0
        preserves_all_buffers = True
        for req_line in request.items:
            avail = stock_lookup.get((supplier.id, req_line.item_id), 0)
            buf = buffer_lookup.get((supplier.id, req_line.item_id), 0)
            matched = min(avail, req_line.quantity)
            can_supply_units += matched
            if matched > 0 and (avail - matched) < buf:
                preserves_all_buffers = False

        if can_supply_units == 0:
            excluded_suppliers[supplier.name] = "No available stock for requested items."
            continue

        fulfilment_ratio = (
            Decimal(can_supply_units) / Decimal(total_requested_units)
            if total_requested_units > 0
            else Decimal(0)
        )
        status_bonus = (
            Decimal("20.0") if supplier.status == SupplierStatus.OPERATIONAL else Decimal("5.0")
        )
        buffer_bonus = Decimal("5.0") if preserves_all_buffers else Decimal("0.0")
        score = (
            (fulfilment_ratio * Decimal("100.0") * urgency_weight)
            + status_bonus
            + buffer_bonus
            - distance_km
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        scored_suppliers.append((score, distance_km, str(supplier.id), supplier))

    # Highest score first, then closest distance, then deterministic UUID string
    scored_suppliers.sort(key=lambda row: (-row[0], row[1], row[2]))

    remaining_needed: dict[UUID, int] = {line.item_id: line.quantity for line in request.items}
    allocated_by_sku: dict[str, int] = {line.sku: 0 for line in request.items}
    supplier_breakdown: list[SupplierAllocation] = []
    total_weight_kg = Decimal(0)
    total_volume_m3 = Decimal(0)

    for score, distance_km, _, supplier in scored_suppliers:
        if all(qty == 0 for qty in remaining_needed.values()):
            break

        allocated_lines: list[AllocatedLineItem] = []
        sup_weight = Decimal(0)
        sup_volume = Decimal(0)

        for req_line in request.items:
            need = remaining_needed[req_line.item_id]
            if need <= 0:
                continue
            avail = stock_lookup.get((supplier.id, req_line.item_id), 0)
            if avail <= 0:
                continue

            take = min(need, avail)
            item_def = item_by_id.get(req_line.item_id)
            if item_def is None:
                continue

            line_weight = (item_def.unit_weight_kg * Decimal(take)).quantize(
                Decimal("0.001"), rounding=ROUND_HALF_UP
            )
            line_volume = (item_def.unit_volume_m3 * Decimal(take)).quantize(
                Decimal("0.001"), rounding=ROUND_HALF_UP
            )

            allocated_lines.append(
                AllocatedLineItem(
                    item_id=item_def.id,
                    sku=item_def.sku,
                    name=item_def.name,
                    requested_quantity=req_line.quantity,
                    allocated_quantity=take,
                    unit_weight_kg=item_def.unit_weight_kg,
                    unit_volume_m3=item_def.unit_volume_m3,
                    line_weight_kg=line_weight,
                    line_volume_m3=line_volume,
                )
            )
            remaining_needed[req_line.item_id] -= take
            stock_lookup[(supplier.id, req_line.item_id)] -= take
            allocated_by_sku[req_line.sku] += take
            sup_weight += line_weight
            sup_volume += line_volume

        if allocated_lines:
            supplier_breakdown.append(
                SupplierAllocation(
                    supplier_id=supplier.id,
                    supplier_name=supplier.name,
                    supplier_node_id=supplier.node_id,
                    distance_to_destination_km=distance_km,
                    score=score,
                    items=allocated_lines,
                    total_weight_kg=sup_weight.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP),
                    total_volume_m3=sup_volume.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP),
                )
            )
            total_weight_kg += sup_weight
            total_volume_m3 += sup_volume

    # Summaries across all requested items
    unfulfilled_quantities: dict[str, int] = {}
    unfulfilled_items: list[UnfulfilledItemSummary] = []
    stock_availability: list[ItemAvailabilitySummary] = []

    for req_line in request.items:
        total_network_avail = sum(
            max(0, stock.quantity_available)
            for stock in stocks
            if stock.item_id == req_line.item_id
            and any(s.id == stock.supplier_id and s.status != SupplierStatus.CLOSED for s in suppliers)
        )
        allocated_qty = allocated_by_sku[req_line.sku]
        unfulfilled_qty = max(0, req_line.quantity - allocated_qty)
        unfulfilled_quantities[req_line.sku] = unfulfilled_qty

        stock_availability.append(
            ItemAvailabilitySummary(
                item_id=req_line.item_id,
                sku=req_line.sku,
                requested_quantity=req_line.quantity,
                total_network_available=total_network_avail,
                allocated_quantity=allocated_qty,
                unfulfilled_quantity=unfulfilled_qty,
            )
        )
        if unfulfilled_qty > 0:
            unfulfilled_items.append(
                UnfulfilledItemSummary(
                    item_id=req_line.item_id,
                    sku=req_line.sku,
                    requested_quantity=req_line.quantity,
                    allocated_quantity=allocated_qty,
                    unfulfilled_quantity=unfulfilled_qty,
                )
            )

    total_allocated = sum(allocated_by_sku.values())
    if total_allocated == 0:
        fulfilment_status = FulfilmentStatus.UNFULFILLED
    elif not unfulfilled_items:
        fulfilment_status = FulfilmentStatus.FULL
    else:
        fulfilment_status = FulfilmentStatus.PARTIAL

    if fulfilment_status == FulfilmentStatus.FULL:
        sup_names = ", ".join(s.supplier_name for s in supplier_breakdown)
        explanation = (
            f"Full allocation planned across {len(supplier_breakdown)} supplier(s) ({sup_names}) "
            f"for {request.destination_name} (urgency={request.urgency.value})."
        )
    elif fulfilment_status == FulfilmentStatus.PARTIAL:
        shortfalls = ", ".join(
            f"{u.sku}: short {u.unfulfilled_quantity}" for u in unfulfilled_items
        )
        explanation = (
            f"Partial allocation planned across {len(supplier_breakdown)} supplier(s); "
            f"unfulfilled quantities remain ({shortfalls})."
        )
    else:
        explanation = (
            f"Unable to allocate supplies for {request.destination_name}; "
            "no eligible supplier holds available stock."
        )

    return AllocationPlan(
        request_id=request.id,
        fulfilment_status=fulfilment_status,
        reservation_status=ReservationStatus.NOT_RESERVED,
        requested_quantities=requested_quantities,
        allocated_quantities=allocated_by_sku,
        unfulfilled_quantities=unfulfilled_quantities,
        supplier_breakdown=supplier_breakdown,
        stock_availability=stock_availability,
        unfulfilled_items=unfulfilled_items,
        excluded_suppliers=excluded_suppliers,
        total_weight_kg=total_weight_kg.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP),
        total_volume_m3=total_volume_m3.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP),
        explanation=explanation,
    )


def reserve_allocation_plan(
    plan: AllocationPlan,
    inventory_repo: InventoryRepository,
) -> ReservationResult:
    """Reserve planned stock lines with compensating release if any line fails.

    Individual per-stock calls are atomic in the repository, and failures trigger
    compensating release_stock calls for previously reserved lines in the batch.
    """
    lines_to_reserve: list[tuple[UUID, UUID, int]] = [
        (sup.supplier_id, line.item_id, line.allocated_quantity)
        for sup in plan.supplier_breakdown
        for line in sup.items
        if line.allocated_quantity > 0
    ]

    if not lines_to_reserve:
        return ReservationResult(
            request_id=plan.request_id,
            success=False,
            reservation_status=ReservationStatus.NOTHING_TO_RESERVE,
            failed_reason="Allocation plan contains zero units to reserve.",
        )

    committed: list[tuple[UUID, UUID, int]] = []
    try:
        for supplier_id, item_id, qty in lines_to_reserve:
            inventory_repo.reserve_stock(supplier_id, item_id, qty)
            committed.append((supplier_id, item_id, qty))
    except RepositoryError as exc:
        rollback_errors: list[str] = []
        for supplier_id, item_id, qty in reversed(committed):
            try:
                inventory_repo.release_stock(supplier_id, item_id, qty)
            except RepositoryError as rel_exc:
                rollback_errors.append(str(rel_exc))

        detail = f"Reservation failed ({exc}); rolled back {len(committed)} prior line(s)."
        if rollback_errors:
            detail += f" Rollback warnings: {'; '.join(rollback_errors)}"
        return ReservationResult(
            request_id=plan.request_id,
            success=False,
            reservation_status=ReservationStatus.ROLLED_BACK,
            reserved_lines=[],
            failed_reason=detail,
        )

    return ReservationResult(
        request_id=plan.request_id,
        success=True,
        reservation_status=ReservationStatus.RESERVED,
        reserved_lines=committed,
    )
