import { Link } from "react-router-dom";
import type { EvolutionStatus, ResearchComparison, TaskSummary } from "../api/types";
import { shortDate } from "../lib/format";

const BADGE_CLASSES: Record<EvolutionStatus, string> = {
  NEW: "bg-blue-950/50 text-blue-300 border-blue-800/60",
  RESOLVED: "bg-emerald-950/50 text-emerald-300 border-emerald-800/60",
  PERSISTENT: "bg-zinc-800/70 text-zinc-300 border-zinc-700",
  IMPROVING: "bg-emerald-950/50 text-emerald-300 border-emerald-800/60",
  WORSENING: "bg-rose-950/50 text-rose-300 border-rose-800/60",
  CHANGED: "bg-amber-950/50 text-amber-300 border-amber-800/60",
  INCOMPARABLE: "bg-zinc-900 text-zinc-400 border-zinc-700 border-dashed",
};

interface Props {
  comparison: ResearchComparison | null;
  versions: TaskSummary[];
  currentTaskId: string;
  selectedBaselineId: string;
  onSelectBaseline: (taskId: string) => void;
  loading?: boolean;
}

export function EvolutionPanel({
  comparison,
  versions,
  currentTaskId,
  selectedBaselineId,
  onSelectBaseline,
  loading = false,
}: Props) {
  const priorVersions = versions.filter((v) => v.task_id !== currentTaskId);

  if (loading) {
    return (
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 text-xs text-zinc-400">
        Loading historical research comparison...
      </div>
    );
  }

  if (!comparison || !comparison.has_prior) {
    return (
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 space-y-2">
        <div className="text-sm font-bold text-white">No Prior Research Version Available</div>
        <p className="text-xs text-zinc-400">
          Run another research dossier for this ticker and market to compare how signals, financial health,
          market behaviour, events, risks, and evidence evolve over time.
        </p>
      </div>
    );
  }

  const counts = comparison.counts || {};

  return (
    <div className="space-y-6">
      {/* Version selector & metadata */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-bold text-white">Historical Research Evolution</h3>
            <p className="text-xs text-zinc-400 mt-0.5">
              Compares immutable research snapshots without conflating unavailable data with resolved findings.
            </p>
          </div>
          {priorVersions.length > 0 && (
            <label className="flex items-center gap-2 text-xs text-zinc-300">
              <span>Compare with:</span>
              <select
                aria-label="Baseline research version"
                value={selectedBaselineId || comparison.baseline_task?.task_id || ""}
                onChange={(e) => onSelectBaseline(e.target.value)}
                className="rounded-lg border border-[#282D36] bg-[#171A20] px-2.5 py-1.5 text-xs text-white"
              >
                {priorVersions.map((v) => (
                  <option key={v.task_id} value={v.task_id}>
                    {shortDate(v.created_at)} · {v.requested_period || "2y"} · {v.status} ({v.task_id.slice(0, 8)})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>

        {/* Before / After snapshot cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {comparison.baseline_task && (
            <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-bold text-zinc-300">Baseline Run</span>
                <Link
                  to={`/research/${comparison.baseline_task.task_id}`}
                  className="text-[#E50914] hover:underline font-mono"
                >
                  {comparison.baseline_task.task_id.slice(0, 8)} →
                </Link>
              </div>
              <div className="text-zinc-400">
                Created: {shortDate(comparison.baseline_task.created_at)} · Period: {comparison.baseline_task.requested_period}
                {comparison.baseline_task.fiscal_year ? ` · FY${comparison.baseline_task.fiscal_year}` : ""}
              </div>
              <div className="text-zinc-400">
                Evidence: {comparison.baseline_task.verified_claims}/{comparison.baseline_task.total_claims} claims (
                {comparison.baseline_task.evidence_percent}%) · {comparison.baseline_task.source_count} sources
              </div>
            </div>
          )}
          {comparison.current_task && (
            <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5 text-xs space-y-1">
              <div className="flex items-center justify-between">
                <span className="font-bold text-white">Current Run</span>
                <span className="font-mono text-zinc-400">{comparison.current_task.task_id.slice(0, 8)}</span>
              </div>
              <div className="text-zinc-400">
                Created: {shortDate(comparison.current_task.created_at)} · Period: {comparison.current_task.requested_period}
                {comparison.current_task.fiscal_year ? ` · FY${comparison.current_task.fiscal_year}` : ""}
              </div>
              <div className="text-zinc-400">
                Evidence: {comparison.current_task.verified_claims}/{comparison.current_task.total_claims} claims (
                {comparison.current_task.evidence_percent}%) · {comparison.current_task.source_count} sources
              </div>
            </div>
          )}
        </div>

        {/* Summary Counts */}
        <div className="flex flex-wrap gap-2">
          {(["NEW", "WORSENING", "IMPROVING", "PERSISTENT", "RESOLVED", "CHANGED", "INCOMPARABLE"] as EvolutionStatus[]).map(
            (st) => (
              <span
                key={st}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${BADGE_CLASSES[st]}`}
              >
                <span>{st}</span>
                <span className="font-mono">{counts[st] ?? 0}</span>
              </span>
            )
          )}
        </div>

        {comparison.incomparability_notes.length > 0 && (
          <div className="rounded-xl border border-amber-900/50 bg-amber-950/20 p-3 text-xs text-amber-300 space-y-1">
            <div className="font-bold">Comparability Notices</div>
            {comparison.incomparability_notes.map((n, idx) => (
              <div key={idx}>• {n}</div>
            ))}
          </div>
        )}
      </div>

      {/* Findings Table */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#282D36] bg-[#171A20] text-zinc-400 uppercase tracking-wider text-[10px]">
              <tr>
                <th className="px-4 py-3">Dimension</th>
                <th className="px-4 py-3">Finding</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Before</th>
                <th className="px-4 py-3">After</th>
                <th className="px-4 py-3">Detail</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#282D36]">
              {comparison.findings.map((f, idx) => (
                <tr key={idx} className="hover:bg-[#171A20]/60">
                  <td className="px-4 py-3 font-mono text-zinc-400">{f.dimension}</td>
                  <td className="px-4 py-3 font-semibold text-white">{f.name}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${BADGE_CLASSES[f.status]}`}
                    >
                      {f.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-zinc-400">{f.before ?? "—"}</td>
                  <td className="px-4 py-3 font-mono text-zinc-200">{f.after ?? "—"}</td>
                  <td className="px-4 py-3 text-zinc-300">{f.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

