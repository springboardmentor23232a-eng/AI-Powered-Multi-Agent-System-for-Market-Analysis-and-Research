import { CheckCircle2, CircleDashed, CircleSlash, Loader2, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";

const ICON = {
  pending: <CircleDashed className="h-5 w-5 text-slate-400" />, running: <Loader2 className="h-5 w-5 animate-spin text-brand-500" />,
  retrying: <RefreshCw className="h-5 w-5 animate-spin text-amber-500" />, completed: <CheckCircle2 className="h-5 w-5 text-teal-500" />,
  unavailable: <CircleSlash className="h-5 w-5 text-red-500" />, failed: <CircleSlash className="h-5 w-5 text-red-500" />,
};
const LABEL = { pending: "Waiting", running: "Running", retrying: "Failed, retrying", completed: "Completed", unavailable: "Unavailable", failed: "Failed" };
const PAGE = { fundamental: "/fundamental", technical: "/technical", news: "/news", risk: "/risk" };

function Summary({ a }) {
  const s = a.summary;
  if (!s) return null;
  const items = {
    fundamental: [["Company", s.company], ["Sector", s.sector], ["Latest period", s.latest_period], ["Data completeness", s.completeness_pct != null ? `${Math.round(s.completeness_pct)}%` : null], ["Insights", s.insights]],
    technical: [["Verdict", s.verdict], ["Score", s.score], ["As of", s.as_of], ["Bullish / bearish", s.bullish != null ? `${s.bullish} / ${s.bearish}` : null]],
    news: [["Sentiment", s.sentiment ? `${s.sentiment}${s.score != null ? ` (${s.score}/100)` : ""}` : null], ["Items", s.items], ["Official filings", s.official], ["Conflict level", s.conflict_level], ["Sources ok / failed", `${s.sources_ok} / ${s.sources_failed}`]],
    risk: [["Risk level", s.risk_level], ["Reliability", s.reliability ? `${s.reliability} (${s.reliability_score}/100)` : null], ["Conflicts", s.conflicts], ["Data gaps", s.data_gaps]],
  }[a.agent] || [];
  return <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">{items.filter(([, v]) => v != null && v !== "").map(([k, v]) => <div key={k}><dt className="text-slate-500">{k}</dt><dd className="font-medium">{String(v)}</dd></div>)}</dl>;
}

/** One card per agent: status, attempts, duration, the reason for any failure, headline facts and a link to the full page. */
export default function AgentTimeline({ agents, linkQuery }) {
  return (
    <ol className="space-y-3">
      {agents.map((a, i) => (
        <li key={a.agent} className="flex gap-3 rounded-lg border border-slate-200 p-4 dark:border-slate-800">
          <div className="pt-0.5">{ICON[a.status] || ICON.pending}</div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-medium">{i + 1}. {a.label} <span className="text-xs font-normal text-slate-500">({a.module})</span></p>
              <p className="text-xs text-slate-500">{LABEL[a.status] || a.status}{a.attempts > 0 ? ` · ${a.attempts} attempt${a.attempts > 1 ? "s" : ""}` : ""}{a.duration_s != null ? ` · ${a.duration_s}s` : ""}</p>
            </div>
            {a.reason && ["unavailable", "retrying", "failed"].includes(a.status) && <p className="mt-1 text-sm text-red-600 dark:text-red-400">{a.status === "unavailable" ? "Marked unavailable. No data was invented. " : ""}{a.reason}</p>}
            <Summary a={a} />
            {a.status === "completed" && <Link className="mt-2 inline-block text-xs font-medium text-brand-500 hover:underline" to={`${PAGE[a.agent]}?${linkQuery}`}>Open the full {a.label} page</Link>}
          </div>
        </li>))}
    </ol>
  );
}
