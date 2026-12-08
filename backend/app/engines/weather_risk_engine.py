"""Deterministic weather-derived risk assessment engine.

Strictly separates meteorological risk estimates from verified flooding or
verified road closure authority.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.engines.contracts import (
    WeatherRiskAssessment,
    WeatherRiskThresholds,
    WeatherSnapshot,
)
from app.models import DataSourceType


def assess_weather_risk(
    snapshot: WeatherSnapshot,
    *,
    thresholds: WeatherRiskThresholds | None = None,
) -> WeatherRiskAssessment:
    """Compute a weather-derived risk level and explanation from validated telemetry."""
    if not isinstance(snapshot, WeatherSnapshot):
        raise TypeError("snapshot must be a validated WeatherSnapshot instance.")

    cfg = thresholds or WeatherRiskThresholds()
    obs = snapshot.observation

    # Check if all primary risk observation fields are missing
    has_any_observation = any(
        val is not None
        for val in (obs.rain_mm, obs.precipitation_mm, obs.wind_speed_kmh, obs.weather_code)
    )

    observed_metrics: dict[str, str | int | None] = {
        "temperature_c": str(obs.temperature_c) if obs.temperature_c is not None else None,
        "precipitation_mm": str(obs.precipitation_mm) if obs.precipitation_mm is not None else None,
        "rain_mm": str(obs.rain_mm) if obs.rain_mm is not None else None,
        "wind_speed_kmh": str(obs.wind_speed_kmh) if obs.wind_speed_kmh is not None else None,
        "weather_code": obs.weather_code,
        "observation_provenance": obs.provenance.value,
    }

    forecast_rain_values = [
        pt.rain_mm if pt.rain_mm is not None else pt.precipitation_mm
        for pt in snapshot.forecast_points
        if pt.rain_mm is not None or pt.precipitation_mm is not None
    ]
    forecast_peak_rain = max(forecast_rain_values) if forecast_rain_values else None

    if not has_any_observation and forecast_peak_rain is None:
        return WeatherRiskAssessment(
            region_name=snapshot.region_name,
            risk_level="unknown",
            risk_score=Decimal("0.00"),
            contributing_factors=[
                "Insufficient meteorological observations and forecast data to estimate weather risk."
            ],
            observed_metrics=observed_metrics,
            forecast_peak_rain_mm=None,
            provenance=DataSourceType.WEATHER_DERIVED_RISK,
        )

    score = Decimal("0.00")
    factors: list[str] = []

    if snapshot.is_fallback:
        factors.append(
            f"Input sourced from offline fallback ({snapshot.source_label}), not live sensors."
        )

    # 1. Observed rainfall / precipitation
    observed_rain = obs.rain_mm if obs.rain_mm is not None else obs.precipitation_mm
    if observed_rain is None:
        factors.append("Observed rainfall/precipitation is missing.")
    elif observed_rain >= cfg.high_rain_mm:
        score += Decimal("0.50")
        factors.append(
            f"Observed rainfall {observed_rain} mm/h meets/exceeds high threshold "
            f"({cfg.high_rain_mm} mm/h)."
        )
    elif observed_rain >= cfg.moderate_rain_mm:
        score += Decimal("0.25")
        factors.append(
            f"Observed rainfall {observed_rain} mm/h meets/exceeds moderate threshold "
            f"({cfg.moderate_rain_mm} mm/h)."
        )
    else:
        factors.append(f"Observed rainfall {observed_rain} mm/h is below moderate threshold.")

    # 2. Observed wind speed
    if obs.wind_speed_kmh is None:
        factors.append("Observed wind speed is missing.")
    elif obs.wind_speed_kmh >= cfg.high_wind_kmh:
        score += Decimal("0.30")
        factors.append(
            f"Observed wind {obs.wind_speed_kmh} km/h meets/exceeds high threshold "
            f"({cfg.high_wind_kmh} km/h)."
        )
    elif obs.wind_speed_kmh >= cfg.moderate_wind_kmh:
        score += Decimal("0.15")
        factors.append(
            f"Observed wind {obs.wind_speed_kmh} km/h meets/exceeds moderate threshold "
            f"({cfg.moderate_wind_kmh} km/h)."
        )
    else:
        factors.append(f"Observed wind {obs.wind_speed_kmh} km/h is within normal range.")

    # 3. Severe WMO weather code
    if obs.weather_code is not None and obs.weather_code in cfg.severe_weather_codes:
        score += Decimal("0.15")
        factors.append(f"Observed WMO weather code {obs.weather_code} indicates severe precipitation/storm.")

    # 4. Short-term forecast peak rainfall (kept distinct from observations)
    if forecast_peak_rain is not None:
        if forecast_peak_rain >= cfg.high_rain_mm:
            score += Decimal("0.20")
            factors.append(
                f"Forecast peak rainfall {forecast_peak_rain} mm/h indicates elevated near-term weather risk."
            )
        elif forecast_peak_rain >= cfg.moderate_rain_mm:
            score += Decimal("0.10")
            factors.append(
                f"Forecast peak rainfall {forecast_peak_rain} mm/h indicates moderate near-term rainfall."
            )

    clamped_score = min(Decimal("1.00"), score).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if clamped_score >= Decimal("0.60"):
        risk_level = "high"
    elif clamped_score >= Decimal("0.25"):
        risk_level = "moderate"
    else:
        risk_level = "low"

    return WeatherRiskAssessment(
        region_name=snapshot.region_name,
        risk_level=risk_level,
        risk_score=clamped_score,
        contributing_factors=factors,
        observed_metrics=observed_metrics,
        forecast_peak_rain_mm=forecast_peak_rain,
        provenance=DataSourceType.WEATHER_DERIVED_RISK,
    )
