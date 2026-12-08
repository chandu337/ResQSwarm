"""Tests for Firestore repository layer, transactions, idempotency, and fail-closed startup."""

import copy
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
import pytest
from app.agents import CentralOrchestrator, CoordinationRunRequest
from app.clients import OpenMeteoClient
from app.core.config import Settings
from app.main import create_app
from app.models import UrgencyLevel
from app.repositories import (
    DuplicateRecordError,
    InsufficientStockError,
    build_firestore_repositories_from_client,
    seed_repositories,
)
from google.api_core import exceptions as google_exceptions
from google.cloud import firestore


class _FakeDocumentSnapshot:
    def __init__(self, doc_id: str, data: dict[str, Any] | None) -> None:
        self.id = doc_id
        self._data = copy.deepcopy(data)

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> dict[str, Any] | None:
        return copy.deepcopy(self._data) if self._data is not None else None


class _FakeTransaction:
    def __init__(self, client: "_FakeFirestoreClient") -> None:
        self._client = client
        self._id = uuid4()
        self._read_only = False
        self._writes: list[tuple[str, str, str, dict[str, Any] | None]] = []
        self._read_versions: dict[tuple[str, str], int] = {}
        self._max_attempts = 10

    def _begin(self, retry_id: Any = None) -> None:
        del retry_id
        self._writes.clear()
        self._read_versions.clear()

    def _commit(self) -> list[Any]:
        with self._client._lock:
            for key, expected_ver in self._read_versions.items():
                if self._client._versions.get(key, 0) != expected_ver:
                    raise google_exceptions.Aborted("Simulated Firestore transaction contention")
            for op, col_name, doc_id, payload in self._writes:
                col = self._client._store.setdefault(col_name, {})
                key = (col_name, doc_id)
                if op == "set":
                    col[doc_id] = self._client._materialize(payload or {})
                elif op == "delete":
                    col.pop(doc_id, None)
                self._client._versions[key] = self._client._versions.get(key, 0) + 1
            return []

    def _rollback(self) -> None:
        self._writes.clear()

    def _clean_up(self) -> None:
        self._writes.clear()

    def set(self, doc_ref: "_FakeDocumentReference", data: dict[str, Any]) -> None:
        self._writes.append(("set", doc_ref._collection, doc_ref.id, copy.deepcopy(data)))

    def delete(self, doc_ref: "_FakeDocumentReference") -> None:
        self._writes.append(("delete", doc_ref._collection, doc_ref.id, None))


class _FakeDocumentReference:
    def __init__(self, client: "_FakeFirestoreClient", collection: str, doc_id: str) -> None:
        self._client = client
        self._collection = collection
        self.id = doc_id

    def get(self, transaction: _FakeTransaction | None = None) -> _FakeDocumentSnapshot:
        with self._client._lock:
            if transaction is not None:
                key = (self._collection, self.id)
                transaction._read_versions[key] = self._client._versions.get(key, 0)
            data = self._client._store.get(self._collection, {}).get(self.id)
            return _FakeDocumentSnapshot(self.id, data)

    def set(self, data: dict[str, Any]) -> None:
        with self._client._lock:
            col = self._client._store.setdefault(self._collection, {})
            col[self.id] = self._client._materialize(data)
            key = (self._collection, self.id)
            self._client._versions[key] = self._client._versions.get(key, 0) + 1


class _FakeQuery:
    def __init__(
        self,
        client: "_FakeFirestoreClient",
        collection: str,
        field: str,
        value: Any,
        limit_n: int | None = None,
    ) -> None:
        self._client = client
        self._collection = collection
        self._field = field
        self._value = value
        self._limit_n = limit_n

    def limit(self, n: int) -> "_FakeQuery":
        return _FakeQuery(self._client, self._collection, self._field, self._value, n)

    def stream(self) -> list[_FakeDocumentSnapshot]:
        with self._client._lock:
            docs = self._client._store.get(self._collection, {})
            snaps = [
                _FakeDocumentSnapshot(doc_id, data)
                for doc_id, data in docs.items()
                if data.get(self._field) == self._value
            ]
            return snaps[: self._limit_n] if self._limit_n is not None else snaps


class _FakeCollectionReference:
    def __init__(self, client: "_FakeFirestoreClient", name: str) -> None:
        self._client = client
        self._name = name

    def document(self, doc_id: str) -> _FakeDocumentReference:
        return _FakeDocumentReference(self._client, self._name, doc_id)

    def stream(self) -> list[_FakeDocumentSnapshot]:
        with self._client._lock:
            docs = self._client._store.get(self._name, {})
            return [_FakeDocumentSnapshot(doc_id, data) for doc_id, data in docs.items()]

    def where(self, field: str, op: str, value: Any) -> _FakeQuery:
        assert op == "=="
        return _FakeQuery(self._client, self._name, field, value)


