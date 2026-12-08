/** Explicit data provenance badges preventing simulated data from appearing live. */

import { Info } from "lucide-react";
import type { DataSourceType } from "../../types/domain";
import { PROVENANCE_LABELS } from "../../utils/formatters";

const PROVENANCE_STYLE: Record<DataSourceType, string> = {
  simulated_demo_data: "border-slate-600 bg-slate-800/90 text-slate-200",
  operator_reported_hazard: "border-amber-500/40 bg-amber-950/60 text-amber-200",
  verified_road_closure: "border-rose-500/50 bg-rose-950/70 text-rose-200",
  weather_derived_risk: "border-orange-500/40 bg-orange-950/60 text-orange-200",
  actual_weather_observation: "border-cyan-500/40 bg-cyan-950/60 text-cyan-200",
  weather_forecast: "border-sky-500/40 bg-sky-950/60 text-sky-200",
};

export function ProvenanceBadge({
  source,
  customLabel,
}: {
  source: DataSourceType;
  customLabel?: string;
}) {
  const label = customLabel ?? PROVENANCE_LABELS[source];
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${PROVENANCE_STYLE[source]}`}
    >
      <Info className="h-3 w-3 shrink-0" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
