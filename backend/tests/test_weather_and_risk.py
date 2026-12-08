"""Tests for Open-Meteo client (mocked HTTP, caching, fallback) and weather risk engine."""

from decimal import Decimal

import httpx
import pytest
from app.clients import OpenMeteoClient
from app.engines import (
    WeatherObservation,
    WeatherRiskThresholds,
    WeatherSnapshot,
    assess_weather_risk,
)
from app.models import DataSourceType, utc_now


def _sample_open_meteo_payload(
    *, rain: float = 2.0, wind: float = 15.0, code: int = 3
) -> dict[str, object]:
    return {
        "latitude": 14.25,
        "longitude": 76.22,
        "current": {
            "time": "2026-12-08T06:00",
            "temperature_2m": 25.4,
            "precipitation": rain,
            "rain": rain,
            "wind_speed_10m": wind,
            "weather_code": code,
        },
        "hourly": {
            "time": ["2026-12-08T07:00", "2026-12-08T08:00"],
            "temperature_2m": [25.0, 24.5],
            "precipitation": [rain, rain + 1.0],
            "rain": [rain, rain + 1.0],
            "wind_speed_10m": [wind, wind + 2.0],
            "weather_code": [code, code],
        },
    }


async def test_open_meteo_success_and_provenance_labels() -> None:
    """Valid Open-Meteo payload populates live observations and forecast provenance."""
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json=_sample_open_meteo_payload(rain=6.5, wind=28.0))
    )
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenMeteoClient(http_client=http_client)
        snap = await client.fetch_weather(14.25, 76.22, region_name="Riverbend")

    assert snap.is_fallback is False
    assert snap.cache_hit is False
    assert snap.source_label == "LIVE: Open-Meteo API"
    assert snap.observation.provenance == DataSourceType.ACTUAL_WEATHER_OBSERVATION
    assert snap.observation.rain_mm == Decimal("6.5")
    assert len(snap.forecast_points) == 2
    assert all(pt.provenance == DataSourceType.WEATHER_FORECAST for pt in snap.forecast_points)


async def test_open_meteo_cache_hit_and_expiration() -> None:
    """Cache serves hits before TTL and refreshes after TTL expires."""
    calls = 0
    current_time = [100.0]

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=_sample_open_meteo_payload(rain=float(calls)))

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = OpenMeteoClient(
            ttl_seconds=60.0,
            http_client=http_client,
            clock=lambda: current_time[0],
        )
        first = await client.fetch_weather(14.25, 76.22)
        second = await client.fetch_weather(14.25, 76.22)

        assert calls == 1
        assert first.cache_hit is False
        assert second.cache_hit is True
        assert second.source_label == "CACHED: Open-Meteo API"

        # Advance clock past TTL expiration
        current_time[0] = 165.0
        third = await client.fetch_weather(14.25, 76.22)
        assert calls == 2
        assert third.cache_hit is False
        assert third.observation.rain_mm == Decimal("2.0")


async def test_open_meteo_timeout_and_invalid_response_use_offline_fallback() -> None:
    """Network timeouts and malformed payloads safely fall back to labeled demo data."""
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as http_client:
        client = OpenMeteoClient(http_client=http_client)
        timeout_snap = await client.fetch_weather(14.25, 76.22, region_name="Valley")

    assert timeout_snap.is_fallback is True
    assert "OFFLINE DEMONSTRATION FALLBACK" in timeout_snap.source_label
    assert timeout_snap.observation.provenance == DataSourceType.SIMULATED_DEMO_DATA

    bad_transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"unexpected": "shape"})
    )
    async with httpx.AsyncClient(transport=bad_transport) as http_client:
        client = OpenMeteoClient(http_client=http_client)
        invalid_snap = await client.fetch_weather(14.25, 76.22)

    assert invalid_snap.is_fallback is True
    assert invalid_snap.observation.provenance == DataSourceType.SIMULATED_DEMO_DATA


async def test_open_meteo_rejects_invalid_coordinates() -> None:
    """Out-of-bounds coordinates raise ValueError before issuing requests."""
    client = OpenMeteoClient()
    with pytest.raises(ValueError):
        await client.fetch_weather(95.0, 10.0)


@pytest.mark.parametrize(
    ("rain", "wind", "code", "expected_level"),
    [
        ("1.0", "10.0", 3, "low"),
        ("8.0", "20.0", 61, "moderate"),
        ("28.0", "65.0", 95, "high"),
    ],
)
def test_weather_risk_levels_and_disclaimers(
    rain: str, wind: str, code: int, expected_level: str
) -> None:
    """Weather risk engine computes expected tiers without claiming confirmed flooding."""
    snapshot = WeatherSnapshot(
        latitude=14.25,
        longitude=76.22,
        region_name="Riverbend",
        observation=WeatherObservation(
            rain_mm=Decimal(rain),
            precipitation_mm=Decimal(rain),
            wind_speed_kmh=Decimal(wind),
            weather_code=code,
            observed_at=utc_now(),
        ),
        source_label="LIVE: Open-Meteo API",
        fetched_at=utc_now(),
    )
    assessment = assess_weather_risk(snapshot, thresholds=WeatherRiskThresholds())

    assert assessment.risk_level == expected_level
    assert assessment.provenance == DataSourceType.WEATHER_DERIVED_RISK
    assert assessment.is_verified_flood_detection is False
    assert assessment.is_verified_road_closure is False
    assert len(assessment.contributing_factors) >= 2
    assert "WEATHER-DERIVED RISK ESTIMATE ONLY" in assessment.advisory_note


def test_weather_risk_handles_missing_observations_and_invalid_type() -> None:
    """Missing observations yield 'unknown' risk; invalid input raises TypeError."""
    empty_snapshot = WeatherSnapshot(
        latitude=14.25,
        longitude=76.22,
        observation=WeatherObservation(),
        source_label="LIVE: Open-Meteo API",
        fetched_at=utc_now(),
    )
    assessment = assess_weather_risk(empty_snapshot)
    assert assessment.risk_level == "unknown"
    assert assessment.risk_score == Decimal("0.00")

    with pytest.raises(TypeError):
        assess_weather_risk({"bad": "input"})  # type: ignore[arg-type]
