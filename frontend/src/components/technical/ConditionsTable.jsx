import { fmtNumber } from "../../utils/format.js";

const BADGE = {
  bullish: "bg-teal-100 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300",
  bearish: "bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300",
  neutral: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
  unavailable: "bg-slate-100 text-slate-400 dark:bg-slate-800",
};

export default function ConditionsTable({ conditions }) {
  return (
    <div className="space-y-3">
      <div className="overflow-x-auto"><table className="w-full">
        <thead><tr className="border-b border-slate-200 dark:border-slate-800">
          <th className="th">Condition</th><th className="th">Type</th><th className="th">Signal</th><th className="th text-right">Value</th><th className="th">Detail</th></tr></thead>
        <tbody>
          {conditions.map((c) => (
            <tr key={c.id} className="border-b border-slate-100 align-top dark:border-slate-800/60">
              <td className="td whitespace-nowrap font-medium">{c.name}{c.counts_toward_verdict && <span title="Counts toward the trend summary" className="ml-1 text-brand-500">●</span>}</td>
              <td className="td capitalize">{c.category}</td>
              <td className="td"><span className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${BADGE[c.signal]}`}>{c.signal}</span></td>
              <td className="td text-right tabular-nums">{c.value == null ? "N/A" : fmtNumber(c.value, 2)}</td>
              <td className="td text-slate-600 dark:text-slate-300">{c.detail}</td>
            </tr>))}
        </tbody></table></div>
      <p className="text-xs text-slate-500">● = counted in the Upward / Downward / Mixed summary (score = (bullish − bearish) ÷ conditions evaluated; ≥ +0.5 Upward, ≤ −0.5 Downward, otherwise Mixed).
        RSI, volatility and range are shown for context and are not counted. Value is the percentage gap, indicator reading or distance described in the detail.</p>
    </div>
  );
}
