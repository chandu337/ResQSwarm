/** Leaflet + OpenStreetMap disaster map canvas with tile-error fallback. */

import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useState } from "react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from "react-leaflet";
import type { RouteOption } from "../../types/api";
import type {
  Emergency,
  RoadSegment,
  RoadStatus,
  Supplier,
  Vehicle,
} from "../../types/domain";
import { ProvenanceBadge } from "../common/ProvenanceBadge";
import { StatusBadge } from "../common/StatusBadge";

export interface MapLayerVisibility {
  villages: boolean;
  suppliers: boolean;
  vehicles: boolean;
  roads: boolean;
  selectedRoute: boolean;
  alternativeRoutes: boolean;
}

interface DisasterMapCanvasProps {
  emergencies: Emergency[];
  suppliers: Supplier[];
  vehicles: Vehicle[];
  roads: RoadSegment[];
  selectedRoute: RouteOption | null;
  alternativeRoutes: RouteOption[];
  layers: MapLayerVisibility;
}

const ROAD_COLORS: Record<RoadStatus, { color: string; weight: number; dash?: string }> = {
  open: { color: "#475569", weight: 3 },
  caution: { color: "#f59e0b", weight: 4, dash: "6 6" },
  high_risk: { color: "#f97316", weight: 4, dash: "8 4" },
  blocked: { color: "#ef4444", weight: 5, dash: "4 6" },
};

function MapBoundsFitter({ points }: { points: [number, number][] }) {
  const map = useMap();

  useEffect(() => {
    if (points.length < 2) {
      return;
    }
    const bounds = L.latLngBounds(points);
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [36, 36], maxZoom: 12 });
    }
  }, [map, points]);

  return null;
}

