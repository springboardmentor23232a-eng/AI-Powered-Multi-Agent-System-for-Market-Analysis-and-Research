import { ArrowLeft, Download, FileText, Loader2, Star } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ConflictBanner from "../components/news/ConflictBanner.jsx";
import EventBars from "../components/news/EventBars.jsx";
import KeyEvents from "../components/news/KeyEvents.jsx";
import NewsFeed, { NO_FILTERS } from "../components/news/NewsFeed.jsx";
import SentimentPanel from "../components/news/SentimentPanel.jsx";
import SourcesPanel from "../components/news/SourcesPanel.jsx";
import { Insights, OverviewCards } from "../components/fundamental/Overview.jsx";
import { RatioList } from "../components/fundamental/RatioTables.jsx";
import TrendCharts from "../components/fundamental/TrendCharts.jsx";
import ReportDocument from "../components/reports/ReportDocument.jsx";
import RiskReport from "../components/risk/RiskReport.jsx";
import ConditionsTable from "../components/technical/ConditionsTable.jsx";
import { Explanations, StatCards, VerdictCard } from "../components/technical/Summary.jsx";
import TechCharts from "../components/technical/TechCharts.jsx";
import { Card, EmptyState, ErrorMessage, PageHeader, Spinner, StatusBadge, Tabs } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { downloadError, reportService } from "../services/reportService.js";
import { supervisorService } from "../services/supervisorService.js";
import { watchlistService } from "../services/endpoints.js";
import { fmtDateTime } from "../utils/format.js";

const TABS = [{ value: "overview", label: "Overview" }, { value: "price", label: "Price & indicators" }, { value: "fundamental", label: "Fundamentals" },
  { value: "news", label: "News & sources" }, { value: "risk", label: "Risk" }, { value: "report", label: "Full report" }];

/** Loads one agent's stored result for this task. A missing result is shown as unavailable, with the reason the Supervisor recorded. */
function AgentData({ taskId, agent, children }) {
  const q = useAsync(() => supervisorService.agent(taskId, agent), [taskId, agent]);
  if (q.loading) return <Spinner />;
  if (q.error) return <EmptyState title="Unavailable" hint={q.error} />;
  return children(q.data.output);
}

function Technical({ r }) {
  const [tab, setTab] = useState("charts");
  return (
    <div className="space-y-4">
      <VerdictCard report={r} /><StatCards report={r} />
      <Tabs value={tab} onChange={setTab} tabs={[{ value: "charts", label: "Charts" }, { value: "conditions", label: "Technical conditions" }, { value: "summary", label: "Explanations" }]} />
      {tab === "charts" && <TechCharts series={r.series} />}
      {tab === "conditions" && <ConditionsTable conditions={r.conditions} />}
      {tab === "summary" && <Explanations items={r.explanations} />}
    </div>);
}

function Fundamental({ r }) {
  const [freq, setFreq] = useState("annual");
  const f = r.market === "DATASET" ? "annual" : freq;
  return (
    <div className="space-y-4">
      <OverviewCards report={r} />
      <Tabs value={freq} onChange={setFreq} tabs={[{ value: "annual", label: "Annual" }, { value: "quarterly", label: "Quarterly" }]} />
      <TrendCharts periods={r[f] || []} freq={f} />
      <div className="grid gap-4 lg:grid-cols-2"><RatioList title="Valuation and returns" items={r.valuation} /><RatioList title="Profitability, debt and liquidity (latest year)" items={r.key_ratios} /></div>
      <Insights items={r.insights} disclaimer={r.disclaimer} />
    </div>);
}

function News({ r }) {
  const [filters, setFilters] = useState(NO_FILTERS);
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <SentimentPanel overall={r.overall} active={filters.sentiment} onPick={(v) => setFilters({ ...filters, sentiment: v })} />
        <EventBars counts={r.event_counts} active={filters.category} onPick={(v) => setFilters({ ...filters, category: v })} />
      </div>
      <ConflictBanner conflicts={r.conflicts} uncertainActive={filters.uncertain} onShowUncertain={() => setFilters({ ...filters, uncertain: !filters.uncertain })} />
      <KeyEvents events={r.key_events} />
      <NewsFeed items={r.items} filters={filters} setFilters={setFilters} />
      <Card title="Sources, method and data quality"><SourcesPanel report={r} /></Card>
    </div>);
}

