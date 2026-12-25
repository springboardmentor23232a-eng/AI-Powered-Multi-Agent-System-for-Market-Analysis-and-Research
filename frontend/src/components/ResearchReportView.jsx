/**
 * Consolidated AI Research Report & Live SSE Agent Status Monitor (Features 8 & 9):
 * - Dynamic Research Query & Agent Scope Selection
 * - Real-Time Server-Sent Events (SSE) Task & Agent Status Board
 * - 10-Section Collapsible Consolidated Research Report
 * - Information Classification Badges & Filter (Factual Data / Calculated Metric / AI-Generated Interpretation)
 * - Embedded Technical Chart, Financial Tables, Conflicts, Sources & Limitations
 * - PDF & Markdown Download Exports
 */
import { useState } from "react";
import {
  Activity,
  Bot,
  ChevronDown,
  ChevronRight,
  Code2,
  Download,
  ExternalLink,
  FileDown,
  FileText,
  GitCompare,
  ListChecks,
  Sparkles,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { researchApi } from "../api/client";

const AGENT_OPTIONS = [
  { key: "fundamental", label: "Fundamental" },
  { key: "technical", label: "Technical" },
  { key: "news_sentiment", label: "News & Sentiment" },
  { key: "risk", label: "Risk" },
];

const AGENT_DISPLAY_NAMES = {
  fundamental: "Fundamental Agent",
  technical: "Technical Agent",
  news_sentiment: "News & Sentiment Agent",
  risk: "Risk Analysis Agent",
};

function statusBadgeStyle(status) {
  switch (status) {
    case "Completed":
    case "completed":
      return "bg-emerald-500/15 text-emerald-400 border-emerald-500/30";
    case "Retrying":
    case "Running":
      return "bg-sky-500/15 text-sky-300 border-sky-500/30";
    case "Partially Completed":
    case "Completed with Warnings":
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
    case "Unavailable":
    case "Failed":
    case "failed":
      return "bg-rose-500/15 text-rose-400 border-rose-500/30";
    case "Skipped":
      return "bg-slate-800 text-slate-400 border-slate-700";
    default:
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
  }
}

function classificationBadge(category) {
  if (category === "Factual Data") {
    return "bg-sky-500/15 text-sky-300 border-sky-500/30";
  }
  if (category === "Calculated Metric") {
    return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
  }
  return "bg-purple-500/15 text-purple-300 border-purple-500/30";
}

export default function ResearchReportView({
  data,
  loading,
  liveStream,
  onRun,
}) {
  const [showTrace, setShowTrace] = useState(false);
  const [showLogs, setShowLogs] = useState(false);
  const [researchQuery, setResearchQuery] = useState("");
  const [selectedAgents, setSelectedAgents] = useState([]);
  const [classFilter, setClassFilter] = useState("ALL");
  const [exportError, setExportError] = useState("");
  const [downloading, setDownloading] = useState("");
  const [openSections, setOpenSections] = useState({
    overview: true,
    fundamental: true,
    technical: true,
    news: true,
    risk: true,
    conflicts: true,
    classification: true,
    sources: true,
    limitations: true,
    insights: true,
  });

  function toggleSection(key) {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  function toggleAgent(agentKey) {
    setSelectedAgents((prev) =>
      prev.includes(agentKey)
        ? prev.filter((k) => k !== agentKey)
        : [...prev, agentKey]
    );
  }

  function triggerRun(e) {
    if (e) e.preventDefault();
    const payload = {};
    if (researchQuery.trim()) payload.research_query = researchQuery.trim();
    if (selectedAgents.length > 0) payload.selected_agents = selectedAgents;
    onRun(payload);
  }

  async function handleExportPdf(taskId, ticker) {
    setExportError("");
    setDownloading("pdf");
    try {
      await researchApi.downloadPdf(taskId, ticker);
    } catch (err) {
      setExportError(err.response?.data?.detail || "PDF export failed.");
    } finally {
      setDownloading("");
    }
  }

  async function handleExportMarkdown(taskId, ticker) {
    setExportError("");
    setDownloading("md");
    try {
      await researchApi.downloadMarkdown(taskId, ticker);
    } catch (err) {
      setExportError(err.response?.data?.detail || "Markdown export failed.");
    } finally {
      setDownloading("");
    }
  }

  const queryControls = (
    <form
      onSubmit={triggerRun}
      className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs font-semibold text-white">
          Supervisor Orchestration Query &amp; Agent Scope
        </div>
        <span className="text-[11px] text-slate-400">
          Leave blank &amp; unselected for full multi-agent research
        </span>
      </div>

      <div className="flex flex-wrap gap-2.5">
        <input
          type="text"
          value={researchQuery}
          onChange={(e) => setResearchQuery(e.target.value)}
          placeholder="Optional focus (e.g. 'Analyze fundamentals and news risk' or 'Technical trend check')"
          className="flex-1 min-w-[240px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60"
        >
          <Sparkles className="h-3.5 w-3.5" />
          {data ? "Run Orchestration" : "Generate AI Report"}
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-[11px]">
        <span className="text-slate-400">Agents:</span>
        {AGENT_OPTIONS.map((opt) => {
          const active = selectedAgents.includes(opt.key);
          return (
            <button
              key={opt.key}
              type="button"
              onClick={() => toggleAgent(opt.key)}
              className={`rounded-full border px-2.5 py-1 transition ${
                active
                  ? "border-emerald-500 bg-emerald-500/15 text-emerald-300 font-semibold"
                  : "border-slate-700 bg-slate-950 text-slate-400 hover:text-slate-200"
              }`}
            >
              {opt.label}
            </button>
          );
        })}
        {selectedAgents.length > 0 && (
          <button
            type="button"
            onClick={() => setSelectedAgents([])}
            className="text-slate-400 hover:text-white underline ml-1"
          >
            Reset to All
          </button>
        )}
      </div>
    </form>
  );

  // Real-time SSE Live Task Monitor while running
  if (loading) {
    const liveStatuses = liveStream?.agent_statuses || {};
    const liveMessages = liveStream?.messages || [];
    const activeAgent = liveStream?.active_agent;
    const completedCount = Object.values(liveStatuses).filter(
      (s) => s === "Completed"
    ).length;
    const failedCount = Object.values(liveStatuses).filter(
      (s) => s === "Failed" || s === "Unavailable"
    ).length;

    return (
      <div className="space-y-4">
        {queryControls}
        <div className="rounded-2xl border border-emerald-500/30 bg-slate-900/80 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-5 w-5 text-emerald-400 animate-pulse" />
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Live LangGraph Supervisor Execution (SSE)
                </h3>
                <p className="text-xs text-slate-400">
                  Task ID: {liveStream?.task_id || "Initializing..."} • Status:{" "}
                  <strong className="text-sky-300">{liveStream?.status || "Pending"}</strong>
                  {activeAgent ? ` • Active: ${AGENT_DISPLAY_NAMES[activeAgent] || activeAgent}` : ""}
                </p>
              </div>
            </div>
            <div className="text-xs text-slate-300">
              Completed: <strong>{completedCount}</strong> | Failed/Unavailable:{" "}
              <strong>{failedCount}</strong>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            {Object.entries(AGENT_DISPLAY_NAMES).map(([key, label]) => {
              const st = liveStatuses[key] || "Pending";
              return (
                <div
                  key={key}
                  className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 flex items-center justify-between gap-2"
                >
                  <span className="font-medium text-white truncate">{label}</span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${statusBadgeStyle(
                      st
                    )}`}
                  >
                    {st}
                  </span>
                </div>
              );
            })}
          </div>

          {liveMessages.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-[11px] font-mono text-slate-300 space-y-1 max-h-40 overflow-y-auto">
              {liveMessages.map((msg, i) => (
                <div key={i}>• {msg}</div>
              ))}
            </div>
          )}

          {liveStream?.error && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs text-amber-200">
              {liveStream.error}
            </div>
          )}
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="space-y-4">
        {queryControls}
        <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
          <p className="text-sm text-slate-400 mb-3">
            Start a real-time LangGraph Supervisor research task to monitor agents live,
            generate a 10-section classified report, and export to PDF or Markdown.
          </p>
          <button
            type="button"
            onClick={() => triggerRun()}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Generate Full AI Research Report
          </button>
        </div>
      </div>
    );
  }

  const { task, report, agent_results } = data;
  const supervisorResult = (agent_results || []).find(
    (a) => a.agent_name === "supervisor_agent"
  );
  const supOut = supervisorResult?.output_payload || {};
  const structured =
    report?.structured_report && Object.keys(report.structured_report).length > 0
      ? report.structured_report
      : supOut.structured_report || {};

  const stances = supOut.stances || {};
  const agentStatuses = supOut.agent_statuses || structured.agent_statuses || {};
  const retryCounts = supOut.retry_counts || structured.retry_counts || {};
  const validationResults = supOut.validation_results || structured.validation_results || {};
  const researchPlan = supOut.research_plan || structured.research_plan || [];
  const conflictingFindings = supOut.conflicting_findings || structured.conflicting_findings || [];
  const executionLogs = supOut.execution_logs || [];
  const finalStatus = supOut.final_report_status || report?.report_status || "Completed";

  const overview = structured.company_overview || {};
  const fundSec = structured.fundamental_analysis || {};
  const techSec = structured.technical_analysis || {};
  const newsSec = structured.news_sentiment || {};
  const riskSec = structured.risk_assessment || {};
  const limitations = structured.limitations || [];
  const classified = structured.classified_statements || [];
  const filteredClassified =
    classFilter === "ALL"
      ? classified
      : classified.filter((c) => c.category === classFilter);
  const sourcesList = structured.sources?.length ? structured.sources : report?.sources || [];

  const SectionHeader = ({ sectionKey, title }) => (
    <button
      type="button"
      onClick={() => toggleSection(sectionKey)}
      className="w-full flex items-center justify-between text-left text-sm font-semibold text-white"
    >
      <span>{title}</span>
      {openSections[sectionKey] ? (
        <ChevronDown className="h-4 w-4 text-slate-400" />
      ) : (
        <ChevronRight className="h-4 w-4 text-slate-400" />
      )}
    </button>
  );

  return (
    <div className="space-y-5">
      {queryControls}

      {/* Executive Summary & Export Header */}
      <div className="rounded-2xl border border-emerald-500/30 bg-slate-900/80 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Bot className="h-5 w-5 text-emerald-400" />
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-semibold text-white">
                  Consolidated AI Research Report — {report.company_name || report.ticker} ({report.ticker})
                </h3>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${statusBadgeStyle(
                    finalStatus
                  )}`}
                >
                  {finalStatus}
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Task ID: <span className="font-mono">{task.id}</span> • Period:{" "}
                {task.analysis_period?.toUpperCase()} • Generated:{" "}
                {new Date(report.generated_at).toLocaleString()}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={downloading === "pdf"}
              onClick={() => handleExportPdf(task.id, report.ticker)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-60"
            >
              <FileDown className="h-3.5 w-3.5" />
              {downloading === "pdf" ? "Exporting PDF..." : "Download PDF"}
            </button>
            <button
              type="button"
              disabled={downloading === "md"}
              onClick={() => handleExportMarkdown(task.id, report.ticker)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-60"
            >
              <Download className="h-3.5 w-3.5" />
              Download .md
            </button>
            <button
              type="button"
              onClick={() => setShowLogs((s) => !s)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              <Activity className="h-3.5 w-3.5" />
              Logs ({executionLogs.length})
            </button>
            <button
              type="button"
              onClick={() => setShowTrace((s) => !s)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              <Code2 className="h-3.5 w-3.5" />
              Trace
            </button>
          </div>
        </div>

        {exportError && (
          <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-300">
            {exportError}
          </div>
        )}

        <p className="mt-3 text-sm leading-relaxed text-slate-200">
          {report.executive_summary}
        </p>

        <p className="mt-2 text-[11px] text-amber-300/90">
          Informational research synthesis only — not guaranteed stock returns or personalized financial advice.
        </p>

        <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          {[
            { label: "Fundamental", val: stances.fundamental },
            { label: "Technical", val: stances.technical },
            { label: "News Sentiment", val: stances.news_sentiment },
            { label: "Risk Profile", val: stances.risk },
          ].map((s) => (
            <div
              key={s.label}
              className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
            >
              <div className="text-slate-400">{s.label}</div>
              <div className="mt-1 font-semibold text-white">{s.val || "N/A"}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Agent Monitoring & Execution Status */}
      {Object.keys(agentStatuses).length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <ListChecks className="h-4 w-4 text-emerald-400" />
            Supervisor Agent Execution Status
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            {Object.entries(AGENT_DISPLAY_NAMES).map(([key, label]) => {
              const st = agentStatuses[key] || "Skipped";
              const retries = retryCounts[key] ?? 0;
              const val = validationResults[key];
              return (
                <div
                  key={key}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-white truncate">{label}</span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${statusBadgeStyle(
                        st
                      )}`}
                    >
                      {st}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400 flex justify-between">
                    <span>Retries: {retries}</span>
                    {val && (
                      <span className={val.is_valid ? "text-emerald-400" : "text-rose-400"}>
                        {val.is_valid ? "Validated" : "Incomplete"}
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
          {researchPlan.length > 0 && (
            <ul className="text-[11px] text-slate-400 space-y-0.5 pt-1">
              {researchPlan.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ul>
          )}
          {showLogs && executionLogs.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-slate-300 space-y-1 max-h-52 overflow-y-auto">
              {executionLogs.map((log, i) => (
                <div key={i}>
                  <span className="text-slate-500">[{log.stage}]</span> {log.message}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Information Classification Explorer */}
      {classified.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
          <SectionHeader
            sectionKey="classification"
            title={`Information Classification (${classified.length} Tagged Findings)`}
          />
          {openSections.classification && (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2 text-[11px]">
                {["ALL", "Factual Data", "Calculated Metric", "AI-Generated Interpretation"].map(
                  (cat) => (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setClassFilter(cat)}
                      className={`rounded-full border px-2.5 py-1 transition ${
                        classFilter === cat
                          ? "border-emerald-500 bg-emerald-500/15 text-emerald-300 font-semibold"
                          : "border-slate-700 bg-slate-950 text-slate-400 hover:text-white"
                      }`}
                    >
                      {cat}
                    </button>
                  )
                )}
              </div>
              <div className="space-y-2 text-xs">
                {filteredClassified.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 flex flex-wrap items-start justify-between gap-2"
                  >
                    <div className="flex-1 min-w-[200px]">
                      <div className="text-slate-200">{item.statement}</div>
                      <div className="mt-1 text-[11px] text-slate-500">
                        {item.section} • {item.agent} • {item.source}
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[10px] font-semibold ${classificationBadge(
                        item.category
                      )}`}
                    >
                      {item.category}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Structured 10-Section Expandable Report */}
      {structured.company_overview && (
        <div className="space-y-4">
          {/* 3.2 Company Overview */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <SectionHeader sectionKey="overview" title="3.2 Company Overview" />
            {openSections.overview && (
              <div className="space-y-2 text-xs text-slate-300">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <div className="text-slate-400">Exchange</div>
                    <div className="font-semibold text-white">{overview.exchange}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <div className="text-slate-400">Sector</div>
                    <div className="font-semibold text-white">{overview.sector}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <div className="text-slate-400">Industry</div>
                    <div className="font-semibold text-white">{overview.industry}</div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <div className="text-slate-400">Market Cap</div>
                    <div className="font-semibold text-white">{overview.market_cap_formatted}</div>
                  </div>
                </div>
                <p className="leading-relaxed text-slate-300">
                  {overview.operations_and_products_summary}
                </p>
              </div>
            )}
          </div>

          {/* 3.3 Fundamental Analysis Table */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <SectionHeader sectionKey="fundamental" title="3.3 Fundamental Analysis" />
            {openSections.fundamental && (
              <div className="overflow-x-auto text-xs">
                {fundSec.metrics_table?.length ? (
                  <table className="w-full text-left">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="py-2 pr-4">Metric</th>
                        <th className="py-2 px-3">Value</th>
                        <th className="py-2 pl-3">Classification</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70 text-slate-200">
                      {fundSec.metrics_table.map((row) => (
                        <tr key={row.metric}>
                          <td className="py-2 pr-4 text-slate-300">{row.metric}</td>
                          <td className="py-2 px-3 font-semibold text-white">{row.value}</td>
                          <td className="py-2 pl-3">
                            <span
                              className={`rounded-full border px-2 py-0.5 text-[10px] ${classificationBadge(
                                row.classification
                              )}`}
                            >
                              {row.classification}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : (
                  <p className="text-slate-400">Fundamental metrics unavailable/skipped.</p>
                )}
              </div>
            )}
          </div>

          {/* 3.4 Technical Analysis + Embedded Chart */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <SectionHeader sectionKey="technical" title="3.4 Technical Analysis & Chart" />
            {openSections.technical && (
              <div className="space-y-3 text-xs">
                <div className="text-slate-300">
                  Trend: <strong className="text-white">{techSec.trend}</strong> • RSI(14):{" "}
                  <strong>{techSec.indicators?.rsi_14 ?? "N/A"}</strong> • MACD:{" "}
                  <strong>{techSec.indicators?.macd ?? "N/A"}</strong> • Bollinger:{" "}
                  <strong>
                    [{techSec.indicators?.bb_lower ?? "N/A"},{" "}
                    {techSec.indicators?.bb_upper ?? "N/A"}]
                  </strong>
                </div>
                {techSec.chart_series?.length > 0 && (
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={techSec.chart_series}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 10 }} minTickGap={25} />
                        <YAxis domain={["auto", "auto"]} tick={{ fill: "#94a3b8", fontSize: 10 }} width={55} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#0f172a",
                            borderColor: "#334155",
                            borderRadius: "8px",
                            fontSize: "11px",
                          }}
                        />
                        <Legend wrapperStyle={{ fontSize: "11px" }} />
                        <Line type="monotone" dataKey="close" name="Close" stroke="#10b981" dot={false} strokeWidth={2} />
                        <Line type="monotone" dataKey="sma_20" name="SMA 20" stroke="#38bdf8" dot={false} strokeWidth={1.3} />
                        <Line type="monotone" dataKey="bb_upper" name="BB Upper" stroke="#94a3b8" strokeDasharray="3 3" dot={false} />
                        <Line type="monotone" dataKey="bb_lower" name="BB Lower" stroke="#94a3b8" strokeDasharray="3 3" dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* 3.5 News & Sentiment */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <SectionHeader sectionKey="news" title="3.5 News & Sentiment Summary" />
            {openSections.news && (
              <div className="space-y-2 text-xs text-slate-300">
                <div>
                  Overall: <strong className="text-white">{newsSec.overall_sentiment}</strong> •{" "}
                  {newsSec.article_count || 0} article(s)
                </div>
                {(newsSec.articles || []).slice(0, 5).map((art, i) => (
                  <div key={i} className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5">
                    <a
                      href={art.url || "#"}
                      target="_blank"
                      rel="noreferrer"
                      className="font-semibold text-white hover:text-emerald-400"
                    >
                      {art.title}
                    </a>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      {art.sentiment_label} • {art.publisher} • {art.published_at}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 3.6 Risk Assessment & 3.7 Conflicting Findings */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <SectionHeader
              sectionKey="conflicts"
              title={`3.6–3.7 Risk Assessment & Conflicting Findings (${conflictingFindings.length})`}
            />
            {openSections.conflicts && (
              <div className="space-y-2.5 text-xs text-slate-300">
                <div>
                  Risk Level: <strong className="text-white">{riskSec.risk_level}</strong> (
                  {riskSec.risk_score ?? "N/A"}/100) • Volatility:{" "}
                  {riskSec.historical_volatility_pct ?? "N/A"}% • Max Drawdown: -
                  {riskSec.max_drawdown_pct ?? "N/A"}%
                </div>
                {conflictingFindings.length ? (
                  conflictingFindings.map((cf, i) => (
                    <div
                      key={i}
                      className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-amber-100"
                    >
                      <GitCompare className="inline h-3.5 w-3.5 mr-1 text-amber-300" />
                      <strong>{cf.agents}:</strong> {cf.conflict} — {cf.detail}
                    </div>
                  ))
                ) : (
                  <div className="text-emerald-400">No major cross-agent conflicts detected.</div>
                )}
              </div>
            )}
          </div>

          {/* 3.9 Limitations & 3.10 Overall Insights */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
            <SectionHeader
              sectionKey="limitations"
              title="3.9–3.10 Data Limitations & Overall Research Insights"
            />
            {openSections.limitations && (
              <div className="space-y-2.5 text-xs text-slate-300">
                {limitations.length > 0 && (
                  <ul className="list-disc pl-4 text-amber-200/90 space-y-1">
                    {limitations.map((l, i) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                )}
                <p className="leading-relaxed text-slate-200">
                  {structured.overall_insights}
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Full Markdown Report Body */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-3">
          <FileText className="h-4 w-4 text-emerald-400" />
          Full Markdown Report
        </div>
        <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-slate-200 bg-slate-950/70 border border-slate-800 rounded-xl p-4">
          {report.report_markdown}
        </pre>
      </div>

      {/* 3.8 Supporting Sources & Timestamps */}
      {sourcesList.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
          <SectionHeader
            sectionKey="sources"
            title={`3.8 Supporting Sources & Timestamps (${sourcesList.length})`}
          />
          {openSections.sources && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
              {sourcesList.map((src, idx) => (
                <a
                  key={idx}
                  href={src.url}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-sky-400 hover:border-sky-500/40"
                >
                  <div className="min-w-0">
                    <div className="truncate">{src.source_name || src.label}</div>
                    {src.retrieved_at && (
                      <div className="text-[10px] text-slate-500 truncate">
                        {src.agent} • Retrieved {src.retrieved_at}
                      </div>
                    )}
                  </div>
                  <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                </a>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Full LangGraph Multi-Agent Trace */}
      {showTrace && (
        <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 text-xs space-y-3">
          <div className="font-semibold text-emerald-400">
            Stored MongoDB Agent Executions ({agent_results?.length || 0} agents)
          </div>
          {(agent_results || []).map((ag) => (
            <details
              key={ag.id}
              className="rounded-xl border border-slate-800 bg-slate-900/60 p-3"
            >
              <summary className="cursor-pointer font-mono text-xs text-white">
                {ag.agent_name} — status: {ag.status}
              </summary>
              <pre className="mt-2 overflow-x-auto text-[11px] text-slate-300 max-h-72">
                {JSON.stringify(
                  {
                    input: ag.input_payload,
                    output:
                      ag.agent_name === "technical_agent"
                        ? {
                            ...ag.output_payload,
                            chart_series: `[${
                              ag.output_payload?.chart_series?.length || 0
                            } points]`,
                          }
                        : ag.output_payload,
                  },
                  null,
                  2
                )}
              </pre>
            </details>
          ))}
        </div>
      )}
    </div>
  );
}
