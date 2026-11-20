import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { TaskSummary } from "../api/types";
import { StatusPill } from "../components/Badges";
import Icon from "../components/Icon";
import { shortDate } from "../lib/format";

type FilterTab = "all" | "completed" | "partial" | "processing" | "failed";

export default function HistoryPage() {
  const [tasks, setTasks] = useState<TaskSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeFilter, setActiveFilter] = useState<FilterTab>("all");
  const [searchFilter, setSearchFilter] = useState("");

  const loadHistory = useCallback(async () => {
    try {
      setLoading(true);
      const data = await api.history();
      setTasks(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load research history");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const counts = useMemo(() => {
    return {
      all: tasks.length,
      completed: tasks.filter((t) => t.status === "completed").length,
      partial: tasks.filter((t) => t.status === "partial").length,
      processing: tasks.filter((t) => t.status === "queued" || t.status === "running").length,
      failed: tasks.filter((t) => t.status === "failed").length,
    };
  }, [tasks]);

  const filteredTasks = useMemo(() => {
    return tasks.filter((t) => {
      // Status filter
      if (activeFilter === "completed" && t.status !== "completed") return false;
      if (activeFilter === "partial" && t.status !== "partial") return false;
      if (activeFilter === "processing" && t.status !== "queued" && t.status !== "running") return false;
      if (activeFilter === "failed" && t.status !== "failed") return false;

      // Search keyword filter
      if (searchFilter.trim()) {
        const q = searchFilter.toLowerCase();
        const matchesTicker = t.ticker.toLowerCase().includes(q);
        const matchesName = (t.company_name || "").toLowerCase().includes(q);
        if (!matchesTicker && !matchesName) return false;
      }
      return true;
    });
  }, [tasks, activeFilter, searchFilter]);

  const tabs: { key: FilterTab; label: string; count: number }[] = [
    { key: "all", label: "All Research", count: counts.all },
    { key: "completed", label: "Completed", count: counts.completed },
    { key: "partial", label: "Partial", count: counts.partial },
    { key: "processing", label: "Processing", count: counts.processing },
    { key: "failed", label: "Failed", count: counts.failed },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-[#F5F5F6]">Research Archive</h1>
            <span className="rounded-md border border-[#282D36] bg-[#171A20] px-2 py-0.5 text-xs font-mono font-medium tabular-nums text-[#A1A1AA]">
              {tasks.length} {tasks.length === 1 ? "task" : "tasks"}
            </span>
          </div>
          <p className="mt-1 text-xs text-[#71717A]">
            Audit trail of all multi-agent equity evaluations executed in your institutional workspace.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadHistory}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#282D36] bg-[#111318] px-3.5 py-2 text-xs font-semibold text-[#F5F5F6] transition hover:bg-[#171A20] hover:border-[#3E4552]"
          >
            <Icon name="refresh" size={13} />
            <span>Refresh</span>
          </button>
          <Link
            to="/hub"
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#E50914] px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-[#C40812]"
          >
            <Icon name="search" size={13} />
            <span>New Research</span>
          </Link>
        </div>
      </div>

      {/* Filter Tabs & Search Bar */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        {/* Pills */}
        <div className="flex flex-wrap items-center gap-1 rounded-xl border border-[#282D36] bg-[#111318] p-1">
          {tabs.map((tab) => {
            const active = activeFilter === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveFilter(tab.key)}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-[#1C2028] text-[#F5F5F6] shadow-sm font-semibold border border-[#3E4552]"
                    : "text-[#A1A1AA] hover:bg-[#171A20] hover:text-[#F5F5F6]"
                }`}
              >
                <span>{tab.label}</span>
                <span
                  className={`rounded-full px-1.5 py-0.2 text-[10px] font-mono tabular-nums ${
                    active ? "bg-[#E50914] text-white" : "bg-[#171A20] text-[#71717A]"
                  }`}
                >
                  {tab.count}
                </span>
              </button>
            );
          })}
        </div>

        {/* Search Filter */}
        <div className="relative w-full sm:w-72">
          <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-[#71717A]">
            <Icon name="search" size={14} />
          </span>
          <input
            type="text"
            value={searchFilter}
            onChange={(e) => setSearchFilter(e.target.value)}
            placeholder="Search by ticker or name..."
            className="w-full rounded-xl border border-[#282D36] bg-[#111318] py-2 pl-9 pr-3 text-xs text-[#F5F5F6] placeholder:text-[#71717A] focus:border-[#E50914] focus:outline-none focus:ring-1 focus:ring-[#E50914]"
          />
          {searchFilter && (
            <button
              type="button"
              onClick={() => setSearchFilter("")}
              className="absolute inset-y-0 right-0 flex items-center pr-3 text-[#71717A] hover:text-[#F5F5F6]"
            >
              ×
            </button>
          )}
        </div>
      </div>

      {/* Error state */}
      {error && (
        <div role="alert" className="rounded-xl border border-red-900/50 bg-red-950/20 p-4 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Main Table / Card Container */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] shadow-card overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-xs text-[#A1A1AA]">
            <div className="mx-auto mb-3 flex size-8 animate-spin items-center justify-center rounded-full border-2 border-[#282D36] border-t-[#E50914]" />
            Loading research archive...
          </div>
        ) : filteredTasks.length === 0 ? (
          <div className="p-12 text-center">
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-xl border border-[#282D36] bg-[#171A20] text-[#71717A]">
              <Icon name="history" size={20} />
            </div>
            <h3 className="text-sm font-semibold text-[#F5F5F6]">No research records found</h3>
            <p className="mx-auto mt-1 max-w-sm text-xs text-[#71717A]">
              {activeFilter === "all"
                ? "No equity evaluations have been executed yet. Initiate research from the Research Hub or stock detail page."
                : `No research evaluations matching the "${activeFilter}" filter state.`}
            </p>
            {activeFilter === "all" ? (
              <Link
                to="/hub"
                className="mt-4 inline-flex items-center justify-center rounded-lg bg-[#E50914] px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-[#C40812] transition"
              >
                Initiate First Research
              </Link>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setActiveFilter("all");
                  setSearchFilter("");
                }}
                className="mt-4 inline-flex items-center justify-center rounded-lg border border-[#282D36] bg-[#171A20] px-3.5 py-1.5 text-xs font-medium text-[#F5F5F6] hover:bg-[#1C2028] transition"
              >
                Reset Filters
              </button>
            )}
          </div>
        ) : (
          <>
            {/* Desktop Table View (Hidden on mobile) */}
            <div className="hidden sm:block overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#282D36] bg-[#171A20]/80 font-mono text-[10px] uppercase tracking-wider text-[#71717A]">
                  <tr>
                    <th className="px-5 py-3">Security</th>
                    <th className="px-5 py-3">Execution Date</th>
                    <th className="px-5 py-3">Lookback</th>
                    <th className="px-5 py-3">Workflow State</th>
                    <th className="px-5 py-3 text-right">Evidence Verification</th>
                    <th className="px-5 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#282D36]/60 font-sans">
                  {filteredTasks.map((t) => {
                    const isCompleted = t.status === "completed";
                    const isPartial = t.status === "partial";
                    const isRunning = t.status === "running" || t.status === "queued";
                    return (
                      <tr key={t.task_id} className="hover:bg-[#171A20]/60 transition">
                        <td className="px-5 py-3.5">
                          <Link
                            to={`/research/${t.task_id}`}
                            className="font-bold text-[#F5F5F6] hover:text-[#E50914] transition"
                          >
                            {t.ticker}
                          </Link>
                          {t.company_name && (
                            <div className="text-[11px] text-[#71717A] truncate max-w-xs">{t.company_name}</div>
                          )}
                        </td>
                        <td className="px-5 py-3.5 font-mono text-[#A1A1AA] tabular-nums">
                          {shortDate(t.created_at)}
                        </td>
                        <td className="px-5 py-3.5 font-mono text-[#71717A]">
                          {t.requested_period || "2y"}
                        </td>
                        <td className="px-5 py-3.5">
                          <StatusPill status={t.status} />
                        </td>
                        <td className="px-5 py-3.5 text-right font-mono tabular-nums">
                          {t.evidence_percent != null ? (
                            <div className="inline-flex items-center gap-1.5">
                              <span
                                className={`text-[11px] font-semibold ${
                                  t.evidence_percent >= 80
                                    ? "text-[#10B981]"
                                    : t.evidence_percent >= 50
                                    ? "text-[#F59E0B]"
                                    : "text-[#EF4444]"
                                }`}
                              >
                                {t.evidence_percent.toFixed(1)}%
                              </span>
                              <span className="text-[10px] text-[#71717A]">verified</span>
                            </div>
                          ) : isCompleted ? (
                            <div className="inline-flex items-center gap-1.5">
                              <span className="text-[11px] font-semibold text-[#10B981]">100.0%</span>
                              <span className="text-[10px] text-[#71717A]">verified</span>
                            </div>
                          ) : isRunning ? (
                            <span className="text-[10px] text-[#60A5FA] animate-pulse">evaluating...</span>
                          ) : (
                            <span className="text-[#71717A]">—</span>
                          )}
                        </td>
                        <td className="px-5 py-3.5 text-right">
                          <Link
                            to={`/research/${t.task_id}`}
                            className="inline-flex items-center gap-1 rounded-md border border-[#282D36] bg-[#171A20] px-2.5 py-1 text-[11px] font-semibold text-[#F5F5F6] hover:bg-[#1C2028] hover:border-[#3E4552] hover:text-white transition"
                          >
                            <span>{isCompleted || isPartial ? "Open Dossier" : "View Pipeline"}</span>
                            <span>→</span>
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobile Card List (Visible below sm) */}
            <div className="sm:hidden divide-y divide-[#282D36]/60">
              {filteredTasks.map((t) => {
                const isCompleted = t.status === "completed";
                const isPartial = t.status === "partial";
                const isRunning = t.status === "running" || t.status === "queued";
                return (
                  <div key={t.task_id} className="p-4 space-y-2.5">
                    <div className="flex items-start justify-between">
                      <div>
                        <Link
                          to={`/research/${t.task_id}`}
                          className="font-bold text-sm text-[#F5F5F6] hover:text-[#E50914] transition"
                        >
                          {t.ticker}
                        </Link>
                        {t.company_name && (
                          <div className="text-xs text-[#71717A] line-clamp-1">{t.company_name}</div>
                        )}
                      </div>
                      <StatusPill status={t.status} />
                    </div>

                    <div className="flex items-center justify-between text-xs text-[#A1A1AA] pt-1">
                      <div className="flex items-center gap-2 font-mono text-[11px] tabular-nums">
                        <span>{shortDate(t.created_at)}</span>
                        <span>•</span>
                        <span>{t.requested_period || "2y"}</span>
                      </div>
                      <div className="font-mono text-xs">
                        {t.evidence_percent != null ? (
                          <span className={t.evidence_percent >= 75 ? "text-[#10B981]" : "text-[#F59E0B]"}>
                            {t.evidence_percent.toFixed(1)}% verified
                          </span>
                        ) : isCompleted ? (
                          <span className="text-[#10B981]">100.0% verified</span>
                        ) : isRunning ? (
                          <span className="text-[#60A5FA]">evaluating...</span>
                        ) : (
                          <span className="text-[#71717A]">—</span>
                        )}
                      </div>
                    </div>

                    <div className="pt-1">
                      <Link
                        to={`/research/${t.task_id}`}
                        className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-[#282D36] bg-[#171A20] py-2 text-xs font-semibold text-[#F5F5F6] hover:bg-[#1C2028] transition"
                      >
                        <span>{isCompleted || isPartial ? "Open Research Dossier" : "Track Progress"}</span>
                        <span>→</span>
                      </Link>
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>

      {/* Institutional Explanatory Note */}
      <div className="rounded-xl border border-[#282D36] bg-[#111318]/60 p-4 text-xs text-[#71717A]">
        <div className="flex items-start gap-2.5">
          <Icon name="shield" size={15} className="mt-0.5 shrink-0 text-[#A1A1AA]" />
          <div>
            <span className="font-semibold text-[#A1A1AA]">Auditable Multi-Agent Traceability: </span>
            Every dossier record links to an immutable snapshot of raw historical data, agent reasoning chains, and verified citations. Research artifacts are preserved for regulatory compliance and audit review.
          </div>
        </div>
      </div>
    </div>
  );
}
