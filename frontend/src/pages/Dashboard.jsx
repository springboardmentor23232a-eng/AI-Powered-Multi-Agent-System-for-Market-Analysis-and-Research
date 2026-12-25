import { CalendarRange, FileSearch, Globe2, RefreshCw, Star } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Card, EmptyState, ErrorMessage, PageHeader, Spinner, StatCard } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService, researchService, stockService, watchlistService } from "../services/endpoints.js";
import { MARKETS, periodLabel } from "../utils/constants.js";
import { fmtDate, fmtNumber } from "../utils/format.js";

export default function Dashboard() {
  const prefs = useAsync(preferenceService.get, []);
  const watch = useAsync(watchlistService.list, []);
  const hist = useAsync(researchService.history, []);
  const [market, setMarket] = useState(null);
  const [live, setLive] = useState({}); // symbol -> { last, change, date } | { error }
  const [busy, setBusy] = useState(false);

  useEffect(() => { if (prefs.data && !market) setMarket(prefs.data.preferred_market); }, [prefs.data, market]);

  const inMarket = (watch.data || []).filter((s) => s.market === market);
  const period = prefs.data?.analysis_period;

  // Real data only: fetch history for the user's saved stocks in this market and derive movement from it.
  const refresh = async () => {
    setBusy(true);
    const next = {};
    await Promise.all(inMarket.slice(0, 8).map(async (s) => {
      try {
        const h = await stockService.history(s.symbol, s.market, period || "1mo");
        const first = h.data[0].close, last = h.data[h.data.length - 1];
        next[s.symbol] = { last: last.close, date: last.date, change: ((last.close - first) / first) * 100, cached: h.from_cache };
      } catch (e) { next[s.symbol] = { error: errorMessage(e) }; }
    }));
    setLive((l) => ({ ...l, ...next }));
    setBusy(false);
  };

  return (
    <>
      <PageHeader title="Dashboard" subtitle="Your research workspace at a glance." />
      <ErrorMessage message={prefs.error || watch.error || hist.error} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard icon={Star} label="Total Saved Stocks" value={watch.data?.length} loading={watch.loading} />
        <StatCard icon={FileSearch} label="Research Requests" value={hist.data?.length} loading={hist.loading} />
        <StatCard icon={Globe2} label="Selected Stock Market" value={prefs.data?.preferred_market} loading={prefs.loading} />
        <StatCard icon={CalendarRange} label="Preferred Analysis Period" value={prefs.data && periodLabel(prefs.data.analysis_period)} loading={prefs.loading} />
      </div>

      <Card className="mt-6" title="Market overview"
        actions={<button className="btn-ghost" disabled={busy || !inMarket.length} onClick={refresh}><RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} /> Refresh prices</button>}>
        <div className="mb-4 flex flex-wrap gap-2">
          {MARKETS.map((m) => (
            <button key={m} onClick={() => setMarket(m)}
              className={`rounded-full px-4 py-1.5 text-sm font-medium ${market === m ? "bg-brand-500 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"}`}>{m}</button>
          ))}
        </div>
        {watch.loading ? <Spinner /> : !inMarket.length ? (
          <EmptyState icon={Globe2} title={`No ${market || ""} data to show yet`}
            hint="Market figures appear here only when they come from real Yahoo Finance data. Save a stock from this market to your watchlist, then refresh."
            action={<Link className="btn-primary" to="/search">Search stocks</Link>} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr className="border-b border-slate-200 dark:border-slate-800">
                <th className="th">Stock</th><th className="th text-right">Last close</th>
                <th className="th text-right">Change ({periodLabel(period)})</th><th className="th">As of</th></tr></thead>
              <tbody>
                {inMarket.map((s) => {
                  const l = live[s.symbol];
                  const price = l?.last ?? s.latest_price?.close;
                  return (
                    <tr key={s.stock_id} className="border-b border-slate-100 dark:border-slate-800/60">
                      <td className="td"><Link className="font-medium text-brand-500 hover:underline" to={`/stocks/${s.symbol}?market=${s.market}&name=${encodeURIComponent(s.name || "")}`}>{s.symbol}</Link>
                        <span className="ml-2 text-slate-500">{s.name}</span></td>
                      <td className="td text-right tabular-nums">{l?.error ? <span className="text-red-600">Failed</span> : price != null ? fmtNumber(price) : "—"}</td>
                      <td className={`td text-right tabular-nums ${l?.change > 0 ? "text-teal-600" : l?.change < 0 ? "text-red-600" : ""}`}>
                        {l?.change != null ? `${l.change > 0 ? "+" : ""}${l.change.toFixed(2)}%` : "—"}</td>
                      <td className="td text-slate-500">{l?.date || s.latest_price?.date || "Not retrieved"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="mt-6" title="Recent research requests" actions={<Link to="/history" className="text-sm text-brand-500">View all</Link>}>
        {hist.loading ? <Spinner /> : !hist.data?.length ? <EmptyState title="No research requests yet" hint="Open a stock and choose “Request research”." /> : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {hist.data.slice(0, 5).map((r) => (
              <li key={r.task_id} className="flex items-center justify-between py-2 text-sm">
                <span><b>{r.symbol}</b> · {r.market} · {periodLabel(r.period)}</span><span className="text-slate-500">{fmtDate(r.created_at)}</span>
              </li>))}
          </ul>
        )}
      </Card>
    </>
  );
}
