"""Coordination, relief-request creation, and delivery tracking REST endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.agents import (
    AgentDescriptor,
    CentralOrchestrator,
    CoordinationRunRequest,
    CoordinationRunResult,
    DeliveryTrackingUpdateRequest,
)
from app.api.dependencies import get_gemini_client, get_orchestrator, get_repositories
from app.clients import GeminiAdvisoryClient, ReliefNoteInterpretation
from app.core.firebase_auth import AuthenticatedOperator
from app.core.security import (
    enforce_mutation_rate_limit,
    require_operator_auth,
    require_operator_in_production,
)
from app.models import (
    AgentActivity,
    DataSourceType,
    DeliveryOrder,
    GeographicLocation,
    ReliefRequest,
    ReliefRequestItem,
    ReliefRequestStatus,
    UrgencyLevel,
)
from app.repositories import (
    DuplicateRecordError,
    RecordNotFoundError,
    RepositoryContainer,
)

router = APIRouter(tags=["coordination"])


class CreateReliefRequestItemInput(BaseModel):
    """Item SKU and quantity requested by a relief coordinator."""

    sku: str = Field(..., min_length=2, max_length=40)
    quantity: int = Field(..., gt=0)


class CreateReliefRequestInput(BaseModel):
    """Validated input schema for creating a new relief request."""

    emergency_id: UUID
    requester_name: str = Field(..., min_length=2, max_length=120)
    destination_name: str = Field(..., min_length=2, max_length=120)
    destination: GeographicLocation
    destination_node_id: str = Field(..., min_length=2, max_length=40)
    urgency: UrgencyLevel
    items: list[CreateReliefRequestItemInput] = Field(..., min_length=1)
    notes: str = Field(default="", max_length=500)


class TriggerCoordinationBody(BaseModel):
    """Payload to trigger a 6-agent coordination workflow run."""

    request_id: UUID
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=128)


class InterpretNotesBody(BaseModel):
    """Optional natural-language emergency note interpretation payload."""

    notes: str = Field(..., min_length=1, max_length=500)


@router.get("/coordination/agents", response_model=list[AgentDescriptor])
def list_coordination_agents(
    orchestrator: Annotated[CentralOrchestrator, Depends(get_orchestrator)],
    _operator: Annotated[
        AuthenticatedOperator | None, Depends(require_operator_in_production)
    ] = None,
) -> list[AgentDescriptor]:
    """List metadata and input/output contracts for all specialised agents."""
    return orchestrator.registry.list_descriptors()


@router.post(
    "/relief-requests",
    response_model=ReliefRequest,
    status_code=status.HTTP_201_CREATED,
)
def create_relief_request(
    payload: CreateReliefRequestInput,
    _operator: Annotated[AuthenticatedOperator, Depends(require_operator_auth)],
    _rate_limit: Annotated[None, Depends(enforce_mutation_rate_limit)],
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
) -> ReliefRequest:
    """Validate and persist a new emergency relief request."""
    emergency = repositories.emergencies.get_emergency(payload.emergency_id)
    if emergency is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Emergency {payload.emergency_id} not found.",
        )

    catalog_by_sku = {item.sku: item for item in repositories.inventory.list_items()}
    resolved_items: list[ReliefRequestItem] = []
    for line in payload.items:
        item = catalog_by_sku.get(line.sku)
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown supply SKU '{line.sku}'.",
            )
        resolved_items.append(
            ReliefRequestItem(item_id=item.id, sku=item.sku, quantity=line.quantity)
        )

    new_request = ReliefRequest(
        emergency_id=payload.emergency_id,
        requester_name=payload.requester_name,
        destination_name=payload.destination_name,
        destination=payload.destination,
        destination_node_id=payload.destination_node_id,
        urgency=payload.urgency,
        items=resolved_items,
        notes=payload.notes,
        status=ReliefRequestStatus.PENDING,
        is_demonstration=emergency.is_demonstration,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
    )
    return repositories.emergencies.create_relief_request(new_request)


@router.post("/coordination/runs", response_model=CoordinationRunResult)
async def create_coordination_run(
    payload: TriggerCoordinationBody,
    response: Response,
    _operator: Annotated[AuthenticatedOperator, Depends(require_operator_auth)],
    _rate_limit: Annotated[None, Depends(enforce_mutation_rate_limit)],
    orchestrator: Annotated[CentralOrchestrator, Depends(get_orchestrator)],
    idempotency_key_header: Annotated[
        str | None, Header(alias="Idempotency-Key")
    ] = None,
) -> CoordinationRunResult:
    """Execute or replay an idempotent 6-agent emergency coordination workflow."""
    resolved_key = (idempotency_key_header or payload.idempotency_key or "").strip()
    if len(resolved_key) < 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="An idempotency key (minimum 4 characters) is required via header or body.",
        )

    try:
        result = await orchestrator.coordinate(
            CoordinationRunRequest(
                request_id=payload.request_id,
                idempotency_key=resolved_key,
            )
        )
    except RecordNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except DuplicateRecordError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    response.status_code = (
        status.HTTP_200_OK if result.reused_from_idempotency else status.HTTP_201_CREATED
    )
    return result


@router.get("/coordination/runs/{run_id}", response_model=CoordinationRunResult)
def get_coordination_run(
    run_id: UUID,
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
    _operator: Annotated[
        AuthenticatedOperator | None, Depends(require_operator_in_production)
    ] = None,
) -> CoordinationRunResult:
    """Retrieve a previously executed coordination run by ID."""
    record = repositories.coordination.get_run(run_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Coordination run {run_id} not found.",
        )
    result = CoordinationRunResult.model_validate(record.payload)
    traces = repositories.agent_activities.list_activities_by_run(run_id)
    return result.model_copy(update={"traces": traces})


@router.get("/coordination/runs/{run_id}/activities", response_model=list[AgentActivity])
def get_coordination_run_activities(
    run_id: UUID,
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
    _operator: Annotated[
        AuthenticatedOperator | None, Depends(require_operator_in_production)
    ] = None,
) -> list[AgentActivity]:
    """Return ordered agent decision traces for a specific coordination run."""
    record = repositories.coordination.get_run(run_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Coordination run {run_id} not found.",
        )
    return repositories.agent_activities.list_activities_by_run(run_id)


@router.post("/coordination/interpret-notes", response_model=ReliefNoteInterpretation)
async def interpret_relief_notes(
    payload: InterpretNotesBody,
    _operator: Annotated[AuthenticatedOperator, Depends(require_operator_auth)],
    _rate_limit: Annotated[None, Depends(enforce_mutation_rate_limit)],
    repositories: Annotated[RepositoryContainer, Depends(get_repositories)],
    gemini_client: Annotated[GeminiAdvisoryClient, Depends(get_gemini_client)],
) -> ReliefNoteInterpretation:
    """Optionally interpret unstructured emergency notes with deterministic fallback."""
    allowed_skus = [item.sku for item in repositories.inventory.list_items()]
    return await gemini_client.interpret_relief_notes(payload.notes, allowed_skus)


@router.patch("/deliveries/{delivery_id}/tracking", response_model=DeliveryOrder)
def update_delivery_tracking(
    delivery_id: UUID,
    payload: DeliveryTrackingUpdateRequest,
    _operator: Annotated[AuthenticatedOperator, Depends(require_operator_auth)],
    _rate_limit: Annotated[None, Depends(enforce_mutation_rate_limit)],
    orchestrator: Annotated[CentralOrchestrator, Depends(get_orchestrator)],
) -> DeliveryOrder:
    """Advance delivery tracking lifecycle with verified-completion enforcement."""
    try:
        return orchestrator.tracking_agent.advance_delivery_stage(delivery_id, payload)
    except RecordNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
