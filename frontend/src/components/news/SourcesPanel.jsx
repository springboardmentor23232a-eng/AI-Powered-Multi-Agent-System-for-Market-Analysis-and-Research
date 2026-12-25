import { AlertTriangle, CheckCircle2, Database, MinusCircle, XCircle } from "lucide-react";
import { fmtDateTime } from "../../utils/format.js";

const ICON = {
  ok: <CheckCircle2 className="h-4 w-4 text-teal-500" />, failed: <XCircle className="h-4 w-4 text-red-500" />,
  not_applicable: <MinusCircle className="h-4 w-4 text-slate-400" />, disabled: <MinusCircle className="h-4 w-4 text-slate-400" />,
};
const LABEL = { ok: "Retrieved", failed: "Failed", not_applicable: "Not available for this market", disabled: "Switched off" };

export default function SourcesPanel({ report }) {
  const d = report.dropped;
  return (
    <div className="space-y-5 text-sm">
      {report.from_cache && (
        <div className="flex gap-2 rounded-lg bg-amber-50 p-3 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300">
          <Database className="h-4 w-4 shrink-0" /> Showing the analysis stored on {fmtDateTime(report.retrieved_at)}, not fresh news.</div>)}
      <div>
        <h3 className="mb-2 font-semibold">Sources</h3>
        <ul className="space-y-2">
          {report.sources.map((s) => (
            <li key={s.id} className="flex gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <span className="mt-0.5">{ICON[s.status]}</span>
              <div className="min-w-0 flex-1">
                <p className="font-medium">{s.url ? <a href={s.url} target="_blank" rel="noreferrer" className="text-brand-500 hover:underline">{s.name}</a> : s.name}
                  <span className="ml-2 text-xs font-normal text-slate-500">{LABEL[s.status]}{s.status === "ok" ? ` · ${s.count} item(s)` : ""}</span></p>
                {s.error && <p className="text-xs text-red-600 dark:text-red-300">{s.error}</p>}
                {s.note && <p className="text-xs text-slate-500">{s.note}</p>}
              </div>
            </li>))}
        </ul>
      </div>
      <div>
        <h3 className="mb-2 font-semibold">How sentiment is decided</h3>
        <p><span className="font-medium">{report.engine.label}.</span> {report.engine.note}</p>
        {report.engine.fallback_note && <p className="mt-1 flex gap-2 text-amber-700 dark:text-amber-300"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />{report.engine.fallback_note}</p>}
        <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-600 dark:text-slate-300">
          <li>Official filings: the filing text is not read. Their sentiment is Neutral unless the filing type itself signals trouble (for example a delisting notice or non-reliance on financial statements).</li>
          <li>Event categories come from keyword rules and SEC item codes. “Why it may matter” sentences are fixed templates per category, not generated analysis.</li>
          <li>Reports are called uncertain when they contain hedging words such as “reportedly”, “in talks” or “could”.</li>
          <li>Market-wide stories that do not name the company are listed but not counted in the sentiment score.</li>
        </ul>
      </div>
      <dl className="grid gap-3 sm:grid-cols-2">
        <div><dt className="text-xs uppercase text-slate-500">Retrieved at</dt><dd className="font-medium">{fmtDateTime(report.retrieved_at)}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">Window</dt><dd className="font-medium">Last {report.window_days} days</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">Removed</dt>
          <dd className="font-medium">{d.outside_window} older than the window · {d.duplicates} duplicate headline(s) merged</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">Items without a date</dt><dd className="font-medium">{d.missing_date}</dd></div>
        <div className="sm:col-span-2"><dt className="text-xs uppercase text-slate-500">Content hash (SHA-256 of item ids)</dt><dd className="break-all font-mono text-xs">{report.content_hash}</dd></div>
      </dl>
      <p className="border-t border-slate-200 pt-3 text-xs text-slate-500 dark:border-slate-800">{report.disclaimer}</p>
    </div>
  );
}
