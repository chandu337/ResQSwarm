/** Reusable loading, empty, and accessible alert components. */

import { AlertCircle, Inbox, Loader2 } from "lucide-react";

export function LoadingPanel({ message = "Loading operational data..." }: { message?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-6 text-sm text-slate-300"
    >
      <Loader2 className="h-5 w-5 animate-spin text-cyan-400" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
      <Inbox className="mx-auto h-8 w-8 text-slate-500" aria-hidden="true" />
      <h3 className="mt-3 text-sm font-semibold text-slate-200">{title}</h3>
      <p className="mt-1 text-xs text-slate-400">{description}</p>
    </div>
  );
}

export function ErrorBanner({
  title = "Operation Error",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-950/40 p-4 text-sm text-rose-200"
    >
      <div className="flex items-start gap-2.5">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
        <div>
          <p className="font-semibold text-rose-100">{title}</p>
          <p className="mt-0.5 text-xs text-rose-200/90">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-md border border-rose-400/50 bg-rose-900/50 px-3 py-1.5 text-xs font-semibold text-rose-100 transition hover:bg-rose-800/60 focus-visible:outline-2 focus-visible:outline-cyan-400"
        >
          Retry
        </button>
      )}
    </div>
  );
}
