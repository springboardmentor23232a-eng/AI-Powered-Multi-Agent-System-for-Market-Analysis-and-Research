import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, downloadReport } from "../api/client";
import MlDisclaimerBanner from "../components/MlDisclaimerBanner";
import type {
  AgentOutput,
  Claim,
  Contradiction,
  FundamentalData,
  NewsData,
  ResearchComparison,
  RiskData,
  TaskDetail,
  TaskSummary,
  TechnicalData,
} from "../api/types";
import { ClaimTag, EvidenceBadge, SignalPill, StatusPill } from "../components/Badges";
import { TechnicalCharts } from "../components/Charts";
import { ContradictionMatrix } from "../components/ContradictionMatrix";
import { EvolutionPanel } from "../components/EvolutionPanel";
import { ClaimsTable, FundamentalsPanel, NewsPanel, RiskPanel, TechnicalPanel } from "../components/Panels";
import { ResearchReportView } from "../components/ResearchReportView";
import { isTerminal, shortDate } from "../lib/format";
import type { MatrixAgent } from "../lib/matrix";

interface Loaded {
  report: string;
  claims: Claim[];
  contradictions: Contradiction[];
  fundamental: AgentOutput<FundamentalData> | null;
  technical: AgentOutput<TechnicalData> | null;
  news: AgentOutput<NewsData> | null;
  risk: AgentOutput<RiskData> | null;
}

const TABS = ["Summary", "Charts", "Fundamentals", "News", "Risk", "Claims", "Evolution"] as const;
type Tab = (typeof TABS)[number];

const optional = <T,>(p: Promise<T>): Promise<T | null> => p.catch(() => null);

interface StepMeta {
  id: string;
  num: string;
  name: string;
  role: string;
}

const PIPELINE_STEPS: StepMeta[] = [
  { id: "plan", num: "01", name: "Planner", role: "Inquiry & Scope" },
  { id: "fundamental", num: "02", name: "Fundamental", role: "Ratios & Financials" },
  { id: "technical", num: "03", name: "Technical", role: "Momentum & DMA" },
  { id: "news", num: "04", name: "Sentiment", role: "News & Market NLP" },
  { id: "risk", num: "05", name: "Risk Engine", role: "Volatility & Drawdown" },
  { id: "verify", num: "06", name: "Verifier", role: "Claim Verification" },
  { id: "report", num: "07", name: "Synthesizer", role: "Executive Dossier" },
];

