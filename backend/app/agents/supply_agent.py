"""Agent 2: Supply and Inventory Agent."""

from decimal import Decimal

from app.agents.base import AgentExecutionStepResult, BaseAgent
from app.agents.contracts import SupplyAssessment, SupplyInput
from app.engines import (
    AllocationPlan,
    FulfilmentStatus,
    ReservationResult,
    plan_allocation,
    reserve_allocation_plan,
)
from app.models import ActivityStatus, AgentRole, DataSourceType
from app.repositories import InventoryRepository, SupplierRepository


class SupplyInventoryAgent(BaseAgent[SupplyInput, SupplyAssessment]):
    """Plans supply allocations from regional depots using the Inventory Engine."""

    agent_id = "agent-2-supply-inventory"
    agent_name = "Supply and Inventory Agent"
    agent_role = AgentRole.SUPPLY_INVENTORY
    description = (
        "Evaluates regional supplier stock availability and plans deterministic allocations. "
        "Stock is reserved only when explicitly instructed by the Central Orchestrator."
    )
    input_model = SupplyInput
    output_model = SupplyAssessment

    def __init__(
        self,
        supplier_repo: SupplierRepository,
        inventory_repo: InventoryRepository,
    ) -> None:
        self._supplier_repo = supplier_repo
        self._inventory_repo = inventory_repo

    def _summarize_input(self, agent_input: SupplyInput) -> str:
        req = agent_input.request
        return (
            f"Request {req.id} for {req.destination_name} "
            f"({len(req.items)} item lines, urgency={req.urgency.value})"
        )

    async def _run(
        self, agent_input: SupplyInput
    ) -> AgentExecutionStepResult[SupplyAssessment]:
        request = agent_input.request
        suppliers = self._supplier_repo.list_suppliers()
        items = self._inventory_repo.list_items()
        stocks = self._inventory_repo.list_stocks()

        plan = plan_allocation(request, suppliers, items, stocks)

        if not plan.supplier_breakdown or plan.fulfilment_status == FulfilmentStatus.UNFULFILLED:
            assessment = SupplyAssessment(
                request_id=request.id,
                allocation_plan=plan,
                feasible=False,
                summary=plan.explanation,
            )
            return AgentExecutionStepResult(
                output=assessment,
                status=ActivityStatus.BLOCKED,
                input_summary=self._summarize_input(agent_input),
                output_summary=plan.explanation,
                decision_explanation=plan.explanation,
                provenance_tags=[request.provenance, DataSourceType.SIMULATED_DEMO_DATA],
                details={
                    "fulfilment_status": plan.fulfilment_status.value,
                    "unfulfilled_quantities": plan.unfulfilled_quantities,
                },
            )

        primary = plan.supplier_breakdown[0]
        primary_supplier = self._supplier_repo.get_supplier(primary.supplier_id)
        summary = (
            f"{plan.explanation} Primary depot: {primary.supplier_name} "
            f"({primary.total_weight_kg} kg, {primary.total_volume_m3} m3)."
        )
        assessment = SupplyAssessment(
            request_id=request.id,
            allocation_plan=plan,
            selected_supplier_id=primary.supplier_id,
            selected_supplier_name=primary.supplier_name,
            selected_supplier_node_id=primary.supplier_node_id,
            selected_supplier_location=(
                primary_supplier.location if primary_supplier else None
            ),
            allocated_weight_kg=primary.total_weight_kg,
            allocated_volume_m3=primary.total_volume_m3,
            feasible=True,
            summary=summary,
        )
        status = (
            ActivityStatus.WARNING
            if plan.fulfilment_status == FulfilmentStatus.PARTIAL
            else ActivityStatus.COMPLETED
        )
        return AgentExecutionStepResult(
            output=assessment,
            status=status,
            input_summary=self._summarize_input(agent_input),
            output_summary=summary,
            decision_explanation=plan.explanation,
            provenance_tags=[request.provenance, DataSourceType.SIMULATED_DEMO_DATA],
            details={
                "fulfilment_status": plan.fulfilment_status.value,
                "primary_supplier": primary.supplier_name,
                "allocated_quantities": plan.allocated_quantities,
                "unfulfilled_quantities": plan.unfulfilled_quantities,
                "primary_weight_kg": str(primary.total_weight_kg),
                "primary_volume_m3": str(primary.total_volume_m3),
            },
        )

    def reserve_plan(self, plan: AllocationPlan) -> ReservationResult:
        """Reserve planned stock explicitly when coordinated by the orchestrator."""
        return reserve_allocation_plan(plan, self._inventory_repo)

    def release_reserved_lines(
        self, lines: list[tuple[object, object, int]]
    ) -> list[str]:
        """Compensate previously reserved stock lines in reverse order."""
        errors: list[str] = []
        for supplier_id, item_id, qty in reversed(lines):
            try:
                self._inventory_repo.release_stock(supplier_id, item_id, qty)  # type: ignore[arg-type]
            except Exception as exc:  # noqa: BLE001
                errors.append(str(exc))
        return errors


def primary_dispatch_weight_and_volume(plan: AllocationPlan) -> tuple[Decimal, Decimal]:
    """Return weight and volume for the primary supplier allocation."""
    if not plan.supplier_breakdown:
        return Decimal(0), Decimal(0)
    primary = plan.supplier_breakdown[0]
    return primary.total_weight_kg, primary.total_volume_m3
