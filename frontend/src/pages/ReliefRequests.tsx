/** Relief Request management page with accessible creation form and swarm trigger. */

import { useMemo, useState, type FormEvent } from "react";
import { Cpu, PlusCircle } from "lucide-react";
import type { ResQSwarmState } from "../hooks/useResQData";
import type { CreateReliefRequestInput } from "../types/api";
import type { ReliefRequest, UrgencyLevel } from "../types/domain";
import { formatUtcTimestamp } from "../utils/formatters";
import { EmptyState, ErrorBanner } from "../components/common/FeedbackStates";
import { ProvenanceBadge } from "../components/common/ProvenanceBadge";
import { StatusBadge } from "../components/common/StatusBadge";

interface VillageOption {
  name: string;
  nodeId: string;
  latitude: number;
  longitude: number;
}

interface ReliefRequestsProps {
  data: ResQSwarmState;
  readOnly?: boolean;
  onCreateRequest: (payload: CreateReliefRequestInput) => Promise<ReliefRequest>;
  onSelectForCoordination: (request: ReliefRequest) => void;
}

export function ReliefRequests({
  data,
  readOnly = false,
  onCreateRequest,
  onSelectForCoordination,
}: ReliefRequestsProps) {
  const emergency = data.emergencies[0] ?? null;

  const villageOptions: VillageOption[] = useMemo(() => {
    const nodeByName = new Map<string, { nodeId: string; lat: number; lng: number }>();
    for (const seg of data.roads) {
      if (seg.from_location.name) {
        nodeByName.set(seg.from_location.name, {
          nodeId: seg.from_node_id,
          lat: seg.from_location.latitude,
          lng: seg.from_location.longitude,
        });
      }
      if (seg.to_location.name) {
        nodeByName.set(seg.to_location.name, {
          nodeId: seg.to_node_id,
          lat: seg.to_location.latitude,
          lng: seg.to_location.longitude,
        });
      }
    }

    if (!emergency) {
      return [];
    }

    return emergency.affected_locations
      .map((loc) => {
        const label = loc.name ?? "Affected Village";
        const matched = nodeByName.get(label);
        if (!matched) {
          return null;
        }
        return {
          name: label,
          nodeId: matched.nodeId,
          latitude: loc.latitude,
          longitude: loc.longitude,
        };
      })
      .filter((item): item is VillageOption => item !== null);
  }, [data.roads, emergency]);

  const [requesterName, setRequesterName] = useState("Field Relief Coordinator");
  const [selectedNodeId, setSelectedNodeId] = useState("");
  const [urgency, setUrgency] = useState<UrgencyLevel>("high");
  const [notes, setNotes] = useState("");
  const [quantities, setQuantities] = useState<Record<string, number>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const activeNodeId =
    selectedNodeId || villageOptions[0]?.nodeId || "";

  const handleQuantityChange = (sku: string, raw: string) => {
    const parsed = Number.parseInt(raw, 10);
    setQuantities((prev) => ({
      ...prev,
      [sku]: Number.isNaN(parsed) || parsed < 0 ? 0 : parsed,
    }));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSubmitSuccess(null);

    if (!emergency) {
      setFormError("No active emergency record available from backend.");
      return;
    }

    const village = villageOptions.find((v) => v.nodeId === activeNodeId);
    if (!village) {
      setFormError("Please select a valid affected village.");
      return;
    }

    if (requesterName.trim().length < 2) {
      setFormError("Requester name must be at least 2 characters.");
      return;
    }

    const requestedItems = data.inventory.items
      .map((item) => ({
        sku: item.sku,
        quantity: quantities[item.sku] ?? 0,
      }))
      .filter((line) => line.quantity > 0);

    if (requestedItems.length === 0) {
      setFormError("Enter a positive quantity for at least one supply item.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await onCreateRequest({
        emergency_id: emergency.id,
        requester_name: requesterName.trim(),
        destination_name: village.name,
        destination: {
          latitude: village.latitude,
          longitude: village.longitude,
          name: village.name,
        },
        destination_node_id: village.nodeId,
        urgency,
        items: requestedItems,
        notes: notes.trim(),
      });
      setSubmitSuccess(
        `Relief request created for ${created.destination_name} (${created.urgency.toUpperCase()}).`
      );
      setQuantities({});
      setNotes("");
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Failed to create relief request."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-white">Relief Requests</h2>
        <p className="text-sm text-slate-400">
          Submit new emergency supply requests and trigger the six-agent swarm
          coordination pipeline.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Create Form (hidden in Read-Only Public Demo) */}
        <section
          aria-labelledby="create-request-heading"
          className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2"
        >
          <div className="flex items-center justify-between">
            <h3 id="create-request-heading" className="text-base font-semibold text-white">
              {readOnly ? "Read-Only Demo Access" : "New Relief Request"}
            </h3>
            <PlusCircle className="h-4 w-4 text-cyan-400" aria-hidden="true" />
          </div>

          {readOnly ? (
            <div className="mt-4 rounded-lg border border-cyan-500/30 bg-cyan-950/30 p-4 text-xs leading-relaxed text-slate-200">
              <p className="font-semibold text-cyan-200">
                Public Demo Mode — Submissions Disabled
              </p>
              <p className="mt-1.5 text-slate-300">
                Creating relief requests, reserving depot inventory, and running the
                six-agent coordination workflow require Firebase Operator Sign-In.
              </p>
            </div>
          ) : (
            <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4" noValidate>
            {formError && <ErrorBanner title="Validation Error" message={formError} />}
            {submitSuccess && (
              <div
                role="status"
                aria-live="polite"
                className="rounded-lg border border-emerald-500/40 bg-emerald-950/40 p-3 text-xs text-emerald-200"
              >
                {submitSuccess}
              </div>
            )}

            <div>
              <label
                htmlFor="req-village"
                className="block text-xs font-medium text-slate-300"
              >
                Affected Village
              </label>
              <select
                id="req-village"
                value={activeNodeId}
                onChange={(e) => setSelectedNodeId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
              >
                {villageOptions.map((v) => (
                  <option key={v.nodeId} value={v.nodeId}>
                    {v.name} ({v.nodeId})
                  </option>
                ))}
              </select>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="req-urgency"
                  className="block text-xs font-medium text-slate-300"
                >
                  Urgency Level
                </label>
                <select
                  id="req-urgency"
                  value={urgency}
                  onChange={(e) => setUrgency(e.target.value as UrgencyLevel)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
                >
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="req-requester"
                  className="block text-xs font-medium text-slate-300"
                >
                  Requester Name
                </label>
                <input
                  id="req-requester"
                  type="text"
                  value={requesterName}
                  onChange={(e) => setRequesterName(e.target.value)}
                  required
                  minLength={2}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
            </div>

            <fieldset className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <legend className="px-1 text-xs font-semibold text-slate-300">
                Required Supply Items
              </legend>
              {data.inventory.items.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-3 text-xs"
                >
                  <label htmlFor={`qty-${item.sku}`} className="text-slate-200">
                    {item.name}{" "}
                    <span className="text-slate-400">({item.sku})</span>
                  </label>
                  <input
                    id={`qty-${item.sku}`}
                    type="number"
                    min={0}
                    step={1}
                    value={quantities[item.sku] ?? 0}
                    onChange={(e) => handleQuantityChange(item.sku, e.target.value)}
                    className="w-20 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-right text-sm text-white focus:border-cyan-400 focus:outline-none"
                  />
                </div>
              ))}
            </fieldset>

            <div>
              <label
                htmlFor="req-notes"
                className="block text-xs font-medium text-slate-300"
              >
                Access &amp; Situational Notes
              </label>
              <textarea
                id="req-notes"
                rows={2}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                maxLength={500}
                placeholder="Optional road access or shelter notes..."
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={submitting || villageOptions.length === 0}
              className="w-full rounded-lg bg-cyan-500 px-4 py-2.5 text-xs font-bold uppercase tracking-wide text-slate-950 transition hover:bg-cyan-400 focus-visible:outline-2 focus-visible:outline-cyan-300 disabled:opacity-60"
            >
              {submitting ? "Submitting Request..." : "Create Relief Request"}
            </button>
          </form>
          )}
        </section>

        {/* Existing Requests List */}
        <section
          aria-labelledby="requests-list-heading"
          className="space-y-3 lg:col-span-3"
        >
          <div className="flex items-center justify-between">
            <h3 id="requests-list-heading" className="text-base font-semibold text-white">
              Recorded Relief Requests ({data.reliefRequests.length})
            </h3>
            <ProvenanceBadge source="simulated_demo_data" />
          </div>

          {data.reliefRequests.length === 0 ? (
            <EmptyState
              title="No Relief Requests"
              description="Create a relief request using the form to begin coordination."
            />
          ) : (
            <div className="space-y-3">
              {data.reliefRequests.map((req) => (
                <article
                  key={req.id}
                  className="rounded-xl border border-slate-800 bg-slate-900/70 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h4 className="text-sm font-bold text-white">
                          {req.destination_name}
                        </h4>
                        <StatusBadge value={req.urgency} />
                        <StatusBadge value={req.status} />
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        {req.requester_name} · Node {req.destination_node_id} ·{" "}
                        {formatUtcTimestamp(req.created_at)}
                      </p>
                    </div>

                    {req.status === "pending" && !readOnly && (
                      <button
                        type="button"
                        onClick={() => onSelectForCoordination(req)}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-bold uppercase tracking-wide text-slate-950 transition hover:bg-cyan-400 focus-visible:outline-2 focus-visible:outline-cyan-300"
                      >
                        <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Coordinate Relief Swarm</span>
                      </button>
                    )}
                  </div>

                  <div className="mt-3 flex flex-wrap gap-2">
                    {req.items.map((item) => (
                      <span
                        key={item.item_id}
                        className="rounded-md border border-slate-700 bg-slate-950/70 px-2.5 py-1 text-xs text-slate-200"
                      >
                        {item.sku}: <strong>{item.quantity}</strong>
                      </span>
                    ))}
                  </div>

                  {req.notes && (
                    <p className="mt-2.5 text-xs text-slate-300">{req.notes}</p>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
