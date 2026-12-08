"""Thread-safe in-memory repository implementations for development and tests."""

import threading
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
    utc_now,
)
from app.repositories.base import (
    DuplicateRecordError,
    InsufficientStockError,
    InvalidOperationError,
    RecordNotFoundError,
)


class InMemoryEmergencyRepository:
    """In-memory storage for emergencies and relief requests."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._emergencies: dict[UUID, Emergency] = {}
        self._relief_requests: dict[UUID, ReliefRequest] = {}

    def list_emergencies(self) -> list[Emergency]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._emergencies.values()]

    def get_emergency(self, emergency_id: UUID) -> Emergency | None:
        with self._lock:
            record = self._emergencies.get(emergency_id)
            return record.model_copy(deep=True) if record else None

    def create_emergency(self, emergency: Emergency) -> Emergency:
        with self._lock:
            if emergency.id in self._emergencies:
                raise DuplicateRecordError(f"Emergency {emergency.id} already exists.")
            stored = emergency.model_copy(deep=True)
            self._emergencies[stored.id] = stored
            return stored.model_copy(deep=True)

    def update_emergency(self, emergency: Emergency) -> Emergency:
        with self._lock:
            if emergency.id not in self._emergencies:
                raise RecordNotFoundError(f"Emergency {emergency.id} not found.")
            stored = emergency.model_copy(deep=True)
            self._emergencies[stored.id] = stored
            return stored.model_copy(deep=True)

    def list_relief_requests(self) -> list[ReliefRequest]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._relief_requests.values()]

    def get_relief_request(self, request_id: UUID) -> ReliefRequest | None:
        with self._lock:
            record = self._relief_requests.get(request_id)
            return record.model_copy(deep=True) if record else None

    def create_relief_request(self, request: ReliefRequest) -> ReliefRequest:
        with self._lock:
            if request.id in self._relief_requests:
                raise DuplicateRecordError(f"ReliefRequest {request.id} already exists.")
            stored = request.model_copy(deep=True)
            self._relief_requests[stored.id] = stored
            return stored.model_copy(deep=True)

    def update_relief_request(self, request: ReliefRequest) -> ReliefRequest:
        with self._lock:
            if request.id not in self._relief_requests:
                raise RecordNotFoundError(f"ReliefRequest {request.id} not found.")
            stored = request.model_copy(deep=True)
            self._relief_requests[stored.id] = stored
            return stored.model_copy(deep=True)


class InMemorySupplierRepository:
    """In-memory storage for regional suppliers."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._suppliers: dict[UUID, Supplier] = {}

    def list_suppliers(self) -> list[Supplier]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._suppliers.values()]

    def get_supplier(self, supplier_id: UUID) -> Supplier | None:
        with self._lock:
            record = self._suppliers.get(supplier_id)
            return record.model_copy(deep=True) if record else None

    def create_supplier(self, supplier: Supplier) -> Supplier:
        with self._lock:
            if supplier.id in self._suppliers:
                raise DuplicateRecordError(f"Supplier {supplier.id} already exists.")
            stored = supplier.model_copy(deep=True)
            self._suppliers[stored.id] = stored
            return stored.model_copy(deep=True)

    def update_supplier(self, supplier: Supplier) -> Supplier:
        with self._lock:
            if supplier.id not in self._suppliers:
                raise RecordNotFoundError(f"Supplier {supplier.id} not found.")
            stored = supplier.model_copy(deep=True)
            self._suppliers[stored.id] = stored
            return stored.model_copy(deep=True)


