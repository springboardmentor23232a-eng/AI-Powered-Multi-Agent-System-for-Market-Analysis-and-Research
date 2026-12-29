import { useEffect, useState } from "react";
import { api } from "../api.js";
import { DataTable } from "./ConsolidatedReport.jsx";

const pct = (v) => (v == null ? "n/a" : `${(v * 100).toFixed(1)}%`);

// "Quality" tab: how well THIS report holds up (calculation accuracy, citations, completeness, time, cost) and the same
// metrics averaged over all of my recent tasks. Everything is recomputed on the server from what was stored.
export default function EvaluationCard({ taskId }) {
  const [ev, setEv] = useState(null);
  const [sum, setSum] = useState(null);
  const [err, setErr] = useState("");
  const [links, setLinks] = useState(null);
  const [checking, setChecking] = useState(false);
  async function verify() {
    setChecking(true);
    try { setLinks(await api(`/research/${taskId}/verify-links`, { method: "POST" })); } catch (e) { setLinks({ error: e.message }); } finally { setChecking(false); }
  }
  useEffect(() => {
    let live = true;
    Promise.all([api(`/research/${taskId}/evaluation`), api("/evaluation/summary")])
      .then(([a, b]) => { if (live) { setEv(a); setSum(b); } })
      .catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, [taskId]);
  if (err) return <p className="text-sm text-red-600">{err}</p>;
  if (!ev) return <div className="skeleton h-40" />;
  if (!ev.available) return <p className="text-sm">{ev.reason}</p>;
  const ca = ev.calculation_accuracy, cit = ev.citations, comp = ev.completeness, perf = ev.performance;
  const seconds = (v) => (v == null ? "n/a" : `${v.toFixed(2)} s`);
  return (
    <div className="space-y-4" role="tabpanel">
      <DataTable title="This report" columns={["Metric", "Result", "Detail"]} rows={[
        ["Calculation accuracy", pct(ca.score), `${ca.passed} of ${ca.total} numbers match an independent pandas/numpy recalculation` + (ca.skipped.length ? ` (skipped: ${ca.skipped.join("; ")})` : "")],
        ["Citation coverage", pct(cit.coverage.score), `${cit.coverage.covered} of ${cit.coverage.total} factual statements and news items point to a recorded source`],
        ["Citation correctness", pct(cit.correctness.score), `${cit.correctness.passed} of ${cit.correctness.total} source checks passed (link, time, flag, stored headline and hash)`],
        ["Report completeness", pct(comp.score), comp.missing.length ? `Missing: ${comp.missing.join(", ")}` : `All ${comp.total} required parts present`],
        ["Response time", seconds(perf.task_seconds), `analysis ${seconds(perf.analysis_seconds)}; retries used: ${perf.retries ?? 0}`],
        ["Estimated cost", perf.estimated_cost_usd == null ? "n/a" : `$${perf.estimated_cost_usd.toFixed(4)}`, `LLM calls: ${perf.llm?.calls ?? 0} (${perf.llm?.input_tokens ?? 0} in / ${perf.llm?.output_tokens ?? 0} out tokens); data sources are free`],
      ]} />
      {ca.checks.some((c) => !c.ok) && <DataTable title="Calculation checks that did not match" columns={["Check", "Reported", "Reference"]} rows={ca.checks.filter((c) => !c.ok).map((c) => [c.name, c.reported, c.reference])} />}
      <div className="rounded-md border border-slate-200 p-3 text-sm">
        <p className="mb-2">The scores above check the links' format and stored records. <b>Verify links now</b> really opens each source and article link (takes a few seconds).</p>
        <button className="btn-ghost !py-1.5 text-xs" onClick={verify} disabled={checking}>{checking ? "Opening links…" : "Verify links now"}</button>
        {links?.error && <p className="mt-2 text-red-600">{links.error}</p>}
        {links && !links.error && (
          <div className="mt-2">
            <p>{links.checked} checked: {links.ok} working, {links.blocked} reachable but blocking bots, {links.broken} broken or unreachable{links.not_checked_limit ? ` (${links.not_checked_limit} more not checked)` : ""}.</p>
            <DataTable title="Link results" columns={["Source", "Result", "HTTP", "Link"]} rows={links.links.map((l) => [l.label, l.result, l.status ?? l.detail ?? "", l.url])} />
          </div>
        )}
      </div>
      {cit.correctness.failed.length > 0 && <DataTable title="Citation checks that failed" columns={["Check", "Detail"]} rows={cit.correctness.failed.map((c) => [c.name, c.detail])} />}
      {cit.coverage.uncited.length > 0 && <DataTable title="Statements without a source" columns={["Statement"]} rows={cit.coverage.uncited.map((u) => [u])} />}
      <DataTable title="Time per agent" columns={["Agent", "Seconds", "Attempts"]} rows={Object.entries(perf.agent_seconds || {}).map(([k, v]) => [k, v.toFixed(3), perf.attempts?.[k] ?? 1])} />
      {sum && (
        <DataTable title={`All my recent tasks (${sum.tasks_evaluated})`} columns={["Metric", "Value"]} rows={[
          ["Task completion rate", pct(sum.task_completion_rate)], ["Agent completion rate", `${pct(sum.agent_completion_rate)} of ${sum.agent_runs} agent runs`],
          ["Error recovery", sum.error_recovery.rate == null ? "no agent needed a retry" : `${pct(sum.error_recovery.rate)} (${sum.error_recovery.recovered} of ${sum.error_recovery.agents_that_needed_retries} retried agents recovered)`],
          ["Calculation accuracy", pct(sum.calculation_accuracy)], ["Citation coverage", pct(sum.citation_coverage)], ["Citation correctness", pct(sum.citation_correctness)],
          ["Report completeness", pct(sum.report_completeness)],
          ["Response time (mean / median / p95)", `${seconds(sum.response_time_seconds.mean)} / ${seconds(sum.response_time_seconds.median)} / ${seconds(sum.response_time_seconds.p95)}`],
          ["Cost per task", sum.cost_per_task_usd == null ? "n/a" : `$${sum.cost_per_task_usd.toFixed(4)}`],
        ]} />
      )}
    </div>
  );
}
