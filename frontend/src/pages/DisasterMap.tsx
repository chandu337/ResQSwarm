/** Interactive Disaster Map page integrating Leaflet, layers, and route warnings. */

import { useState } from "react";
import { AlertTriangle, ShieldAlert } from "lucide-react";
import type { ResQSwarmState } from "../hooks/useResQData";
import {
  DisasterMapCanvas,
  type MapLayerVisibility,
} from "../components/map/DisasterMapCanvas";
import { ProvenanceBadge } from "../components/common/ProvenanceBadge";
import { StatusBadge } from "../components/common/StatusBadge";

export function DisasterMap({ data }: { data: ResQSwarmState }) {
  const [layers, setLayers] = useState<MapLayerVisibility>({
    villages: true,
    suppliers: true,
    vehicles: true,
    roads: true,
    selectedRoute: true,
    alternativeRoutes: true,
  });

  const routing = data.activeRun?.routing ?? null;
  const selectedRoute = routing?.selected_route ?? null;
  const alternativeRoutes = routing?.alternative_routes ?? [];

  const toggleLayer = (key: keyof MapLayerVisibility) => {
    setLayers((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">Interactive Disaster Map</h2>
          <p className="text-sm text-slate-400">
            Regional road network, verified closures, hazard segments, depots, simulated
            vehicles, and A* optimised relief routes.
          </p>
        </div>

        <fieldset className="flex flex-wrap gap-2 rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs">
          <legend className="sr-only">Map Layer Visibility</legend>
          {(
            [
              ["villages", "Villages"],
              ["suppliers", "Suppliers"],
              ["vehicles", "Vehicles"],
              ["roads", "Roads"],
              ["selectedRoute", "Selected Route"],
              ["alternativeRoutes", "Alternatives"],
            ] as const
          ).map(([key, label]) => (
            <label
              key={key}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-slate-200 hover:bg-slate-800"
            >
              <input
                type="checkbox"
                checked={layers[key]}
                onChange={() => toggleLayer(key)}
                className="accent-cyan-400"
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
      </div>

      {routing && (
        <div
          role="region"
          aria-label="Route Optimisation Summary"
          className={`rounded-xl border p-4 text-xs ${
            selectedRoute?.contains_high_risk
              ? "border-orange-500/50 bg-orange-950/30 text-orange-100"
              : "border-emerald-500/40 bg-emerald-950/20 text-emerald-100"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {selectedRoute?.contains_high_risk ? (
                <AlertTriangle className="h-4 w-4 text-orange-400" aria-hidden="true" />
              ) : (
                <ShieldAlert className="h-4 w-4 text-emerald-400" aria-hidden="true" />
              )}
              <span className="font-bold">
                {selectedRoute
                  ? `Active Route: ${selectedRoute.segment_codes.join(" -> ")} (${selectedRoute.total_distance_km} km, ~${selectedRoute.estimated_travel_minutes} min)`
                  : "No Feasible Route Selected"}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <StatusBadge value={routing.risk_level} label={`RISK: ${routing.risk_level.toUpperCase()}`} />
              <ProvenanceBadge source="verified_road_closure" />
            </div>
          </div>

          {selectedRoute?.contains_high_risk && (
            <p className="mt-2 font-semibold text-orange-200">
              WARNING: Selected route traverses a HIGH-RISK segment. Use extreme caution and
              verify field clearance.
            </p>
          )}
          <p className="mt-1.5 text-slate-200">{routing.route_plan.selection_reason}</p>
          <p className="mt-1 text-[11px] text-slate-400">{routing.safety_disclaimer}</p>
        </div>
      )}

      <DisasterMapCanvas
        emergencies={data.emergencies}
        suppliers={data.suppliers}
        vehicles={data.vehicles}
        roads={data.roads}
        selectedRoute={selectedRoute}
        alternativeRoutes={alternativeRoutes}
        layers={layers}
      />
    </div>
  );
}
