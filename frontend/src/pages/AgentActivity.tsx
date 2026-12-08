/** AI Agent Activity Centre showing Central Orchestrator state & 6 agent traces. */

import { Cpu } from "lucide-react";
import type { ResQSwarmState } from "../hooks/useResQData";
import type { AgentActivity as AgentActivityRecord } from "../types/domain";
import { formatUtcTimestamp } from "../utils/formatters";
import { ProvenanceBadge } from "../components/common/ProvenanceBadge";
import { StatusBadge } from "../components/common/StatusBadge";

interface AgentActivityProps {
  data: ResQSwarmState;
  onSelectRun: (runId: string) => Promise<void>;
}

export function AgentActivity({ data, onSelectRun }: AgentActivityProps) {
  const activeRun = data.activeRun;
  const tracesByRole = new Map<string, AgentActivityRecord>();
  if (activeRun) {
    for (const trace of activeRun.traces) {
      tracesByRole.set(trace.agent_role, trace);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-white">AI Agent Activity Centre</h2>
          <p className="text-sm text-slate-400">
            Specialised deterministic software agents coordinated by the Central
            Orchestrator via typed Pydantic contracts.
          </p>
        </div>

        {data.runsHistory.length > 0 && (
          <div className="flex items-center gap-2">
            <label htmlFor="run-selector" className="text-xs text-slate-400">
              Inspect Run:
            </label>
            <select
              id="run-selector"
              value={activeRun?.run_id ?? ""}
              onChange={(e) => void onSelectRun(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white focus:border-cyan-400 focus:outline-none"
            >
              {data.runsHistory.map((run) => (
                <option key={run.run_id} value={run.run_id}>
                  {run.run_id.slice(0, 8)} · {run.workflow_state.toUpperCase()}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Central Orchestrator Status */}
      <section
        aria-labelledby="orchestrator-status-heading"
        className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Cpu className="h-5 w-5 text-cyan-400" aria-hidden="true" />
            <div>
              <h3 id="orchestrator-status-heading" className="text-sm font-bold text-white">
                Central Orchestrator State
              </h3>
              <p className="text-xs text-slate-400">
                {activeRun
                  ? `Run ${activeRun.run_id} · Idempotency Key: ${activeRun.idempotency_key}`
                  : "No active coordination run executed in this session yet."}
              </p>
            </div>
          </div>

          {activeRun ? (
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge value={activeRun.workflow_state} />
              {activeRun.reused_from_idempotency && (
                <StatusBadge value="info" label="IDEMPOTENT REPLAY" />
              )}
              {activeRun.compensation_performed && (
                <StatusBadge value="warning" label="COMPENSATION EXECUTED" />
              )}
            </div>
          ) : (
            <StatusBadge value="pending" label="AWAITING COORDINATION" />
          )}
        </div>

        {activeRun && (
          <div className="mt-4 space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="rounded-md border border-slate-700 bg-slate-950/70 px-2.5 py-1 text-slate-200">
                Coordination Workflow:{" "}
                <strong className="text-white">
                  {activeRun.workflow_state.toUpperCase()}
                </strong>
              </span>
              {activeRun.delivery_order && (
                <span className="rounded-md border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-cyan-200">
                  Resulting Delivery:{" "}
                  <strong>{activeRun.delivery_order.status.toUpperCase()}</strong>{" "}
                  (physical delivery requires verified field completion)
                </span>
              )}
            </div>
            {activeRun.monitoring && (
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
                <span>
                  Weather Telemetry:{" "}
                  <strong className="text-slate-100">
                    {activeRun.monitoring.weather_snapshot.source_label}
                  </strong>
                </span>
                {activeRun.monitoring.weather_snapshot.cache_hit && (
                  <StatusBadge value="info" label="CACHED WEATHER" />
                )}
                <span className="text-slate-400">
                  (
                  {formatUtcTimestamp(
                    activeRun.monitoring.weather_snapshot.observation.observed_at ??
                      activeRun.monitoring.weather_snapshot.fetched_at
                  )}
                  )
                </span>
              </div>
            )}
            <p className="text-xs text-slate-300">
              State Transitions:{" "}
              <span className="font-mono text-cyan-300">
                {activeRun.state_history.join(" -> ")}
              </span>
            </p>
            {activeRun.tracking_summary && (
              <p className="text-xs text-slate-300">
                {activeRun.tracking_summary.operational_summary}
              </p>
            )}
            {activeRun.failure_reason && (
              <p className="rounded-md border border-rose-500/40 bg-rose-950/40 p-2.5 text-xs text-rose-200">
                Failure Detail: {activeRun.failure_reason}
              </p>
            )}
          </div>
        )}
      </section>

      {/* Six Specialised Agents Grid */}
      <section aria-labelledby="specialised-agents-heading" className="space-y-3">
        <h3 id="specialised-agents-heading" className="text-base font-semibold text-white">
          Six Specialised Agents
        </h3>

        <div className="grid gap-4 md:grid-cols-2">
          {data.agentDescriptors.map((agent, index) => {
            const trace = tracesByRole.get(agent.agent_role);
            const hasRun = Boolean(activeRun);
            const displayStatus = trace
              ? trace.status
              : hasRun
              ? "skipped"
              : "pending";
            const statusLabel = trace
              ? undefined
              : hasRun
              ? "SKIPPED"
              : "NOT RUN YET";

            return (
              <article
                key={agent.agent_id}
                className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/70 p-5"
              >
                <div className="space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="text-[11px] font-mono text-cyan-400">
                        {agent.agent_id}
                      </p>
                      <h4 className="text-sm font-bold text-white">
                        {index + 1}. {agent.agent_name}
                      </h4>
                    </div>
                    <StatusBadge value={displayStatus} label={statusLabel} />
                  </div>

                  <p className="text-xs text-slate-400">{agent.description}</p>

                  {trace ? (
                    <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                        <span>Sequence #{trace.sequence}</span>
                        <span>Duration: {trace.duration_ms} ms</span>
                        <span>
                          Engine: {trace.used_external_ai ? "External AI" : "Deterministic"}
                        </span>
                      </div>
                      <p className="font-medium text-slate-100">
                        {trace.decision_summary}
                      </p>
                      <p className="text-[11px] text-slate-400">
                        Completed: {formatUtcTimestamp(trace.completed_at)}
                      </p>
                      {trace.error_message && (
                        <p className="text-rose-300">Error: {trace.error_message}</p>
                      )}
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {trace.provenance_tags.map((tag, idx) => (
                          <ProvenanceBadge key={`${tag}-${idx}`} source={tag} />
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="rounded-lg border border-dashed border-slate-800 bg-slate-950/40 p-3 text-xs text-slate-400">
                      {hasRun
                        ? "Skipped because an upstream agent blocked or halted the workflow."
                        : "No trace recorded yet for this run. Trigger 'Coordinate Relief Swarm' on a pending request."}
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      </section>

      {/* Persisted Historical Activity Timeline */}
      <section
        aria-labelledby="persisted-traces-heading"
        className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
      >
        <h3 id="persisted-traces-heading" className="text-sm font-semibold text-white">
          All Persisted Agent Activity Logs ({data.agentActivities.length})
        </h3>
        <div className="mt-3 space-y-2">
          {data.agentActivities
            .slice()
            .reverse()
            .map((act) => (
              <div
                key={act.id}
                className="flex flex-col gap-1 rounded-lg border border-slate-800 bg-slate-950/60 px-3.5 py-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-white">
                    [Seq {act.sequence}] {act.agent_name} ·{" "}
                    <span className="font-mono text-slate-400">{act.action}</span>
                  </span>
                  <div className="flex items-center gap-2">
                    <StatusBadge value={act.status} />
                    <span className="text-[11px] text-slate-400">
                      {formatUtcTimestamp(act.created_at)}
                    </span>
                  </div>
                </div>
                <p className="text-slate-300">{act.decision_summary}</p>
              </div>
            ))}
        </div>
      </section>
    </div>
  );
}
