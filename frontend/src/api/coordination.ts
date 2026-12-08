/** API helpers for multi-agent coordination runs and agent activity traces. */

import type { AgentDescriptor, CoordinationRunResult } from "../types/api";
import type { AgentActivity } from "../types/domain";
import { apiRequest } from "./client";

export function fetchCoordinationAgents(
  signal?: AbortSignal
): Promise<AgentDescriptor[]> {
  return apiRequest<AgentDescriptor[]>("/api/v1/coordination/agents", { signal });
}

export function fetchAllAgentActivities(
  signal?: AbortSignal
): Promise<AgentActivity[]> {
  return apiRequest<AgentActivity[]>("/api/v1/agent-activities", { signal });
}

export function triggerCoordinationRun(
  requestId: string,
  idempotencyKey: string
): Promise<CoordinationRunResult> {
  return apiRequest<CoordinationRunResult>("/api/v1/coordination/runs", {
    method: "POST",
    body: { request_id: requestId },
    idempotencyKey,
  });
}

export function fetchCoordinationRun(
  runId: string,
  signal?: AbortSignal
): Promise<CoordinationRunResult> {
  return apiRequest<CoordinationRunResult>(`/api/v1/coordination/runs/${runId}`, {
    signal,
  });
}

export function fetchCoordinationRunActivities(
  runId: string,
  signal?: AbortSignal
): Promise<AgentActivity[]> {
  return apiRequest<AgentActivity[]>(
    `/api/v1/coordination/runs/${runId}/activities`,
    { signal }
  );
}