export function DisasterMapCanvas({
  emergencies,
  suppliers,
  vehicles,
  roads,
  selectedRoute,
  alternativeRoutes,
  layers,
}: DisasterMapCanvasProps) {
  const [tileFallback, setTileFallback] = useState(false);

  const centerLat = emergencies[0]?.epicenter.latitude ?? 14.27;
  const centerLng = emergencies[0]?.epicenter.longitude ?? 76.24;

  const affectedVillages = emergencies.flatMap((em) =>
    em.affected_locations.map((loc, idx) => ({
      key: `${em.id}-loc-${idx}`,
      emergencyTitle: em.title,
      severity: em.severity,
      location: loc,
      provenance: em.provenance,
    }))
  );

  const boundsPoints: [number, number][] =
    selectedRoute && selectedRoute.coordinates.length >= 2
      ? selectedRoute.coordinates.map((c) => [c.latitude, c.longitude])
      : [
          ...affectedVillages.map(
            (v): [number, number] => [v.location.latitude, v.location.longitude]
          ),
          ...suppliers.map(
            (s): [number, number] => [s.location.latitude, s.location.longitude]
          ),
          ...vehicles.map(
            (v): [number, number] => [
              v.current_location.latitude,
              v.current_location.longitude,
            ]
          ),
        ];

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
      {tileFallback && (
        <div
          role="status"
          className="border-b border-amber-500/40 bg-amber-950/70 px-4 py-2 text-xs text-amber-200"
        >
          OpenStreetMap tiles are unavailable in this environment. Displaying vector
          network coordinates, hazard segments, and planned routes over fallback canvas.
        </div>
      )}

      <div className="h-[460px] w-full bg-slate-950 sm:h-[540px]">
        <MapContainer
          center={[centerLat, centerLng]}
          zoom={11}
          scrollWheelZoom
          className="h-full w-full bg-slate-950"
        >
          <MapBoundsFitter points={boundsPoints} />
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            eventHandlers={{
              tileerror: () => setTileFallback(true),
            }}
          />

          {/* Road Network Segments */}
          {layers.roads &&
            roads.map((seg) => {
              const style = ROAD_COLORS[seg.status];
              return (
                <Polyline
                  key={seg.id}
                  positions={[
                    [seg.from_location.latitude, seg.from_location.longitude],
                    [seg.to_location.latitude, seg.to_location.longitude],
                  ]}
                  pathOptions={{
                    color: style.color,
                    weight: style.weight,
                    dashArray: style.dash,
                    opacity: seg.status === "blocked" ? 0.95 : 0.8,
                  }}
                >
                  <Popup>
                    <div className="space-y-1.5 text-slate-900">
                      <p className="font-bold">
                        {seg.code}: {seg.name}
                      </p>
                      <p className="text-xs">
                        Status: <strong>{seg.status.toUpperCase()}</strong> ·{" "}
                        {seg.distance_km} km
                      </p>
                      {seg.hazard_reason && (
                        <p className="text-xs text-red-700">{seg.hazard_reason}</p>
                      )}
                      <p className="text-[10px] uppercase tracking-wide text-slate-600">
                        Source: {seg.provenance.replace(/_/g, " ")}
                      </p>
                    </div>
                  </Popup>
                </Polyline>
              );
            })}

          {/* Alternative Feasible Routes */}
          {layers.alternativeRoutes &&
            alternativeRoutes.map((alt, index) => (
              <Polyline
                key={`alt-${index}-${alt.segment_codes.join("-")}`}
                positions={alt.coordinates.map((c) => [c.latitude, c.longitude])}
                pathOptions={{
                  color: "#38bdf8",
                  weight: 4,
                  dashArray: "10 6",
                  opacity: 0.85,
                }}
              >
                <Popup>
                  <div className="space-y-1 text-slate-900">
                    <p className="font-bold">Alternative Route #{index + 1}</p>
                    <p className="text-xs">{alt.segment_codes.join(" -> ")}</p>
                    <p className="text-xs">
                      {alt.total_distance_km} km · ~{alt.estimated_travel_minutes} min
                    </p>
                  </div>
                </Popup>
              </Polyline>
            ))}

          {/* Selected Optimal Feasible Route */}
          {layers.selectedRoute && selectedRoute && (
            <Polyline
              positions={selectedRoute.coordinates.map((c) => [c.latitude, c.longitude])}
              pathOptions={{
                color: selectedRoute.contains_high_risk ? "#fb923c" : "#10b981",
                weight: 6,
                opacity: 0.95,
              }}
            >
              <Popup>
                <div className="space-y-1 text-slate-900">
                  <p className="font-bold">Selected Optimal Route</p>
                  <p className="text-xs">{selectedRoute.segment_codes.join(" -> ")}</p>
                  <p className="text-xs">
                    {selectedRoute.total_distance_km} km · ~
                    {selectedRoute.estimated_travel_minutes} min
                  </p>
                  <p className="text-[10px] text-slate-600">
                    {selectedRoute.selection_reason}
                  </p>
                </div>
              </Popup>
            </Polyline>
          )}

          {/* Affected Villages */}
          {layers.villages &&
            affectedVillages.map((v) => (
              <CircleMarker
                key={v.key}
                center={[v.location.latitude, v.location.longitude]}
                radius={9}
                pathOptions={{
                  color: "#f43f5e",
                  fillColor: "#e11d48",
                  fillOpacity: 0.85,
                  weight: 2,
                }}
              >
                <Popup>
                  <div className="space-y-1 text-slate-900">
                    <p className="font-bold">{v.location.name ?? "Affected Village"}</p>
                    <p className="text-xs">Region: {v.location.region ?? "Affected Zone"}</p>
                    <p className="text-xs">Severity: {v.severity}/5</p>
                    <p className="text-[10px] uppercase text-slate-600">
                      DEMONSTRATION DATA
                    </p>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {/* Regional Suppliers */}
          {layers.suppliers &&
            suppliers.map((sup) => (
              <CircleMarker
                key={sup.id}
                center={[sup.location.latitude, sup.location.longitude]}
                radius={9}
                pathOptions={{
                  color: "#34d399",
                  fillColor: "#059669",
                  fillOpacity: 0.9,
                  weight: 2,
                }}
              >
                <Popup>
                  <div className="space-y-1 text-slate-900">
                    <p className="font-bold">{sup.name}</p>
                    <p className="text-xs">
                      Node {sup.node_id} · Status: {sup.status.toUpperCase()}
                    </p>
                    <p className="text-[10px] uppercase text-slate-600">
                      DEMONSTRATION DATA
                    </p>
                  </div>
                </Popup>
              </CircleMarker>
            ))}

          {/* Simulated Vehicle Locations */}
          {layers.vehicles &&
            vehicles.map((veh) => (
              <CircleMarker
                key={veh.id}
                center={[
                  veh.current_location.latitude + 0.004,
                  veh.current_location.longitude + 0.004,
                ]}
                radius={7}
                pathOptions={{
                  color: "#22d3ee",
                  fillColor: "#0891b2",
                  fillOpacity: 0.95,
                  weight: 2,
                }}
              >
                <Popup>
                  <div className="space-y-1 text-slate-900">
                    <p className="font-bold">{veh.callsign}</p>
                    <p className="text-xs">
                      {veh.vehicle_type} · {veh.status.toUpperCase()}
                    </p>
                    <p className="text-xs">
                      Capacity: {veh.max_weight_kg} kg / {veh.max_volume_m3} m³
                    </p>
                    <p className="text-[10px] font-semibold uppercase text-cyan-800">
                      SIMULATED VEHICLE LOCATION (NOT LIVE GPS)
                    </p>
                  </div>
                </Popup>
              </CircleMarker>
            ))}
        </MapContainer>
      </div>

      {/* Provenance & Legend Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 bg-slate-900/95 px-4 py-3 text-xs">
        <div className="flex flex-wrap items-center gap-4 text-slate-300">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3 w-3 rounded-full bg-rose-600" /> Affected Village
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3 w-3 rounded-full bg-emerald-600" /> Supplier Depot
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3 w-3 rounded-full bg-cyan-500" /> Simulated Vehicle
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1 w-4 bg-rose-500" /> Blocked Road
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1 w-4 bg-orange-500" /> High-Risk
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1 w-4 bg-amber-500" /> Caution
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1 w-4 bg-emerald-500" /> Selected Route
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1 w-4 bg-sky-400" /> Alternative Route
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <ProvenanceBadge source="simulated_demo_data" />
          <ProvenanceBadge source="verified_road_closure" />
          <ProvenanceBadge source="weather_derived_risk" />
          <ProvenanceBadge
            source="simulated_demo_data"
            customLabel="SIMULATED VEHICLE LOCATION"
          />
        </div>
      </div>

      {/* Road Segment Status Strip */}
      <div className="grid gap-2 border-t border-slate-800 bg-slate-950/60 p-4 sm:grid-cols-2 lg:grid-cols-4">
        {roads
          .filter((r) => r.status !== "open")
          .map((seg) => (
            <div
              key={seg.id}
              className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-white">
                  {seg.code} · {seg.name}
                </span>
                <StatusBadge value={seg.status} />
              </div>
              {seg.hazard_reason && (
                <p className="mt-1 text-[11px] text-slate-400">{seg.hazard_reason}</p>
              )}
              <div className="mt-1.5">
                <ProvenanceBadge source={seg.provenance} />
              </div>
            </div>
          ))}
      </div>
      <p className="border-t border-slate-800 bg-slate-950 px-4 py-2 text-[11px] text-slate-400">
        Demonstration map coordinates depict fictional Riverbend Valley geography for
        simulation purposes and do not represent verified real-world emergency locations.
      </p>
    </div>
  );
}
