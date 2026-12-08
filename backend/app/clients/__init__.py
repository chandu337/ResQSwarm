"""External API clients package."""

from app.clients.gemini_client import (
    GeminiAdvisoryClient,
    OperationalNarrative,
    OperationalSummaryInput,
    ReliefNoteInterpretation,
)
from app.clients.open_meteo import OPEN_METEO_FORECAST_URL, OpenMeteoClient

__all__ = [
    "OPEN_METEO_FORECAST_URL",
    "GeminiAdvisoryClient",
    "OpenMeteoClient",
    "OperationalNarrative",
    "OperationalSummaryInput",
    "ReliefNoteInterpretation",
]
