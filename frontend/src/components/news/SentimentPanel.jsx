import { Gauge } from "lucide-react";
import { Card } from "../ui.jsx";
import { SENTIMENT, overallColor, pctOf } from "../../utils/news.js";

function GaugeArc({ score, label }) {
  const len = Math.PI * 50;
  const v = score == null ? 0 : Math.max(0, Math.min(100, score));
  return (
    <div className="flex w-36 shrink-0 flex-col items-center">
      <svg viewBox="0 0 120 72" className="w-36" role="img" aria-label={`Sentiment score ${score ?? "unavailable"} out of 100`}>
        <path d="M10 62 A50 50 0 0 1 110 62" fill="none" stroke="currentColor" strokeWidth="10" strokeLinecap="round" className="text-slate-200 dark:text-slate-700" />
        {score != null && <path d="M10 62 A50 50 0 0 1 110 62" fill="none" stroke={overallColor(label)} strokeWidth="10" strokeLinecap="round" strokeDasharray={`${(len * v) / 100} ${len}`} />}
        <text x="60" y="54" textAnchor="middle" className="fill-current text-[22px] font-bold">{score ?? "—"}</text>
      </svg>
      <p className="-mt-1 text-xs text-slate-500">out of 100</p>
      <span className="mt-1 rounded-full px-2.5 py-0.5 text-xs font-semibold" style={{ background: `${overallColor(label)}26`, color: overallColor(label) }}>{label}</span>
    </div>
  );
}

export default function SentimentPanel({ overall, active, onPick }) {
  const rows = ["positive", "neutral", "negative"];
  return (
    <Card title={<span className="flex items-center gap-2"><Gauge className="h-4 w-4 text-slate-400" /> Market sentiment gauge</span>}
      actions={<span className="text-xs text-slate-500">Click a bar to filter the feed</span>}>
      <div className="flex flex-wrap items-center gap-6">
        <GaugeArc score={overall.score} label={overall.label} />
        <div className="min-w-[220px] flex-1 space-y-2">
          {rows.map((k) => {
            const n = overall[k];
            const on = active === k;
            return (
              <button key={k} onClick={() => onPick(on ? null : k)} aria-pressed={on}
                className={`block w-full rounded-lg border px-3 py-2 text-left transition ${on ? "border-brand-500 bg-brand-50 dark:bg-brand-500/10" : "border-transparent hover:bg-slate-50 dark:hover:bg-slate-800/60"}`}>
                <div className="flex items-center justify-between text-sm"><span className="font-medium">{SENTIMENT[k].label}</span>
                  <span className="text-slate-500">{n} ({pctOf(n, overall.total)}%)</span></div>
                <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div className={`h-full rounded-full ${SENTIMENT[k].bar}`} style={{ width: `${pctOf(n, overall.total)}%` }} /></div>
              </button>);
          })}
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">Score = 50 + 50 × (positive − negative) ÷ company-specific items ({overall.total}). 50 means balanced. {overall.limited_data && "Fewer than 5 items: treat this score as very uncertain."}</p>
    </Card>
  );
}
