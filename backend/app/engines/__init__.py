"""Deterministic business engines and integration contracts."""

from app.engines.contracts import (
    AllocatedLineItem,
    AllocationPlan,
    FleetMatchResult,
    FulfilmentStatus,
    ItemAvailabilitySummary,
    ReservationResult,
    ReservationStatus,
    RouteOption,
    RoutePenaltyConfig,
    RoutePlanResult,
    SupplierAllocation,
    UnfulfilledItemSummary,
    VehicleCandidateEvaluation,
    WeatherForecastPoint,
    WeatherObservation,
    WeatherRiskAssessment,
    WeatherRiskThresholds,
    WeatherSnapshot,
)
from app.engines.fleet_engine import match_fleet_vehicle
from app.engines.geo import haversine_km
from app.engines.inventory_engine import plan_allocation, reserve_allocation_plan
from app.engines.route_engine import find_hazard_aware_routes
from app.engines.weather_risk_engine import assess_weather_risk

__all__ = [
    "AllocatedLineItem",
    "AllocationPlan",
    "FleetMatchResult",
    "FulfilmentStatus",
    "ItemAvailabilitySummary",
    "ReservationResult",
    "ReservationStatus",
    "RouteOption",
    "RoutePenaltyConfig",
    "RoutePlanResult",
    "SupplierAllocation",
    "UnfulfilledItemSummary",
    "VehicleCandidateEvaluation",
    "WeatherForecastPoint",
    "WeatherObservation",
    "WeatherRiskAssessment",
    "WeatherRiskThresholds",
    "WeatherSnapshot",
    "assess_weather_risk",
    "find_hazard_aware_routes",
    "haversine_km",
    "match_fleet_vehicle",
    "plan_allocation",
    "reserve_allocation_plan",
]
