import { BarChart3 } from "lucide-react";
import { Card } from "../ui.jsx";

export default function EventBars({ counts, active, onPick }) {
  const max = Math.max(1, ...counts.map((c) => c.count));
  return (
    <Card title={<span className="flex items-center gap-2"><BarChart3 className="h-4 w-4 text-slate-400" /> Corporate events detected</span>}
      actions={<span className="text-xs text-slate-500">Click a bar to filter the feed</span>}>
      {!counts.length ? <p className="text-sm text-slate-500">No items to classify.</p> : (
        <div className="space-y-1.5">
          {counts.map((c) => {
            const on = active === c.category;
            return (
              <button key={c.category} onClick={() => onPick(on ? null : c.category)} aria-pressed={on}
                className={`block w-full rounded-lg border px-3 py-1.5 text-left transition ${on ? "border-brand-500 bg-brand-50 dark:bg-brand-500/10" : "border-transparent hover:bg-slate-50 dark:hover:bg-slate-800/60"}`}>
                <div className="flex items-center justify-between text-sm"><span className="font-medium">{c.category}</span>
                  <span className="text-slate-500" title={`${c.positive} positive, ${c.neutral} neutral, ${c.negative} negative`}>{c.count}</span></div>
                <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                  <div className="h-full rounded-full bg-brand-500" style={{ width: `${(c.count / max) * 100}%` }} /></div>
              </button>);
          })}
        </div>)}
      <p className="mt-3 text-xs text-slate-500">Categories come from keyword rules and SEC filing item codes. Each article card shows the words that triggered its category.</p>
    </Card>
  );
}
