import { CheckCircle2, ClipboardCheck, Download, Gauge, Loader2, Timer, XCircle } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Card, EmptyState, ErrorMessage, PageHeader, Spinner, StatCard, StatusBadge } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { evaluationService } from "../services/evaluationService.js";
import { downloadError } from "../services/reportService.js";
import { fmtDateTime } from "../utils/format.js";

const pct = (v) => (v == null ? "—" : `${v}%`);
const AGENT_NAMES = { fundamental: "Fundamental", technical: "Technical", news: "News & Sentiment" };

function TaskEvaluation({ ev }) {
  const ca = ev.calculation_accuracy, ci = ev.citations, rc = ev.report_completeness;
  const groups = Object.entries(ca.groups);
  return (
    <div className="mt-3 space-y-4 rounded-lg bg-slate-50 p-4 text-sm dark:bg-slate-800/40">
      <div className="grid gap-3 sm:grid-cols-4">
        <div><p className="text-xs text-slate-500">Calculation accuracy</p><p className="text-lg font-semibold">{ca.total ? `${ca.passed}/${ca.total} (${pct(ca.rate)})` : "—"}</p></div>
        <div><p className="text-xs text-slate-500">Citation coverage</p><p className="text-lg font-semibold">{ci.available ? pct(ci.coverage_pct) : "—"}</p></div>
        <div><p className="text-xs text-slate-500">Citation correctness</p><p className="text-lg font-semibold">{ci.available ? pct(ci.correctness_pct) : "—"}</p></div>
        <div><p className="text-xs text-slate-500">Report structure</p><p className="text-lg font-semibold">{rc.available ? pct(rc.structure_pct) : "—"}</p></div>
      </div>
      {groups.map(([name, g]) => (
        <div key={name}>
          <p className="mb-1 font-medium capitalize">{name} checks {g.available ? `· ${g.passed}/${g.total} passed${g.not_scored ? `, ${g.not_scored} unavailable on both sides` : ""}` : ""}</p>
          {!g.available ? <p className="text-slate-500">Not checked: {g.reason}</p> : (
            <div className="overflow-x-auto"><table className="w-full text-left text-xs"><thead><tr><th className="th">Figure</th><th className="th">Reported</th><th className="th">Independent value</th><th className="th" /></tr></thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{g.checks.map((c, i) => (
                <tr key={i}><td className="td">{c.name}</td><td className="td">{c.reported ?? "unavailable"}</td><td className="td">{c.reference ?? "unavailable"}</td>
                  <td className="td">{!c.scored ? <span className="text-slate-400">not scored</span> : c.passed ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <XCircle className="h-4 w-4 text-red-600" />}</td></tr>))}</tbody></table></div>)}
        </div>))}
      {ci.available && ci.uncited_claims?.length > 0 && (
        <div><p className="mb-1 font-medium">Statements without a source ({ci.uncited})</p>
          <ul className="list-disc space-y-0.5 pl-5 text-slate-600 dark:text-slate-300">{ci.uncited_claims.slice(0, 8).map((c, i) => <li key={i}>({c.section}) {c.text}</li>)}</ul></div>)}
      {ci.available && ci.failed_checks?.length > 0 && (
        <div><p className="mb-1 font-medium text-red-700 dark:text-red-400">Citation problems</p>
          <ul className="list-disc space-y-0.5 pl-5">{ci.failed_checks.map((c, i) => <li key={i}>{c.claim} — {c.problem}</li>)}</ul></div>)}
      {ev.ai_text?.available ? (
        <div><p className="font-medium">AI text check ({ev.ai_text.model}): {ev.ai_text.passed}/{ev.ai_text.statements} sentences passed</p>
          {ev.ai_text.failed.length > 0 && <ul className="mt-1 list-disc space-y-0.5 pl-5 text-red-700 dark:text-red-400">{ev.ai_text.failed.map((f, i) => <li key={i}>{f.text} — {f.problems.join("; ")}</li>)}</ul>}
          <p className="text-xs text-slate-500">{ev.ai_text.note}</p></div>
      ) : ev.ai_text && <p className="text-xs text-slate-500">AI text check: {ev.ai_text.reason}</p>}
      {rc.available && <p className="text-slate-500">Analyses with data: {pct(rc.analyses_available_pct)}{rc.analyses_missing?.length ? ` (missing: ${rc.analyses_missing.join(", ")})` : ""}. {rc.missing_parts?.length ? `Missing report parts: ${rc.missing_parts.join(", ")}.` : ""}</p>}
      <p className="text-xs text-slate-500">{ca.note}</p>
    </div>
  );
}

