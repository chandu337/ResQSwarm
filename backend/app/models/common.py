"""Shared types, coordinate validation, and provenance metadata."""

import math
from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def ensure_timezone_aware(value: datetime) -> datetime:
    """Validate that a datetime carries timezone info and normalize to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must be timezone-aware.")
    return value.astimezone(UTC)


class DataSourceType(str, Enum):
    """Strict provenance classification preventing simulated data from posing as live."""

    SIMULATED_DEMO_DATA = "simulated_demo_data"
    OPERATOR_REPORTED_HAZARD = "operator_reported_hazard"
    VERIFIED_ROAD_CLOSURE = "verified_road_closure"
    WEATHER_DERIVED_RISK = "weather_derived_risk"
    ACTUAL_WEATHER_OBSERVATION = "actual_weather_observation"
    WEATHER_FORECAST = "weather_forecast"


class GeographicLocation(BaseModel):
    """Validated WGS84 geographic coordinate with optional location label."""

    latitude: float = Field(
        ...,
        ge=-90.0,
        le=90.0,
        description="Latitude in decimal degrees (-90 to 90).",
    )
    longitude: float = Field(
        ...,
        ge=-180.0,
        le=180.0,
        description="Longitude in decimal degrees (-180 to 180).",
    )
    name: str | None = Field(
        default=None,
        max_length=120,
        description="Human-readable fictional or regional location label.",
    )
    region: str | None = Field(
        default=None,
        max_length=120,
        description="Administrative or geographic sub-region name.",
    )

    @field_validator("latitude", "longitude")
    @classmethod
    def check_finite_coordinate(cls, value: float) -> float:
        """Reject NaN or infinite floating-point coordinates."""
        if not math.isfinite(value):
            raise ValueError("Coordinate must be a finite number.")
        return value
