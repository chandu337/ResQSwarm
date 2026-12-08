/** Read-only Fleet Management view with simulated vehicle telemetry labels. */

import { Droplets, MapPin, Truck } from "lucide-react";
import type { ResQSwarmState } from "../hooks/useResQData";
import { EmptyState } from "../components/common/FeedbackStates";
import { ProvenanceBadge } from "../components/common/ProvenanceBadge";
import { StatusBadge } from "../components/common/StatusBadge";

export function Fleet({ data }: { data: ResQSwarmState }) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Fleet Management</h2>
          <p className="text-sm text-slate-400">
            Vehicle availability, payload limits, flood-clearance ratings, and assigned
            orders.
          </p>
        </div>
        <ProvenanceBadge
          source="simulated_demo_data"
          customLabel="SIMULATED VEHICLE LOCATION (NOT LIVE GPS)"
        />
      </div>

      {data.vehicles.length === 0 ? (
        <EmptyState
          title="No Fleet Vehicles"
          description="No transport assets were returned by the backend."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {data.vehicles.map((veh) => (
            <article
              key={veh.id}
              className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-5"
            >
              <div className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <Truck className="h-5 w-5 text-cyan-400" aria-hidden="true" />
                    <div>
                      <h3 className="text-base font-bold text-white">{veh.callsign}</h3>
                      <p className="text-xs uppercase text-slate-400">
                        {veh.vehicle_type.replace(/_/g, " ")}
                      </p>
                    </div>
                  </div>
                  <StatusBadge value={veh.status} />
                </div>

                <dl className="grid grid-cols-2 gap-2 rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                  <div>
                    <dt className="text-slate-400">Max Payload</dt>
                    <dd className="font-semibold text-white">{veh.max_weight_kg} kg</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Max Volume</dt>
                    <dd className="font-semibold text-white">{veh.max_volume_m3} m³</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Home Region</dt>
                    <dd className="text-slate-200">{veh.home_region}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Flood Capable</dt>
                    <dd className="inline-flex items-center gap-1 font-semibold text-slate-100">
                      <Droplets
                        className={`h-3.5 w-3.5 ${
                          veh.flood_capable ? "text-cyan-400" : "text-slate-500"
                        }`}
                        aria-hidden="true"
                      />
                      <span>{veh.flood_capable ? "Yes" : "No"}</span>
                    </dd>
                  </div>
                </dl>

                <div className="flex items-start gap-2 text-xs text-slate-300">
                  <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" aria-hidden="true" />
                  <span>
                    Node <strong>{veh.current_node_id}</strong> (
                    {veh.current_location.latitude.toFixed(4)},{" "}
                    {veh.current_location.longitude.toFixed(4)})
                  </span>
                </div>

                {veh.assigned_delivery_id && (
                  <p className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1.5 text-xs text-cyan-200">
                    Assigned Delivery:{" "}
                    <span className="font-mono">{veh.assigned_delivery_id}</span>
                  </p>
                )}
              </div>

              <div className="mt-4">
                <ProvenanceBadge
                  source={veh.provenance}
                  customLabel="SIMULATED VEHICLE LOCATION"
                />
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
