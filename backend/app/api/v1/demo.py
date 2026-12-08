"""Strictly guarded demonstration reset endpoint (disabled by default)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.agents import CentralOrchestrator
from app.core.config import Settings, get_settings
from app.core.firebase_auth import AuthenticatedOperator
from app.core.security import enforce_mutation_rate_limit, require_admin_auth
from app.repositories import create_seeded_repositories

router = APIRouter(tags=["demonstration"])


@router.post("/demo/reset")
async def reset_demonstration_state(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    _admin: Annotated[AuthenticatedOperator, Depends(require_admin_auth)],
    _rate_limit: Annotated[None, Depends(enforce_mutation_rate_limit)],
) -> dict[str, str]:
    """Reset in-memory demonstration dataset when explicitly enabled.

    Strictly forbidden in production mode and disabled unless ALLOW_DEMO_RESET=true
    with a valid ADMIN_API_KEY.
    """
    if settings.app_mode != "demonstration" or not settings.allow_demo_reset:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demonstration reset is disabled.",
        )

    async with request.app.state.demo_reset_lock:
        fresh_repos = create_seeded_repositories()
        weather_client = getattr(request.app.state, "weather_client", None)
        request.app.state.repositories = fresh_repos
        request.app.state.orchestrator = CentralOrchestrator(
            repositories=fresh_repos,
            weather_client=weather_client,
        )

    return {"status": "reset_complete", "app_mode": settings.app_mode}
