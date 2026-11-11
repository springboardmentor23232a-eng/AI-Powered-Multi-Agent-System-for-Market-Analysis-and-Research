import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, downloadReport } from "../api/client";
import type {
  AgentOutput, Claim, Contradiction, FundamentalData, NewsData, RiskData, TaskDetail, TechnicalData,
} from "../api/types";
import { ClaimTag, EvidenceBadge, SignalPill, StatusPill } from "../components/Badges";
import { TechnicalCharts } from "../components/Charts";
import { ContradictionMatrix } from "../components/ContradictionMatrix";
import { ClaimsTable, FundamentalsPanel, NewsPanel, RiskPanel, TechnicalPanel } from "../components/Panels";
import { isTerminal } from "../lib/format";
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

export default function ResearchPage() {
  const { id = "" } = useParams();
  const [detail, setDetail] = useState<TaskDetail | null>(null);
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [tab, setTab] = useState<Tab>("Summary");
  const [error, setError] = useState<string | null>(null);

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
    return () => { stop = true; clearTimeout(timer); };
  }, [id]);

  const status = detail?.status;
  useEffect(() => {
    if (!status || !isTerminal(status) || status === "failed") return;
    let stop = false;
    Promise.all([
      api.report(id), api.claims(id), api.contradictions(id),
      optional(api.agent<FundamentalData>(id, "fundamental")), optional(api.agent<TechnicalData>(id, "technical")),
      optional(api.agent<NewsData>(id, "news")), optional(api.agent<RiskData>(id, "risk")),
    ]).then(([r, claims, contradictions, fundamental, technical, news, risk]) => {
      if (!stop) setLoaded({ report: r.content, claims, contradictions, fundamental, technical, news, risk });
    }).catch(() => !stop && setError("Could not load the report"));
    return () => { stop = true; };
  }, [id, status]);

  if (error) return <p role="alert" className="text-red-700">{error}</p>;
  if (!detail) return <p className="text-slate-500">Loading…</p>;

  const running = !isTerminal(detail.status);
  const ok = (a: AgentOutput<{ signal?: never }> | AgentOutput<unknown> | null) => a?.status === "success";
  const signals: Record<MatrixAgent, FundamentalData["signal"] | null> = {
    fundamental: loaded && ok(loaded.fundamental) ? loaded.fundamental!.data.signal : null,
    technical: loaded && ok(loaded.technical) ? loaded.technical!.data.signal : null,
    news: loaded && ok(loaded.news) ? loaded.news!.data.signal : null,
  };

  return (
    <div className="space-y-4">
      <Link to="/" className="text-sm text-slate-600 underline">← Back</Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{detail.ticker} <span className="text-base font-normal text-slate-500">{detail.market} · {detail.period}{detail.as_of ? ` · replay as of ${detail.as_of}` : ""}</span></h1>
          <div className="mt-1 flex items-center gap-2"><StatusPill status={detail.status} />
            {detail.latency_ms !== null && <span className="text-xs text-slate-500">{(detail.latency_ms / 1000).toFixed(1)}s</span>}</div>
        </div>
        <div className="flex items-center gap-3">
          {detail.evidence.total > 0 && <EvidenceBadge {...detail.evidence} />}
          {loaded && <button onClick={() => downloadReport(id, detail.ticker)} className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm">Download Markdown</button>}
        </div>
      </div>

      {/* Pipeline Progress Stepper */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-navy-900">Research Pipeline Progress</h3>
            <p className="text-xs text-slate-500">Autonomous supervisor coordinating specialized agent nodes.</p>
          </div>
          <div className="text-right">
            <span className="text-lg font-extrabold text-navy-900">
              {Math.round(detail.progress_percent ?? (running ? 35 : 100))}%
            </span>
            <span className="ml-1 text-xs text-slate-400">completed</span>
          </div>
        </div>

        {/* Progress Bar */}
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className="h-full bg-primary transition-all duration-500 rounded-full"
            style={{ width: `${Math.max(5, detail.progress_percent ?? (running ? 35 : 100))}%` }}
          />
        </div>

        {/* Steps Grid */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7 pt-1">
          {(detail.progress && detail.progress.length > 0 ? detail.progress : [
            { step: "plan", status: "completed", duration_ms: 0 },
            { step: "fundamental", status: running ? "running" : "completed", duration_ms: 0 },
            { step: "technical", status: running ? "running" : "completed", duration_ms: 0 },
            { step: "news", status: running ? "running" : (detail.as_of ? "unavailable" : "completed"), duration_ms: 0 },
            { step: "risk", status: running ? "pending" : "completed", duration_ms: 0 },
            { step: "verify", status: running ? "pending" : "completed", duration_ms: 0 },
            { step: "report", status: running ? "pending" : "completed", duration_ms: 0 },
          ]).map((s) => {
            const isRunning = s.status === "running";
            const isDone = s.status === "completed" || s.status === "success";
            const isFailed = s.status === "failed";
            const isUnavailable = s.status === "unavailable";
            return (
              <div
                key={s.step}
                className={`rounded-xl border p-2 text-xs transition ${
                  isDone
                    ? "border-emerald-200 bg-emerald-50/50 text-emerald-950"
                    : isRunning
                    ? "border-primary/40 bg-blue-50/60 text-primary animate-pulse"
                    : isFailed
                    ? "border-red-200 bg-red-50 text-red-900"
                    : isUnavailable
                    ? "border-slate-200 bg-slate-50/50 text-slate-400"
                    : "border-slate-200 bg-white text-slate-500"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[11px] truncate uppercase tracking-wider">
                    {s.step}
                  </span>
                  {isDone && <span className="text-emerald-600 font-bold">✓</span>}
                  {isRunning && <span className="text-primary font-bold">●</span>}
                </div>
                <div className="mt-0.5 text-[10px] capitalize">
                  {s.status}
                  {s.duration_ms ? ` (${s.duration_ms}ms)` : ""}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {running && (
        <div className="flex items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 p-3 text-xs font-medium text-blue-800">
          <span className="size-2 rounded-full bg-blue-600 animate-ping" />
          <span>Agents are working on {detail.ticker}. This page automatically updates in real time.</span>
        </div>
      )}
      {detail.status === "failed" && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{detail.error ?? "Research failed."}</p>}

      {loaded && (
        <>
          <nav className="flex gap-1 overflow-x-auto border-b border-slate-200" role="tablist">
            {TABS.map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                className={`whitespace-nowrap px-3 py-2 text-sm ${tab === t ? "border-b-2 border-slate-900 font-medium" : "text-slate-500"}`}>{t}</button>
            ))}
          </nav>

          {tab === "Summary" && (
            <div className="space-y-6">
              <div className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="mb-3 flex flex-wrap gap-3 text-sm">
                  {(["fundamental", "technical", "news"] as MatrixAgent[]).map((a) => <span key={a} className="capitalize">{a}: <SignalPill signal={signals[a]} /></span>)}
                </div>
                <ContradictionMatrix signals={signals} contradictions={loaded.contradictions} />
              </div>
              <div className="flex justify-end print:hidden">
                <button onClick={() => window.print()} className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm">
                  Print / Save as PDF
                </button>
              </div>
              <article className="report print-report rounded-lg border border-slate-200 bg-white p-4">
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={{
                  code: ({ children }) => {
                    const m = /^\[(FACT|CALC|AI) · (.+)\]$/.exec(String(children));
                    if (!m) return <code>{children}</code>;
                    const type = m[1] === "CALC" ? "CALCULATED" : m[1] === "AI" ? "INTERPRETATION" : "FACT";
                    return <span className="ml-1 whitespace-nowrap"><ClaimTag type={type} /> <span className="font-mono text-[11px] text-slate-400">{m[2]}</span></span>;
                  },
                }}>{loaded.report}</ReactMarkdown>
              </article>
            </div>
          )}
          {tab === "Charts" && (loaded.technical && ok(loaded.technical) ? (
            <div className="space-y-6">
              <TechnicalPanel data={loaded.technical.data} limitations={loaded.technical.limitations} />
              <TechnicalCharts chart={loaded.technical.data.chart} />
            </div>
          ) : <Unavailable agent={loaded.technical} name="Technical analysis" />)}
          {tab === "Fundamentals" && (loaded.fundamental && ok(loaded.fundamental) ? <FundamentalsPanel data={loaded.fundamental.data} limitations={loaded.fundamental.limitations} /> : <Unavailable agent={loaded.fundamental} name="Fundamental analysis" />)}
          {tab === "News" && (loaded.news && ok(loaded.news) ? <NewsPanel data={loaded.news.data} limitations={loaded.news.limitations} /> : <Unavailable agent={loaded.news} name="News analysis" />)}
          {tab === "Risk" && (loaded.risk && ok(loaded.risk) ? <RiskPanel data={loaded.risk.data} limitations={loaded.risk.limitations} /> : <Unavailable agent={loaded.risk} name="Risk analysis" />)}
          {tab === "Claims" && <ClaimsTable claims={loaded.claims} />}
        </>
      )}
    </div>
  );
}

function Unavailable({ agent, name }: { agent: AgentOutput<unknown> | null; name: string }) {
  const why = agent?.error ?? agent?.limitations?.join("; ") ?? "This analysis was not run.";
  return <p className="rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"><strong>{name} unavailable.</strong> {why}</p>;
}
