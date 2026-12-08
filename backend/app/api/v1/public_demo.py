"""Restricted read-only public demonstration API endpoint."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.agents import AgentDescriptor, CentralOrchestrator
from app.api.dependencies import get_orchestrator, get_repositories
from app.api.v1.read_only import InventoryCatalogResponse
from app.core.config import Settings, get_settings
from app.models import (
    AgentActivity,
    DeliveryOrder,
    Emergency,
    ReliefRequest,
    RoadSegment,
    Supplier,
    Vehicle,
)
from app.repositories import RepositoryContainer
from app.repositories.seed_data import build_seed_dataset

router = APIRouter(tags=["public-demo"])


@dataclass(frozen=True)
class _SeedDemoAllowlist:
    emergency_ids: frozenset[UUID]
    relief_request_ids: frozenset[UUID]
    supplier_ids: frozenset[UUID]
    item_ids: frozenset[UUID]
    stock_ids: frozenset[UUID]
    vehicle_ids: frozenset[UUID]
    road_segment_ids: frozenset[UUID]
    delivery_ids: frozenset[UUID]
    agent_activity_ids: frozenset[UUID]


@lru_cache(maxsize=1)
def _get_seed_demo_allowlist() -> _SeedDemoAllowlist:
    """Allowlist strictly matching the deterministic Riverbend Valley seeded scenario."""
    dataset = build_seed_dataset()
    return _SeedDemoAllowlist(
        emergency_ids=frozenset(item.id for item in dataset.emergencies),
        relief_request_ids=frozenset(item.id for item in dataset.relief_requests),
        supplier_ids=frozenset(item.id for item in dataset.suppliers),
        item_ids=frozenset(item.id for item in dataset.items),
        stock_ids=frozenset(item.id for item in dataset.stocks),
        vehicle_ids=frozenset(item.id for item in dataset.vehicles),
        road_segment_ids=frozenset(item.id for item in dataset.road_segments),
        delivery_ids=frozenset(item.id for item in dataset.deliveries),
        agent_activity_ids=frozenset(item.id for item in dataset.agent_activities),
    )


class PublicDemoSnapshotResponse(BaseModel):
    """Sanitized read-only snapshot restricted strictly to seeded demo records."""

    scenario_name: str
    read_only: bool = True
    health: dict[str, str]
    emergencies: list[Emergency]
    relief_requests: list[ReliefRequest]
    suppliers: list[Supplier]
    inventory: InventoryCatalogResponse
    vehicles: list[Vehicle]
    roads: list[RoadSegment]
    deliveries: list[DeliveryOrder]
    agent_activities: list[AgentActivity]
    agent_descriptors: list[AgentDescriptor]


@router.get("/public-demo/snapshot", response_model=PublicDemoSnapshotResponse)
def get_public_demo_snapshot(
    settings: Annotated[Settings, Depends(get_settings)],
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
    orchestrator: Annotated[CentralOrchestrator, Depends(get_orchestrator)],
) -> PublicDemoSnapshotResponse:
    """Return read-only Riverbend Valley demo records without exposing operational data."""
    allowlist = _get_seed_demo_allowlist()

    emergencies = [
        item
        for item in repositories.emergencies.list_emergencies()
        if item.id in allowlist.emergency_ids and item.is_demonstration
    ]
    relief_requests = [
        item
        for item in repositories.emergencies.list_relief_requests()
        if item.id in allowlist.relief_request_ids and item.is_demonstration
    ]
    suppliers = [
        item
        for item in repositories.suppliers.list_suppliers()
        if item.id in allowlist.supplier_ids and item.is_demonstration
    ]
    items = [
        item
        for item in repositories.inventory.list_items()
        if item.id in allowlist.item_ids
    ]
    stocks = [
        item
        for item in repositories.inventory.list_stocks()
        if item.id in allowlist.stock_ids and item.is_demonstration
    ]
    vehicles = [
        item
        for item in repositories.vehicles.list_vehicles()
        if item.id in allowlist.vehicle_ids and item.is_demonstration
    ]
    roads = [
        item
        for item in repositories.roads.list_segments()
        if item.id in allowlist.road_segment_ids and item.is_demonstration
    ]
    deliveries = [
        item
        for item in repositories.deliveries.list_deliveries()
        if item.id in allowlist.delivery_ids and item.is_demonstration
    ]
    agent_activities = [
        item
        for item in repositories.agent_activities.list_activities()
        if item.id in allowlist.agent_activity_ids and item.is_demonstration
    ]

    return PublicDemoSnapshotResponse(
        scenario_name="Riverbend Valley Monsoon Flood (Seeded Public Demo)",
        read_only=True,
        health={
            "status": "operational",
            "service": settings.app_title,
            "version": settings.app_version,
            "app_mode": settings.app_mode,
        },
        emergencies=emergencies,
        relief_requests=relief_requests,
        suppliers=suppliers,
        inventory=InventoryCatalogResponse(items=items, stocks=stocks),
        vehicles=vehicles,
        roads=roads,
        deliveries=deliveries,
        agent_activities=agent_activities,
        agent_descriptors=orchestrator.registry.list_descriptors(),
    )
