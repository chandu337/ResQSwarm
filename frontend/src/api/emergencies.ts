/** API helpers for health, emergencies, and road segments. */

import type { HealthResponse } from "../types/api";
import type { Emergency, RoadSegment } from "../types/domain";
import { apiRequest } from "./client";

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/v1/health", { signal });
}

export function fetchEmergencies(signal?: AbortSignal): Promise<Emergency[]> {
  return apiRequest<Emergency[]>("/api/v1/emergencies", { signal });
}

export function fetchRoadSegments(signal?: AbortSignal): Promise<RoadSegment[]> {
  return apiRequest<RoadSegment[]>("/api/v1/roads", { signal });
}
