/** Public read-only demonstration snapshot API helper (no auth required). */

import type { PublicDemoSnapshotResponse } from "../types/api";
import { apiRequest } from "./client";

export function fetchPublicDemoSnapshot(
  signal?: AbortSignal
): Promise<PublicDemoSnapshotResponse> {
  return apiRequest<PublicDemoSnapshotResponse>("/api/v1/public-demo/snapshot", {
    signal,
  });
}