class _FakeFirestoreClient:
    """Thread-safe simulated Firestore client supporting @firestore.transactional."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._store: dict[str, dict[str, dict[str, Any]]] = {}
        self._versions: dict[tuple[str, str], int] = {}

    def _materialize(self, data: dict[str, Any]) -> dict[str, Any]:
        copied = copy.deepcopy(data)
        if copied.get("server_updated_at") is firestore.SERVER_TIMESTAMP:
            copied["server_updated_at"] = datetime.now(UTC)
        return copied

    def collection(self, name: str) -> _FakeCollectionReference:
        return _FakeCollectionReference(self, name)

    def transaction(self) -> _FakeTransaction:
        return _FakeTransaction(self)


def _offline_weather() -> OpenMeteoClient:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "latitude": 14.25,
                "longitude": 76.22,
                "current": {
                    "time": "2026-12-08T06:00",
                    "temperature_2m": 25.0,
                    "precipitation": 2.0,
                    "rain": 2.0,
                    "wind_speed_10m": 12.0,
                    "weather_code": 2,
                },
            },
        )
    )
    return OpenMeteoClient(http_client=httpx.AsyncClient(transport=transport))


def test_firestore_repositories_seed_crud_and_server_timestamp() -> None:
    """Firestore repositories persist domain models cleanly with server timestamps."""
    fake_db = _FakeFirestoreClient()
    repos = build_firestore_repositories_from_client(fake_db)  # type: ignore[arg-type]

    counts = seed_repositories(repos)
    assert counts["emergencies"] == 1
    assert counts["suppliers"] == 3
    assert counts["stocks"] == 12
    assert len(repos.emergencies.list_emergencies()) == 1
    assert len(repos.roads.list_segments()) == 12

    # Idempotent seeding skips existing documents
    second_counts = seed_repositories(repos)
    assert all(val == 0 for val in second_counts.values())

    # Server timestamp materialized in raw Firestore storage without secrets
    raw_emergencies = fake_db._store["emergencies"]
    first_doc = next(iter(raw_emergencies.values()))
    assert isinstance(first_doc["server_updated_at"], datetime)


def test_firestore_concurrent_stock_reservations_prevent_negative_stock() -> None:
    """Concurrent transactional stock reservations never oversell or go negative."""
    fake_db = _FakeFirestoreClient()
    repos = build_firestore_repositories_from_client(fake_db)  # type: ignore[arg-type]
    seed_repositories(repos)

    stock = repos.inventory.list_stocks()[0]
    # Test with 40 units per request against Northridge water (120 units) across 5 threads
    # -> exactly 3 succeed (120 reserved, 0 available) and 2 fail InsufficientStockError
    results: list[bool] = []

    def try_reserve() -> bool:
        try:
            repos.inventory.reserve_stock(stock.supplier_id, stock.item_id, 40)
        except InsufficientStockError:
            return False
        else:
            return True

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: try_reserve(), range(5)))

    assert sum(1 for ok in results if ok) == 3
    assert sum(1 for ok in results if not ok) == 2

    final_stock = repos.inventory.get_stock_by_supplier_and_item(
        stock.supplier_id, stock.item_id
    )
    assert final_stock is not None
    assert final_stock.quantity_available == 0
    assert final_stock.quantity_reserved == 120


async def test_firestore_persistent_idempotency_across_orchestrator_instances() -> None:
    """Two separate orchestrator instances sharing Firestore prevent duplicate deliveries."""
    fake_db = _FakeFirestoreClient()
    repos_instance_a = build_firestore_repositories_from_client(fake_db)  # type: ignore[arg-type]
    repos_instance_b = build_firestore_repositories_from_client(fake_db)  # type: ignore[arg-type]
    seed_repositories(repos_instance_a)

    orch_a = CentralOrchestrator(repos_instance_a, weather_client=_offline_weather())
    orch_b = CentralOrchestrator(repos_instance_b, weather_client=_offline_weather())

    crit_req = next(
        r
        for r in repos_instance_a.emergencies.list_relief_requests()
        if r.urgency == UrgencyLevel.CRITICAL
    )

    first = await orch_a.coordinate(
        CoordinationRunRequest(request_id=crit_req.id, idempotency_key="multi-pod-key-01")
    )
    assert first.success is True
    deliveries_count = len(repos_instance_b.deliveries.list_deliveries())

    # Second Cloud Run instance receives retry with same idempotency key
    replay = await orch_b.coordinate(
        CoordinationRunRequest(request_id=crit_req.id, idempotency_key="multi-pod-key-01")
    )
    assert replay.run_id == first.run_id
    assert replay.reused_from_idempotency is True
    assert len(repos_instance_b.deliveries.list_deliveries()) == deliveries_count

    # In-progress claim from another instance blocks concurrent duplicate execution
    assert (
        repos_instance_a.coordination.claim_idempotency_key("inflight-key", crit_req.id)
        is None
    )
    with pytest.raises(DuplicateRecordError):
        repos_instance_b.coordination.claim_idempotency_key("inflight-key", crit_req.id)
    repos_instance_a.coordination.release_idempotency_claim("inflight-key")
    assert (
        repos_instance_b.coordination.claim_idempotency_key("inflight-key", crit_req.id)
        is None
    )


def test_production_mode_fails_closed_without_firestore_project_id() -> None:
    """APP_MODE=production never silently falls back to in-memory storage."""
    with pytest.raises(RuntimeError, match="FIREBASE_PROJECT_ID"):
        create_app(
            settings=Settings(
                APP_MODE="production",
                FIREBASE_PROJECT_ID=None,
            )
        )
