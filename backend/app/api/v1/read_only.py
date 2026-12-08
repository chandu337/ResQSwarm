"""Read-only REST API endpoints for Phase 1 domain inspection."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.dependencies import get_repositories
from app.core.security import require_operator_in_production
from app.models import (
    AgentActivity,
    DeliveryOrder,
    Emergency,
    InventoryItem,
    InventoryStock,
    ReliefRequest,
    RoadSegment,
    Supplier,
    Vehicle,
)
from app.repositories import RepositoryContainer

router = APIRouter(
    tags=["read-only-domain"],
    dependencies=[Depends(require_operator_in_production)],
)


class InventoryCatalogResponse(BaseModel):
    """Combined item catalog and supplier stock snapshot."""

    items: list[InventoryItem] = Field(..., description="Canonical relief supply item definitions.")
    stocks: list[InventoryStock] = Field(..., description="Per-supplier stock balances.")


@router.get("/emergencies", response_model=list[Emergency])
def list_emergencies(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> list[Emergency]:
    """Return all recorded emergencies."""
    return repositories.emergencies.list_emergencies()


@router.get("/emergencies/{emergency_id}", response_model=Emergency)
def get_emergency(
    emergency_id: UUID,
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> Emergency:
    """Return a single emergency by ID or 404 if not found."""
    emergency = repositories.emergencies.get_emergency(emergency_id)
    if emergency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Emergency {emergency_id} not found.",
        )
    return emergency


@router.get("/relief-requests", response_model=list[ReliefRequest])
def list_relief_requests(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> list[ReliefRequest]:
    """Return all emergency relief requests."""
    return repositories.emergencies.list_relief_requests()


@router.get("/suppliers", response_model=list[Supplier])
def list_suppliers(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> list[Supplier]:
    """Return all regional suppliers."""
    return repositories.suppliers.list_suppliers()


@router.get("/inventory", response_model=InventoryCatalogResponse)
def list_inventory(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> InventoryCatalogResponse:
    """Return canonical supply items and supplier stock records."""
    return InventoryCatalogResponse(
        items=repositories.inventory.list_items(),
        stocks=repositories.inventory.list_stocks(),
    )


@router.get("/vehicles", response_model=list[Vehicle])
def list_vehicles(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> list[Vehicle]:
    """Return all fleet vehicles."""
    return repositories.vehicles.list_vehicles()


@router.get("/roads", response_model=list[RoadSegment])
def list_roads(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> list[RoadSegment]:
    """Return all road network segments and hazard statuses."""
    return repositories.roads.list_segments()


@router.get("/deliveries", response_model=list[DeliveryOrder])
def list_deliveries(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> list[DeliveryOrder]:
    """Return all relief delivery orders."""
    return repositories.deliveries.list_deliveries()


@router.get("/agent-activities", response_model=list[AgentActivity])
def list_agent_activities(
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> list[AgentActivity]:
    """Return recorded collaborative agent decision traces."""
    return repositories.agent_activities.list_activities()
