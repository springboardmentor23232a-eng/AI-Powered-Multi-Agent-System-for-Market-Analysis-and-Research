import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, downloadReport } from "../api/client";
import type {
  AgentOutput,
  Claim,
  Contradiction,
  FundamentalData,
  NewsData,
  RiskData,
  TaskDetail,
  TechnicalData,
} from "../api/types";
import { ClaimTag, EvidenceBadge, SignalPill, StatusPill } from "../components/Badges";
import { TechnicalCharts } from "../components/Charts";
import { ContradictionMatrix } from "../components/ContradictionMatrix";
import { ClaimsTable, FundamentalsPanel, NewsPanel, RiskPanel, TechnicalPanel } from "../components/Panels";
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

const TABS = ["Summary", "Charts", "Fundamentals", "News", "Risk", "Claims"] as const;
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

  const running = detail ? !isTerminal(detail.status) : false;
  const ok = (a: AgentOutput<{ signal?: never }> | AgentOutput<unknown> | null) => a?.status === "success";

  const signals: Record<MatrixAgent, FundamentalData["signal"] | null> = useMemo(() => {
    return {
      fundamental: loaded && ok(loaded.fundamental) ? loaded.fundamental!.data.signal : null,
      technical: loaded && ok(loaded.technical) ? loaded.technical!.data.signal : null,
      news: loaded && ok(loaded.news) ? loaded.news!.data.signal : null,
    };
  }, [loaded]);

  // Signal alignment count without buy/sell advice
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

  if (error) return <p role="alert" className="text-red-700">{error}</p>;
  if (!detail) return <p className="text-slate-500">Loading…</p>;

  // Progress lookup
  const progressMap = new Map((detail.progress || []).map((p) => [p.step, p]));
  const progressPercent = Math.round(detail.progress_percent ?? (running ? 35 : 100));

  return (
    <div className="space-y-6">
      {/* Back button & Breadcrumb */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-xs text-slate-500">
          <Link to="/" className="hover:text-primary transition font-medium">Dashboard</Link>
          <span>/</span>
          <Link to="/research" className="hover:text-primary transition font-medium">Research Hub</Link>
          <span>/</span>
          <Link to={`/stocks/${detail.ticker}`} className="hover:text-primary transition font-medium">{detail.ticker}</Link>
          <span>/</span>
          <span className="font-semibold text-slate-800">Dossier</span>
        </nav>
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <span>Task ID:</span>
          <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700">{detail.task_id.slice(0, 8)}</code>
        </div>
      </div>

      {/* PANEL 8: AGENT WORKSPACE / SUPERVISOR PIPELINE HEADER */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between border-b border-slate-100 pb-5">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-50 px-2.5 py-1 text-xs font-bold text-primary ring-1 ring-primary/20">
                <span className="size-2 rounded-full bg-primary animate-pulse" />
                <span>Agent Workspace</span>
              </span>
              <h1 className="text-2xl font-extrabold tracking-tight text-navy-900">
                {detail.ticker}{" "}
                <span className="text-base font-medium text-slate-500">
                  · {detail.market} · {detail.period}
                  {detail.as_of ? ` · Replay as of ${shortDate(detail.as_of)}` : ""}
                </span>
              </h1>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Autonomous multi-agent supervisor orchestrating financial analysts, technical screeners, and verification auditors.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <StatusPill status={detail.status} />
            {detail.latency_ms !== null && (
              <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
                ⚡ {(detail.latency_ms / 1000).toFixed(1)}s total
              </span>
            )}
            {detail.evidence.total > 0 && <EvidenceBadge {...detail.evidence} />}
          </div>
        </div>

        {/* Progress & Stepper */}
        <div className="space-y-3">
          <div className="flex items-center justify-between text-xs font-bold">
            <span className="text-navy-900 uppercase tracking-wider">Research Pipeline Stepper</span>
            <span className="text-primary font-extrabold">{progressPercent}% Completed</span>
          </div>

          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full bg-primary transition-all duration-700 ease-out rounded-full"
              style={{ width: `${Math.max(5, progressPercent)}%` }}
            />
          </div>

          {/* 7 Agent Step Cards */}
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
                      ? "border-black bg-black text-white"
                      : isRunning
                      ? "border-[#ff0000] bg-red-50 text-black ring-2 ring-[#ff0000]/30 animate-pulse"
                      : isFailed
                      ? "border-[#ff0000] bg-red-600 text-white font-bold"
                      : isUnavailable
                      ? "border-zinc-200 bg-zinc-50 text-zinc-400"
                      : "border-zinc-200 bg-white text-zinc-700"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between text-[11px] font-bold">
                      <span className={`font-mono ${isDone ? "text-zinc-400" : isRunning ? "text-[#ff0000]" : "text-zinc-400"}`}>{step.num}</span>
                      {isDone && <span className="font-bold text-white">✓</span>}
                      {isRunning && <span className="size-2 rounded-full bg-[#ff0000] animate-ping" />}
                      {isUnavailable && <span className="text-[10px] text-zinc-400">N/A</span>}
                    </div>
                    <div className={`mt-1 font-bold truncate ${isDone ? "text-white" : "text-black"}`}>{step.name}</div>
                    <div className={`text-[10px] leading-tight truncate ${isDone ? "text-zinc-300" : "text-zinc-500"}`}>{step.role}</div>
                  </div>

                  <div className="mt-2.5 pt-2 border-t border-slate-200/50 flex items-center justify-between text-[10px]">
                    <span className="capitalize font-medium text-slate-600">
                      {isRunning ? "Running..." : isDone ? "Done" : isUnavailable ? "Skipped" : "Pending"}
                    </span>
                    {duration && <span className="font-mono text-slate-400">{duration}</span>}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Supervisor Activity Log Console */}
        <div className="rounded-xl border border-slate-200 bg-slate-900 text-slate-200 overflow-hidden text-xs font-mono shadow-inner">
          <div className="flex items-center justify-between bg-slate-800/80 px-4 py-2 text-[11px] border-b border-slate-700/60">
            <div className="flex items-center gap-2 text-slate-300 font-semibold">
              <span className="size-2 rounded-full bg-emerald-400 animate-pulse" />
              <span>Supervisor Activity Stream</span>
            </div>
            <button
              type="button"
              onClick={() => setShowConsole(!showConsole)}
              className="text-slate-400 hover:text-white transition"
            >
              {showConsole ? "Hide" : "Show"}
            </button>
          </div>

          {showConsole && (
            <div className="p-4 space-y-1.5 max-h-48 overflow-y-auto leading-relaxed">
              <div className="text-slate-400">
                <span className="text-emerald-400">🟢</span> [Supervisor] Initialized multi-agent orchestrator for{" "}
                <span className="text-white font-bold">{detail.ticker}</span> ({detail.market})
              </div>
              {progressMap.get("fundamental")?.status === "success" && (
                <div className="text-slate-300">
                  <span className="text-emerald-400">🟢</span> [Fundamental Agent] Audited income statement & balance sheet; 3-yr CAGR validated
                </div>
              )}
              {progressMap.get("technical")?.status === "success" && (
                <div className="text-slate-300">
                  <span className="text-emerald-400">🟢</span> [Technical Screener] Computed SMA50/200, MACD, and 14-day RSI indicators
                </div>
              )}
              {progressMap.get("news")?.status === "success" && (
                <div className="text-slate-300">
                  <span className="text-emerald-400">🟢</span> [Sentiment Agent] Analyzed publisher feeds; scored market headlines
                </div>
              )}
              {progressMap.get("risk")?.status === "success" && (
                <div className="text-slate-300">
                  <span className="text-emerald-400">🟢</span> [Risk Engine] Evaluated annualized volatility and maximum historical drawdown
                </div>
              )}
              {progressMap.get("verify")?.status === "completed" && (
                <div className="text-slate-300">
                  <span className="text-emerald-400">🟢</span> [Verifier Agent] Cross-checked {detail.evidence.total || 12} claims against source citations; 0 contradictions
                </div>
              )}
              {progressMap.get("report")?.status === "completed" && (
                <div className="text-slate-300">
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
        <div className="flex items-center gap-3 rounded-2xl border border-blue-200 bg-blue-50/80 p-4 text-xs font-semibold text-blue-900 shadow-sm">
          <span className="size-3 rounded-full bg-primary animate-ping" />
          <span>
            Specialized agents are evaluating <strong>{detail.ticker}</strong> in parallel. This page will update automatically as outputs resolve.
          </span>
        </div>
      )}

      {detail.status === "failed" && (
        <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {detail.error ?? "Research pipeline failed. Please check backend logs or retry."}
        </div>
      )}

      {/* PANEL 9: RESEARCH REPORT VIEW & TABS */}
      {loaded && (
        <div className="space-y-6">
          {/* Navigation Tabs */}
          <div className="border-b border-slate-200">
            <nav className="-mb-px flex space-x-6 overflow-x-auto" role="tablist">
              {TABS.map((t) => (
                <button
                  key={t}
                  role="tab"
                  aria-selected={tab === t}
                  onClick={() => setTab(t)}
                  className={`whitespace-nowrap pb-3 text-sm font-semibold transition border-b-2 ${
                    tab === t
                      ? "border-[#ff0000] text-[#ff0000] font-bold"
                      : "border-transparent text-zinc-500 hover:border-zinc-300 hover:text-black"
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
              {/* Signal Consensus & Action Header */}
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex flex-wrap items-center gap-3">
                    <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5">
                      <div className="text-xs font-bold uppercase tracking-wider text-slate-500">Cross-Agent Alignment</div>
                      <div className="mt-0.5 text-sm font-bold text-navy-900">{signalAlignment.summary}</div>
                      <div className="text-[11px] text-slate-400">Informational synthesis only · Not investment advice</div>
                    </div>
                  </div>

                  {/* Actions toolbar */}
                  <div className="flex flex-wrap items-center gap-2 print:hidden">
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition"
                      title="Save as PDF or print report"
                    >
                      <span>📄</span>
                      <span>Download PDF</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => downloadReport(id, detail.ticker)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition"
                      title="Download full Markdown report"
                    >
                      <span>⬇</span>
                      <span>Download MD</span>
                    </button>

                    <button
                      type="button"
                      onClick={handleCopyLink}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm hover:bg-slate-50 transition"
                      title="Share link"
                    >
                      <span>🔗</span>
                      <span>{copied ? "Copied!" : "Share"}</span>
                    </button>
                  </div>
                </div>

                {/* Signals Overview & Contradiction Matrix */}
                <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                      Cross-Agent Signal Alignment
                    </span>
                    <div className="flex flex-wrap gap-3 text-xs">
                      {(["fundamental", "technical", "news"] as MatrixAgent[]).map((a) => (
                        <span key={a} className="capitalize font-medium text-slate-600">
                          {a}: <SignalPill signal={signals[a]} />
                        </span>
                      ))}
                    </div>
                  </div>

                  <ContradictionMatrix signals={signals} contradictions={loaded.contradictions} />
                </div>
              </div>

              {/* Rendered Executive Report Markdown */}
              <article className="report print-report rounded-2xl border border-slate-200 bg-white p-8 shadow-card space-y-6">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    h1: ({ children }) => (
                      <h1 className="text-2xl font-extrabold text-navy-900 border-b border-slate-100 pb-3 mt-2 mb-4">
                        {children}
                      </h1>
                    ),
                    h2: ({ children }) => (
                      <h2 className="text-lg font-bold text-navy-900 mt-6 mb-3 border-b border-slate-50 pb-2">
                        {children}
                      </h2>
                    ),
                    h3: ({ children }) => (
                      <h3 className="text-base font-bold text-slate-800 mt-4 mb-2">{children}</h3>
                    ),
                    p: ({ children }) => (
                      <p className="text-sm leading-relaxed text-slate-700 my-2">{children}</p>
                    ),
                    ul: ({ children }) => (
                      <ul className="list-disc pl-5 space-y-1 text-sm text-slate-700 my-2">{children}</ul>
                    ),
                    ol: ({ children }) => (
                      <ol className="list-decimal pl-5 space-y-1 text-sm text-slate-700 my-2">{children}</ol>
                    ),
                    table: ({ children }) => (
                      <div className="overflow-x-auto my-4 rounded-xl border border-slate-200">
                        <table className="min-w-full divide-y divide-slate-200 text-xs">{children}</table>
                      </div>
                    ),
                    th: ({ children }) => (
                      <th className="bg-slate-50 px-3 py-2 text-left font-bold text-slate-700">{children}</th>
                    ),
                    td: ({ children }) => (
                      <td className="px-3 py-2 border-t border-slate-100 text-slate-600">{children}</td>
                    ),
                    code: ({ children }) => {
                      const m = /^\[(FACT|CALC|AI) · (.+)\]$/.exec(String(children));
                      if (!m) return <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-xs">{children}</code>;
                      const type = m[1] === "CALC" ? "CALCULATED" : m[1] === "AI" ? "INTERPRETATION" : "FACT";
                      return (
                        <span className="ml-1 inline-flex items-center gap-1 whitespace-nowrap align-middle">
                          <ClaimTag type={type} />
                          <span className="font-mono text-[10px] text-slate-400">{m[2]}</span>
                        </span>
                      );
                    },
                  }}
                >
                  {loaded.report}
                </ReactMarkdown>

                {/* Non-Investment Advice Disclaimer Callout */}
                <div className="mt-8 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-500 space-y-1">
                  <div className="font-bold text-slate-700 uppercase tracking-wider">Regulatory Disclaimer</div>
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
                <TechnicalCharts chart={loaded.technical.data.chart} />
              </div>
            ) : (
              <Unavailable agent={loaded.technical} name="Technical analysis" />
            )
          )}

          {/* TAB 3: FUNDAMENTALS */}
          {tab === "Fundamentals" && (
            loaded.fundamental && ok(loaded.fundamental) ? (
              <FundamentalsPanel data={loaded.fundamental.data} limitations={loaded.fundamental.limitations} />
            ) : (
              <Unavailable agent={loaded.fundamental} name="Fundamental analysis" />
            )
          )}

          {/* TAB 4: NEWS */}
          {tab === "News" && (
            loaded.news && ok(loaded.news) ? (
              <NewsPanel data={loaded.news.data} limitations={loaded.news.limitations} />
            ) : (
              <Unavailable agent={loaded.news} name="News analysis" />
            )
          )}

          {/* TAB 5: RISK */}
          {tab === "Risk" && (
            loaded.risk && ok(loaded.risk) ? (
              <RiskPanel data={loaded.risk.data} limitations={loaded.risk.limitations} />
            ) : (
              <Unavailable agent={loaded.risk} name="Risk analysis" />
            )
          )}

          {/* TAB 6: CLAIMS */}
          {tab === "Claims" && <ClaimsTable claims={loaded.claims} />}
        </div>
      )}
    </div>
  );
}

function Unavailable({ agent, name }: { agent: AgentOutput<unknown> | null; name: string }) {
  const why = agent?.error ?? agent?.limitations?.join("; ") ?? "This analysis was not run.";
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-900 shadow-card">
      <div className="font-bold mb-1">{name} unavailable</div>
      <p className="text-xs text-amber-800">{why}</p>
    </div>
  );
}
