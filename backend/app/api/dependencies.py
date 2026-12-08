"""Shared FastAPI dependencies for accessing application state."""

from fastapi import Request

from app.agents import CentralOrchestrator
from app.clients import GeminiAdvisoryClient
from app.repositories import RepositoryContainer


def get_repositories(request: Request) -> RepositoryContainer:
    """Return the RepositoryContainer attached to FastAPI application state."""
    return request.app.state.repositories


def get_orchestrator(request: Request) -> CentralOrchestrator:
    """Return the CentralOrchestrator attached to FastAPI application state."""
    return request.app.state.orchestrator


def get_gemini_client(request: Request) -> GeminiAdvisoryClient:
    """Return the optional GeminiAdvisoryClient attached to application state."""
    return request.app.state.gemini_client


