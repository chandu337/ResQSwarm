"""Opt-in live Cloud Firestore integration verification test (project: resqswarm).

Run explicitly with:
  $env:RESQSWARM_LIVE_FIRESTORE_TEST="1"; pytest tests/test_firestore_live_integration.py -v

Skipped during normal offline CI runs so standard pytest never mutates cloud state.
All created records use unique UUIDs prefixed/labelled for temporary verification and
are deleted individually by exact document ID inside try/finally blocks.
"""

import hashlib
import os
from decimal import Decimal
from uuid import uuid4

import pytest
from app.core.config import Settings
from app.core.firebase_auth import _get_or_init_firebase_app
from app.main import create_app
from app.models import (
    ActivityStatus,
    AgentActivity,
    AgentRole,
    CoordinationRunRecord,
    DataSourceType,
    DisasterType,
    Emergency,
    EmergencyStatus,
    GeographicLocation,
    InventoryStock,
    WorkflowState,
)
from app.repositories import (
    DuplicateRecordError,
    FirestoreEmergencyRepository,
    build_firestore_repositories_from_client,
)
from google.cloud import firestore

pytestmark = pytest.mark.skipif(
    os.environ.get("RESQSWARM_LIVE_FIRESTORE_TEST") != "1",
    reason="Opt-in live Firestore test (set RESQSWARM_LIVE_FIRESTORE_TEST=1 to run).",
)


