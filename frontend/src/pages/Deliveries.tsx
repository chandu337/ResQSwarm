/** Delivery Tracking page enforcing backend verified-completion lifecycle rules. */

import { useState } from "react";
import type { ResQSwarmState } from "../hooks/useResQData";
import type { DeliveryTrackingUpdateRequest } from "../types/api";
import type { DeliveryOrder, DeliveryTrackingStage } from "../types/domain";
import { formatUtcTimestamp } from "../utils/formatters";
import { EmptyState, ErrorBanner } from "../components/common/FeedbackStates";
import { ProvenanceBadge } from "../components/common/ProvenanceBadge";
import { StatusBadge } from "../components/common/StatusBadge";

interface DeliveriesProps {
  data: ResQSwarmState;
  readOnly?: boolean;
  onAdvanceTracking: (
    deliveryId: string,
    payload: DeliveryTrackingUpdateRequest
  ) => Promise<DeliveryOrder>;
}

export function Deliveries({
  data,
  readOnly = false,
  onAdvanceTracking,
}: DeliveriesProps) {
  const [verifiedChecks, setVerifiedChecks] = useState<Record<string, boolean>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const requestMap = new Map(data.reliefRequests.map((r) => [r.id, r]));
  const supplierMap = new Map(data.suppliers.map((s) => [s.id, s]));
  const vehicleMap = new Map(data.vehicles.map((v) => [v.id, v]));

  const handleTransition = async (
    deliveryId: string,
    targetStage: DeliveryTrackingStage,
    verifiedCompletion = false,
    reason?: string
  ) => {
    setError(null);
    setStatusMessage(null);
    setBusyId(deliveryId);
    try {
      const updated = await onAdvanceTracking(deliveryId, {
        target_stage: targetStage,
        verified_completion: verifiedCompletion,
        reason,
      });
      setStatusMessage(
        `Delivery ${updated.id.slice(0, 8)}... updated to '${updated.status.toUpperCase()}' (${updated.progress_pct}%).`
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update delivery tracking stage."
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Delivery Tracking</h2>
          <p className="text-sm text-slate-400">
            Track coordinated relief dispatches and submit explicit lifecycle transitions
            (completion requires verified confirmation).
          </p>
        </div>
        <ProvenanceBadge source="simulated_demo_data" />
      </div>

      {error && <ErrorBanner title="Tracking Update Rejected" message={error} />}
      {statusMessage && (
        <div
          role="status"
          aria-live="polite"
          className="rounded-xl border border-emerald-500/40 bg-emerald-950/40 px-4 py-3 text-xs text-emerald-200"
        >
          {statusMessage}
        </div>
      )}

      {data.deliveries.length === 0 ? (
        <EmptyState
          title="No Delivery Orders"
          description="Delivery orders are created when the Relief Coordination Agent validates a feasible dispatch plan."
        />
      ) : (
        <div className="space-y-4">
          {data.deliveries.map((del) => {
            const req = requestMap.get(del.request_id);
            const sup = supplierMap.get(del.supplier_id);
            const veh = vehicleMap.get(del.vehicle_id);
            const isTerminal =
              del.status === "delivered" || del.status === "cancelled";
            const verifiedChecked = Boolean(verifiedChecks[del.id]);

            return (
              <article
                key={del.id}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-bold text-white">
                        {req?.destination_name ?? "Relief Destination"}
                      </h3>
                      <StatusBadge value={del.status} />
                      {del.status === "scheduled" && (
                        <span className="text-[11px] text-slate-400">
                          (Coordinated &amp; scheduled — awaiting physical completion)
                        </span>
                      )}
                    </div>
                    <p className="mt-1 font-mono text-xs text-slate-400">
                      Delivery ID: {del.id}
                    </p>
                  </div>

                  <p className="text-xs text-slate-400">
                    Created: {formatUtcTimestamp(del.created_at)}
                  </p>
                </div>

                <div className="mt-4 grid gap-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3.5 text-xs sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <span className="text-slate-400">Origin Supplier</span>
                    <p className="font-semibold text-white">
                      {sup?.name ?? del.supplier_id}
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Assigned Vehicle</span>
                    <p className="font-semibold text-white">
                      {veh?.callsign ?? del.vehicle_id}
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Route Distance / ETA</span>
                    <p className="font-semibold text-white">
                      {del.total_distance_km} km · ~{del.estimated_minutes} min
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Progress</span>
                    <p className="font-semibold text-cyan-300">{del.progress_pct}%</p>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  {del.items.map((item) => (
                    <span
                      key={item.item_id}
                      className="rounded-md border border-slate-700 bg-slate-950/70 px-2.5 py-1 text-xs text-slate-200"
                    >
                      {item.name} ({item.sku}): <strong>{item.quantity}</strong> ·{" "}
                      {item.total_weight_kg} kg
                    </span>
                  ))}
                </div>

                <p className="mt-3 text-[11px] text-slate-400">{del.safety_disclaimer}</p>

                {!isTerminal && !readOnly && (
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-3">
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={busyId === del.id}
                        onClick={() =>
                          void handleTransition(del.id, "vehicle_dispatched")
                        }
                        className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-cyan-400 disabled:opacity-50"
                      >
                        Mark Dispatched
                      </button>
                      <button
                        type="button"
                        disabled={busyId === del.id}
                        onClick={() => void handleTransition(del.id, "in_transit")}
                        className="rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/20 focus-visible:outline-2 focus-visible:outline-cyan-400 disabled:opacity-50"
                      >
                        Mark In Transit
                      </button>
                      <button
                        type="button"
                        disabled={busyId === del.id}
                        onClick={() =>
                          void handleTransition(
                            del.id,
                            "failed",
                            false,
                            "Reported delivery failure by operator"
                          )
                        }
                        className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-500/20 focus-visible:outline-2 focus-visible:outline-cyan-400 disabled:opacity-50"
                      >
                        Mark Failed
                      </button>
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                      <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-slate-300">
                        <input
                          type="checkbox"
                          checked={verifiedChecked}
                          onChange={(e) =>
                            setVerifiedChecks((prev) => ({
                              ...prev,
                              [del.id]: e.target.checked,
                            }))
                          }
                          className="accent-emerald-400"
                        />
                        <span>Verified physical completion</span>
                      </label>
                      <button
                        type="button"
                        disabled={busyId === del.id || !verifiedChecked}
                        onClick={() =>
                          void handleTransition(del.id, "completed", true)
                        }
                        className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-bold text-slate-950 hover:bg-emerald-400 focus-visible:outline-2 focus-visible:outline-emerald-300 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        Confirm Completed
                      </button>
                    </div>
                  </div>
                )}

                {!isTerminal && readOnly && (
                  <p className="mt-4 border-t border-slate-800 pt-3 text-xs text-slate-400">
                    Read-only public demo — dispatch lifecycle actions require Firebase operator sign-in.
                  </p>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
