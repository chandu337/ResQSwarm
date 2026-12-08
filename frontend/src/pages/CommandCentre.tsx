/** Command Centre overview dashboard using live FastAPI backend records. */

import {
  Activity,
  AlertTriangle,
  Boxes,
  CloudRain,
  Cpu,
  MapPin,
  Truck,
} from "lucide-react";
import type { ResQSwarmState } from "../hooks/useResQData";
import type { ReliefRequest } from "../types/domain";
import { formatUtcTimestamp } from "../utils/formatters";
import { EmptyState } from "../components/common/FeedbackStates";
import { ProvenanceBadge } from "../components/common/ProvenanceBadge";
import { StatusBadge } from "../components/common/StatusBadge";
import type { NavSectionId } from "../components/layout/AppShell";

interface CommandCentreProps {
  data: ResQSwarmState;
  readOnly?: boolean;
  onNavigate: (section: NavSectionId) => void;
  onSelectForCoordination: (request: ReliefRequest) => void;
}

export function CommandCentre({
  data,
  readOnly = false,
  onNavigate,
  onSelectForCoordination,
}: CommandCentreProps) {
  const activeEmergencies = data.emergencies.filter((e) => e.status === "active");
  const pendingRequests = data.reliefRequests.filter((r) => r.status === "pending");
  const operationalSuppliers = data.suppliers.filter((s) => s.status !== "closed");
  const availableVehicles = data.vehicles.filter((v) => v.status === "available");
  const totalAvailableUnits = data.inventory.stocks.reduce(
    (sum, s) => sum + s.quantity_available,
    0
  );
  const totalReservedUnits = data.inventory.stocks.reduce(
    (sum, s) => sum + s.quantity_reserved,
    0
  );
  const totalInventoryUnits = totalAvailableUnits + totalReservedUnits;
  const weatherDerivedRoads = data.roads.filter(
    (r) => r.provenance === "weather_derived_risk"
  );
  const latestWeatherRisk = data.activeRun?.monitoring?.weather_risk ?? null;
  const latestWeatherSnap = data.activeRun?.monitoring?.weather_snapshot ?? null;

  const summaryCards = [
    {
      label: "Active Emergencies",
      value: activeEmergencies.length,
      sub: `${data.emergencies.length} total monitored`,
      icon: AlertTriangle,
      accent: "text-rose-400",
    },
    {
      label: "Pending Requests",
      value: pendingRequests.length,
      sub: `${data.reliefRequests.length} total requests`,
      icon: MapPin,
      accent: "text-amber-400",
    },
    {
      label: "Available Suppliers",
      value: operationalSuppliers.length,
      sub: `${data.suppliers.length} regional depots`,
      icon: Boxes,
      accent: "text-emerald-400",
    },
    {
      label: "Available Vehicles",
      value: availableVehicles.length,
      sub: `${data.vehicles.length} total fleet assets`,
      icon: Truck,
      accent: "text-cyan-400",
    },
    {
      label: "Total Inventory",
      value: totalInventoryUnits,
      sub: `${totalAvailableUnits} available · ${totalReservedUnits} reserved`,
      icon: Boxes,
      accent: "text-sky-400",
    },
    {
      label: "Delivery Orders",
      value: data.deliveries.length,
      sub: `${data.agentActivities.length} agent traces`,
      icon: Activity,
      accent: "text-emerald-300",
    },
  ];

  return (
    <div className="space-y-6">
      <section aria-labelledby="command-overview-heading">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="command-overview-heading" className="text-xl font-bold text-white">
              Emergency Command Centre
            </h2>
            <p className="text-sm text-slate-400">
              Operational status across disaster zones, regional depots, fleet assets, and
              autonomous coordination runs.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <ProvenanceBadge source="simulated_demo_data" />
          </div>
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {summaryCards.map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className="rounded-xl border border-slate-800 bg-slate-900/70 p-4"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-400">{card.label}</span>
                  <Icon className={`h-4 w-4 ${card.accent}`} aria-hidden="true" />
                </div>
                <p className="mt-2 text-2xl font-bold text-white">{card.value}</p>
                <p className="mt-0.5 text-xs text-slate-400">{card.sub}</p>
              </div>
            );
          })}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Pending Requests & Swarm Dispatch */}
        <section
          aria-labelledby="pending-dispatch-heading"
          className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 lg:col-span-2"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 id="pending-dispatch-heading" className="text-base font-semibold text-white">
              Pending Relief Requests Ready for Swarm Coordination
            </h3>
            <button
              type="button"
              onClick={() => onNavigate("requests")}
              className="text-xs font-semibold text-cyan-400 hover:text-cyan-300 focus-visible:outline-2 focus-visible:outline-cyan-400"
            >
              Manage All Requests
            </button>
          </div>

          {pendingRequests.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                title="No Pending Requests"
                description="All recorded relief requests have been coordinated or resolved. Create a new request to trigger the six-agent swarm."
              />
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              {pendingRequests.map((req) => (
                <div
                  key={req.id}
                  className="flex flex-col justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4 sm:flex-row sm:items-center"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-white">
                        {req.destination_name}
                      </span>
                      <StatusBadge value={req.urgency} />
                      <StatusBadge value={req.status} />
                    </div>
                    <p className="text-xs text-slate-400">
                      {req.items.map((i) => `${i.sku} × ${i.quantity}`).join(" · ")}
                    </p>
                    {req.notes && <p className="text-xs text-slate-300">{req.notes}</p>}
                  </div>
                  {readOnly ? (
                    <span className="inline-flex shrink-0 items-center rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300">
                      Read-Only Demo
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onSelectForCoordination(req)}
                      className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-bold uppercase tracking-wide text-slate-950 transition hover:bg-cyan-400 focus-visible:outline-2 focus-visible:outline-cyan-300"
                    >
                      <Cpu className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Coordinate Relief Swarm</span>
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Weather-Derived Risk Indicators */}
        <section
          aria-labelledby="weather-risk-heading"
          className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
        >
          <div className="flex items-center justify-between gap-2">
            <h3 id="weather-risk-heading" className="text-base font-semibold text-white">
              Weather-Derived Risk
            </h3>
            <CloudRain className="h-4 w-4 text-cyan-400" aria-hidden="true" />
          </div>
          <div className="mt-2">
            <ProvenanceBadge source="weather_derived_risk" />
          </div>

          {latestWeatherRisk && latestWeatherSnap ? (
            <div className="mt-4 space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 p-3">
                <span className="text-slate-300">Estimated Risk Level</span>
                <StatusBadge value={latestWeatherRisk.risk_level} />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge
                  value={latestWeatherSnap.is_fallback ? "warning" : "info"}
                  label={
                    latestWeatherSnap.is_fallback
                      ? "OFFLINE FALLBACK"
                      : latestWeatherSnap.cache_hit
                      ? "CACHED WEATHER"
                      : "LIVE FETCH"
                  }
                />
                <span className="text-[11px] text-slate-400">
                  {formatUtcTimestamp(
                    latestWeatherSnap.observation.observed_at ??
                      latestWeatherSnap.fetched_at
                  )}
                </span>
              </div>
              <p className="text-slate-300">
                Source:{" "}
                <span className="font-semibold text-slate-100">
                  {latestWeatherSnap.source_label}
                </span>
              </p>
              <p className="text-slate-400">{latestWeatherRisk.advisory_note}</p>
            </div>
          ) : (
            <div className="mt-4 space-y-3 text-xs text-slate-300">
              <p className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-slate-300">
                No Open-Meteo assessment executed in this browser session yet. Coordinate a
                relief request to invoke Agent 1 (Disaster Monitoring).
              </p>
              {weatherDerivedRoads.map((road) => (
                <div
                  key={road.id}
                  className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">
                      {road.code} · {road.name}
                    </span>
                    <StatusBadge value={road.status} />
                  </div>
                  {road.hazard_reason && (
                    <p className="mt-1 text-slate-300">{road.hazard_reason}</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Recent Deliveries & Emergency Activity Timeline */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section
          aria-labelledby="recent-deliveries-heading"
          className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
        >
          <div className="flex items-center justify-between">
            <h3 id="recent-deliveries-heading" className="text-base font-semibold text-white">
              Recent Delivery Orders
            </h3>
            <button
              type="button"
              onClick={() => onNavigate("deliveries")}
              className="text-xs font-semibold text-cyan-400 hover:text-cyan-300 focus-visible:outline-2 focus-visible:outline-cyan-400"
            >
              View Tracking
            </button>
          </div>
          {data.deliveries.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                title="No Delivery Orders"
                description="Delivery orders appear after coordinating a relief request."
              />
            </div>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {data.deliveries.slice(0, 4).map((del) => {
                const req = data.reliefRequests.find((r) => r.id === del.request_id);
                return (
                  <li
                    key={del.id}
                    className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-white">
                        {req?.destination_name ?? del.id.slice(0, 8)}
                      </p>
                      <p className="text-slate-400">
                        {del.total_distance_km} km · ~{del.estimated_minutes} min ·{" "}
                        {del.progress_pct}%
                      </p>
                    </div>
                    <StatusBadge value={del.status} />
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section
          aria-labelledby="activity-timeline-heading"
          className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
        >
          <div className="flex items-center justify-between">
            <h3 id="activity-timeline-heading" className="text-base font-semibold text-white">
              Recent Emergency &amp; Agent Timeline
            </h3>
            <button
              type="button"
              onClick={() => onNavigate("agents")}
              className="text-xs font-semibold text-cyan-400 hover:text-cyan-300 focus-visible:outline-2 focus-visible:outline-cyan-400"
            >
              AI Agent Centre
            </button>
          </div>
          {data.agentActivities.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                title="No Recorded Activity"
                description="Agent decision traces will appear here once operations begin."
              />
            </div>
          ) : (
            <ol className="mt-4 space-y-2.5">
              {data.agentActivities
                .slice(-5)
                .reverse()
                .map((act) => (
                  <li
                    key={act.id}
                    className="rounded-lg border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-100">
                        {act.agent_name}
                      </span>
                      <StatusBadge value={act.status} />
                    </div>
                    <p className="mt-1 text-slate-300">{act.decision_summary}</p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      {formatUtcTimestamp(act.created_at)}
                    </p>
                  </li>
                ))}
            </ol>
          )}
        </section>
      </div>
    </div>
  );
}
