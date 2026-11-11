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
    { key: "all", label: "All", count: counts.all },
    { key: "completed", label: "Completed", count: counts.completed },
    { key: "partial", label: "Partial", count: counts.partial },
    { key: "processing", label: "Processing", count: counts.processing },
    { key: "failed", label: "Failed", count: counts.failed },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">Research History</h1>
          <p className="text-sm text-slate-500">
            All multi-agent stock research evaluations executed in your workspace.
          </p>
        </div>
        <button
          type="button"
          onClick={loadHistory}
          className="inline-flex items-center gap-1.5 self-start rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition"
        >
          <Icon name="refresh" size={14} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Filter Tabs & Search Bar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        {/* Pills */}
        <div className="flex flex-wrap items-center gap-1.5 rounded-2xl border border-slate-200 bg-white p-1.5 shadow-sm">
          {tabs.map((tab) => {
            const active = activeFilter === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveFilter(tab.key)}
                className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
                  active
                    ? "bg-primary text-white shadow-sm"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                {tab.label} <span className={`ml-1 text-[11px] ${active ? "text-white/80" : "text-slate-400"}`}>({tab.count})</span>
              </button>
            );
          })}
        </div>

        {/* Search Filter */}
        <div className="relative sm:w-64">
          <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3 text-slate-400">
            <Icon name="search" size={16} />
          </span>
          <input
            type="text"
            value={searchFilter}
            onChange={(e) => setSearchFilter(e.target.value)}
            placeholder="Filter by company or ticker..."
            className="w-full rounded-xl border border-slate-300 bg-white py-1.5 pl-9 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary/20"
          />
        </div>
      </div>

      {/* Error state */}
      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {/* Table Card */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-card overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading research history...</div>
        ) : filteredTasks.length === 0 ? (
          <div className="p-12 text-center">
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-slate-100 text-slate-400">
              <Icon name="history" size={24} />
            </div>
            <h3 className="text-base font-semibold text-navy-900">No research records found</h3>
            <p className="mt-1 text-sm text-slate-500">
              {activeFilter === "all"
                ? "You haven't run any equity research tasks yet. Search for a company on the Dashboard to start."
                : `No research tasks matching the "${activeFilter}" filter.`}
            </p>
            {activeFilter === "all" && (
              <Link
                to="/"
                className="mt-4 inline-flex items-center justify-center rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-primary-hover transition"
              >
                Go to Dashboard
              </Link>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50/75 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3.5">Company & Ticker</th>
                  <th className="px-6 py-3.5">Date</th>
                  <th className="hidden px-6 py-3.5 md:table-cell">Period</th>
                  <th className="px-6 py-3.5">Status</th>
                  <th className="hidden px-6 py-3.5 text-right sm:table-cell">Evidence Score</th>
                  <th className="px-6 py-3.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredTasks.map((t) => (
                  <tr key={t.task_id} className="hover:bg-slate-50/60 transition">
                    <td className="px-6 py-4">
                      <Link
                        to={`/research/${t.task_id}`}
                        className="font-bold text-navy-900 hover:text-primary transition"
                      >
                        {t.ticker}
                      </Link>
                      {t.company_name && (
                        <div className="text-xs text-slate-500 line-clamp-1">{t.company_name}</div>
                      )}
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-600">
                      {shortDate(t.created_at)}
                    </td>
                    <td className="hidden px-6 py-4 text-xs text-slate-500 md:table-cell">
                      {t.requested_period || "2y"}
                    </td>
                    <td className="px-6 py-4">
                      <StatusPill status={t.status} />
                    </td>
                    <td className="hidden px-6 py-4 text-right text-xs font-medium text-slate-700 sm:table-cell">
                      {t.evidence_percent != null ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 font-semibold text-slate-700">
                          {t.evidence_percent.toFixed(1)}% verified
                        </span>
                      ) : t.status === "completed" ? (
                        "100.0% verified"
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <Link
                        to={`/research/${t.task_id}`}
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-navy-900 hover:bg-primary hover:text-white transition"
                      >
                        <span>{t.status === "completed" || t.status === "partial" ? "View Report" : "View Status"}</span>
                        <span>→</span>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
