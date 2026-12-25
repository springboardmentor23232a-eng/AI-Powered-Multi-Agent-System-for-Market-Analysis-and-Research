import { AlertTriangle, CheckCircle2, CircleSlash, GitCompareArrows, Info, ShieldAlert } from "lucide-react";
import { Card, StatCard } from "../ui.jsx";
import { fmtDateTime } from "../../utils/format.js";
import { AGENT_NAME, SEVERITY, pct, reliabilityColor, riskColor } from "../../utils/risk.js";

const Tag = ({ sev, children }) => <span className={`rounded-full px-2 py-0.5 text-xs font-medium capitalize ${SEVERITY[sev]?.tag || SEVERITY.info.tag}`}>{children}</span>;
const Unavailable = ({ reason }) => (
  <p className="flex items-start gap-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-600 dark:bg-slate-800/50 dark:text-slate-300"><CircleSlash className="mt-0.5 h-4 w-4 shrink-0" /> Unavailable: {reason}</p>);
const Row = ({ k, v, hint }) => (<tr><td className="td text-slate-500">{k}</td><td className="td font-medium">{v}</td><td className="td text-xs text-slate-500">{hint}</td></tr>);

/** Shared by the Risk Analysis page (Module 6) and the Multi-Agent Research page (Module 7). */
export default function RiskReport({ r }) {
  const p = r.price_risk, d = p.drawdown, v = p.volatility, f = r.financial_risks, s = r.scenarios;
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon={ShieldAlert} label="Overall risk level" value={<span style={{ color: riskColor(r.overall.level) }}>{r.overall.level}</span>} hint="Rule-based, from volatility, drawdown, financial flags and conflicts" />
        <StatCard icon={CheckCircle2} label="Reliability of findings" value={<span style={{ color: reliabilityColor(r.reliability.level) }}>{r.reliability.level} · {r.reliability.score}/100</span>} hint="How complete, recent and consistent the findings are" />
        <StatCard icon={GitCompareArrows} label="Conflicts between agents" value={r.conflicts.length} hint={r.conflicts.length ? "Shown below, not hidden" : "No disagreement found by the rules"} />
        <StatCard icon={AlertTriangle} label="Missing or outdated data" value={r.data_gaps.filter((g) => g.severity !== "info").length} hint="Errors and warnings listed below" />
      </div>

      <Card title="Agents combined in this analysis">
        <ul className="grid gap-2 sm:grid-cols-3">
          {r.agents.map((a) => (
            <li key={a.agent} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800">
              <p className="font-medium">{AGENT_NAME[a.agent]} analysis</p>
              <p className={a.status === "completed" ? "text-teal-600" : "text-red-600"}>{a.status === "completed" ? "Used" : a.status === "not_run" ? "Not run yet" : "Unavailable"}</p>
              {a.run_at && <p className="text-xs text-slate-500">Stored result from {fmtDateTime(a.run_at)}</p>}
              {a.status !== "completed" && a.reason && <p className="mt-1 text-xs text-slate-500">{a.reason}</p>}
            </li>))}
        </ul>
      </Card>

      <Card title="Conflicting findings">
        {!r.conflicts.length ? <p className="text-sm text-slate-500">No disagreement between the agents was found by the rules. Agents that are unavailable cannot be compared.</p> : (
          <ul className="space-y-3">{r.conflicts.map((c) => (
            <li key={c.id} className={`rounded-lg border p-4 ${SEVERITY[c.severity].box}`}>
              <div className="flex flex-wrap items-center gap-2"><Tag sev={c.severity}>{c.severity}</Tag><p className="font-semibold">{c.title}</p></div>
              <p className="mt-1 text-sm">{c.description}</p>
              <ul className="mt-2 space-y-1 text-sm text-slate-600 dark:text-slate-300">{c.evidence.map((e, i) => <li key={i}>• <span className="font-medium">{AGENT_NAME[e.agent]}:</span> {e.statement}</li>)}</ul>
              <p className="mt-2 text-xs text-slate-500">{c.guidance}</p>
            </li>))}</ul>)}
      </Card>

      <Card title="Price risk: volatility and maximum drawdown">
        {!p.available ? <Unavailable reason={p.reason} /> : (
          <div className="overflow-x-auto"><table className="w-full text-left"><tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            <Row k="Annualised volatility (1 year)" v={pct(v.y1_pct ?? v.full_pct)} hint={`${v.tier} · based on the ${v.basis} of daily returns`} />
            <Row k="Volatility, last 20 / 60 sessions" v={`${pct(v.d20_pct)} / ${pct(v.d60_pct)}`} hint={v.regime ? `Recent volatility is ${v.regime.label} for this stock (${v.regime.percentile_rank}th percentile of its own history)` : "Not enough history to compare"} />
            <Row k="Maximum drawdown" v={pct(d.max_pct)} hint={`${d.tier} · peak ${d.peak_date}, trough ${d.trough_date}, ${d.recovered ? `recovered ${d.recovery_date}` : "not yet recovered"}`} />
            <Row k="Current drawdown from peak" v={pct(d.current_pct)} hint="Distance below the highest close in the period" />
            <Row k="1-day value at risk (95%, historical)" v={pct(p.var.var95_1d_pct)} hint={`Average of the worst 5% of days: ${pct(p.var.es95_1d_pct)}`} />
            <Row k="Worst / best single day" v={`${pct(p.extremes.worst_day_pct)} / ${pct(p.extremes.best_day_pct)}`} hint={`${p.sessions} sessions, ${p.start_date} to ${p.end_date}`} />
          </tbody></table></div>)}
        {r.price_source && <p className="mt-3 text-xs text-slate-500">Prices: {r.price_source}{r.price_from_cache ? " (stored data, Yahoo unreachable)" : ""}, retrieved {fmtDateTime(r.price_retrieved_at)}.</p>}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Financial risks (from the Fundamental agent)">
          {!f.available ? <Unavailable reason={f.reason} /> : (
            <>
              <p className="mb-3 text-xs text-slate-500">Statements for the period ending {f.period_end} ({f.basis}). Fundamental view: <span className="font-medium">{f.fundamental_view}</span>.</p>
              {!f.flags.length ? <p className="text-sm text-slate-500">No financial risk flags were triggered by the rules.</p> : (
                <ul className="space-y-2">{f.flags.map((x) => (
                  <li key={x.id} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-800"><div className="flex items-center gap-2"><Tag sev={x.severity}>{x.severity}</Tag><span className="font-medium">{x.title}</span></div><p className="mt-1 text-slate-600 dark:text-slate-300">{x.detail}</p></li>))}</ul>)}
              {f.leverage_note && <p className="mt-2 text-xs text-slate-500">{f.leverage_note}</p>}
            </>)}
        </Card>
        <Card title="Sector considerations">
          {!r.sector_risks.available ? <Unavailable reason={r.sector_risks.reason} /> : (
            <>
              <p className="mb-2 text-xs text-slate-500">{r.sector_risks.sector}{r.sector_risks.industry ? ` · ${r.sector_risks.industry}` : ""}. {r.sector_risks.note}</p>
              <ul className="list-disc space-y-1.5 pl-5 text-sm">{r.sector_risks.considerations.map((c) => <li key={c}>{c}</li>)}</ul>
            </>)}
        </Card>
      </div>

      <Card title="Alternative scenarios (historical what-ifs, not forecasts)">
        {!s.available ? <Unavailable reason={s.reason} /> : (
          <>
            <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr><th className="th">Scenario</th><th className="th">Basis</th><th className="th text-right">{s.horizon_sessions}-session move</th><th className="th text-right">Implied price</th></tr></thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{s.rows.map((x) => (
                <tr key={x.name}><td className="td font-medium">{x.name}</td><td className="td text-slate-500">{x.basis}</td>
                  <td className={`td text-right font-medium ${x.return_pct < 0 ? "text-red-600" : "text-teal-600"}`}>{x.return_pct > 0 ? "+" : ""}{pct(x.return_pct)}</td><td className="td text-right">{x.implied_price}</td></tr>))}</tbody></table></div>
            <p className="mt-3 text-xs text-slate-500">{s.negative_window_share_pct}% of the {s.windows} past 20-session windows ended lower. {s.note}</p>
          </>)}
      </Card>

      <Card title="Missing, stored or outdated information">
        {!r.data_gaps.length ? <p className="text-sm text-slate-500">No data gaps were found.</p> : (
          <ul className="space-y-2">{r.data_gaps.map((g, i) => (
            <li key={i} className="flex items-start gap-2 text-sm"><Tag sev={g.severity}>{g.severity}</Tag><span><span className="font-medium">{AGENT_NAME[g.agent] || g.agent}:</span> {g.message}</span></li>))}</ul>)}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="How the reliability score was reached">
          <p className="mb-2 text-sm">Starts at 100, minus:</p>
          {!r.reliability.deductions.length ? <p className="text-sm text-slate-500">No deductions.</p> : (
            <ul className="space-y-1 text-sm">{r.reliability.deductions.map((x, i) => <li key={i} className="flex justify-between gap-3"><span>{x.reason}</span><span className="font-medium text-red-600">−{x.points}</span></li>)}</ul>)}
          <p className="mt-3 text-xs text-slate-500">{r.reliability.note}</p>
        </Card>
        <Card title="How the overall risk level was reached">
          <ul className="space-y-1 text-sm">{r.overall.components.map((c) => <li key={c.name} className="flex justify-between gap-3"><span>{c.name}: <span className="text-slate-500">{c.detail}</span></span><span className="font-medium">{c.points}/{c.max}</span></li>)}</ul>
          <p className="mt-3 text-xs text-slate-500">{r.overall.note}</p>
        </Card>
      </div>

      <Card title="Uncertainty and limitations">
        <ul className="list-disc space-y-1.5 pl-5 text-sm">{r.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
        <p className="mt-3 flex items-start gap-2 text-xs text-slate-500"><Info className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {r.disclaimer}</p>
      </Card>
    </div>
  );
}
