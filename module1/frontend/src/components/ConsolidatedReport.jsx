import { useState } from "react";
import { lazy, Suspense } from "react";
import { Banner, Findings } from "./AgentPanels.jsx";

const TechnicalChart = lazy(() => import("./TechnicalChart.jsx"));
const EvaluationCard = lazy(() => import("./EvaluationCard.jsx"));
const FundamentalChart = lazy(() => import("./FundamentalChart.jsx"));

const when = (s) => (s ? new Date(s).toLocaleString() : "not given");
const STATUS = {
  Completed: "bg-green-100 text-green-800", Failed: "bg-red-100 text-red-700", Unavailable: "bg-amber-100 text-amber-800",
};
const KINDS = { fact: "bg-slate-100 text-slate-700", calculated: "bg-green-100 text-green-800", interpretation: "bg-amber-100 text-amber-800" };
const NODE = { plan: "Plan", fetch_data: "Fetch data", run_agent: "Run agent", validate: "Validate", retry: "Retry", consolidate: "Consolidate", report: "Report" };

function Cell({ v }) {
  return /^https?:\/\//.test(v) ? <a className="break-all text-brand-600 underline" href={v} target="_blank" rel="noreferrer">link</a> : <>{v}</>;
}

export function DataTable({ title, columns, rows }) {
  return (
    <div className="overflow-x-auto">
      {title && <h4 className="mb-1 text-sm font-semibold">{title}</h4>}
      <table className="data-table">
        <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}><Cell v={c} /></td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Section({ sec, charts, name }) {
  const shown = new Set(sec.lists.flatMap((l) => l.items));      // findings already printed in a list below are not repeated
  return (
    <div className="space-y-3" role="tabpanel">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`chip ${STATUS[sec.status] || ""}`}>{sec.status}</span>
        <span className={`chip ${sec.attempts > 1 ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-700"}`}>{sec.attempts} attempt{sec.attempts === 1 ? "" : "s"}</span>
      </div>
      <p className="text-sm font-medium">{sec.summary}</p>
      {sec.status !== "Completed" && <Banner tone="red">This analysis is {sec.status.toLowerCase()}{sec.error ? `: ${sec.error.replace(/\.?$/, ".")}` : "."} Nothing was estimated or invented in its place.</Banner>}
      {sec.validation_issues?.length > 0 && <Banner>Supervisor validation issues: {sec.validation_issues.join("; ")}</Banner>}
      <Findings items={sec.findings.filter((f) => !shown.has(f.text))} />
      {name === "technical" && charts?.price && <Suspense fallback={<div className="skeleton h-80" />}><TechnicalChart chart={charts.price} currency={charts.currency} /></Suspense>}
      {name === "fundamental" && charts?.fundamental?.periods?.length > 1 && <Suspense fallback={<div className="skeleton h-64" />}><FundamentalChart history={charts.fundamental} currency={charts.currency} /></Suspense>}
      {sec.tables.map((t) => <DataTable key={t.title} {...t} />)}
      {sec.lists.map((l) => <div key={l.title}><h4 className="text-sm font-semibold">{l.title}</h4><ul className="list-disc pl-5 text-sm">{l.items.map((x, i) => <li key={i}>{x}</li>)}</ul></div>)}
      {sec.limitations?.length > 0 && <div className="text-xs text-slate-500"><b>Limitations of this analysis</b><ul className="list-disc pl-5">{sec.limitations.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
    </div>
  );
}

function Workflow({ wf }) {
  return (
    <div className="rounded-md border border-slate-200 p-3">
      <h3 className="section-title mb-2">How this report was produced</h3>
      <p className="mb-2 text-xs text-slate-500">The Supervisor planned the steps, ran each agent, validated its output and retried failures up to {wf.max_retries} time(s). Nothing is invented to fill a gap.</p>
      <ol className="flex flex-wrap items-stretch gap-2" aria-label="Supervisor workflow">
        {wf.plan.map((name, i) => {
          const a = wf.agents[name];
          return (
            <li key={name} className="flex min-w-[8.5rem] flex-1 items-center gap-2 rounded bg-slate-50 p-2 text-xs">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white">{i + 1}</span>
              <span><b className="capitalize">{name}</b><br /><span className={`chip ${STATUS[a.status] || ""}`}>{a.status}</span>{a.attempts > 1 && <span className="ml-1 text-amber-700">retried ×{a.attempts - 1}</span>}</span>
            </li>
          );
        })}
      </ol>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer font-medium text-brand-600">Supervisor log ({wf.trace.length} steps)</summary>
        <table className="data-table mt-1">
          <thead><tr><th>#</th><th>Node</th><th>Agent</th><th>Message</th><th>Time</th></tr></thead>
          <tbody>{wf.trace.map((t) => <tr key={t.step}><td>{t.step}</td><td>{NODE[t.node] || t.node}</td><td>{t.agent || "—"}{t.attempt ? ` #${t.attempt}` : ""}</td><td>{t.message}</td><td className="whitespace-nowrap">{new Date(t.at).toLocaleTimeString()}</td></tr>)}</tbody>
        </table>
      </details>
    </div>
  );
}

export default function ConsolidatedReport({ taskId, rep }) {
  const keys = ["overview", ...Object.keys(rep.sections), "sources", "quality"];
  const [tab, setTab] = useState("overview");
  const label = (k) => (k === "overview" ? "Overview" : k === "sources" ? "Sources" : k === "quality" ? "Quality" : rep.sections[k].title);
  const es = rep.executive_summary;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <a className="btn-primary !py-1.5 text-xs" href={`/api/research/${taskId}/report.pdf`} download>⬇ Download PDF</a>
        <a className="btn-ghost !py-1.5 text-xs" href={`/api/research/${taskId}/report.md`} download>⬇ Markdown</a>
        <a className="btn-ghost !py-1.5 text-xs" href={`/api/research/${taskId}/report.zip`} download title="Markdown + chart images (SVG) + PDF">⬇ ZIP with charts</a>
        <span className="text-xs text-slate-500">Generated {when(rep.generated_at)} · executive summary written by {rep.generator === "rule-based" ? "the rule-based engine (no AI model)" : `AI model (${rep.generator.replace("llm:", "")})`}</span>
      </div>

      <div className="rounded-md border-l-4 border-nse-orange bg-slate-50 p-4">
        <div className="mb-1 flex items-center gap-2"><h3 className="section-title">Executive summary</h3><span className={`chip ${KINDS.interpretation}`}>interpretation</span></div>
        <p className="text-sm leading-relaxed">{es.text}</p>
        {es.note && <p className="mt-1 text-xs text-slate-500">{es.note}</p>}
        <p className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
          {Object.entries(rep.legend).map(([k, v]) => <span key={k} title={v} className={`chip ${KINDS[k]}`}>{k}</span>)}
          <span className="text-slate-500">— every statement below carries one of these labels (hover for the meaning)</span>
        </p>
      </div>

      {rep.conflicts.length > 0 ? (
        <div className="space-y-1.5" role="region" aria-label="Conflicting findings">
          <h3 className="section-title">Conflicting findings <span className="text-sm font-normal text-slate-500">({rep.conflicts.length}) — reported, not resolved</span></h3>
          {rep.conflicts.map((c, i) => <Banner key={i}><b>{c.between.join(" vs ")}</b> <span className="opacity-70">(raised by {c.raised_by})</span>: {c.description}</Banner>)}
        </div>
      ) : <p className="text-sm text-slate-500">No conflicting findings were identified.</p>}

      <Workflow wf={rep.workflow} />

      <div>
        <div role="tablist" className="mb-3 flex flex-wrap gap-x-1 border-b border-slate-200">
          {keys.map((k) => (
            <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                    className={`border-b-2 border-transparent px-3 py-2 text-sm font-medium ${tab === k ? "text-nse-navy dark:text-white" : "text-slate-500 hover:text-slate-800"}`}>
              {label(k)}{rep.sections[k] && rep.sections[k].status !== "Completed" && <span className="ml-1 text-red-600" title={rep.sections[k].status}>●</span>}
            </button>
          ))}
        </div>
        {tab === "overview" && (
          <div role="tabpanel" className="space-y-2">
            <DataTable columns={["Item", "Value", "Type"]} rows={rep.overview.facts.map(([a, b, c]) => [a, b, c])} />
            {rep.overview.note && <Banner>{rep.overview.note}</Banner>}
          </div>
        )}
        {rep.sections[tab] && <Section sec={rep.sections[tab]} charts={rep.charts} name={tab} />}
        {tab === "quality" && <Suspense fallback={<div className="skeleton h-40" />}><EvaluationCard taskId={taskId} /></Suspense>}
        {tab === "sources" && (
          <div role="tabpanel" className="space-y-2">
            <DataTable columns={["Source", "Retrieved", "Used by", "Data"]}
                       rows={rep.sources.map((s) => [s.url || s.name, when(s.retrieved_at), s.used_by.join(", "), s.synthetic ? "SYNTHETIC demo" : "real"])} />
            <ul className="list-disc pl-5 text-xs text-slate-500">{rep.sources.map((s, i) => <li key={i}>{s.name}</li>)}</ul>
          </div>
        )}
      </div>

      <div className="rounded-md border border-slate-200 p-3">
        <h3 className="section-title mb-1">Data limitations and uncertainty</h3>
        <ul className="list-disc space-y-0.5 pl-5 text-xs text-slate-600">{rep.limitations.map((x, i) => <li key={i}>{x}</li>)}</ul>
      </div>
      <p className="rounded-md border border-amber-200 bg-amber-50 p-2 text-xs text-amber-800">{rep.disclaimer}</p>
    </div>
  );
}
