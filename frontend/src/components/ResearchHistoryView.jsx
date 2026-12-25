/**
 * Research History & Historical Report Comparison View (Feature 9):
 * - Search & filter past research tasks by company/ticker and date range
 * - Open saved report, download PDF / Markdown, or delete
 * - Select two saved reports to compare side-by-side via /api/research/compare
 */
import { useState } from "react";
import {
  Download,
  FileText,
  GitCompare,
  History,
  Search,
  Trash2,
} from "lucide-react";

export default function ResearchHistoryView({
  items = [],
  activeTaskId,
  onFilter,
  onOpenReport,
  onDownloadPdf,
  onDownloadMarkdown,
  onDelete,
  onCompare,
  comparisonData,
  comparing,
}) {
  const [query, setQuery] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [compareA, setCompareA] = useState("");
  const [compareB, setCompareB] = useState("");
  const [actionError, setActionError] = useState("");

  function handleSearchSubmit(e) {
    e.preventDefault();
    onFilter({
      q: query.trim() || undefined,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
    });
  }

  function handleReset() {
    setQuery("");
    setStartDate("");
    setEndDate("");
    onFilter({});
  }

  async function handleExport(fn, taskId, ticker) {
    setActionError("");
    try {
      await fn(taskId, ticker);
    } catch (err) {
      setActionError(err.response?.data?.detail || "Export failed.");
    }
  }

  return (
    <div className="space-y-5">
      {/* Filter & Search Bar */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <History className="h-4 w-4 text-sky-400" />
            Research History ({items.length})
          </div>
          <span className="text-[11px] text-slate-400">
            Stored in MongoDB • Search by company/ticker &amp; date
          </span>
        </div>

        <form onSubmit={handleSearchSubmit} className="grid grid-cols-1 md:grid-cols-5 gap-2.5 text-xs">
          <div className="relative md:col-span-2">
            <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter by ticker or company name..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 pl-8 pr-3 py-2 text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white focus:border-emerald-500 focus:outline-none"
          />
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-white focus:border-emerald-500 focus:outline-none"
          />
          <div className="flex gap-2">
            <button
              type="submit"
              className="flex-1 rounded-lg bg-emerald-500 px-3 py-2 font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Filter
            </button>
            <button
              type="button"
              onClick={handleReset}
              className="rounded-lg border border-slate-700 px-3 py-2 text-slate-300 hover:bg-slate-800"
            >
              Reset
            </button>
          </div>
        </form>

        {/* Compare Controls */}
        {items.length >= 2 && (
          <div className="pt-3 border-t border-slate-800 flex flex-wrap items-center gap-2.5 text-xs">
            <GitCompare className="h-4 w-4 text-sky-400" />
            <span className="text-slate-300 font-medium">Compare Reports:</span>
            <select
              value={compareA}
              onChange={(e) => setCompareA(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
            >
              <option value="">Select Report A...</option>
              {items.map((h) => (
                <option key={h.task_id} value={h.task_id}>
                  {h.ticker} — {new Date(h.created_at).toLocaleDateString()} ({h.task_id.slice(-6)})
                </option>
              ))}
            </select>
            <select
              value={compareB}
              onChange={(e) => setCompareB(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-white"
            >
              <option value="">Select Report B...</option>
              {items.map((h) => (
                <option key={h.task_id} value={h.task_id}>
                  {h.ticker} — {new Date(h.created_at).toLocaleDateString()} ({h.task_id.slice(-6)})
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!compareA || !compareB || compareA === compareB || comparing}
              onClick={() => onCompare(compareA, compareB)}
              className="rounded-lg bg-sky-500 px-3.5 py-1.5 font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
            >
              {comparing ? "Comparing..." : "Compare"}
            </button>
          </div>
        )}

        {actionError && (
          <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            {actionError}
          </div>
        )}
      </div>

      {/* Side-by-Side Comparison Result */}
      {comparisonData && (
        <div className="rounded-2xl border border-sky-500/30 bg-slate-900/80 p-5 space-y-3 text-xs">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <GitCompare className="h-4 w-4 text-sky-400" />
            Historical Report Comparison
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-4">Metric</th>
                  <th className="py-2 px-3">
                    Report A ({comparisonData.report_a.ticker} •{" "}
                    {new Date(comparisonData.report_a.generated_at).toLocaleDateString()})
                  </th>
                  <th className="py-2 pl-3">
                    Report B ({comparisonData.report_b.ticker} •{" "}
                    {new Date(comparisonData.report_b.generated_at).toLocaleDateString()})
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                {[
                  ["Company", comparisonData.report_a.company_name, comparisonData.report_b.company_name],
                  ["Price", `${comparisonData.report_a.currency || ""} ${comparisonData.report_a.price ?? "N/A"}`, `${comparisonData.report_b.currency || ""} ${comparisonData.report_b.price ?? "N/A"}`],
                  ["Fundamental Health", comparisonData.report_a.fundamental_health || "N/A", comparisonData.report_b.fundamental_health || "N/A"],
                  ["Technical Trend", comparisonData.report_a.technical_trend || "N/A", comparisonData.report_b.technical_trend || "N/A"],
                  ["RSI (14)", comparisonData.report_a.rsi_14 ?? "N/A", comparisonData.report_b.rsi_14 ?? "N/A"],
                  ["News Sentiment", comparisonData.report_a.news_sentiment || "N/A", comparisonData.report_b.news_sentiment || "N/A"],
                  ["Risk Level & Score", `${comparisonData.report_a.risk_level || "N/A"} (${comparisonData.report_a.risk_score ?? "N/A"})`, `${comparisonData.report_b.risk_level || "N/A"} (${comparisonData.report_b.risk_score ?? "N/A"})`],
                  ["Volatility / Max DD", `${comparisonData.report_a.volatility_pct ?? "N/A"}% / -${comparisonData.report_a.max_drawdown_pct ?? "N/A"}%`, `${comparisonData.report_b.volatility_pct ?? "N/A"}% / -${comparisonData.report_b.max_drawdown_pct ?? "N/A"}%`],
                ].map(([label, aVal, bVal]) => (
                  <tr key={label}>
                    <td className="py-2 pr-4 text-slate-400">{label}</td>
                    <td className="py-2 px-3">{aVal}</td>
                    <td className="py-2 pl-3">{bVal}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {comparisonData.differences?.risk_score_delta !== null &&
            comparisonData.differences?.risk_score_delta !== undefined && (
              <div className="text-[11px] text-sky-300">
                Risk Score Delta (B - A):{" "}
                <strong>
                  {comparisonData.differences.risk_score_delta > 0 ? "+" : ""}
                  {comparisonData.differences.risk_score_delta}
                </strong>
              </div>
            )}
        </div>
      )}

      {/* History List */}
      {items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-xs text-slate-400">
          No research records match your filter.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((h) => (
            <div
              key={h.task_id}
              className={`rounded-2xl border p-4 text-xs transition ${
                activeTaskId === h.task_id
                  ? "border-sky-500/50 bg-sky-500/10"
                  : "border-slate-800 bg-slate-900/70"
              }`}
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-bold text-white">
                      {h.company_name || h.ticker}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
                      {h.ticker}
                    </span>
                    <span className="rounded-full border border-slate-700 bg-slate-950 px-2 py-0.5 text-[10px] text-slate-300">
                      {h.analysis_period?.toUpperCase()}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        h.status === "Completed" || h.status === "completed"
                          ? "bg-emerald-500/15 text-emerald-400"
                          : h.status === "Failed" || h.status === "failed"
                          ? "bg-rose-500/15 text-rose-400"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {h.status}
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-slate-400">
                    Task ID: <span className="font-mono">{h.task_id}</span> • Date:{" "}
                    {new Date(h.created_at).toLocaleString()} • Formats:{" "}
                    {h.export_formats?.length ? h.export_formats.join(", ").toUpperCase() : "MD, PDF"}
                  </div>
                  {h.executive_summary && (
                    <p className="mt-2 text-slate-300 line-clamp-2">{h.executive_summary}</p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => onOpenReport(h.task_id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-slate-950 hover:bg-emerald-400"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    Open
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExport(onDownloadPdf, h.task_id, h.ticker)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-slate-200 hover:bg-slate-800"
                  >
                    <Download className="h-3.5 w-3.5" />
                    PDF
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExport(onDownloadMarkdown, h.task_id, h.ticker)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-slate-200 hover:bg-slate-800"
                  >
                    <Download className="h-3.5 w-3.5" />
                    MD
                  </button>
                  <button
                    type="button"
                    onClick={() => onDelete(h.task_id)}
                    title="Delete research"
                    className="p-1.5 text-slate-500 hover:text-rose-400"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
