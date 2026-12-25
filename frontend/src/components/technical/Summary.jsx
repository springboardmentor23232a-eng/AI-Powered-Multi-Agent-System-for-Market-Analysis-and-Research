import { Activity, ArrowDownRight, ArrowUpRight, Minus, TrendingDown, TrendingUp, Waves } from "lucide-react";
import { Card, StatCard } from "../ui.jsx";
import { fmtNumber } from "../../utils/format.js";

const TONE = { positive: "bg-teal-500", neutral: "bg-slate-400", caution: "bg-amber-500" };
const pct = (v, d = 1) => (v == null ? "N/A" : `${v > 0 ? "+" : ""}${fmtNumber(v, d)}%`);

export function VerdictCard({ report }) {
  const v = report.verdict;
  const cls = v.label === "Upward trend" ? "border-teal-300 bg-teal-50 dark:border-teal-800 dark:bg-teal-500/10"
    : v.label === "Downward trend" ? "border-red-300 bg-red-50 dark:border-red-900 dark:bg-red-500/10"
    : "border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-800/50";
  const Icon = v.label === "Upward trend" ? ArrowUpRight : v.label === "Downward trend" ? ArrowDownRight : Minus;
  return (
    <div className={`rounded-xl border p-5 ${cls}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3"><Icon className="h-8 w-8" />
          <div><p className="text-xs uppercase tracking-wide text-slate-500">Indicator summary as of {report.as_of}</p><p className="text-2xl font-bold">{v.label}</p></div></div>
        <div className="flex gap-4 text-center text-sm">
          <div><p className="text-xl font-bold text-teal-600">{v.bullish}</p><p className="text-xs text-slate-500">Bullish</p></div>
          <div><p className="text-xl font-bold text-slate-500">{v.neutral}</p><p className="text-xs text-slate-500">Neutral</p></div>
          <div><p className="text-xl font-bold text-red-600">{v.bearish}</p><p className="text-xs text-slate-500">Bearish</p></div>
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">Based on {v.evaluated} predefined trend and momentum conditions. {report.disclaimer}</p>
    </div>
  );
}

export function StatCards({ report }) {
  const t = report.trend;
  const hv = report.conditions.find((c) => c.id === "volatility");
  const rsi = report.conditions.find((c) => c.id === "rsi_zone");
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard icon={Activity} label="Latest close" value={fmtNumber(report.latest_close)} hint={report.as_of} />
      <StatCard icon={t.period_return_pct >= 0 ? TrendingUp : TrendingDown} label="Return over period" value={t.available ? pct(t.period_return_pct) : "N/A"} hint={t.available ? `Max drawdown ${fmtNumber(t.max_drawdown_pct, 1)}%` : t.reason} />
      <StatCard icon={Activity} label="RSI (14)" value={rsi?.value == null ? "N/A" : fmtNumber(rsi.value, 1)} hint={rsi?.signal === "unavailable" ? rsi.detail : "0-100 scale"} />
      <StatCard icon={Waves} label="Volatility (20-day)" value={hv?.value == null ? "N/A" : `${fmtNumber(hv.value, 1)}%`} hint={hv?.signal === "unavailable" ? hv.detail : "Annualised"} />
    </div>
  );
}

export function Explanations({ items }) {
  return (
    <Card title="What the indicators show">
      <ul className="space-y-3">
        {items.map((i, n) => (
          <li key={n} className="flex gap-3 text-sm"><span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${TONE[i.tone]}`} />
            <p><span className="font-semibold">{i.category}: </span>{i.text}</p></li>))}
      </ul>
      <p className="mt-4 border-t border-slate-200 pt-3 text-xs text-slate-500 dark:border-slate-800">
        These explanations are rule-based descriptions of the calculated indicators. The AI models are on the “AI models” tab.</p>
    </Card>
  );
}