class InMemoryInventoryRepository:
    """In-memory storage for inventory items and atomic stock reservations."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._items: dict[UUID, InventoryItem] = {}
        self._stocks: dict[UUID, InventoryStock] = {}
        self._stock_index: dict[tuple[UUID, UUID], UUID] = {}

    def list_items(self) -> list[InventoryItem]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._items.values()]

    def get_item(self, item_id: UUID) -> InventoryItem | None:
        with self._lock:
            record = self._items.get(item_id)
            return record.model_copy(deep=True) if record else None

    def create_item(self, item: InventoryItem) -> InventoryItem:
        with self._lock:
            if item.id in self._items:
                raise DuplicateRecordError(f"InventoryItem {item.id} already exists.")
            stored = item.model_copy(deep=True)
            self._items[stored.id] = stored
            return stored.model_copy(deep=True)

    def list_stocks(self) -> list[InventoryStock]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._stocks.values()]

    def get_stock(self, stock_id: UUID) -> InventoryStock | None:
        with self._lock:
            record = self._stocks.get(stock_id)
            return record.model_copy(deep=True) if record else None

    def get_stock_by_supplier_and_item(
        self, supplier_id: UUID, item_id: UUID
    ) -> InventoryStock | None:
        with self._lock:
            stock_id = self._stock_index.get((supplier_id, item_id))
            if stock_id is None:
                return None
            record = self._stocks.get(stock_id)
            return record.model_copy(deep=True) if record else None

    def upsert_stock(self, stock: InventoryStock) -> InventoryStock:
        with self._lock:
            stored = stock.model_copy(deep=True)
            self._stocks[stored.id] = stored
            self._stock_index[(stored.supplier_id, stored.item_id)] = stored.id
            return stored.model_copy(deep=True)

    def reserve_stock(
        self, supplier_id: UUID, item_id: UUID, quantity: int
    ) -> InventoryStock:
        """Atomically reserve quantity if sufficient available stock exists."""
        if quantity <= 0:
            raise InvalidOperationError("Reservation quantity must be positive.")

        with self._lock:
            stock_id = self._stock_index.get((supplier_id, item_id))
            if stock_id is None or stock_id not in self._stocks:
                raise RecordNotFoundError(
                    f"Stock record for supplier={supplier_id}, item={item_id} not found."
                )

            current = self._stocks[stock_id]
            if quantity > current.quantity_available:
                raise InsufficientStockError(
                    f"Cannot reserve {quantity} units of {current.sku}; "
                    f"only {current.quantity_available} available."
                )

            updated = current.model_copy(
                update={
                    "quantity_available": current.quantity_available - quantity,
                    "quantity_reserved": current.quantity_reserved + quantity,
                    "updated_at": utc_now(),
                }
            )
            self._stocks[stock_id] = updated
            return updated.model_copy(deep=True)

    def release_stock(
        self, supplier_id: UUID, item_id: UUID, quantity: int
    ) -> InventoryStock:
        """Atomically release previously reserved units back to available stock."""
        if quantity <= 0:
            raise InvalidOperationError("Release quantity must be positive.")

        with self._lock:
            stock_id = self._stock_index.get((supplier_id, item_id))
            if stock_id is None or stock_id not in self._stocks:
                raise RecordNotFoundError(
                    f"Stock record for supplier={supplier_id}, item={item_id} not found."
                )

            current = self._stocks[stock_id]
            if quantity > current.quantity_reserved:
                raise InsufficientStockError(
                    f"Cannot release {quantity} units of {current.sku}; "
                    f"only {current.quantity_reserved} reserved."
                )

            updated = current.model_copy(
                update={
                    "quantity_available": current.quantity_available + quantity,
                    "quantity_reserved": current.quantity_reserved - quantity,
                    "updated_at": utc_now(),
                }
            )
            self._stocks[stock_id] = updated
            return updated.model_copy(deep=True)


class InMemoryVehicleRepository:
    """In-memory storage for fleet vehicles."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._vehicles: dict[UUID, Vehicle] = {}

    def list_vehicles(self) -> list[Vehicle]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._vehicles.values()]

    def get_vehicle(self, vehicle_id: UUID) -> Vehicle | None:
        with self._lock:
            record = self._vehicles.get(vehicle_id)
            return record.model_copy(deep=True) if record else None

    def create_vehicle(self, vehicle: Vehicle) -> Vehicle:
        with self._lock:
            if vehicle.id in self._vehicles:
                raise DuplicateRecordError(f"Vehicle {vehicle.id} already exists.")
            stored = vehicle.model_copy(deep=True)
            self._vehicles[stored.id] = stored
            return stored.model_copy(deep=True)

    def update_vehicle(self, vehicle: Vehicle) -> Vehicle:
        with self._lock:
            if vehicle.id not in self._vehicles:
                raise RecordNotFoundError(f"Vehicle {vehicle.id} not found.")
            stored = vehicle.model_copy(deep=True)
            self._vehicles[stored.id] = stored
            return stored.model_copy(deep=True)


