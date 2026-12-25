import { CalendarClock, ExternalLink } from "lucide-react";
import { Card } from "../ui.jsx";
import { fmtDateTime } from "../../utils/format.js";
import { SENTIMENT } from "../../utils/news.js";

export default function KeyEvents({ events }) {
  return (
    <Card title={<span className="flex items-center gap-2"><CalendarClock className="h-4 w-4 text-slate-400" /> Important corporate events</span>}>
      {!events.length ? <p className="text-sm text-slate-500">No earnings, acquisition, regulatory, management, dividend or similar events were identified in the retrieved items.</p> : (
        <ul className="divide-y divide-slate-100 dark:divide-slate-800">
          {events.map((e) => (
            <li key={e.id} className="py-3 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-full bg-brand-50 px-2 py-0.5 font-semibold text-brand-600 dark:bg-brand-500/15 dark:text-brand-100">{e.category}</span>
                <span className={`rounded-full px-2 py-0.5 font-medium ${SENTIMENT[e.sentiment].tag}`}>{SENTIMENT[e.sentiment].label}</span>
                <span className="text-slate-500">{e.source_type === "official" ? "Official announcement" : "Financial media"} · {e.source_name} · {e.date ? fmtDateTime(e.date) : "date unavailable"}</span>
              </div>
              <p className="mt-1 font-medium">{e.url ? <a className="hover:underline" href={e.url} target="_blank" rel="noreferrer">{e.title} <ExternalLink className="inline h-3 w-3" /></a> : e.title}</p>
              {e.summary && e.summary !== e.title && <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-300">{e.summary}</p>}
              <p className="mt-1 text-xs text-slate-500"><span className="font-semibold">Why it may matter:</span> {e.why_it_matters}</p>
            </li>))}
        </ul>)}
    </Card>
  );
}