export default function Evaluation() {
  const data = useAsync(evaluationService.overview, []);
  const [open, setOpen] = useState({});
  const [busy, setBusy] = useState(null);
  const [exporting, setExporting] = useState(false);
  const [err, setErr] = useState(null);

  const evaluate = async (id) => {
    setBusy(id); setErr(null);
    try { const ev = await evaluationService.task(id); setOpen((o) => ({ ...o, [id]: ev })); } catch (e) { setErr(errorMessage(e)); } finally { setBusy(null); }
  };
  const exportDoc = async () => {
    setExporting(true); setErr(null);
    try { await evaluationService.exportMarkdown(); } catch (e) { setErr(await downloadError(e)); } finally { setExporting(false); }
  };

  const op = data.data?.operational;
  return (
    <>
      <PageHeader title="Testing & Evaluation"
        subtitle="Measures how well the system performed on your own Multi-Agent Research tasks. Calculation accuracy recomputes each reported figure with independent formulas. Operational metrics, including the language model cost per task, come from the Supervisor's records. Nothing is re-run."
        actions={<button className="btn-ghost" onClick={exportDoc} disabled={exporting || !op?.available}>{exporting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />} Export results (Markdown)</button>} />
      {err && <div className="mb-4"><ErrorMessage message={err} /></div>}
      {data.loading ? <Spinner /> : data.error ? <ErrorMessage message={data.error} onRetry={data.run} /> : !op?.available ? (
        <Card><EmptyState icon={ClipboardCheck} title="Nothing to evaluate yet" hint={op?.reason || "Run a task on the Multi-Agent Research page first."} action={<Link className="btn-primary" to="/multi-agent">Multi-Agent Research</Link>} /></Card>) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard icon={CheckCircle2} label="Task completion" value={pct(op.task_completion_rate)} hint={`${op.tasks} finished task(s)`} />
            <StatCard icon={Gauge} label="Full completion" value={pct(op.full_completion_rate)} hint="All four analyses and a report" />
            <StatCard icon={Timer} label="Median response time" value={op.response_time ? `${op.response_time.median_s} s` : "—"} hint={op.response_time ? `90th percentile ${op.response_time.p90_s} s` : ""} />
            <StatCard icon={ClipboardCheck} label="Error recovery" value={pct(op.error_recovery.recovery_rate)} hint={`${op.error_recovery.recovered} of ${op.error_recovery.agent_runs_needing_retry} retried runs recovered`} />
          </div>
          <Card title="Agent completion">
            <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr><th className="th">Agent</th><th className="th">Runs</th><th className="th">Completed</th><th className="th">Unavailable</th><th className="th">Completion rate</th><th className="th">Mean duration</th></tr></thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{Object.entries(op.per_agent).map(([k, v]) => (
                <tr key={k}><td className="td font-medium">{AGENT_NAMES[k] || k}</td><td className="td">{v.runs}</td><td className="td">{v.completed}</td><td className="td">{v.unavailable}</td><td className="td">{pct(v.completion_rate)}</td><td className="td">{v.mean_duration_s != null ? `${v.mean_duration_s} s` : "—"}</td></tr>))}</tbody></table></div>
            <p className="mt-3 text-xs text-slate-500">{op.error_recovery.note} Reports generated: {op.report.generated} ({pct(op.report.generation_rate)}). Model cost: ${op.operational_cost.model_cost_usd.toFixed(4)} in total, ${(op.operational_cost.cost_per_task_usd ?? 0).toFixed(4)} per task ({op.operational_cost.llm_calls} model call(s), {op.operational_cost.tokens} tokens). {op.operational_cost.note}</p>
          </Card>
          <Card title="Evaluate a task">
            <p className="mb-3 text-sm text-slate-500">Checks one task's figures against independent calculations, and its report's citations and completeness. Run it soon after the task: prices revised since then (a stock split, for example) can cause differences that are not calculation errors.</p>
            <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr><th className="th">Task</th><th className="th">Status</th><th className="th">Started</th><th className="th">Report</th><th className="th" /></tr></thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{data.data.tasks.map((t) => (
                <tr key={t.task_id} className="align-top"><td className="td font-medium">{t.ticker} <span className="text-xs font-normal text-slate-500">{t.market} · #{t.task_id}</span>{open[t.task_id] && <TaskEvaluation ev={open[t.task_id]} />}</td>
                  <td className="td"><StatusBadge status={t.status} /></td><td className="td text-slate-500">{fmtDateTime(t.created_at)}</td><td className="td">{t.report ? pct(t.report_pct) : "—"}</td>
                  <td className="td text-right">{t.status === "completed" ? <button className="btn-ghost !py-1" onClick={() => evaluate(t.task_id)} disabled={busy === t.task_id}>{busy === t.task_id ? <Loader2 className="h-4 w-4 animate-spin" /> : "Evaluate"}</button> : null}</td></tr>))}</tbody></table></div>
          </Card>
          <Card title="How each metric is measured">
            <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600 dark:text-slate-300">
              <li><strong>Calculation accuracy:</strong> every reported ratio, indicator and risk figure is recomputed from the raw statement lines or stored prices with separate plain formulas. It passes within 0.01%.</li>
              <li><strong>Citation coverage:</strong> share of factual or calculated report statements that cite a numbered source.</li>
              <li><strong>Citation correctness:</strong> the cited source is of a suitable kind, has a link, hash and retrieval date and, for news, the same headline. It does not read the web page, so a manual sample is still advisable.</li>
              <li><strong>AI text check:</strong> every AI-written sentence is re-checked: its numbers must appear in the report's factual and calculated content and its citations must exist. It cannot prove that the reasoning is right.</li>
              <li><strong>Cost per task:</strong> the token counts the model API reported for planning and report wording, at the configured prices.</li>
              <li><strong>Completion, recovery, response time:</strong> from the status, attempts and timing the Supervisor stored.</li>
              <li><strong>Limits:</strong> the reference formulas are written by the same project, so they catch coding slips but cannot prove a formula choice is right.</li>
            </ul>
          </Card>
        </div>)}
    </>
  );
}
