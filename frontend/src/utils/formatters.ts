/** Display and provenance formatting helpers (zero business logic duplication). */

import type { DataSourceType } from "../types/domain";

export const PROVENANCE_LABELS: Record<DataSourceType, string> = {
  simulated_demo_data: "DEMONSTRATION DATA",
  operator_reported_hazard: "OPERATOR-REPORTED HAZARD",
  verified_road_closure: "VERIFIED ROAD CLOSURE",
  weather_derived_risk: "WEATHER-DERIVED RISK",
  actual_weather_observation: "WEATHER OBSERVATION",
  weather_forecast: "WEATHER FORECAST",
};

export function formatUtcTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  }) + " UTC";
}

export function formatNumber(value: string | number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) {
    return String(value);
  }
  return num.toFixed(digits);
}

export function generateIdempotencyKey(requestId: string): string {
  const suffix =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID().slice(0, 8)
      : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
  return `coord-${requestId.slice(0, 8)}-${suffix}`;
}
