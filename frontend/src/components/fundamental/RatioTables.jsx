import { Card, EmptyState } from "../ui.jsx";
import { fmtMoney, fmtPct, fmtRatio, growthColor, NA, periodLabel } from "../../utils/fundamental.js";

function Badge({ r }) {
  const cls = !r.available ? "bg-slate-100 text-slate-500 dark:bg-slate-800"
    : r.method.startsWith("Computed") ? "bg-teal-100 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300"
    : "bg-blue-100 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300";
  return <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>{!r.available ? "Unavailable" : r.method.startsWith("Computed") ? "Computed" : "Reported"}</span>;
}

export function RatioList({ title, items }) {
  return (
    <Card title={title}>
      <ul className="divide-y divide-slate-100 dark:divide-slate-800">
        {items.map((r) => (
          <li key={r.key} className="py-3">
            <div className="flex items-center justify-between gap-3">
              <span className="text-sm font-medium">{r.label}</span>
              <span className="flex items-center gap-2"><span className="text-lg font-bold tabular-nums">{fmtRatio(r.value, r.unit)}</span><Badge r={r} /></span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">{r.available ? r.method : r.reason}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const ROWS = [
  ["Revenue", "revenue", fmtMoney], ["Revenue growth (YoY)", "revenue_growth", fmtPct, true],
  ["Revenue growth (QoQ)", "revenue_growth_qoq", fmtPct, true, "q"], ["Gross profit", "gross_profit", fmtMoney],
  ["Operating income", "operating_income", fmtMoney], ["Net income", "net_income", fmtMoney],
  ["Net income growth (YoY)", "net_income_growth", fmtPct, true], ["EPS (diluted)", "eps", (v) => (v == null ? NA : v.toFixed(2))],
  ["Gross margin", "gross_margin", (v) => fmtRatio(v, "%")], ["Operating margin", "operating_margin", (v) => fmtRatio(v, "%")],
  ["Net margin", "net_margin", (v) => fmtRatio(v, "%")], ["ROE", "roe", (v) => fmtRatio(v, "%")], ["ROA", "roa", (v) => fmtRatio(v, "%")],
  ["Total debt", "total_debt", fmtMoney], ["Cash", "cash", fmtMoney], ["Net debt", "net_debt", fmtMoney],
  ["Debt-to-equity", "debt_to_equity", (v) => fmtRatio(v, "x")], ["Current ratio", "current_ratio", (v) => fmtRatio(v, "x")],
  ["Interest coverage", "interest_coverage", (v) => fmtRatio(v, "x")], ["Net debt / EBITDA", "net_debt_to_ebitda", (v) => fmtRatio(v, "x")],
  ["Operating cash flow", "operating_cash_flow", fmtMoney], ["Free cash flow", "free_cash_flow", fmtMoney],
];

export function HistoryTable({ periods, freq }) {
  if (!periods.length) return <EmptyState title={`No ${freq} data available`} />;
  const cols = [...periods].reverse(); // newest first
  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead><tr className="border-b border-slate-200 dark:border-slate-800">
          <th className="th sticky left-0 bg-white dark:bg-slate-900">Metric</th>
          {cols.map((p) => <th key={p.period_end} className="th text-right">{periodLabel(p.period_end, freq)}</th>)}</tr></thead>
        <tbody>
          {ROWS.filter(([, , , , only]) => only !== "q" || freq === "quarterly").map(([label, key, fmt, isGrowth]) => (
            <tr key={key} className="border-b border-slate-100 dark:border-slate-800/60">
              <td className="td sticky left-0 whitespace-nowrap bg-white font-medium dark:bg-slate-900">{label}</td>
              {cols.map((p) => <td key={p.period_end} className={`td text-right tabular-nums ${isGrowth ? growthColor(p[key]) : ""} ${p[key] == null ? "text-slate-400" : ""}`}>{fmt(p[key])}</td>)}
            </tr>))}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-slate-500">N/A = not reported by Yahoo Finance, or not meaningful (for example growth from a zero or negative base).</p>
    </div>
  );
}
