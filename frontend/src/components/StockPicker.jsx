import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { ErrorMessage, Select, Spinner } from "./ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService, stockService, watchlistService } from "../services/endpoints.js";
import { MARKETS } from "../utils/constants.js";

/** Company search (Module 1) plus watchlist chips. Calls onPick(symbol, market, name) when a stock is chosen. */
export default function StockPicker({ onPick, actionLabel, icon: Icon = Search, note }) {
  const prefs = useAsync(preferenceService.get, []);
  const watch = useAsync(watchlistService.list, []);
  const [q, setQ] = useState("");
  const [mkt, setMkt] = useState("ALL");
  const [search, setSearch] = useState({ loading: false, error: null, results: null });
  useEffect(() => { if (prefs.data && mkt === "ALL") setMkt(prefs.data.preferred_market); }, [prefs.data]); // eslint-disable-line

  const doSearch = async (e) => {
    e.preventDefault();
    if (q.trim().length < 2) return setSearch({ loading: false, error: "Enter at least 2 characters.", results: null });
    setSearch({ loading: true, error: null, results: null });
    try {
      const res = await stockService.search(q.trim(), mkt === "ALL" ? undefined : mkt);
      setSearch({ loading: false, error: null, results: res.results });
    } catch (er) { setSearch({ loading: false, error: errorMessage(er), results: null }); }
  };

  return (
    <>
      <form className="flex flex-col gap-3 sm:flex-row" onSubmit={doSearch}>
        <input className="input flex-1" placeholder="Company name or ticker (e.g. Nvidia, Reliance, AAPL)" value={q} onChange={(e) => setQ(e.target.value)} />
        <Select className="sm:w-40" value={mkt} onChange={setMkt} options={[{ value: "ALL", label: "All markets" }, ...MARKETS]} />
        <button className="btn-primary"><Search className="h-4 w-4" /> Search</button>
      </form>
      {note && <p className="mt-2 text-xs text-slate-500">{note}</p>}
      {search.loading && <Spinner label="Searching…" />}
      <div className="mt-3"><ErrorMessage message={search.error} /></div>
      {search.results && (!search.results.length ? <p className="mt-3 text-sm text-slate-500">No companies found.</p> : (
        <ul className="mt-3 divide-y divide-slate-100 dark:divide-slate-800">
          {search.results.map((s) => (
            <li key={s.symbol} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <div><p className="font-medium">{s.name || s.symbol}</p><p className="text-xs text-slate-500">{s.symbol} · {s.exchange}</p></div>
              <button className="btn-primary" onClick={() => onPick(s.symbol, s.market, s.name)}><Icon className="h-4 w-4" /> {actionLabel}</button>
            </li>))}
        </ul>))}
      {watch.data?.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3 dark:border-slate-800">
          <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">From your watchlist</p>
          <div className="flex flex-wrap gap-2">{watch.data.map((w) => (
            <button key={w.stock_id} className="btn-ghost !px-3 !py-1.5" onClick={() => onPick(w.symbol, w.market, w.name)}>{w.symbol}</button>))}</div>
        </div>)}
    </>
  );
}
