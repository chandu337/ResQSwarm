/** Centralized state & data-fetching hook connecting the command centre to FastAPI. */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchAllAgentActivities,
  fetchCoordinationAgents,
  fetchCoordinationRun,
  fetchCoordinationRunActivities,
  triggerCoordinationRun,
} from "../api/coordination";
import { fetchDeliveries, updateDeliveryTracking } from "../api/deliveries";
import {
  fetchEmergencies,
  fetchHealth,
  fetchRoadSegments,
} from "../api/emergencies";
import { fetchInventoryCatalog, fetchSuppliers } from "../api/inventory";
import { createReliefRequest, fetchReliefRequests } from "../api/reliefRequests";
import { fetchVehicles } from "../api/vehicles";
import type {
  AgentDescriptor,
  CoordinationRunResult,
  CreateReliefRequestInput,
  DeliveryTrackingUpdateRequest,
  HealthResponse,
  InventoryCatalogResponse,
} from "../types/api";
import type {
  AgentActivity,
  DeliveryOrder,
  Emergency,
  ReliefRequest,
  RoadSegment,
  Supplier,
  Vehicle,
} from "../types/domain";
import { generateIdempotencyKey } from "../utils/formatters";

export interface ResQSwarmState {
  health: HealthResponse | null;
  connected: boolean;
  loading: boolean;
  refreshing: boolean;
  error: string | null;
  emergencies: Emergency[];
  reliefRequests: ReliefRequest[];
  suppliers: Supplier[];
  inventory: InventoryCatalogResponse;
  vehicles: Vehicle[];
  roads: RoadSegment[];
  deliveries: DeliveryOrder[];
  agentActivities: AgentActivity[];
  agentDescriptors: AgentDescriptor[];
  runsHistory: CoordinationRunResult[];
  activeRun: CoordinationRunResult | null;
  coordinatingRequestId: string | null;
}

export function useResQData() {
  const [state, setState] = useState<ResQSwarmState>({
    health: null,
    connected: false,
    loading: true,
    refreshing: false,
    error: null,
    emergencies: [],
    reliefRequests: [],
    suppliers: [],
    inventory: { items: [], stocks: [] },
    vehicles: [],
    roads: [],
    deliveries: [],
    agentActivities: [],
    agentDescriptors: [],
    runsHistory: [],
    activeRun: null,
    coordinatingRequestId: null,
  });

  // Stable idempotency key per logical pending request retry
  const pendingIdempotencyKeys = useRef<Record<string, string>>({});
  const abortControllerRef = useRef<AbortController | null>(null);

  const loadAll = useCallback(async (isInitial = false) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    setState((prev) => ({
      ...prev,
      loading: isInitial ? true : prev.loading,
      refreshing: !isInitial,
      error: null,
    }));

    try {
      const [
        health,
        emergencies,
        reliefRequests,
        suppliers,
        inventory,
        vehicles,
        roads,
        deliveries,
        agentActivities,
        agentDescriptors,
      ] = await Promise.all([
        fetchHealth(controller.signal),
        fetchEmergencies(controller.signal),
        fetchReliefRequests(controller.signal),
        fetchSuppliers(controller.signal),
        fetchInventoryCatalog(controller.signal),
        fetchVehicles(controller.signal),
        fetchRoadSegments(controller.signal),
        fetchDeliveries(controller.signal),
        fetchAllAgentActivities(controller.signal),
        fetchCoordinationAgents(controller.signal),
      ]);

      setState((prev) => ({
        ...prev,
        health,
        connected: health.status === "operational",
        loading: false,
        refreshing: false,
        error: null,
        emergencies,
        reliefRequests,
        suppliers,
        inventory,
        vehicles,
        roads,
        deliveries,
        agentActivities,
        agentDescriptors,
      }));
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      const message =
        err instanceof Error ? err.message : "Failed to load ResQSwarm backend data.";
      setState((prev) => ({
        ...prev,
        connected: false,
        loading: false,
        refreshing: false,
        error: message,
      }));
    }
  }, []);

  useEffect(() => {
    void loadAll(true);
    return () => {
      abortControllerRef.current?.abort();
    };
  }, [loadAll]);

  const getOrCreateIdempotencyKey = useCallback((requestId: string): string => {
    const existing = pendingIdempotencyKeys.current[requestId];
    if (existing) {
      return existing;
    }
    const created = generateIdempotencyKey(requestId);
    pendingIdempotencyKeys.current[requestId] = created;
    return created;
  }, []);

  const submitReliefRequest = useCallback(
    async (payload: CreateReliefRequestInput): Promise<ReliefRequest> => {
      const created = await createReliefRequest(payload);
      await loadAll(false);
      return created;
    },
    [loadAll]
  );

  const runCoordination = useCallback(
    async (requestId: string): Promise<CoordinationRunResult> => {
      const key = getOrCreateIdempotencyKey(requestId);
      setState((prev) => ({ ...prev, coordinatingRequestId: requestId }));

      try {
        const triggered = await triggerCoordinationRun(requestId, key);
        // Retrieve persisted run and ordered activities directly from backend endpoints
        const [fetchedRun, orderedActivities] = await Promise.all([
          fetchCoordinationRun(triggered.run_id),
          fetchCoordinationRunActivities(triggered.run_id),
        ]);
        const fullRun: CoordinationRunResult = {
          ...fetchedRun,
          reused_from_idempotency: triggered.reused_from_idempotency,
          traces: orderedActivities,
        };

        setState((prev) => {
          const withoutCurrent = prev.runsHistory.filter(
            (item) => item.run_id !== fullRun.run_id
          );
          return {
            ...prev,
            activeRun: fullRun,
            runsHistory: [fullRun, ...withoutCurrent],
            coordinatingRequestId: null,
          };
        });

        await loadAll(false);
        return fullRun;
      } catch (err) {
        setState((prev) => ({ ...prev, coordinatingRequestId: null }));
        throw err;
      }
    },
    [getOrCreateIdempotencyKey, loadAll]
  );

  const selectRun = useCallback(async (runId: string) => {
    const [fetchedRun, orderedActivities] = await Promise.all([
      fetchCoordinationRun(runId),
      fetchCoordinationRunActivities(runId),
    ]);
    const fullRun: CoordinationRunResult = {
      ...fetchedRun,
      traces: orderedActivities,
    };
    setState((prev) => ({ ...prev, activeRun: fullRun }));
  }, []);

  const advanceDelivery = useCallback(
    async (deliveryId: string, update: DeliveryTrackingUpdateRequest) => {
      const updated = await updateDeliveryTracking(deliveryId, update);
      await loadAll(false);
      return updated;
    },
    [loadAll]
  );

  return {
    state,
    refresh: () => loadAll(false),
    getOrCreateIdempotencyKey,
    submitReliefRequest,
    runCoordination,
    selectRun,
    advanceDelivery,
  };
}
