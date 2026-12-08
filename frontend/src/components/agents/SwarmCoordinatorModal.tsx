/** Confirmation and live result modal for executing the 6-agent relief swarm. */

import { useState } from "react";
import { Cpu, Loader2, ShieldAlert, ShieldCheck, X } from "lucide-react";
import type { CoordinationRunResult } from "../../types/api";
import type { ReliefRequest } from "../../types/domain";
import { ErrorBanner } from "../common/FeedbackStates";
import { StatusBadge } from "../common/StatusBadge";

interface SwarmCoordinatorModalProps {
  request: ReliefRequest;
  idempotencyKey: string;
  isSubmitting: boolean;
  onConfirm: (requestId: string) => Promise<CoordinationRunResult>;
  onClose: () => void;
  onViewAgentActivity: () => void;
  onViewMap: () => void;
}

export function SwarmCoordinatorModal({
  request,
  idempotencyKey,
  isSubmitting,
  onConfirm,
  onClose,
  onViewAgentActivity,
  onViewMap,
}: SwarmCoordinatorModalProps) {
  const [result, setResult] = useState<CoordinationRunResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleExecute = async () => {
    setError(null);
    try {
      const outcome = await onConfirm(request.id);
      setResult(outcome);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to coordinate relief swarm."
      );
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="swarm-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
    >
      <div className="w-full max-w-2xl rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <Cpu className="h-5 w-5 text-cyan-400" aria-hidden="true" />
            <h2 id="swarm-modal-title" className="text-base font-bold text-white">
              Coordinate Relief Swarm
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close coordination dialog"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white focus-visible:outline-2 focus-visible:outline-cyan-400"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[75vh] space-y-4 overflow-y-auto p-6">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-semibold text-white">
                {request.destination_name}
              </p>
              <div className="flex items-center gap-2">
                <StatusBadge value={request.urgency} />
                <StatusBadge value={request.status} />
              </div>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Requester: {request.requester_name} · Node {request.destination_node_id}
            </p>
            <ul className="mt-3 flex flex-wrap gap-2">
              {request.items.map((item) => (
                <li
                  key={item.item_id}
                  className="rounded-md border border-slate-700 bg-slate-800/80 px-2.5 py-1 text-xs text-slate-200"
                >
                  {item.sku}: <span className="font-semibold">{item.quantity}</span>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-[11px] font-mono text-slate-400">
              Idempotency-Key: <span className="text-cyan-300">{idempotencyKey}</span>
            </p>
          </div>

          {error && <ErrorBanner title="Coordination Request Failed" message={error} />}

          {result && (
            <div
              role="status"
              aria-live="polite"
              className={`rounded-xl border p-4 ${
                result.success
                  ? "border-emerald-500/40 bg-emerald-950/30"
                  : "border-rose-500/40 bg-rose-950/30"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {result.success ? (
                    <ShieldCheck className="h-5 w-5 text-emerald-400" aria-hidden="true" />
                  ) : (
                    <ShieldAlert className="h-5 w-5 text-rose-400" aria-hidden="true" />
                  )}
                  <span className="text-sm font-bold text-white">
                    {result.success
                      ? "Coordination Completed & Delivery Scheduled"
                      : `Coordination ${result.workflow_state.toUpperCase()}`}
                  </span>
                </div>
                <StatusBadge value={result.workflow_state} />
              </div>

              {result.reused_from_idempotency && (
                <p className="mt-2 rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1.5 text-xs text-cyan-200">
                  Idempotent replay: returned existing run {result.run_id} without
                  duplicating reservations or delivery orders.
                </p>
              )}

              {result.failure_reason && (
                <p className="mt-2 text-xs text-rose-200">{result.failure_reason}</p>
              )}

              {result.delivery_order && (
                <div className="mt-3 grid gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-300 sm:grid-cols-3">
                  <div>
                    <span className="text-slate-400">Delivery ID</span>
                    <p className="font-mono text-slate-100">
                      {result.delivery_order.id.slice(0, 8)}...
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Planned Distance</span>
                    <p className="font-semibold text-white">
                      {result.delivery_order.total_distance_km} km
                    </p>
                  </div>
                  <div>
                    <span className="text-slate-400">Estimated Transit</span>
                    <p className="font-semibold text-white">
                      {result.delivery_order.estimated_minutes} min
                    </p>
                  </div>
                </div>
              )}

              <div className="mt-3 space-y-1.5">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Recorded Agent Decisions ({result.traces.length})
                </p>
                {result.traces.map((trace) => (
                  <div
                    key={trace.id}
                    className="flex flex-col gap-1 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-100">
                        #{trace.sequence} {trace.agent_name}
                      </span>
                      <StatusBadge value={trace.status} />
                    </div>
                    <p className="text-slate-300">{trace.decision_summary}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2.5 border-t border-slate-800 px-6 py-4">
          {result ? (
            <>
              <button
                type="button"
                onClick={onViewMap}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-cyan-400"
              >
                Inspect on Disaster Map
              </button>
              <button
                type="button"
                onClick={onViewAgentActivity}
                className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-cyan-400 focus-visible:outline-2 focus-visible:outline-cyan-300"
              >
                Open AI Agent Activity
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                onClick={onClose}
                disabled={isSubmitting}
                className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-cyan-400"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void handleExecute()}
                disabled={isSubmitting}
                className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-bold uppercase tracking-wide text-slate-950 hover:bg-cyan-400 focus-visible:outline-2 focus-visible:outline-cyan-300 disabled:opacity-60"
              >
                {isSubmitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                <span>{isSubmitting ? "Coordinating..." : "Coordinate Relief Swarm"}</span>
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
