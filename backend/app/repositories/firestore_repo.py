"""Production Firebase Firestore repository implementations.

Transactional guarantees vs. Saga scope:
- Individual inventory stock reservations (`reserve_stock` / `release_stock`) and
  individual idempotency claims (`claim_idempotency_key` / `save_run`) execute
  inside Firestore transactions (`@firestore.transactional`) with automatic retry
  on contention.
- The broader multi-step coordination workflow (reserve stock -> assign vehicle ->
  create delivery order -> update relief request) executes as an explicit saga
  with compensating rollback rather than a single cross-collection transaction.
"""

import hashlib
from typing import Any, TypeVar
from uuid import UUID

from google.cloud import firestore
from pydantic import BaseModel, SecretStr

from app.core.firebase_credentials import build_firestore_credentials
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
    RepositoryContainer,
)

ModelT = TypeVar("ModelT", bound=BaseModel)


def _model_to_firestore(model: BaseModel) -> dict[str, Any]:
    data = model.model_dump(mode="json")
    data["server_updated_at"] = firestore.SERVER_TIMESTAMP
    return data


def _firestore_to_model(raw: dict[str, Any] | None, model_cls: type[ModelT]) -> ModelT | None:
    if raw is None:
        return None
    cleaned = {k: v for k, v in raw.items() if k != "server_updated_at"}
    return model_cls.model_validate(cleaned)


def _idempotency_doc_id(idempotency_key: str) -> str:
    return hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()


def _stock_doc_id(supplier_id: UUID, item_id: UUID) -> str:
    return f"{supplier_id}__{item_id}"


