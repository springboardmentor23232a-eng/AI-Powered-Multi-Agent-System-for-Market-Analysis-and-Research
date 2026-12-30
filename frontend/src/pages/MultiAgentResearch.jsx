import { Download, FileText, Workflow } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AgentTimeline from "../components/agents/AgentTimeline.jsx";
import RiskReport from "../components/risk/RiskReport.jsx";
import StockPicker from "../components/StockPicker.jsx";
import { Card, EmptyState, ErrorMessage, PageHeader, Select, Spinner, StatusBadge } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { downloadError, reportService } from "../services/reportService.js";
import { supervisorService } from "../services/supervisorService.js";
import { PERIODS } from "../utils/constants.js";
import { fmtDateTime } from "../utils/format.js";

const WINDOWS = [{ value: "7", label: "Last 7 days" }, { value: "14", label: "Last 14 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }];
const LEVEL_TEXT = { info: "text-slate-600 dark:text-slate-300", success: "text-teal-600", warning: "text-amber-600", error: "text-red-600" };

export default function MultiAgentResearch() {
  const [params, setParams] = useSearchParams();
  const taskId = params.get("task");
  const [pick, setPick] = useState(null);
  const [period, setPeriod] = useState("1y");
  const [days, setDays] = useState("30");
  const [question, setQuestion] = useState("");
  const [ai, setAi] = useState(null);
  const [aiTest, setAiTest] = useState(null);
  const testAi = async () => { setAiTest({ busy: true }); try { setAiTest(await supervisorService.aiTest()); } catch (e) { setAiTest({ ok: false, message: errorMessage(e) }); } };
  useEffect(() => { supervisorService.aiStatus().then(setAi).catch(() => setAi(null)); }, []);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState(null);
  const [view, setView] = useState({ data: null, error: null });
  const [sources, setSources] = useState(null);
  const [repBusy, setRepBusy] = useState(null);
  const [repError, setRepError] = useState(null);
  const history = useAsync(supervisorService.list, []);
  const timer = useRef(null);

  const load = useCallback(async () => {
    if (!taskId) return null;
    try { const d = await supervisorService.detail(taskId); setView({ data: d, error: null }); return d; }
    catch (e) { setView((v) => ({ ...v, error: errorMessage(e) })); return null; }
  }, [taskId]);

  useEffect(() => {                       // poll every 2 seconds while the task runs, then stop
    setView({ data: null, error: null }); setSources(null);
    if (!taskId) return undefined;
    let stop = false;
    const tick = async () => {
      const d = await load();
      if (stop) return;
      if (d && !d.running) { history.run(); supervisorService.sources(taskId).then((s) => !stop && setSources(s)).catch(() => {}); return; }
      timer.current = setTimeout(tick, 2000);
    };
    tick();
    return () => { stop = true; clearTimeout(timer.current); };
  }, [taskId]); // eslint-disable-line

  const start = async () => {
    setStarting(true); setStartError(null);
    try {
      const t = await supervisorService.start({ ticker: pick.symbol, market: pick.market || "NSE", period, news_days: Number(days), company_name: pick.name || null, question: question.trim() || null });
      setParams({ task: String(t.task_id) });
    } catch (e) { setStartError(errorMessage(e)); } finally { setStarting(false); }
  };

  const genReport = async () => {
    setRepBusy("gen"); setRepError(null);
    try { await reportService.generate(taskId); await load(); } catch (e) { setRepError(errorMessage(e)); } finally { setRepBusy(null); }
  };
  const dlReport = async (fmt) => {
    setRepBusy(fmt); setRepError(null);
    try { await reportService.download(taskId, fmt); } catch (e) { setRepError(await downloadError(e)); } finally { setRepBusy(null); }
  };

  const d = view.data;
  const t = d?.task;
  const q = t ? `symbol=${encodeURIComponent(t.ticker)}&market=${t.market}&name=${encodeURIComponent(t.company_name || "")}` : "";

  return (
    <>
      <PageHeader title="Multi-Agent Research"
        subtitle="One request runs the Fundamental, Technical, News and Risk agents under a Supervisor. Failed steps are retried a limited number of times; a step that still fails is marked unavailable, and nothing is invented to fill the gap. When the analyses finish, a report is generated." />
      <Card title="Start a research task">
        {!pick ? (
          <StockPicker actionLabel="Select" icon={Workflow} onPick={(symbol, market, name) => setPick({ symbol, market, name })} note="Choose the company, then set the analysis period and news window." />
        ) : (
          <div className="flex flex-wrap items-end gap-4">
            <div><p className="text-xs uppercase tracking-wide text-slate-500">Selected</p><p className="font-semibold">{pick.name || pick.symbol}</p><p className="text-xs text-slate-500">{pick.symbol} · {pick.market}</p></div>
            <div><p className="mb-1 text-xs text-slate-500">Price view</p><Select className="w-36" value={period} onChange={setPeriod} options={PERIODS} /></div>
            <div><p className="mb-1 text-xs text-slate-500">News window</p><Select className="w-40" value={days} onChange={setDays} options={WINDOWS} /></div>
            <button className="btn-primary" disabled={starting || d?.running} onClick={start}><Workflow className="h-4 w-4" /> {starting ? "Starting…" : "Run all agents"}</button>
            <button className="btn-ghost" onClick={() => setPick(null)}>Change stock</button>
            <div className="w-full"><p className="mb-1 text-xs text-slate-500">Research focus (optional){ai?.active ? ` · the AI planner (${ai.model}) will read this` : " · used by the AI planner when a model is configured"}</p>
              <input className="input w-full" maxLength={300} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="For example: Is the company financially healthy and is the recent news a concern?" />
              <p className="mt-1 text-xs text-slate-500">{ai?.active ? `Language model: ${ai.model}.` : "No language model key is set, so planning and reports stay rule-based."}{" "}
                <button type="button" className="underline" onClick={testAi} disabled={aiTest?.busy}>{aiTest?.busy ? "Testing…" : "Test the connection"}</button>
                {aiTest && !aiTest.busy && <span className={aiTest.ok ? " text-emerald-700" : " text-red-600"}> {aiTest.ok ? "Working." : aiTest.message}</span>}</p></div>
          </div>)}
        <div className="mt-3"><ErrorMessage message={startError} /></div>
      </Card>

      {!taskId ? (
        <Card className="mt-6" title="Previous research tasks">
          {history.loading ? <Spinner /> : !history.data?.length ? <EmptyState icon={Workflow} title="No tasks yet" hint="Select a company above and choose Run all agents." /> : (
            <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr><th className="th">Company</th><th className="th">Status</th><th className="th">Started</th><th className="th" /></tr></thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{history.data.map((x) => (
                <tr key={x.task_id}><td className="td"><p className="font-medium">{x.company_name || x.ticker}</p><p className="text-xs text-slate-500">{x.ticker} · {x.market}</p></td>
                  <td className="td"><StatusBadge status={x.status} /></td><td className="td text-slate-500">{fmtDateTime(x.created_at)}</td>
                  <td className="td text-right"><button className="btn-ghost !py-1" onClick={() => setParams({ task: String(x.task_id) })}>Progress</button> <Link className="btn-ghost !py-1" to={`/workspace/${x.task_id}`}>Workspace</Link></td></tr>))}</tbody></table></div>)}
        </Card>
      ) : view.error && !d ? <div className="mt-6"><ErrorMessage message={view.error} onRetry={load} /></div>
        : !d ? <Card className="mt-6"><Spinner label="Loading task…" /></Card> : (
          <div className="mt-6 space-y-6">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div><h2 className="text-xl font-bold">{t.company_name || t.ticker}</h2><p className="text-sm text-slate-500">{t.ticker} · {t.market} · started {fmtDateTime(t.created_at)}{t.completed_at ? ` · finished ${fmtDateTime(t.completed_at)}` : ""}</p></div>
              <div className="flex items-center gap-2"><StatusBadge status={t.status} />{!d.running && <Link className="btn-primary" to={`/workspace/${taskId}`}>Open workspace</Link>}<button className="btn-ghost" onClick={() => setParams({})}>All tasks</button></div>
            </div>
            {t.error_message && <ErrorMessage message={t.error_message} />}
            {d.ai_plan && <p className={`text-xs ${d.ai_plan.used ? "text-violet-700 dark:text-violet-300" : "text-slate-500"}`}>{d.ai_plan.used ? `AI planning used (${d.ai_plan.model}). ${d.ai_plan.note}` : d.ai_plan.reason}</p>}
            {d.plan?.some((s) => s.focus) && <Card title="Plan focus (written by the AI planner)"><ul className="list-disc space-y-1 pl-5 text-sm">{d.plan.filter((s) => s.focus).map((s) => <li key={s.step}><span className="font-medium">{s.label}:</span> {s.focus}</li>)}</ul></Card>}
            {d.interpretation && <p className="text-sm text-slate-600 dark:text-slate-300">{d.interpretation} Orchestrated by: <span className="font-medium">{d.orchestrator || "starting…"}</span>.</p>}

            <Card title={d.running ? "Progress (updates every 2 seconds)" : "Agent results"}><AgentTimeline agents={d.agents} linkQuery={q} /></Card>

            {d.report_trigger && (
              <Card title="Report generation">
                <p className="text-sm">{d.report_trigger.message}</p>
                {d.report?.available ? (
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <Link className="btn-primary" to={`/reports/${taskId}`}><FileText className="h-4 w-4" /> View report</Link>
                    <button className="btn-ghost" disabled={!!repBusy} onClick={() => dlReport("pdf")}><Download className="h-4 w-4" /> {repBusy === "pdf" ? "Preparing…" : "PDF"}</button>
                    <button className="btn-ghost" disabled={!!repBusy} onClick={() => dlReport("md")}><Download className="h-4 w-4" /> {repBusy === "md" ? "Preparing…" : "Markdown"}</button>
                    <span className="text-xs text-slate-500">{d.source_count} source document(s) saved for citations.</span>
                  </div>
                ) : d.report_trigger.ready && !d.running ? (
                  <div className="mt-3">
                    {d.report?.error && <ErrorMessage message={d.report.error} />}
                    <button className="btn-primary mt-2" disabled={!!repBusy} onClick={genReport}><FileText className="h-4 w-4" /> {repBusy === "gen" ? "Generating…" : "Generate report"}</button>
                  </div>
                ) : <p className="mt-1 text-xs text-slate-500">{d.running ? "The report is built automatically when the analyses finish." : "No report can be generated for this task."}</p>}
                <div className="mt-2"><ErrorMessage message={repError} /></div>
              </Card>)}

            {d.risk && <div><h3 className="mb-3 text-lg font-semibold">Risk analysis</h3><RiskReport r={d.risk} /></div>}

            {sources?.length > 0 && (
              <Card title={`Sources saved for citation (${sources.length})`}>
                <ul className="max-h-72 divide-y divide-slate-100 overflow-y-auto text-sm dark:divide-slate-800">{sources.map((s, i) => (
                  <li key={i} className="py-2"><span className="mr-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs dark:bg-slate-800">{s.source_type.replace("_", " ")}</span>
                    {s.url ? <a className="text-brand-500 hover:underline" href={s.url} target="_blank" rel="noreferrer">{s.title}</a> : s.title}
                    <span className="ml-2 text-xs text-slate-500">{s.published_at ? fmtDateTime(s.published_at) : "no date"}</span></li>))}</ul>
              </Card>)}

            <Card title="Supervisor activity log">
              <ul className="max-h-72 space-y-1 overflow-y-auto text-xs">{[...d.events].reverse().map((e, i) => (
                <li key={i} className={LEVEL_TEXT[e.level]}><span className="text-slate-400">{new Date(e.at).toLocaleTimeString()}</span> {e.message}</li>))}</ul>
            </Card>
            <p className="text-xs text-slate-500">Planning, validation and retries are rule-based; no language model is used. Findings describe past data and reports. They are not predictions or investment advice.</p>
            <Link className="text-xs text-brand-500 hover:underline" to={`/risk?${q}`}>Open the standalone Risk page for this stock</Link>
          </div>)}
    </>
  );
}
