import { ShieldAlert } from "lucide-react";
import { LEVEL } from "../../utils/news.js";

export default function ConflictBanner({ conflicts, onShowUncertain, uncertainActive }) {
  const s = LEVEL[conflicts.level] || LEVEL.Low;
  const hasUncertain = conflicts.uncertain_count + conflicts.emerging_count + conflicts.unmatched_count > 0;
  return (
    <div className={`rounded-xl border p-4 ${s.box}`} role="status">
      <div className="flex gap-3">
        <ShieldAlert className={`mt-0.5 h-5 w-5 shrink-0 ${s.text}`} />
        <div className="min-w-0 flex-1 text-sm">
          <p className={`font-semibold ${s.text}`}>Conflicting reports &amp; uncertainty audit ({conflicts.level} conflict level)</p>
          <p className="mt-1">{conflicts.message}</p>
          {conflicts.event_conflicts.map((e) => <p key={e.category} className="mt-1 text-slate-600 dark:text-slate-300">• {e.note}</p>)}
          {!conflicts.official_checked && <p className="mt-1 text-xs text-slate-500">Official filings were not available for this company or market, so reports could not be matched against them.</p>}
          {hasUncertain && (
            <button onClick={onShowUncertain} className="mt-2 text-xs font-medium underline">{uncertainActive ? "Show all reports" : "Show only uncertain / unconfirmed reports"}</button>)}
        </div>
      </div>
    </div>
  );
}