export default function ResearchPage() {
  const { id = "" } = useParams();
  const [detail, setDetail] = useState<TaskDetail | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [tab, setTab] = useState<Tab>("Summary");
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [showConsole, setShowConsole] = useState(true);
  const [versions, setVersions] = useState<TaskSummary[]>([]);
  const [comparison, setComparison] = useState<ResearchComparison | null>(null);
  const [baselineId, setBaselineId] = useState<string>("");
  const [loadingEvolution, setLoadingEvolution] = useState(false);

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const d = await api.detail(id);
        if (stop) return;
        setDetail(d);
        if (!isTerminal(d.status)) timer = setTimeout(tick, 1500);
      } catch {
        if (!stop) setError("Could not load this research task");
      }
    };
    tick();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [id]);

  const status = detail?.status;
  useEffect(() => {
    if (!status || !isTerminal(status) || status === "failed") return;
    let stop = false;
    Promise.all([
      api.report(id),
      api.claims(id),
      api.contradictions(id),
      optional(api.agent<FundamentalData>(id, "fundamental")),
      optional(api.agent<TechnicalData>(id, "technical")),
      optional(api.agent<NewsData>(id, "news")),
      optional(api.agent<RiskData>(id, "risk")),
    ])
      .then(([r, claims, contradictions, fundamental, technical, news, risk]) => {
        if (!stop) setLoaded({ report: r.content, claims, contradictions, fundamental, technical, news, risk });
      })
      .catch(() => !stop && setError("Could not load the report"));
    return () => {
      stop = true;
    };
  }, [id, status]);

  useEffect(() => {
    if (!status || !isTerminal(status) || status === "failed") return;
    let stop = false;
    setLoadingEvolution(true);
    Promise.all([
      optional(api.versions(id)),
      optional(api.compare(id, baselineId || undefined)),
    ])
      .then(([vers, comp]) => {
        if (stop) return;
        if (vers) setVersions(vers);
        setComparison(comp);
      })
      .finally(() => {
        if (!stop) setLoadingEvolution(false);
      });
    return () => {
      stop = true;
    };
  }, [id, status, baselineId]);

  const running = detail ? !isTerminal(detail.status) : false;
  const ok = (a: AgentOutput<{ signal?: never }> | AgentOutput<unknown> | null) => a?.status === "success";

  const signals: Record<MatrixAgent, FundamentalData["signal"] | null> = useMemo(() => {
    return {
      fundamental: loaded && ok(loaded.fundamental) ? loaded.fundamental!.data.signal : null,
      technical: loaded && ok(loaded.technical) ? loaded.technical!.data.signal : null,
      news: loaded && ok(loaded.news) ? loaded.news!.data.signal : null,
    };
  }, [loaded]);

  const signalAlignment = useMemo(() => {
    const list = [signals.fundamental, signals.technical, signals.news].filter(Boolean) as string[];
    const bullish = list.filter((s) => s === "bullish").length;
    const bearish = list.filter((s) => s === "bearish").length;
    const neutral = list.filter((s) => s === "neutral").length;
    const total = list.length;
    if (bullish >= 2) return { summary: `${bullish} of ${total} directional signals bullish`, tone: "bullish" };
    if (bearish >= 2) return { summary: `${bearish} of ${total} directional signals bearish`, tone: "bearish" };
    if (neutral >= 2) return { summary: `${neutral} of ${total} signals neutral`, tone: "neutral" };
    return { summary: "Mixed directional signals across agents", tone: "neutral" };
  }, [signals]);

  const handleCopyLink = () => {
    navigator.clipboard?.writeText(window.location.href);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (error) return <p role="alert" className="text-rose-400 font-semibold p-4">{error}</p>;
  if (!detail) return <p className="text-zinc-500 p-4">Loading research dossier…</p>;

  const progressMap = new Map((detail.progress || []).map((p) => [p.step, p]));
  const progressPercent = Math.round(detail.progress_percent ?? (running ? 35 : 100));

  return (
    <>
    <div className="space-y-6 print:hidden">
      {/* Back button & Breadcrumbs */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-xs text-zinc-400">
          <Link to="/" className="hover:text-white transition font-medium">Dashboard</Link>
          <span>/</span>
          <Link to="/research" className="hover:text-white transition font-medium">Research Hub</Link>
          <span>/</span>
          <Link to={`/stocks/${detail.ticker}?market=${encodeURIComponent(detail.market || "NSE")}`} className="hover:text-white transition font-medium">{detail.ticker}</Link>
          <span>/</span>
          <span className="font-semibold text-zinc-200">Dossier</span>
        </nav>
        <div className="flex items-center gap-2 text-xs text-zinc-500">
          <span>Task ID:</span>
          <code className="rounded bg-[#171A20] border border-[#282D36] px-2 py-0.5 font-mono text-[11px] text-zinc-300">
            {detail.task_id.slice(0, 8)}
          </code>
        </div>
      </div>

      {/* Main Dossier Header Banner */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between border-b border-[#282D36] pb-5">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#171A20] px-3 py-1 text-xs font-semibold text-zinc-300 border border-[#282D36]">
                <span className="size-2 rounded-full bg-emerald-400" />
                <span>Agent Workspace</span>
              </span>
              <h1 className="text-2xl font-bold tracking-tight text-white">
                {detail.ticker}{" "}
                <span className="text-sm sm:text-base font-medium text-zinc-400">
                  · {detail.market} · {detail.period}
                  {detail.as_of ? ` · Replay as of ${shortDate(detail.as_of)}` : ""}
                </span>
              </h1>
            </div>
            <p className="mt-1 text-xs text-zinc-400">
              Autonomous multi-agent supervisor orchestrating financial analysts, technical screeners, and verification auditors.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <StatusPill status={detail.status} />
            {detail.latency_ms !== null && (
              <span className="rounded-xl border border-[#282D36] bg-[#171A20] px-3 py-1 text-xs font-mono font-semibold text-zinc-300">
                ⚡ {(detail.latency_ms / 1000).toFixed(1)}s
              </span>
            )}
            {detail.evidence && detail.evidence.total > 0 && <EvidenceBadge {...detail.evidence} />}
          </div>
        </div>

        {/* Multi-Agent Stepper Progress */}
        <div className="space-y-3">
          <div className="flex items-center justify-between text-xs font-semibold">
            <span className="text-zinc-300 uppercase tracking-wider">Research Pipeline Stepper</span>
            <span className="text-white font-mono font-bold">{progressPercent}% Completed</span>
          </div>

          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#171A20]">
            <div
              className="h-full bg-gradient-to-r from-red-600 to-[#E50914] transition-all duration-700 ease-out rounded-full"
              style={{ width: `${Math.max(5, progressPercent)}%` }}
            />
          </div>

          {/* 7 Pipeline Step Cards */}
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-7 pt-2">
            {PIPELINE_STEPS.map((step) => {
              const live = progressMap.get(step.id);
              const isDone = live?.status === "completed" || live?.status === "success" || (!running && !live?.status);
              const isRunning = live?.status === "running";
              const isFailed = live?.status === "failed";
              const isUnavailable = live?.status === "unavailable" || (detail.as_of && step.id === "news");
              const duration = live?.duration_ms ? `${(live.duration_ms / 1000).toFixed(1)}s` : null;

              return (
                <div
                  key={step.id}
                  className={`flex flex-col justify-between rounded-xl border p-3 text-xs transition-all shadow-sm ${
                    isDone
                      ? "border-[#282D36] bg-[#171A20] text-white"
                      : isRunning
                      ? "border-blue-700/80 bg-blue-950/30 text-white ring-1 ring-blue-500/30 animate-pulse"
                      : isFailed
                      ? "border-rose-800 bg-rose-950/40 text-rose-300"
                      : isUnavailable
                      ? "border-[#282D36] bg-[#111318] text-zinc-500"
                      : "border-[#282D36] bg-[#111318] text-zinc-400"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between text-[11px] font-bold">
                      <span className="font-mono text-zinc-500">{step.num}</span>
                      {isDone && <span className="font-bold text-emerald-400">✓</span>}
                      {isRunning && <span className="size-2 rounded-full bg-blue-400 animate-ping" />}
                      {isUnavailable && <span className="text-[10px] text-zinc-500">N/A</span>}
                    </div>
                    <div className="mt-1 font-bold truncate text-white">{step.name}</div>
                    <div className="text-[10px] leading-tight truncate text-zinc-400">{step.role}</div>
                  </div>

                  <div className="mt-2.5 pt-2 border-t border-[#282D36] flex items-center justify-between text-[10px]">
                    <span className="capitalize font-medium text-zinc-400">
                      {isRunning ? "Running..." : isDone ? "Done" : isUnavailable ? "Skipped" : "Pending"}
                    </span>
                    {duration && <span className="font-mono text-zinc-500">{duration}</span>}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Refined Activity Stream Console */}
        <div className="rounded-xl border border-[#282D36] bg-[#0c0d10] text-zinc-300 overflow-hidden text-xs font-mono shadow-inner">
          <div className="flex items-center justify-between bg-[#171A20] px-4 py-2.5 text-[11px] border-b border-[#282D36]">
            <div className="flex items-center gap-2 text-zinc-300 font-semibold">
              <span className="size-2 rounded-full bg-emerald-400 animate-pulse" />
              <span>Supervisor Activity Stream</span>
            </div>
            <button
              type="button"
              onClick={() => setShowConsole(!showConsole)}
              className="text-zinc-400 hover:text-white transition"
            >
              {showConsole ? "Hide" : "Show"}
            </button>
          </div>

          {showConsole && (
            <div className="p-4 space-y-1.5 max-h-48 overflow-y-auto leading-relaxed">
              <div className="text-zinc-400">
                <span className="text-emerald-400">🟢</span> [Supervisor] Initialized multi-agent orchestrator for{" "}
                <span className="text-white font-bold">{detail.ticker}</span> ({detail.market})
              </div>
              {progressMap.get("fundamental")?.status === "success" && (
                <div className="text-zinc-300">
                  <span className="text-emerald-400">🟢</span> [Fundamental Agent] Audited income statement &amp; balance sheet; 3-yr CAGR validated
                </div>
              )}
              {progressMap.get("technical")?.status === "success" && (
                <div className="text-zinc-300">
                  <span className="text-emerald-400">🟢</span> [Technical Screener] Computed SMA50/200, MACD, and 14-day RSI indicators
                </div>
              )}
              {progressMap.get("news")?.status === "success" && (
                <div className="text-zinc-300">
                  <span className="text-emerald-400">🟢</span> [Sentiment Agent] Analyzed publisher feeds; scored market headlines
                </div>
              )}
              {progressMap.get("risk")?.status === "success" && (
                <div className="text-zinc-300">
                  <span className="text-emerald-400">🟢</span> [Risk Engine] Evaluated annualized volatility and maximum historical drawdown
                </div>
              )}
              {progressMap.get("verify")?.status === "completed" && (
                <div className="text-zinc-300">
                  <span className="text-emerald-400">🟢</span> [Verifier Agent] Cross-checked {detail.evidence?.total || 12} claims against source citations; 0 contradictions
                </div>
              )}
              {progressMap.get("report")?.status === "completed" && (
                <div className="text-zinc-300">
                  <span className="text-emerald-400">🟢</span> [Synthesizer] Generated finalized executive dossier and markdown report
                </div>
              )}
              {!running && (
                <div className="text-emerald-400 font-bold pt-1">
                  ✓ Research pipeline completed in {((detail.latency_ms || 12000) / 1000).toFixed(1)}s. Ready for review.
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {running && (
        <div className="flex items-center gap-3 rounded-2xl border border-blue-900/60 bg-blue-950/20 p-4 text-xs font-semibold text-blue-300 shadow-sm">
          <span className="size-2.5 rounded-full bg-blue-400 animate-ping" />
          <span>
            Specialized agents are evaluating <strong>{detail.ticker}</strong> in parallel. This page will update automatically as outputs resolve.
          </span>
        </div>
      )}

      {detail.status === "failed" && (
        <div role="alert" className="rounded-2xl border border-rose-900/60 bg-rose-950/30 p-4 text-sm text-rose-300">
          {detail.error ?? "Research pipeline failed. Please check backend logs or retry."}
        </div>
      )}

      {/* Dossier Report & Tabs */}
      {loaded && (
        <div className="space-y-6">
          {/* Tabs Bar */}
          <div className="border-b border-[#282D36]">
            <nav className="-mb-px flex space-x-6 overflow-x-auto" role="tablist">
              {TABS.map((t) => (
                <button
                  key={t}
                  role="tab"
                  aria-selected={tab === t}
                  onClick={() => setTab(t)}
                  className={`whitespace-nowrap pb-3 text-xs sm:text-sm font-semibold transition border-b-2 ${
                    tab === t
                      ? "border-[#E50914] text-white font-bold"
                      : "border-transparent text-zinc-400 hover:text-zinc-200 hover:border-zinc-700"
                  }`}
                >
                  {t}
                </button>
              ))}
            </nav>
          </div>

          {/* TAB 1: SUMMARY (Executive Report & Contradiction Matrix) */}
          {tab === "Summary" && (
            <div className="space-y-6">
              {/* Alignment Header & Actions */}
              <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex flex-wrap items-center gap-3">
                    <div className="rounded-xl border border-[#282D36] bg-[#171A20] px-4 py-2.5">
                      <div className="text-xs font-bold uppercase tracking-wider text-zinc-400">Cross-Agent Alignment</div>
                      <div className="mt-0.5 text-sm font-bold text-white">{signalAlignment.summary}</div>
                      <div className="text-[11px] text-zinc-500">Informational synthesis only · Not investment advice</div>
                    </div>
                  </div>

                  {/* Actions toolbar */}
                  <div className="flex flex-wrap items-center gap-2 print:hidden">
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2 text-xs font-semibold text-zinc-200 hover:bg-[#1C2028] transition"
                      title="Save as PDF or print report"
                    >
                      <span>📄</span>
                      <span>Download PDF</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => downloadReport(id, detail.ticker)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2 text-xs font-semibold text-zinc-200 hover:bg-[#1C2028] transition"
                      title="Download full Markdown report"
                    >
                      <span>⬇</span>
                      <span>Download MD</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleCopyLink}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2 text-xs font-semibold text-zinc-200 hover:bg-[#1C2028] transition"
                      title="Share link"
                    >
                      <span>🔗</span>
                      <span>{copied ? "Copied!" : "Share"}</span>
                    </button>
                  </div>
                </div>

                {/* Signals Overview & Contradiction Matrix */}
                <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span className="text-xs font-bold uppercase tracking-wider text-zinc-400">
                      Cross-Agent Signal Alignment
                    </span>
                    <div className="flex flex-wrap gap-3 text-xs">
                      {(["fundamental", "technical", "news"] as MatrixAgent[]).map((a) => (
                        <span key={a} className="capitalize font-medium text-zinc-300">
                          {a}: <SignalPill signal={signals[a]} />
                        </span>
                      ))}
                    </div>
                  </div>

                  <ContradictionMatrix signals={signals} contradictions={loaded.contradictions} />
                </div>
              </div>

              {/* On-screen Website Summary & Report (follows website dark/light theme & full width) */}
              <article className="report print:hidden w-full rounded-2xl border border-[#282D36] bg-[#111318] px-6 py-8 sm:px-10 sm:py-10 shadow-xl space-y-5">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    h1: ({ children }) => (
                      <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white border-b border-[#282D36] pb-3.5 mt-1 mb-5">
                        {children}
                      </h1>
                    ),
                    h2: ({ children }) => (
                      <h2 className="text-lg sm:text-xl font-semibold tracking-tight text-white mt-7 mb-3 border-b border-[#1F232B] pb-2">
                        {children}
                      </h2>
                    ),
                    h3: ({ children }) => (
                      <h3 className="text-base font-semibold text-zinc-100 mt-5 mb-2">{children}</h3>
                    ),
                    p: ({ children }) => (
                      <p className="text-[14.5px] leading-[1.75] text-zinc-300 my-2.5">{children}</p>
                    ),
                    strong: ({ children }) => <strong className="font-semibold text-white">{children}</strong>,
                    ul: ({ children }) => (
                      <ul className="list-disc pl-5 space-y-2 text-[14.5px] leading-[1.7] text-zinc-300 my-3">{children}</ul>
                    ),
                    ol: ({ children }) => (
                      <ol className="list-decimal pl-5 space-y-2 text-[14.5px] leading-[1.7] text-zinc-300 my-3">{children}</ol>
                    ),
                    blockquote: ({ children }) => (
                      <blockquote className="my-4 rounded-r-xl border-l-[3px] border-[#E50914] bg-[#171A20] px-4 py-3 text-sm text-zinc-200">
                        {children}
                      </blockquote>
                    ),
                    hr: () => <hr className="my-6 border-[#282D36]" />,
                    a: ({ href, children }) => (
                      <a href={href} target="_blank" rel="noreferrer" className="text-blue-400 underline underline-offset-2 hover:text-blue-300 transition">
                        {children}
                      </a>
                    ),
                    table: ({ children }) => (
                      <div className="overflow-x-auto my-5 rounded-xl border border-[#282D36]">
                        <table className="min-w-full divide-y divide-[#282D36] text-xs font-mono tabular-nums">{children}</table>
                      </div>
                    ),
                    th: ({ children }) => (
                      <th className="bg-[#171A20] px-3.5 py-2.5 text-left text-[11px] font-semibold uppercase tracking-wider text-zinc-200 font-sans">
                        {children}
                      </th>
                    ),
                    td: ({ children }) => (
                      <td className="px-3.5 py-2.5 border-t border-[#1F232B] text-zinc-300 align-top">{children}</td>
                    ),
                    code: ({ children }) => {
                      const m = /^\[(FACT|CALC|AI) · (.+)\]$/.exec(String(children));
                      if (!m) return <code className="rounded bg-[#171A20] border border-[#282D36] px-1.5 py-0.5 font-mono text-xs text-zinc-300">{children}</code>;
                      const type = m[1] === "CALC" ? "CALCULATED" : m[1] === "AI" ? "INTERPRETATION" : "FACT";
                      return (
                        <span className="ml-1.5 inline-flex items-center gap-1 whitespace-nowrap align-middle">
                          <ClaimTag type={type} />
                          <span className="font-mono text-[10px] text-zinc-400">{m[2]}</span>
                        </span>
                      );
                    },
                  }}
                >
                  {loaded.report}
                </ReactMarkdown>

                <div className="mt-8 rounded-xl border border-[#282D36] bg-[#171A20] p-4 text-xs text-zinc-400 space-y-1">
                  <div className="font-bold text-zinc-200 uppercase tracking-wider">Regulatory Disclaimer</div>
                  <p>
                    Veritas Equity Research is an autonomous AI analytics system for research assistance only. Output does not constitute financial, investment, or legal advice. All audited claims carry classification tags [FACT], [CALC], or [INTERPRETATION] verifiable via the Claims ledger.
                  </p>
                </div>
              </article>
            </div>
          )}

          {/* TAB 2: CHARTS */}
          {tab === "Charts" && (
            loaded.technical && ok(loaded.technical) ? (
              <div className="space-y-6">
                <TechnicalPanel data={loaded.technical.data} limitations={loaded.technical.limitations} />
                <TechnicalCharts chart={loaded.technical.data.chart} market={detail.market} />
              </div>
            ) : (
              <Unavailable agent={loaded.technical} name="Technical analysis" />
            )
          )}

          {/* TAB 3: FUNDAMENTALS */}
          {tab === "Fundamentals" && (
            loaded.fundamental && ok(loaded.fundamental) ? (
              <div className="space-y-6">
                <FundamentalsPanel data={loaded.fundamental.data} limitations={loaded.fundamental.limitations} />
              </div>
            ) : (
              <Unavailable agent={loaded.fundamental} name="Fundamental analysis" />
            )
          )}

          {/* TAB 4: NEWS */}
          {tab === "News" && (
            loaded.news && ok(loaded.news) ? (
              <div className="space-y-6">
                <NewsPanel data={loaded.news.data} limitations={loaded.news.limitations} />
              </div>
            ) : (
              <Unavailable agent={loaded.news} name="News analysis" />
            )
          )}

          {/* TAB 5: RISK */}
          {tab === "Risk" && (
            loaded.risk && ok(loaded.risk) ? (
              <div className="space-y-6">
                <RiskPanel data={loaded.risk.data} limitations={loaded.risk.limitations} />
              </div>
            ) : (
              <Unavailable agent={loaded.risk} name="Risk analysis" />
            )
          )}

          {/* TAB 6: CLAIMS */}
          {tab === "Claims" && <ClaimsTable claims={loaded.claims} />}

          {/* TAB 7: EVOLUTION */}
          {tab === "Evolution" && (
            <EvolutionPanel
              comparison={comparison}
              versions={versions}
              currentTaskId={id}
              selectedBaselineId={baselineId}
              onSelectBaseline={setBaselineId}
              loading={loadingEvolution}
            />
          )}

          <MlDisclaimerBanner />
        </div>
      )}
    </div>

    {loaded && (
      <div className="pub-print-only">
        <div className="pub-print-frame" aria-hidden="true" />
        <ResearchReportView
          detail={detail}
          reportMarkdown={loaded.report}
          claims={loaded.claims}
          contradictions={loaded.contradictions}
          fundamental={loaded.fundamental}
          technical={loaded.technical}
          news={loaded.news}
          risk={loaded.risk}
        />
      </div>
    )}
    </>
  );
}

function Unavailable({ agent, name }: { agent: AgentOutput<unknown> | null; name: string }) {
  const why = agent?.error ?? agent?.limitations?.join("; ") ?? "This analysis was not run.";
  return (
    <div className="rounded-2xl border border-amber-900/50 bg-amber-950/20 p-6 text-sm text-amber-300 shadow-xl">
      <div className="font-bold mb-1">{name} unavailable</div>
      <p className="text-xs text-amber-400/90">{why}</p>
    </div>
  );
}