def test_live_firestore_crud_transactions_and_cleanup() -> None:
    """Verify live Firestore selection, CRUD, transactions, and exact cleanup on `resqswarm`."""
    settings = Settings(
        APP_MODE="demonstration",
        PERSISTENCE_BACKEND="firestore",
        FIREBASE_PROJECT_ID="resqswarm",
        FIRESTORE_DATABASE="(default)",
    )

    # Confirm Firebase Admin initializes via ADC + project ID
    fb_app = _get_or_init_firebase_app("resqswarm")
    assert fb_app.project_id == "resqswarm"

    # Confirm create_app selects Firestore repositories when PERSISTENCE_BACKEND=firestore
    application = create_app(settings=settings)
    assert isinstance(application.state.repositories.emergencies, FirestoreEmergencyRepository)

    client = firestore.Client(project="resqswarm", database="(default)")
    repos = build_firestore_repositories_from_client(client)

    # 1. Isolated CRUD lifecycle (create -> read -> update -> delete exact temp doc)
    temp_emergency_id = uuid4()
    emergency_doc_ref = client.collection("emergencies").document(str(temp_emergency_id))
    temp_emergency = Emergency(
        id=temp_emergency_id,
        title="TEMP_PHASE7_VERIFICATION_DO_NOT_USE",
        disaster_type=DisasterType.FLOOD,
        severity=3,
        status=EmergencyStatus.ACTIVE,
        epicenter=GeographicLocation(latitude=14.25, longitude=76.22, name="Verification Probe"),
        affected_radius_km=Decimal("5.50"),
        affected_locations=[],
        description="Temporary Phase 7 live Firestore CRUD probe.",
        is_demonstration=True,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
    )

    try:
        repos.emergencies.create_emergency(temp_emergency)
        fetched = repos.emergencies.get_emergency(temp_emergency_id)
        assert fetched is not None
        assert fetched.id == temp_emergency_id
        assert fetched.title == "TEMP_PHASE7_VERIFICATION_DO_NOT_USE"
        assert fetched.affected_radius_km == Decimal("5.50")

        updated_model = fetched.model_copy(
            update={"severity": 4, "description": "Temporary Phase 7 probe updated."}
        )
        repos.emergencies.update_emergency(updated_model)
        fetched_after_update = repos.emergencies.get_emergency(temp_emergency_id)
        assert fetched_after_update is not None
        assert fetched_after_update.severity == 4
        assert fetched_after_update.description == "Temporary Phase 7 probe updated."
    finally:
        emergency_doc_ref.delete()

    assert repos.emergencies.get_emergency(temp_emergency_id) is None

    # 2. Isolated @firestore.transactional inventory reservation & release
    temp_supplier_id = uuid4()
    temp_item_id = uuid4()
    temp_stock_id = uuid4()
    stock_doc_id = f"{temp_supplier_id}__{temp_item_id}"
    stock_doc_ref = client.collection("inventory_stocks").document(stock_doc_id)

    try:
        stock = InventoryStock(
            id=temp_stock_id,
            supplier_id=temp_supplier_id,
            item_id=temp_item_id,
            sku="TEMP-PROBE-01",
            quantity_available=50,
            quantity_reserved=10,
        )
        repos.inventory.upsert_stock(stock)

        read_by_query = repos.inventory.get_stock(temp_stock_id)
        assert read_by_query is not None
        assert read_by_query.quantity_available == 50
        assert read_by_query.quantity_reserved == 10

        reserved = repos.inventory.reserve_stock(temp_supplier_id, temp_item_id, 15)
        assert reserved.quantity_available == 35
        assert reserved.quantity_reserved == 25

        released = repos.inventory.release_stock(temp_supplier_id, temp_item_id, 15)
        assert released.quantity_available == 50
        assert released.quantity_reserved == 10
    finally:
        stock_doc_ref.delete()

    assert repos.inventory.get_stock_by_supplier_and_item(temp_supplier_id, temp_item_id) is None

    # 3. Isolated @firestore.transactional idempotency claim, save, replay, and cleanup
    temp_req_id = uuid4()
    temp_run_id = uuid4()
    temp_idem_key = f"phase7-live-idem-{uuid4()}"
    idem_hash = hashlib.sha256(temp_idem_key.encode("utf-8")).hexdigest()
    run_doc_ref = client.collection("coordination_runs").document(str(temp_run_id))
    idem_doc_ref = client.collection("idempotency_records").document(idem_hash)

    try:
        first_claim = repos.coordination.claim_idempotency_key(temp_idem_key, temp_req_id)
        assert first_claim is None

        # Duplicate in-progress claim must raise DuplicateRecordError
        with pytest.raises(DuplicateRecordError):
            repos.coordination.claim_idempotency_key(temp_idem_key, temp_req_id)

        record = CoordinationRunRecord(
            run_id=temp_run_id,
            request_id=temp_req_id,
            emergency_id=temp_emergency_id,
            idempotency_key=temp_idem_key,
            success=True,
            workflow_state=WorkflowState.COMPLETED,
            payload={"run_id": str(temp_run_id), "probe": "phase7"},
        )
        repos.coordination.save_run(record)

        replay = repos.coordination.claim_idempotency_key(temp_idem_key, temp_req_id)
        assert replay is not None
        assert replay.run_id == temp_run_id
        assert replay.payload.get("probe") == "phase7"
    finally:
        run_doc_ref.delete()
        idem_doc_ref.delete()

    assert repos.coordination.get_run(temp_run_id) is None
    assert repos.coordination.get_run_by_idempotency_key(temp_idem_key) is None

    # 4. Isolated agent_activities write + run_id query + cleanup
    temp_act_id = uuid4()
    act_doc_ref = client.collection("agent_activities").document(str(temp_act_id))
    try:
        activity = AgentActivity(
            id=temp_act_id,
            run_id=temp_run_id,
            sequence=1,
            agent_role=AgentRole.DISASTER_MONITORING,
            agent_name="Phase7 Probe Agent",
            action="verify_live_query",
            status=ActivityStatus.COMPLETED,
            decision_summary="Temporary Phase 7 live query probe",
            duration_ms=1,
            used_external_ai=False,
        )
        repos.agent_activities.create_activity(activity)
        queried = repos.agent_activities.list_activities_by_run(temp_run_id)
        assert len(queried) == 1
        assert queried[0].id == temp_act_id
    finally:
        act_doc_ref.delete()

    assert repos.agent_activities.get_activity(temp_act_id) is None