class FirestoreEmergencyRepository:
    """Firestore persistence for emergencies and relief requests."""

    def __init__(self, client: firestore.Client) -> None:
        self._emergencies = client.collection("emergencies")
        self._requests = client.collection("relief_requests")

    def list_emergencies(self) -> list[Emergency]:
        return [
            model
            for snap in self._emergencies.stream()
            if (model := _firestore_to_model(snap.to_dict(), Emergency)) is not None
        ]

    def get_emergency(self, emergency_id: UUID) -> Emergency | None:
        snap = self._emergencies.document(str(emergency_id)).get()
        return _firestore_to_model(snap.to_dict(), Emergency) if snap.exists else None

    def create_emergency(self, emergency: Emergency) -> Emergency:
        doc_ref = self._emergencies.document(str(emergency.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"Emergency {emergency.id} already exists.")
        doc_ref.set(_model_to_firestore(emergency))
        return emergency.model_copy(deep=True)

    def update_emergency(self, emergency: Emergency) -> Emergency:
        doc_ref = self._emergencies.document(str(emergency.id))
        if not doc_ref.get().exists:
            raise RecordNotFoundError(f"Emergency {emergency.id} not found.")
        doc_ref.set(_model_to_firestore(emergency))
        return emergency.model_copy(deep=True)

    def list_relief_requests(self) -> list[ReliefRequest]:
        return [
            model
            for snap in self._requests.stream()
            if (model := _firestore_to_model(snap.to_dict(), ReliefRequest)) is not None
        ]

    def get_relief_request(self, request_id: UUID) -> ReliefRequest | None:
        snap = self._requests.document(str(request_id)).get()
        return _firestore_to_model(snap.to_dict(), ReliefRequest) if snap.exists else None

    def create_relief_request(self, request: ReliefRequest) -> ReliefRequest:
        doc_ref = self._requests.document(str(request.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"ReliefRequest {request.id} already exists.")
        doc_ref.set(_model_to_firestore(request))
        return request.model_copy(deep=True)

    def update_relief_request(self, request: ReliefRequest) -> ReliefRequest:
        doc_ref = self._requests.document(str(request.id))
        if not doc_ref.get().exists:
            raise RecordNotFoundError(f"ReliefRequest {request.id} not found.")
        doc_ref.set(_model_to_firestore(request))
        return request.model_copy(deep=True)


class FirestoreSupplierRepository:
    """Firestore persistence for regional suppliers."""

    def __init__(self, client: firestore.Client) -> None:
        self._col = client.collection("suppliers")

    def list_suppliers(self) -> list[Supplier]:
        return [
            model
            for snap in self._col.stream()
            if (model := _firestore_to_model(snap.to_dict(), Supplier)) is not None
        ]

    def get_supplier(self, supplier_id: UUID) -> Supplier | None:
        snap = self._col.document(str(supplier_id)).get()
        return _firestore_to_model(snap.to_dict(), Supplier) if snap.exists else None

    def create_supplier(self, supplier: Supplier) -> Supplier:
        doc_ref = self._col.document(str(supplier.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"Supplier {supplier.id} already exists.")
        doc_ref.set(_model_to_firestore(supplier))
        return supplier.model_copy(deep=True)

    def update_supplier(self, supplier: Supplier) -> Supplier:
        doc_ref = self._col.document(str(supplier.id))
        if not doc_ref.get().exists:
            raise RecordNotFoundError(f"Supplier {supplier.id} not found.")
        doc_ref.set(_model_to_firestore(supplier))
        return supplier.model_copy(deep=True)


class FirestoreInventoryRepository:
    """Firestore persistence with @firestore.transactional atomic stock mutations."""

    def __init__(self, client: firestore.Client) -> None:
        self._db = client
        self._items = client.collection("inventory_items")
        self._stocks = client.collection("inventory_stocks")

    def list_items(self) -> list[InventoryItem]:
        return [
            model
            for snap in self._items.stream()
            if (model := _firestore_to_model(snap.to_dict(), InventoryItem)) is not None
        ]

    def get_item(self, item_id: UUID) -> InventoryItem | None:
        snap = self._items.document(str(item_id)).get()
        return _firestore_to_model(snap.to_dict(), InventoryItem) if snap.exists else None

    def create_item(self, item: InventoryItem) -> InventoryItem:
        doc_ref = self._items.document(str(item.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"InventoryItem {item.id} already exists.")
        doc_ref.set(_model_to_firestore(item))
        return item.model_copy(deep=True)

    def list_stocks(self) -> list[InventoryStock]:
        return [
            model
            for snap in self._stocks.stream()
            if (model := _firestore_to_model(snap.to_dict(), InventoryStock)) is not None
        ]

    def get_stock(self, stock_id: UUID) -> InventoryStock | None:
        matches = self._stocks.where("id", "==", str(stock_id)).limit(1).stream()
        for snap in matches:
            return _firestore_to_model(snap.to_dict(), InventoryStock)
        return None

    def get_stock_by_supplier_and_item(
        self, supplier_id: UUID, item_id: UUID
    ) -> InventoryStock | None:
        snap = self._stocks.document(_stock_doc_id(supplier_id, item_id)).get()
        return _firestore_to_model(snap.to_dict(), InventoryStock) if snap.exists else None

    def upsert_stock(self, stock: InventoryStock) -> InventoryStock:
        doc_ref = self._stocks.document(_stock_doc_id(stock.supplier_id, stock.item_id))
        doc_ref.set(_model_to_firestore(stock))
        return stock.model_copy(deep=True)

    def reserve_stock(
        self, supplier_id: UUID, item_id: UUID, quantity: int
    ) -> InventoryStock:
        """Atomically reserve quantity inside a Firestore transaction."""
        if quantity <= 0:
            raise InvalidOperationError("Reservation quantity must be positive.")

        doc_ref = self._stocks.document(_stock_doc_id(supplier_id, item_id))
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn_reserve(txn: firestore.Transaction) -> InventoryStock:
            snap = doc_ref.get(transaction=txn)
            if not snap.exists:
                raise RecordNotFoundError(
                    f"Stock record for supplier={supplier_id}, item={item_id} not found."
                )
            current = _firestore_to_model(snap.to_dict(), InventoryStock)
            assert current is not None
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
            txn.set(doc_ref, _model_to_firestore(updated))
            return updated

        return _txn_reserve(transaction)

    def release_stock(
        self, supplier_id: UUID, item_id: UUID, quantity: int
    ) -> InventoryStock:
        """Atomically release reserved quantity inside a Firestore transaction."""
        if quantity <= 0:
            raise InvalidOperationError("Release quantity must be positive.")

        doc_ref = self._stocks.document(_stock_doc_id(supplier_id, item_id))
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn_release(txn: firestore.Transaction) -> InventoryStock:
            snap = doc_ref.get(transaction=txn)
            if not snap.exists:
                raise RecordNotFoundError(
                    f"Stock record for supplier={supplier_id}, item={item_id} not found."
                )
            current = _firestore_to_model(snap.to_dict(), InventoryStock)
            assert current is not None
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
            txn.set(doc_ref, _model_to_firestore(updated))
            return updated

        return _txn_release(transaction)


class FirestoreVehicleRepository:
    """Firestore persistence for fleet vehicles."""

    def __init__(self, client: firestore.Client) -> None:
        self._col = client.collection("vehicles")

    def list_vehicles(self) -> list[Vehicle]:
        return [
            model
            for snap in self._col.stream()
            if (model := _firestore_to_model(snap.to_dict(), Vehicle)) is not None
        ]

    def get_vehicle(self, vehicle_id: UUID) -> Vehicle | None:
        snap = self._col.document(str(vehicle_id)).get()
        return _firestore_to_model(snap.to_dict(), Vehicle) if snap.exists else None

    def create_vehicle(self, vehicle: Vehicle) -> Vehicle:
        doc_ref = self._col.document(str(vehicle.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"Vehicle {vehicle.id} already exists.")
        doc_ref.set(_model_to_firestore(vehicle))
        return vehicle.model_copy(deep=True)

    def update_vehicle(self, vehicle: Vehicle) -> Vehicle:
        doc_ref = self._col.document(str(vehicle.id))
        if not doc_ref.get().exists:
            raise RecordNotFoundError(f"Vehicle {vehicle.id} not found.")
        doc_ref.set(_model_to_firestore(vehicle))
        return vehicle.model_copy(deep=True)


class FirestoreRoadRepository:
    """Firestore persistence for road network segments."""

    def __init__(self, client: firestore.Client) -> None:
        self._col = client.collection("road_segments")

    def list_segments(self) -> list[RoadSegment]:
        return [
            model
            for snap in self._col.stream()
            if (model := _firestore_to_model(snap.to_dict(), RoadSegment)) is not None
        ]

    def get_segment(self, segment_id: UUID) -> RoadSegment | None:
        snap = self._col.document(str(segment_id)).get()
        return _firestore_to_model(snap.to_dict(), RoadSegment) if snap.exists else None

    def create_segment(self, segment: RoadSegment) -> RoadSegment:
        doc_ref = self._col.document(str(segment.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"RoadSegment {segment.id} already exists.")
        doc_ref.set(_model_to_firestore(segment))
        return segment.model_copy(deep=True)

    def update_segment(self, segment: RoadSegment) -> RoadSegment:
        doc_ref = self._col.document(str(segment.id))
        if not doc_ref.get().exists:
            raise RecordNotFoundError(f"RoadSegment {segment.id} not found.")
        doc_ref.set(_model_to_firestore(segment))
        return segment.model_copy(deep=True)


class FirestoreDeliveryRepository:
    """Firestore persistence for delivery orders."""

    def __init__(self, client: firestore.Client) -> None:
        self._col = client.collection("delivery_orders")

    def list_deliveries(self) -> list[DeliveryOrder]:
        return [
            model
            for snap in self._col.stream()
            if (model := _firestore_to_model(snap.to_dict(), DeliveryOrder)) is not None
        ]

    def get_delivery(self, delivery_id: UUID) -> DeliveryOrder | None:
        snap = self._col.document(str(delivery_id)).get()
        return _firestore_to_model(snap.to_dict(), DeliveryOrder) if snap.exists else None

    def create_delivery(self, delivery: DeliveryOrder) -> DeliveryOrder:
        doc_ref = self._col.document(str(delivery.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"DeliveryOrder {delivery.id} already exists.")
        doc_ref.set(_model_to_firestore(delivery))
        return delivery.model_copy(deep=True)

    def update_delivery(self, delivery: DeliveryOrder) -> DeliveryOrder:
        doc_ref = self._col.document(str(delivery.id))
        if not doc_ref.get().exists:
            raise RecordNotFoundError(f"DeliveryOrder {delivery.id} not found.")
        doc_ref.set(_model_to_firestore(delivery))
        return delivery.model_copy(deep=True)


class FirestoreAgentActivityRepository:
    """Firestore persistence for ordered agent decision traces."""

    def __init__(self, client: firestore.Client) -> None:
        self._col = client.collection("agent_activities")

    def list_activities(self) -> list[AgentActivity]:
        return [
            model
            for snap in self._col.stream()
            if (model := _firestore_to_model(snap.to_dict(), AgentActivity)) is not None
        ]

    def list_activities_by_run(self, run_id: UUID) -> list[AgentActivity]:
        snaps = self._col.where("run_id", "==", str(run_id)).stream()
        items = [
            model
            for snap in snaps
            if (model := _firestore_to_model(snap.to_dict(), AgentActivity)) is not None
        ]
        items.sort(key=lambda item: (item.sequence, item.created_at))
        return items

    def get_activity(self, activity_id: UUID) -> AgentActivity | None:
        snap = self._col.document(str(activity_id)).get()
        return _firestore_to_model(snap.to_dict(), AgentActivity) if snap.exists else None

    def create_activity(self, activity: AgentActivity) -> AgentActivity:
        doc_ref = self._col.document(str(activity.id))
        if doc_ref.get().exists:
            raise DuplicateRecordError(f"AgentActivity {activity.id} already exists.")
        doc_ref.set(_model_to_firestore(activity))
        return activity.model_copy(deep=True)


class FirestoreCoordinationRepository:
    """Firestore persistence with transactional multi-instance idempotency claims."""

    def __init__(self, client: firestore.Client) -> None:
        self._db = client
        self._runs = client.collection("coordination_runs")
        self._idempotency = client.collection("idempotency_records")

    def list_runs(self) -> list[CoordinationRunRecord]:
        return [
            model
            for snap in self._runs.stream()
            if (model := _firestore_to_model(snap.to_dict(), CoordinationRunRecord)) is not None
        ]

    def get_run(self, run_id: UUID) -> CoordinationRunRecord | None:
        snap = self._runs.document(str(run_id)).get()
        return (
            _firestore_to_model(snap.to_dict(), CoordinationRunRecord)
            if snap.exists
            else None
        )

    def get_run_by_idempotency_key(
        self, idempotency_key: str
    ) -> CoordinationRunRecord | None:
        idem_snap = self._idempotency.document(_idempotency_doc_id(idempotency_key)).get()
        if not idem_snap.exists:
            return None
        data = idem_snap.to_dict() or {}
        run_id_str = data.get("run_id")
        if not run_id_str:
            return None
        return self.get_run(UUID(str(run_id_str)))

    def claim_idempotency_key(
        self, idempotency_key: str, request_id: UUID
    ) -> CoordinationRunRecord | None:
        """Atomically claim an idempotency key or return an existing completed run."""
        idem_ref = self._idempotency.document(_idempotency_doc_id(idempotency_key))
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn_claim(txn: firestore.Transaction) -> tuple[str, str | None]:
            snap = idem_ref.get(transaction=txn)
            if snap.exists:
                existing_data = snap.to_dict() or {}
                status_val = str(existing_data.get("status", ""))
                run_id_val = existing_data.get("run_id")
                if status_val == "completed" and run_id_val:
                    return ("replay", str(run_id_val))
                return ("in_progress", None)

            txn.set(
                idem_ref,
                {
                    "idempotency_key_hash": _idempotency_doc_id(idempotency_key),
                    "request_id": str(request_id),
                    "status": "in_progress",
                    "run_id": None,
                    "server_updated_at": firestore.SERVER_TIMESTAMP,
                },
            )
            return ("claimed", None)

        outcome, existing_run_id = _txn_claim(transaction)
        if outcome == "replay" and existing_run_id:
            existing_run = self.get_run(UUID(existing_run_id))
            if existing_run is None:
                raise RecordNotFoundError(
                    f"Referenced coordination run {existing_run_id} missing."
                )
            return existing_run
        if outcome == "in_progress":
            raise DuplicateRecordError(
                "Coordination run with this idempotency key is already in progress."
            )
        return None

    def release_idempotency_claim(self, idempotency_key: str) -> None:
        idem_ref = self._idempotency.document(_idempotency_doc_id(idempotency_key))
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn_release(txn: firestore.Transaction) -> None:
            snap = idem_ref.get(transaction=txn)
            if snap.exists and (snap.to_dict() or {}).get("status") == "in_progress":
                txn.delete(idem_ref)

        _txn_release(transaction)

    def save_run(self, record: CoordinationRunRecord) -> CoordinationRunRecord:
        run_ref = self._runs.document(str(record.run_id))
        idem_ref = self._idempotency.document(_idempotency_doc_id(record.idempotency_key))
        transaction = self._db.transaction()

        @firestore.transactional
        def _txn_save(txn: firestore.Transaction) -> None:
            txn.set(run_ref, _model_to_firestore(record))
            txn.set(
                idem_ref,
                {
                    "idempotency_key_hash": _idempotency_doc_id(record.idempotency_key),
                    "request_id": str(record.request_id),
                    "status": "completed",
                    "run_id": str(record.run_id),
                    "server_updated_at": firestore.SERVER_TIMESTAMP,
                },
            )

        _txn_save(transaction)
        return record.model_copy(deep=True)


def build_firestore_repositories_from_client(
    client: firestore.Client,
) -> RepositoryContainer:
    """Construct a RepositoryContainer backed by the supplied Firestore client."""
    return RepositoryContainer(
        emergencies=FirestoreEmergencyRepository(client),
        suppliers=FirestoreSupplierRepository(client),
        inventory=FirestoreInventoryRepository(client),
        vehicles=FirestoreVehicleRepository(client),
        roads=FirestoreRoadRepository(client),
        deliveries=FirestoreDeliveryRepository(client),
        agent_activities=FirestoreAgentActivityRepository(client),
        coordination=FirestoreCoordinationRepository(client),
    )


def create_firestore_repositories(
    *,
    project_id: str | None,
    database: str = "(default)",
    service_account_json: str | SecretStr | None = None,
) -> RepositoryContainer:
    """Initialize production Firestore client and repositories (never falls back)."""
    if not project_id or not project_id.strip():
        raise RuntimeError(
            "FIREBASE_PROJECT_ID is required to initialize production Firestore persistence."
        )
    creds = build_firestore_credentials(service_account_json)
    client = firestore.Client(
        project=project_id.strip(),
        database=database,
        credentials=creds,
    )
    return build_firestore_repositories_from_client(client)
