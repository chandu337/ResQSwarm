"""FastAPI application entry point for ResQSwarm."""

import asyncio
import logging
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.agents import CentralOrchestrator
from app.api.v1.coordination import router as coordination_router
from app.api.v1.demo import router as demo_router
from app.api.v1.public_demo import router as public_demo_router
from app.api.v1.read_only import router as read_only_router
from app.clients import GeminiAdvisoryClient, OpenMeteoClient
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import InMemoryRateLimiter
from app.repositories import (
    RepositoryContainer,
    create_firestore_repositories,
    create_seeded_repositories,
)

logger = logging.getLogger(__name__)


def _mount_safe_spa(application: FastAPI, dist_dir: Path) -> None:
    """Serve built frontend SPA safely without exposing private files or swallowing API 404s."""
    resolved_dist = dist_dir.resolve()
    index_file = resolved_dist / "index.html"
    if not index_file.is_file():
        return

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        normalized = full_path.lstrip("/")

        # Preserve API 404 responses instead of returning index.html
        if normalized == "api" or normalized.startswith("api/"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="API endpoint not found.",
            )

        # Reject dotfiles (.env, .git) and traversal segments
        parts = [part for part in normalized.split("/") if part]
        if any(part.startswith(".") or part == ".." for part in parts):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found.",
            )

        if normalized:
            candidate = (resolved_dist / normalized).resolve()
            if not candidate.is_relative_to(resolved_dist):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Resource not found.",
                )
            if candidate.is_file():
                return FileResponse(candidate)
            # Do not fall back to index.html for missing static files/assets
            if "." in parts[-1] or parts[0] == "assets":
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Static asset not found.",
                )

        return FileResponse(index_file)


def create_app(
    settings: Settings | None = None,
    repositories: RepositoryContainer | None = None,
    weather_client: OpenMeteoClient | None = None,
    gemini_client: GeminiAdvisoryClient | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    configure_logging()
    resolved_settings = settings or get_settings()

    if repositories is not None:
        resolved_repositories = repositories
    elif (
        resolved_settings.app_mode == "production"
        or resolved_settings.persistence_backend == "firestore"
    ):
        # Fail closed in production or explicit firestore mode: never fall back to memory.
        resolved_repositories = create_firestore_repositories(
            project_id=resolved_settings.firebase_project_id,
            database=resolved_settings.firestore_database,
            service_account_json=resolved_settings.firebase_service_account_json,
        )
    else:
        resolved_repositories = create_seeded_repositories()

    resolved_gemini = gemini_client or GeminiAdvisoryClient(
        enabled=resolved_settings.gemini_enabled,
        api_key=resolved_settings.gemini_api_key,
        model=resolved_settings.gemini_model,
        timeout_seconds=resolved_settings.gemini_timeout_seconds,
    )

    application = FastAPI(
        title=resolved_settings.app_title,
        version=resolved_settings.app_version,
        description="Autonomous Emergency Response & Supply Chain Logistics Swarm API",
    )
    application.state.repositories = resolved_repositories
    application.state.weather_client = weather_client
    application.state.gemini_client = resolved_gemini
    application.state.orchestrator = CentralOrchestrator(
        repositories=resolved_repositories,
        weather_client=weather_client,
        gemini_client=resolved_gemini,
    )
    application.state.rate_limiter = InMemoryRateLimiter(
        max_requests=resolved_settings.rate_limit_mutations_per_minute,
        window_seconds=resolved_settings.rate_limit_window_seconds,
    )
    application.state.demo_reset_lock = asyncio.Lock()

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-API-Key",
        ],
    )

    @application.exception_handler(Exception)
    async def safe_unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error(
            "Unhandled server error on %s %s: %s",
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error."},
        )

    @application.get("/api/v1/health", tags=["system"])
    def health_check(
        current_settings: Annotated[Settings, Depends(get_settings)],
    ) -> dict[str, str]:
        """Verify backend availability without exposing any secret values."""
        return {
            "status": "operational",
            "service": current_settings.app_title,
            "version": current_settings.app_version,
            "app_mode": current_settings.app_mode,
        }

    application.include_router(read_only_router, prefix="/api/v1")
    application.include_router(coordination_router, prefix="/api/v1")
    application.include_router(demo_router, prefix="/api/v1")
    application.include_router(public_demo_router, prefix="/api/v1")

    if resolved_settings.serve_static_frontend:
        _mount_safe_spa(application, Path(resolved_settings.static_frontend_dir))

    return application


app = create_app()