class InMemoryRoadRepository:
    """In-memory storage for road network segments."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._segments: dict[UUID, RoadSegment] = {}

    def list_segments(self) -> list[RoadSegment]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._segments.values()]

    def get_segment(self, segment_id: UUID) -> RoadSegment | None:
        with self._lock:
            record = self._segments.get(segment_id)
            return record.model_copy(deep=True) if record else None

    def create_segment(self, segment: RoadSegment) -> RoadSegment:
        with self._lock:
            if segment.id in self._segments:
                raise DuplicateRecordError(f"RoadSegment {segment.id} already exists.")
            stored = segment.model_copy(deep=True)
            self._segments[stored.id] = stored
            return stored.model_copy(deep=True)

    def update_segment(self, segment: RoadSegment) -> RoadSegment:
        with self._lock:
            if segment.id not in self._segments:
                raise RecordNotFoundError(f"RoadSegment {segment.id} not found.")
            stored = segment.model_copy(deep=True)
            self._segments[stored.id] = stored
            return stored.model_copy(deep=True)


class InMemoryDeliveryRepository:
    """In-memory storage for relief delivery orders."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._deliveries: dict[UUID, DeliveryOrder] = {}

    def list_deliveries(self) -> list[DeliveryOrder]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._deliveries.values()]

    def get_delivery(self, delivery_id: UUID) -> DeliveryOrder | None:
        with self._lock:
            record = self._deliveries.get(delivery_id)
            return record.model_copy(deep=True) if record else None

    def create_delivery(self, delivery: DeliveryOrder) -> DeliveryOrder:
        with self._lock:
            if delivery.id in self._deliveries:
                raise DuplicateRecordError(f"DeliveryOrder {delivery.id} already exists.")
            stored = delivery.model_copy(deep=True)
            self._deliveries[stored.id] = stored
            return stored.model_copy(deep=True)

    def update_delivery(self, delivery: DeliveryOrder) -> DeliveryOrder:
        with self._lock:
            if delivery.id not in self._deliveries:
                raise RecordNotFoundError(f"DeliveryOrder {delivery.id} not found.")
            stored = delivery.model_copy(deep=True)
            self._deliveries[stored.id] = stored
            return stored.model_copy(deep=True)


class InMemoryAgentActivityRepository:
    """In-memory storage for collaborative agent decision traces."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._activities: dict[UUID, AgentActivity] = {}

    def list_activities(self) -> list[AgentActivity]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._activities.values()]

    def list_activities_by_run(self, run_id: UUID) -> list[AgentActivity]:
        with self._lock:
            matching = [
                record.model_copy(deep=True)
                for record in self._activities.values()
                if record.run_id == run_id
            ]
            matching.sort(key=lambda item: (item.sequence, item.created_at))
            return matching

    def get_activity(self, activity_id: UUID) -> AgentActivity | None:
        with self._lock:
            record = self._activities.get(activity_id)
            return record.model_copy(deep=True) if record else None

    def create_activity(self, activity: AgentActivity) -> AgentActivity:
        with self._lock:
            if activity.id in self._activities:
                raise DuplicateRecordError(f"AgentActivity {activity.id} already exists.")
            stored = activity.model_copy(deep=True)
            self._activities[stored.id] = stored
            return stored.model_copy(deep=True)


class InMemoryCoordinationRepository:
    """In-memory storage for coordination runs and idempotency keys."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._runs: dict[UUID, CoordinationRunRecord] = {}
        self._idempotency_index: dict[str, UUID] = {}
        self._in_progress_keys: set[str] = set()

    def list_runs(self) -> list[CoordinationRunRecord]:
        with self._lock:
            return [record.model_copy(deep=True) for record in self._runs.values()]

    def get_run(self, run_id: UUID) -> CoordinationRunRecord | None:
        with self._lock:
            record = self._runs.get(run_id)
            return record.model_copy(deep=True) if record else None

    def get_run_by_idempotency_key(
        self, idempotency_key: str
    ) -> CoordinationRunRecord | None:
        with self._lock:
            run_id = self._idempotency_index.get(idempotency_key)
            if run_id is None:
                return None
            record = self._runs.get(run_id)
            return record.model_copy(deep=True) if record else None

    def claim_idempotency_key(
        self, idempotency_key: str, request_id: UUID
    ) -> CoordinationRunRecord | None:
        """Atomically replay an existing run or reserve an in-progress claim."""
        del request_id
        with self._lock:
            existing = self.get_run_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing
            if idempotency_key in self._in_progress_keys:
                raise DuplicateRecordError(
                    "Coordination run with this idempotency key is already in progress."
                )
            self._in_progress_keys.add(idempotency_key)
            return None

    def release_idempotency_claim(self, idempotency_key: str) -> None:
        with self._lock:
            self._in_progress_keys.discard(idempotency_key)

    def save_run(self, record: CoordinationRunRecord) -> CoordinationRunRecord:
        with self._lock:
            stored = record.model_copy(deep=True)
            self._runs[stored.run_id] = stored
            self._idempotency_index[stored.idempotency_key] = stored.run_id
            self._in_progress_keys.discard(stored.idempotency_key)
            return stored.model_copy(deep=True)
