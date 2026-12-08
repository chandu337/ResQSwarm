"""Repository interfaces (Protocols) and domain persistence exceptions."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.models import (
    AgentActivity,
    CoordinationRunRecord,
    DeliveryOrder,
    Emergency,
    InventoryItem,
    InventoryStock,
    ReliefRequest,
    RoadSegment,
    Supplier,
    Vehicle,
)


class RepositoryError(Exception):
    """Base exception for repository layer errors."""


class RecordNotFoundError(RepositoryError):
    """Raised when an expected record does not exist."""


class DuplicateRecordError(RepositoryError):
    """Raised when attempting to create a record with an already existing ID."""


class InsufficientStockError(RepositoryError):
    """Raised when a stock reservation exceeds available inventory."""


class InvalidOperationError(RepositoryError):
    """Raised when a repository operation violates domain invariants."""


class EmergencyRepository(Protocol):
    """Persistence contract for emergencies and relief requests."""

    def list_emergencies(self) -> list[Emergency]: ...

    def get_emergency(self, emergency_id: UUID) -> Emergency | None: ...

    def create_emergency(self, emergency: Emergency) -> Emergency: ...

    def update_emergency(self, emergency: Emergency) -> Emergency: ...

    def list_relief_requests(self) -> list[ReliefRequest]: ...

    def get_relief_request(self, request_id: UUID) -> ReliefRequest | None: ...

    def create_relief_request(self, request: ReliefRequest) -> ReliefRequest: ...

    def update_relief_request(self, request: ReliefRequest) -> ReliefRequest: ...


class SupplierRepository(Protocol):
    """Persistence contract for regional suppliers."""

    def list_suppliers(self) -> list[Supplier]: ...

    def get_supplier(self, supplier_id: UUID) -> Supplier | None: ...

    def create_supplier(self, supplier: Supplier) -> Supplier: ...

    def update_supplier(self, supplier: Supplier) -> Supplier: ...


class InventoryRepository(Protocol):
    """Persistence contract for supply catalog items and supplier stock."""

    def list_items(self) -> list[InventoryItem]: ...

    def get_item(self, item_id: UUID) -> InventoryItem | None: ...

    def create_item(self, item: InventoryItem) -> InventoryItem: ...

    def list_stocks(self) -> list[InventoryStock]: ...

    def get_stock(self, stock_id: UUID) -> InventoryStock | None: ...

    def get_stock_by_supplier_and_item(
        self, supplier_id: UUID, item_id: UUID
    ) -> InventoryStock | None: ...

    def upsert_stock(self, stock: InventoryStock) -> InventoryStock: ...

    def reserve_stock(
        self, supplier_id: UUID, item_id: UUID, quantity: int
    ) -> InventoryStock: ...

    def release_stock(
        self, supplier_id: UUID, item_id: UUID, quantity: int
    ) -> InventoryStock: ...


class VehicleRepository(Protocol):
    """Persistence contract for fleet vehicles."""

    def list_vehicles(self) -> list[Vehicle]: ...

    def get_vehicle(self, vehicle_id: UUID) -> Vehicle | None: ...

    def create_vehicle(self, vehicle: Vehicle) -> Vehicle: ...

    def update_vehicle(self, vehicle: Vehicle) -> Vehicle: ...


class RoadRepository(Protocol):
    """Persistence contract for road network segments."""

    def list_segments(self) -> list[RoadSegment]: ...

    def get_segment(self, segment_id: UUID) -> RoadSegment | None: ...

    def create_segment(self, segment: RoadSegment) -> RoadSegment: ...

    def update_segment(self, segment: RoadSegment) -> RoadSegment: ...


class DeliveryRepository(Protocol):
    """Persistence contract for delivery orders."""

    def list_deliveries(self) -> list[DeliveryOrder]: ...

    def get_delivery(self, delivery_id: UUID) -> DeliveryOrder | None: ...

    def create_delivery(self, delivery: DeliveryOrder) -> DeliveryOrder: ...

    def update_delivery(self, delivery: DeliveryOrder) -> DeliveryOrder: ...


class AgentActivityRepository(Protocol):
    """Persistence contract for agent execution traces."""

    def list_activities(self) -> list[AgentActivity]: ...

    def list_activities_by_run(self, run_id: UUID) -> list[AgentActivity]: ...

    def get_activity(self, activity_id: UUID) -> AgentActivity | None: ...

    def create_activity(self, activity: AgentActivity) -> AgentActivity: ...


class CoordinationRepository(Protocol):
    """Persistence contract for coordination runs and idempotency records."""

    def list_runs(self) -> list[CoordinationRunRecord]: ...

    def get_run(self, run_id: UUID) -> CoordinationRunRecord | None: ...

    def get_run_by_idempotency_key(
        self, idempotency_key: str
    ) -> CoordinationRunRecord | None: ...

    def claim_idempotency_key(
        self, idempotency_key: str, request_id: UUID
    ) -> CoordinationRunRecord | None: ...

    def release_idempotency_claim(self, idempotency_key: str) -> None: ...

    def save_run(self, record: CoordinationRunRecord) -> CoordinationRunRecord: ...


@dataclass(frozen=True)
class RepositoryContainer:
    """Dependency bundle holding all domain repositories."""

    emergencies: EmergencyRepository
    suppliers: SupplierRepository
    inventory: InventoryRepository
    vehicles: VehicleRepository
    roads: RoadRepository
    deliveries: DeliveryRepository
    agent_activities: AgentActivityRepository
    coordination: CoordinationRepository
