"""Asynchronous Open-Meteo weather client with TTL cache and offline fallback."""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.engines.contracts import (
    WeatherForecastPoint,
    WeatherObservation,
    WeatherSnapshot,
)
from app.models import DataSourceType, utc_now

logger = logging.getLogger(__name__)

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


class _OpenMeteoCurrentPayload(BaseModel):
    time: str | None = None
    temperature_2m: float | None = None
    precipitation: float | None = None
    rain: float | None = None
    wind_speed_10m: float | None = None
    weather_code: int | None = None


class _OpenMeteoHourlyPayload(BaseModel):
    time: list[str] = Field(default_factory=list)
    temperature_2m: list[float | None] = Field(default_factory=list)
    precipitation: list[float | None] = Field(default_factory=list)
    rain: list[float | None] = Field(default_factory=list)
    wind_speed_10m: list[float | None] = Field(default_factory=list)
    weather_code: list[int | None] = Field(default_factory=list)


class _OpenMeteoResponsePayload(BaseModel):
    latitude: float
    longitude: float
    current: _OpenMeteoCurrentPayload
    hourly: _OpenMeteoHourlyPayload | None = None


def _to_decimal(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _parse_open_meteo_time(raw: str | None) -> datetime:
    if not raw:
        return utc_now()
    normalized = (
        raw
        if raw.endswith("Z") or "+" in raw
        else f"{raw}:00+00:00"
        if len(raw) == 16
        else f"{raw}+00:00"
    )
    parsed = datetime.fromisoformat(normalized)
    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _build_offline_fallback(
    latitude: float,
    longitude: float,
    region_name: str,
    reason: str,
) -> WeatherSnapshot:
    now = utc_now()
    observation = WeatherObservation(
        temperature_c=Decimal("24.5"),
        precipitation_mm=Decimal("14.0"),
        rain_mm=Decimal("14.0"),
        wind_speed_kmh=Decimal("38.0"),
        weather_code=63,
        observed_at=now,
        provenance=DataSourceType.SIMULATED_DEMO_DATA,
    )
    forecasts = [
        WeatherForecastPoint(
            timestamp=now + timedelta(hours=offset),
            temperature_c=Decimal("24.0"),
            precipitation_mm=Decimal("12.0"),
            rain_mm=Decimal("12.0"),
            wind_speed_kmh=Decimal("36.0"),
            weather_code=63,
            provenance=DataSourceType.SIMULATED_DEMO_DATA,
        )
        for offset in (1, 2, 3)
    ]
    return WeatherSnapshot(
        latitude=latitude,
        longitude=longitude,
        region_name=region_name,
        observation=observation,
        forecast_points=forecasts,
        is_fallback=True,
        cache_hit=False,
        source_label=f"OFFLINE DEMONSTRATION FALLBACK ({reason})",
        fetched_at=now,
    )


class OpenMeteoClient:
    """Async Open-Meteo client with timeouts, validation, TTL cache, and fallback."""

    def __init__(
        self,
        *,
        base_url: str = OPEN_METEO_FORECAST_URL,
        ttl_seconds: float = 300.0,
        connect_timeout: float = 3.0,
        read_timeout: float = 5.0,
        http_client: httpx.AsyncClient | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._base_url = base_url
        self._ttl_seconds = ttl_seconds
        self._timeout = httpx.Timeout(read_timeout, connect=connect_timeout)
        self._external_client = http_client
        self._clock = clock
        self._cache: dict[tuple[float, float], tuple[float, WeatherSnapshot]] = {}

    def clear_cache(self) -> None:
        """Clear all cached weather entries."""
        self._cache.clear()

    def _cache_key(self, latitude: float, longitude: float) -> tuple[float, float]:
        return (round(latitude, 3), round(longitude, 3))

    async def fetch_weather(
        self,
        latitude: float,
        longitude: float,
        *,
        region_name: str = "Monitored Zone",
        force_refresh: bool = False,
    ) -> WeatherSnapshot:
        """Fetch current observations and short-term forecast for coordinates."""
        if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
            raise ValueError(f"Invalid coordinates: ({latitude}, {longitude}).")

        key = self._cache_key(latitude, longitude)
        now_tick = self._clock()
        if not force_refresh and key in self._cache:
            expires_at, cached_snapshot = self._cache[key]
            if now_tick < expires_at:
                return cached_snapshot.model_copy(
                    update={
                        "cache_hit": True,
                        "source_label": (
                            cached_snapshot.source_label
                            if cached_snapshot.is_fallback
                            else "CACHED: Open-Meteo API"
                        ),
                    }
                )
            del self._cache[key]

        params: dict[str, Any] = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,precipitation,rain,wind_speed_10m,weather_code",
            "hourly": "temperature_2m,precipitation,rain,wind_speed_10m,weather_code",
            "forecast_hours": 6,
            "timezone": "UTC",
        }

        try:
            payload = await self._perform_request(params)
            snapshot = self._parse_response(payload, latitude, longitude, region_name)
        except (
            httpx.TimeoutException,
            httpx.HTTPError,
            TypeError,
            ValueError,
            ValidationError,
        ) as exc:
            logger.warning(
                "Open-Meteo lookup failed for (%s, %s); using offline fallback: %s",
                key[0],
                key[1],
                type(exc).__name__,
            )
            return _build_offline_fallback(
                latitude,
                longitude,
                region_name,
                type(exc).__name__,
            )

        self._cache[key] = (self._clock() + self._ttl_seconds, snapshot)
        return snapshot

    async def _perform_request(self, params: dict[str, Any]) -> dict[str, Any]:
        if self._external_client is not None:
            response = await self._external_client.get(
                self._base_url,
                params=params,
                timeout=self._timeout,
            )
            response.raise_for_status()
            data = response.json()
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.get(self._base_url, params=params)
                response.raise_for_status()
                data = response.json()

        if not isinstance(data, dict):
            raise TypeError("Expected JSON object from Open-Meteo API.")
        return data

    def _parse_response(
        self,
        raw_payload: dict[str, Any],
        latitude: float,
        longitude: float,
        region_name: str,
    ) -> WeatherSnapshot:
        parsed = _OpenMeteoResponsePayload.model_validate(raw_payload)
        current = parsed.current
        observation = WeatherObservation(
            temperature_c=_to_decimal(current.temperature_2m),
            precipitation_mm=_to_decimal(current.precipitation),
            rain_mm=_to_decimal(current.rain),
            wind_speed_kmh=_to_decimal(current.wind_speed_10m),
            weather_code=current.weather_code,
            observed_at=_parse_open_meteo_time(current.time),
            provenance=DataSourceType.ACTUAL_WEATHER_OBSERVATION,
        )

        forecast_points: list[WeatherForecastPoint] = []
        if parsed.hourly is not None and parsed.hourly.time:
            hourly = parsed.hourly
            count = len(hourly.time)
            for idx in range(min(count, 6)):
                forecast_points.append(
                    WeatherForecastPoint(
                        timestamp=_parse_open_meteo_time(hourly.time[idx]),
                        temperature_c=(
                            _to_decimal(hourly.temperature_2m[idx])
                            if idx < len(hourly.temperature_2m)
                            else None
                        ),
                        precipitation_mm=(
                            _to_decimal(hourly.precipitation[idx])
                            if idx < len(hourly.precipitation)
                            else None
                        ),
                        rain_mm=(
                            _to_decimal(hourly.rain[idx])
                            if idx < len(hourly.rain)
                            else None
                        ),
                        wind_speed_kmh=(
                            _to_decimal(hourly.wind_speed_10m[idx])
                            if idx < len(hourly.wind_speed_10m)
                            else None
                        ),
                        weather_code=(
                            hourly.weather_code[idx]
                            if idx < len(hourly.weather_code)
                            else None
                        ),
                        provenance=DataSourceType.WEATHER_FORECAST,
                    )
                )

        return WeatherSnapshot(
            latitude=latitude,
            longitude=longitude,
            region_name=region_name,
            observation=observation,
            forecast_points=forecast_points,
            is_fallback=False,
            cache_hit=False,
            source_label="LIVE: Open-Meteo API",
            fetched_at=utc_now(),
        )