function Overview({ taskId, d, onTab }) {
  const rep = useAsync(() => reportService.get(taskId), [taskId]);
  const [busy, setBusy] = useState(null);
  const [err, setErr] = useState(null);
  const dl = async (fmt) => { setBusy(fmt); setErr(null); try { await reportService.download(taskId, fmt); } catch (e) { setErr(await downloadError(e)); } finally { setBusy(null); } };
  const r = rep.data;
  return (
    <div className="space-y-4">
      <Card title="Analyses">
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {["fundamental", "technical", "news", "risk"].map((n) => { const a = d.agents?.[n]; return (
            <div key={n} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800"><p className="font-medium capitalize">{n}</p>
              <StatusBadge status={a?.status === "completed" ? "completed" : a?.status || "pending"} />
              <p className="mt-1 text-xs text-slate-500">{a?.summary?.length ? "Result ready" : a?.reason || ""}{a?.attempts > 1 ? ` · ${a.attempts} attempts` : ""}</p></div>); })}
        </div>
      </Card>
      {rep.loading ? <Spinner /> : !r ? <Card><EmptyState icon={FileText} title="No report yet" hint={rep.error || "A report is created when the task finishes."} /></Card> : (
        <Card title="Executive summary" actions={<div className="flex gap-2">
          <button className="btn-ghost" disabled={!!busy} onClick={() => dl("pdf")}>{busy === "pdf" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />} PDF</button>
          <button className="btn-ghost" disabled={!!busy} onClick={() => dl("md")}>{busy === "md" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />} Markdown</button></div>}>
          <ErrorMessage message={err} />
          <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed">{r.executive_summary.map((s, i) => <li key={i}>{s.text}</li>)}</ul>
          <p className="mt-3 text-xs text-slate-500">{r.completeness.pct}% of the four analyses were available. <button className="underline" onClick={() => onTab("report")}>Read the full report with sources</button>.</p>
        </Card>)}
    </div>);
}

export default function ResearchWorkspace() {
  const { taskId } = useParams();
  const [tab, setTab] = useState("overview");
  const [saved, setSaved] = useState(null);
  const q = useAsync(() => supervisorService.detail(taskId), [taskId]);
  const [poll, setPoll] = useState(0);
  const d = q.data, t = d?.task;
  useEffect(() => { if (d?.running) { const h = setTimeout(() => { q.run(); setPoll((x) => x + 1); }, 2500); return () => clearTimeout(h); } return undefined; }, [d, poll]); // eslint-disable-line
  const save = async () => {
    try { await watchlistService.add({ symbol: t.ticker, market: t.market, company_name: t.company_name }); setSaved("Saved to your watchlist."); }
    catch (e) { setSaved(errorMessage(e)); }
  };
  return (
    <>
      <Link to="/multi-agent" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500"><ArrowLeft className="h-4 w-4" /> Multi-Agent Research</Link>
      {q.loading && !d ? <Spinner /> : q.error && !d ? <ErrorMessage message={q.error} onRetry={q.run} /> : (
        <>
          <PageHeader title={t.company_name || t.ticker} subtitle={`${t.ticker} · ${t.market} · started ${fmtDateTime(t.created_at)}${t.completed_at ? ` · finished ${fmtDateTime(t.completed_at)}` : ""}`}
            actions={<div className="flex items-center gap-2"><StatusBadge status={t.status} /><button className="btn-ghost" onClick={save}><Star className="h-4 w-4" /> Save stock</button><Link className="btn-ghost" to="/reports">Previous reports</Link></div>} />
          {saved && <p className="mb-3 text-sm text-slate-600 dark:text-slate-300">{saved}</p>}
          {t.error_message && <ErrorMessage message={t.error_message} />}
          {d.running ? <Card><Spinner label="The agents are still running. This page refreshes by itself." /></Card> : (
            <Card>
              <Tabs value={tab} onChange={setTab} tabs={TABS} />
              <div className="pt-5">
                {tab === "overview" && <Overview taskId={taskId} d={d} onTab={setTab} />}
                {tab === "price" && <AgentData taskId={taskId} agent="technical">{(r) => <Technical r={r} />}</AgentData>}
                {tab === "fundamental" && <AgentData taskId={taskId} agent="fundamental">{(r) => <Fundamental r={r} />}</AgentData>}
                {tab === "news" && <AgentData taskId={taskId} agent="news">{(r) => <News r={r} />}</AgentData>}
                {tab === "risk" && <AgentData taskId={taskId} agent="risk">{(r) => <RiskReport r={r} />}</AgentData>}
                {tab === "report" && <AgentReport taskId={taskId} />}
              </div>
            </Card>)}
        </>)}
    </>
  );
}

function AgentReport({ taskId }) {
  const rep = useAsync(() => reportService.get(taskId), [taskId]);
  return rep.loading ? <Spinner /> : rep.error ? <EmptyState icon={FileText} title="No report" hint={rep.error} /> : <ReportDocument r={rep.data} />;
}
