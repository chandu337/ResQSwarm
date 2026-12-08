/** API helpers for fleet vehicles. */

import type { Vehicle } from "../types/domain";
import { apiRequest } from "./client";

export function fetchVehicles(signal?: AbortSignal): Promise<Vehicle[]> {
  return apiRequest<Vehicle[]>("/api/v1/vehicles", { signal });
}
