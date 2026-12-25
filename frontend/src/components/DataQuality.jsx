import { AlertTriangle, CheckCircle2, Database } from "lucide-react";
import { fmtDateTime } from "../utils/format.js";

export default function DataQuality({ result }) {
  const v = result.validation;
  const dropped = v.missing_values_dropped + v.duplicate_dates_dropped + v.inconsistent_rows_dropped;
  const clean = dropped === 0 && v.warnings.length === 0;
  return (
    <div className="space-y-4 text-sm">
      <dl className="grid gap-3 sm:grid-cols-2">
        <div><dt className="text-xs uppercase text-slate-500">Data source</dt><dd className="font-medium">{result.source}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">Retrieved at</dt><dd className="font-medium">{fmtDateTime(result.retrieved_at)}</dd></div>
        <div><dt className="text-xs uppercase text-slate-500">Source page</dt>
          <dd><a className="font-medium text-brand-500 hover:underline" href={result.source_url} target="_blank" rel="noreferrer">{result.source_url}</a></dd></div>
        <div><dt className="text-xs uppercase text-slate-500">Content hash (SHA-256)</dt><dd className="break-all font-mono text-xs">{result.content_hash}</dd></div>
      </dl>
      {result.from_cache && (
        <div className="flex gap-2 rounded-lg bg-amber-50 p-3 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300">
          <Database className="h-4 w-4 shrink-0" /> Showing data previously stored in the database, not a fresh Yahoo Finance response.
        </div>
      )}
      <div className={`flex gap-2 rounded-lg p-3 ${clean ? "bg-teal-50 text-teal-800 dark:bg-teal-500/10 dark:text-teal-300" : "bg-amber-50 text-amber-800 dark:bg-amber-500/10 dark:text-amber-300"}`}>
        {clean ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertTriangle className="h-4 w-4 shrink-0" />}
        <div>
          {v.rows_received} rows received, {v.rows_returned} kept.
          {dropped > 0 && <> Dropped: {v.missing_values_dropped} with missing values, {v.duplicate_dates_dropped} duplicate dates, {v.inconsistent_rows_dropped} inconsistent.</>}
          {clean && " No data-quality issues found."}
          {v.warnings.map((w) => <p key={w}>⚠ {w}</p>)}
        </div>
      </div>
    </div>
  );
}
