/** API helpers for delivery orders and tracking transitions. */

import type { DeliveryTrackingUpdateRequest } from "../types/api";
import type { DeliveryOrder } from "../types/domain";
import { apiRequest } from "./client";

export function fetchDeliveries(signal?: AbortSignal): Promise<DeliveryOrder[]> {
  return apiRequest<DeliveryOrder[]>("/api/v1/deliveries", { signal });
}

export function updateDeliveryTracking(
  deliveryId: string,
  payload: DeliveryTrackingUpdateRequest
): Promise<DeliveryOrder> {
  return apiRequest<DeliveryOrder>(`/api/v1/deliveries/${deliveryId}/tracking`, {
    method: "PATCH",
    body: payload,
  });
}
