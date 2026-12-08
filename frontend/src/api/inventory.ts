/** API helpers for suppliers and inventory stock. */

import type { InventoryCatalogResponse } from "../types/api";
import type { Supplier } from "../types/domain";
import { apiRequest } from "./client";

export function fetchSuppliers(signal?: AbortSignal): Promise<Supplier[]> {
  return apiRequest<Supplier[]>("/api/v1/suppliers", { signal });
}

export function fetchInventoryCatalog(
  signal?: AbortSignal
): Promise<InventoryCatalogResponse> {
  return apiRequest<InventoryCatalogResponse>("/api/v1/inventory", { signal });
}
