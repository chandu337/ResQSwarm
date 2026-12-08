/** API helpers for emergency relief requests. */

import type { CreateReliefRequestInput } from "../types/api";
import type { ReliefRequest } from "../types/domain";
import { apiRequest } from "./client";

export function fetchReliefRequests(signal?: AbortSignal): Promise<ReliefRequest[]> {
  return apiRequest<ReliefRequest[]>("/api/v1/relief-requests", { signal });
}

export function createReliefRequest(
  payload: CreateReliefRequestInput
): Promise<ReliefRequest> {
  return apiRequest<ReliefRequest>("/api/v1/relief-requests", {
    method: "POST",
    body: payload,
  });
}
