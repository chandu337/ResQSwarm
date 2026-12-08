/** Accessible status badges pairing restrained emergency color with text and icons. */

import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldAlert,
  Truck,
  XCircle,
} from "lucide-react";

type BadgeTone = "neutral" | "info" | "success" | "warning" | "danger";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-slate-700 bg-slate-800/80 text-slate-200",
  info: "border-cyan-500/40 bg-cyan-500/10 text-cyan-300",
  success: "border-emerald-500/40 bg-emerald-500/10 text-emerald-300",
  warning: "border-amber-500/40 bg-amber-500/10 text-amber-300",
  danger: "border-rose-500/40 bg-rose-500/10 text-rose-300",
};

const STATUS_TONE_MAP: Record<string, BadgeTone> = {
  // Operational / Completion
  operational: "success",
  available: "success",
  open: "success",
  delivered: "success",
  completed: "success",
  low: "info",
  // In-progress / Caution / Medium
  limited: "warning",
  caution: "warning",
  coordinating: "info",
  allocated: "info",
  assigned: "info",
  scheduled: "info",
  en_route: "info",
  in_transit: "info",
  medium: "warning",
  warning: "warning",
  monitoring: "warning",
  pending: "warning",
  // Critical / Blocked / Failed
  critical: "danger",
  high: "danger",
  high_risk: "danger",
  blocked: "danger",
  closed: "danger",
  delayed: "warning",
  maintenance: "neutral",
  cancelled: "neutral",
  failed: "danger",
  compensated: "warning",
  active: "danger",
  resolved: "success",
};

function toneIcon(tone: BadgeTone) {
  switch (tone) {
    case "success":
      return <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
    case "warning":
      return <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
    case "danger":
      return <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
    case "info":
      return <Truck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
    default:
      return <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />;
  }
}

export function StatusBadge({
  value,
  label,
}: {
  value: string;
  label?: string;
}) {
  const normalized = value.toLowerCase();
  const tone = STATUS_TONE_MAP[normalized] ?? "neutral";
  const text = label ?? value.replace(/_/g, " ").toUpperCase();

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${TONE_CLASSES[tone]}`}
    >
      {normalized === "blocked" || normalized === "failed" ? (
        <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      ) : (
        toneIcon(tone)
      )}
      <span>{text}</span>
    </span>
  );
}
