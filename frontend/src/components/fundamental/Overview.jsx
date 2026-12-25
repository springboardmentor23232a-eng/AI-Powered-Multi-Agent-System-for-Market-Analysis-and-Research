import { Banknote, Percent, Scale, TrendingUp, Wallet, Landmark } from "lucide-react";
import { Card, StatCard } from "../ui.jsx";
import { fmtDateTime } from "../../utils/format.js";
import { fmtMoney, fmtPct, fmtRatio, NA } from "../../utils/fundamental.js";

const TONE = { positive: "bg-teal-500", neutral: "bg-slate-400", caution: "bg-amber-500" };

export function OverviewCards({ report }) {
  const last = report.annual[report.annual.length - 1];
  const ratio = (k) => report.key_ratios.find((r) => r.key === k);
  const val = (k) => report.valuation.find((r) => r.key === k);
  const cur = report.financial_currency ? ` (${report.financial_currency})` : "";
  const hint = (r) => (r && !r.available ? r.reason : r?.method?.startsWith("Computed") ? "Computed" : r ? "Reported by Yahoo" : undefined);
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      <StatCard icon={Banknote} label={`Revenue${cur}`} value={fmtMoney(last?.revenue)} hint={last ? `${fmtPct(last.revenue_growth)} YoY · FY ${last.period_end}` : "No annual data"} />
      <StatCard icon={Wallet} label={`Net income${cur}`} value={fmtMoney(last?.net_income)} hint={last ? `${fmtPct(last.net_income_growth)} YoY` : "No annual data"} />
      <StatCard icon={Percent} label="Net margin" value={fmtRatio(ratio("net_margin")?.value, "%")} hint={hint(ratio("net_margin"))} />
      <StatCard icon={TrendingUp} label="ROE" value={fmtRatio(val("roe")?.value, "%")} hint={hint(val("roe"))} />
      <StatCard icon={Scale} label="P/E (trailing)" value={fmtRatio(val("pe")?.value, "x")} hint={hint(val("pe"))} />
      <StatCard icon={Landmark} label="Debt-to-equity" value={fmtRatio(ratio("debt_to_equity")?.value, "x")} hint={hint(ratio("debt_to_equity"))} />
    </div>
  );
}

export function SourceStrip({ report }) {
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-xs text-slate-500">
      <span>Source: {report.source}</span>
      <span>Retrieved: {fmtDateTime(report.retrieved_at)}</span>
      {report.from_cache && <span className="rounded bg-amber-100 px-2 py-0.5 font-medium text-amber-700 dark:bg-amber-500/15 dark:text-amber-300">Stored snapshot</span>}
      <span>Data completeness: {report.completeness_pct == null ? NA : `${report.completeness_pct}%`}</span>
      {report.sector && <span>{report.sector} · {report.industry}</span>}
    </div>
  );
}

export function Insights({ items, disclaimer }) {
  return (
    <Card title="Analysis summary">
      {!items.length ? <p className="text-sm text-slate-500">Not enough data was retrieved to write a summary.</p> : (
        <ul className="space-y-3">
          {items.map((i, n) => (
            <li key={n} className="flex gap-3 text-sm">
              <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${TONE[i.tone]}`} />
              <p><span className="font-semibold">{i.category}: </span>{i.text}</p>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-4 border-t border-slate-200 pt-3 text-xs text-slate-500 dark:border-slate-800">{disclaimer}</p>
    </Card>
  );
}
