import { FileText, Layers, Newspaper, Search, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import ConflictBanner from "../components/news/ConflictBanner.jsx";
import EventBars from "../components/news/EventBars.jsx";
import KeyEvents from "../components/news/KeyEvents.jsx";
import NewsFeed, { NO_FILTERS } from "../components/news/NewsFeed.jsx";
import SentimentPanel from "../components/news/SentimentPanel.jsx";
import SourcesPanel from "../components/news/SourcesPanel.jsx";
import { Card, EmptyState, ErrorMessage, PageHeader, Select, Spinner, StatCard } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService, stockService, watchlistService } from "../services/endpoints.js";
import { newsService } from "../services/newsService.js";
import { MARKETS } from "../utils/constants.js";
import { fmtDateTime } from "../utils/format.js";
import { LEVEL, overallColor } from "../utils/news.js";

const WINDOWS = [{ value: "7", label: "Last 7 days" }, { value: "14", label: "Last 14 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }];

export default function NewsSentiment() {
  const [params, setParams] = useSearchParams();
  const symbol = params.get("symbol");
  const market = params.get("market") || "NSE";
  const name = params.get("name") || "";
  const days = params.get("days") || "30";
  const prefs = useAsync(preferenceService.get, []);
  const watch = useAsync(watchlistService.list, []);
  const recent = useAsync(newsService.recent, []);
  const [q, setQ] = useState("");
  const [mkt, setMkt] = useState("ALL");
  const [search, setSearch] = useState({ loading: false, error: null, results: null });
  const [filters, setFilters] = useState(NO_FILTERS);

  useEffect(() => { if (prefs.data && mkt === "ALL") setMkt(prefs.data.preferred_market); }, [prefs.data]); // eslint-disable-line
  const report = useAsync(
    () => (!symbol ? Promise.resolve(null) : newsService.report(symbol, market, days)),
    [symbol, market, days]);
  useEffect(() => { if (report.data) { recent.run(); } }, [report.data?.snapshot_id]); // eslint-disable-line
  useEffect(() => { setFilters(NO_FILTERS); }, [symbol, market, days]);

  const doSearch = async (e) => {
    e.preventDefault();
    if (q.trim().length < 2) return setSearch({ loading: false, error: "Enter at least 2 characters.", results: null });
    setSearch({ loading: true, error: null, results: null });
    try {
      const res = await stockService.search(q.trim(), mkt === "ALL" ? undefined : mkt); // existing Module 1 search
      setSearch({ loading: false, error: null, results: res.results });
    } catch (er) { setSearch({ loading: false, error: errorMessage(er), results: null }); }
  };
  const analyse = (sym, m, n) => { setParams({ symbol: sym, market: m || "NSE", name: n || "", days }); window.scrollTo({ top: 0 }); };
  const r = report.data;
  const level = r ? LEVEL[r.conflicts.level] : null;

  return (
    <>
      <PageHeader title="News & Sentiment Analysis"
        subtitle="Recent financial news and official company filings for a selected stock, classified by event type and sentiment, with a source link and date on every item. Sentiment describes what reports say; it is not a price prediction." />
      <Card title="Analyse the news for a stock">
        <form className="flex flex-col gap-3 sm:flex-row" onSubmit={doSearch}>
          <input className="input flex-1" placeholder="Company name or ticker (e.g. Nvidia, Reliance, AAPL)" value={q} onChange={(e) => setQ(e.target.value)} />
          <Select className="sm:w-40" value={mkt} onChange={setMkt} options={[{ value: "ALL", label: "All markets" }, ...MARKETS]} />
          <button className="btn-primary"><Search className="h-4 w-4" /> Search</button>
        </form>
        <p className="mt-2 text-xs text-slate-500">Sources: SEC EDGAR filings (US-listed companies), Yahoo Finance news and Google News. Needs an internet connection.</p>
        {search.loading && <Spinner label="Searching…" />}
        <div className="mt-3"><ErrorMessage message={search.error} /></div>
        {search.results && (!search.results.length ? <p className="mt-3 text-sm text-slate-500">No companies found.</p> : (
          <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
            {search.results.map((s) => (
              <li key={s.symbol} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div><p className="font-medium">{s.name || s.symbol}</p><p className="text-xs text-slate-500">{s.symbol} · {s.exchange}</p></div>
                <button className="btn-primary" onClick={() => analyse(s.symbol, s.market, s.name)}><Newspaper className="h-4 w-4" /> Analyse news</button>
              </li>))}
          </ul>))}
        {watch.data?.length > 0 && (
          <div className="mt-4 border-t border-slate-100 pt-3 dark:border-slate-800">
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">From your watchlist</p>
            <div className="flex flex-wrap gap-2">{watch.data.map((w) => (
              <button key={w.stock_id} className="btn-ghost !px-3 !py-1.5" onClick={() => analyse(w.symbol, w.market, w.name)}>{w.symbol}</button>))}</div>
          </div>)}
      </Card>

      {!symbol ? (
        <Card className="mt-6" title="Previous analyses">
          {recent.loading ? <Spinner /> : !recent.data?.length ? <EmptyState icon={Newspaper} title="No analyses yet" hint="Search for a company above and choose Analyse news." /> : (
            <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr><th className="th">Company</th><th className="th">Sentiment</th><th className="th">Items</th><th className="th">Run on</th><th className="th" /></tr></thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">{recent.data.map((x) => (
                <tr key={x.analysis_id}><td className="td"><p className="font-medium">{x.company || x.symbol}</p><p className="text-xs text-slate-500">{x.symbol} · {x.market}</p></td>
                  <td className="td"><span style={{ color: overallColor(x.overall_label) }} className="font-semibold">{x.overall_label}{x.score != null ? ` (${x.score}/100)` : ""}</span></td>
                  <td className="td">{x.total_items}</td><td className="td text-slate-500">{fmtDateTime(x.created_at)}</td>
                  <td className="td text-right"><button className="btn-ghost !py-1" onClick={() => analyse(x.symbol, x.market, x.company)}>Refresh</button></td></tr>))}</tbody></table></div>)}
        </Card>
      ) : report.loading ? (
        <Card className="mt-6"><Spinner label={`Retrieving news and filings for ${symbol} from SEC EDGAR, Yahoo Finance and Google News… this can take up to a minute.`} /></Card>
      ) : report.error ? <div className="mt-6"><ErrorMessage message={report.error} onRetry={report.run} /></div> : r && (
        <div className="mt-6 space-y-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div><h2 className="text-xl font-bold">{r.company || name || r.symbol}</h2>
              <p className="text-sm text-slate-500">{r.symbol} · {r.market} · updated {fmtDateTime(r.retrieved_at)}</p></div>
            <div className="flex items-center gap-2"><span className="text-sm text-slate-500">News window</span>
              <Select className="w-40" value={days} onChange={(v) => setParams({ symbol, market, name, days: v })} options={WINDOWS} /></div>
          </div>
          {r.warnings.map((w) => <ErrorMessage key={w} message={w} />)}
          <Card>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <p className="max-w-3xl text-sm leading-relaxed">{r.summary_text}</p>
              <div className="text-right"><p className="text-xs uppercase tracking-wide text-slate-500">Overall sentiment</p>
                <p className="text-2xl font-bold" style={{ color: overallColor(r.overall.label) }}>{r.overall.label}</p>
                {r.overall.score != null && <p className="text-xs text-slate-500">Score {r.overall.score}/100</p>}</div>
            </div>
          </Card>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard icon={Newspaper} label="Retrieved news & releases" value={r.stats.total} hint={`${r.stats.media} media · last ${r.window_days} days`} />
            <StatCard icon={FileText} label="Official announcements" value={r.stats.official} hint={r.sources.find((s) => s.id === "sec")?.status === "ok" ? "SEC EDGAR filings" : "Not available from SEC EDGAR"} />
            <StatCard icon={Layers} label="Corporate event categories" value={r.stats.event_categories} hint="Excluding general news" />
            <StatCard icon={ShieldAlert} label="Report conflict level" value={<span className={level.text}>{r.stats.conflict_level}</span>} hint="Split, uncertain and unmatched reports" />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <SentimentPanel overall={r.overall} active={filters.sentiment} onPick={(v) => setFilters({ ...filters, sentiment: v })} />
            <EventBars counts={r.event_counts} active={filters.category} onPick={(v) => setFilters({ ...filters, category: v })} />
          </div>
          <ConflictBanner conflicts={r.conflicts} uncertainActive={filters.uncertain} onShowUncertain={() => setFilters({ ...filters, uncertain: !filters.uncertain })} />
          <KeyEvents events={r.key_events} />
          <NewsFeed items={r.items} filters={filters} setFilters={setFilters} />
          <Card title="Sources, method and data quality"><SourcesPanel report={r} /></Card>
        </div>)}
    </>
  );
}
