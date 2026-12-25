import { ExternalLink, Newspaper } from "lucide-react";
import { Card, EmptyState } from "../ui.jsx";
import { fmtDateTime } from "../../utils/format.js";
import { SENTIMENT, sentimentText } from "../../utils/news.js";

const SOURCE_OPTIONS = [["all", "All sources"], ["official", "Official announcements"], ["media", "Financial media"]];

export function applyFilters(items, f) {
  return items.filter((i) =>
    (!f.sentiment || i.sentiment.label === f.sentiment) &&
    (!f.category || i.event.category === f.category) &&
    (f.source === "all" || i.source_type === f.source) &&
    (!f.uncertain || i.status === "uncertain" || i.status === "emerging" || i.official_match === false));
}
export const NO_FILTERS = { sentiment: null, category: null, source: "all", uncertain: false };
export const isFiltered = (f) => !!(f.sentiment || f.category || f.source !== "all" || f.uncertain);

const Tag = ({ cls, children, title }) => <span title={title} className={`rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>{children}</span>;

function NewsCard({ it }) {
  const s = SENTIMENT[it.sentiment.label];
  const border = it.sentiment.label === "negative" ? "border-l-red-400" : it.sentiment.label === "positive" ? "border-l-teal-400" : "border-l-slate-300 dark:border-l-slate-600";
  return (
    <article className={`rounded-xl border border-l-4 border-slate-200 p-4 dark:border-slate-800 ${border}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Tag cls={s.tag} title={it.sentiment.cues.length ? `Words that drove this label: ${it.sentiment.cues.join(", ")}` : undefined}>{sentimentText(it.sentiment)}</Tag>
        <Tag cls="bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-100" title={it.event.cues.length ? `Category matched on: ${it.event.cues.join(", ")}` : "No specific event keyword found"}>{it.event.category}</Tag>
        <Tag cls={it.source_type === "official" ? "bg-indigo-100 text-indigo-800 dark:bg-indigo-500/15 dark:text-indigo-200" : "bg-slate-100 text-slate-700 dark:bg-slate-700/60 dark:text-slate-200"}>
          {it.source_type === "official" ? "Official announcement" : "Financial media"}</Tag>
        {it.status === "uncertain" && <Tag cls="bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" title="Hedging words mean this report is not a confirmed fact">Uncertain: {it.status_cues.join(", ")}</Tag>}
        {it.status === "emerging" && <Tag cls="bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-200" title="Only one source, published in the last 24 hours">Emerging, single source</Tag>}
        {it.official_match === false && <Tag cls="bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" title="SEC filings were checked and no matching filing was found in the retrieved set">No matching filing found</Tag>}
        {it.official_match === true && <Tag cls="bg-teal-100 text-teal-800 dark:bg-teal-500/15 dark:text-teal-300">Matches an official filing</Tag>}
        {!it.direct && <Tag cls="bg-slate-100 text-slate-600 dark:bg-slate-700/60 dark:text-slate-300" title="Does not name the company; listed for context and not counted in the sentiment score">Market-wide</Tag>}
        {it.sentiment.mixed && <Tag cls="bg-slate-100 text-slate-600 dark:bg-slate-700/60 dark:text-slate-300">Mixed wording</Tag>}
      </div>
      <h3 className="mt-2 text-base font-semibold leading-snug">
        {it.url ? <a href={it.url} target="_blank" rel="noreferrer" className="hover:underline">{it.title}</a> : it.title}</h3>
      {it.summary && <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{it.summary}</p>}
      {it.also_reported_by.length > 0 && <p className="mt-1 text-xs text-slate-500">Also reported by: {it.also_reported_by.join(", ")}</p>}
      <p className="mt-2 text-xs text-slate-500"><span className="font-semibold">Why it may matter (rule-based):</span> {it.why_it_matters}</p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>{it.source_name}{it.origin_label !== it.source_name ? ` · via ${it.origin_label}` : ""} · {it.published_at_iso ? fmtDateTime(it.published_at_iso) : "Publication date unavailable"}</span>
        {it.url ? <a href={it.url} target="_blank" rel="noreferrer" className="btn-ghost !px-3 !py-1 text-xs">Read source <ExternalLink className="h-3 w-3" /></a>
          : <span>Source link unavailable</span>}
      </div>
    </article>
  );
}

export default function NewsFeed({ items, filters, setFilters }) {
  const shown = applyFilters(items, filters);
  return (
    <Card title={<span className="flex items-center gap-2"><Newspaper className="h-4 w-4 text-slate-400" /> News and announcements</span>}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-sm">
        <div className="flex items-center gap-2 text-slate-500">
          <span>Showing {shown.length} of {items.length} articles</span>
          {isFiltered(filters) && <button className="btn-ghost !px-2 !py-1 text-xs" onClick={() => setFilters(NO_FILTERS)}>Clear filters ×</button>}
          {filters.sentiment && <span className="rounded bg-slate-100 px-2 py-0.5 text-xs dark:bg-slate-800">{SENTIMENT[filters.sentiment].label}</span>}
          {filters.category && <span className="rounded bg-slate-100 px-2 py-0.5 text-xs dark:bg-slate-800">{filters.category}</span>}
          {filters.uncertain && <span className="rounded bg-slate-100 px-2 py-0.5 text-xs dark:bg-slate-800">Uncertain / unconfirmed</span>}
        </div>
        <div className="flex items-center gap-1" role="group" aria-label="Source type">
          <span className="mr-1 text-xs text-slate-500">Source:</span>
          {SOURCE_OPTIONS.map(([v, label]) => (
            <button key={v} onClick={() => setFilters({ ...filters, source: v })} aria-pressed={filters.source === v}
              className={`rounded-full px-3 py-1 text-xs font-medium ${filters.source === v ? "bg-brand-500 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"}`}>{label}</button>))}
        </div>
      </div>
      {!items.length ? <EmptyState icon={Newspaper} title="No news found" hint="None of the sources returned recent items for this company in the chosen window. Try a longer window." />
        : !shown.length ? <p className="py-6 text-center text-sm text-slate-500">No articles match these filters.</p>
        : <div className="space-y-3">{shown.map((it) => <NewsCard key={it.id} it={it} />)}</div>}
    </Card>
  );
}
