import { Eye, Search, Star } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Card, EmptyState, ErrorMessage, PageHeader, Select, Spinner } from "../components/ui.jsx";
import useAsync from "../hooks/useAsync.js";
import { errorMessage } from "../services/api.js";
import { preferenceService, stockService, watchlistService } from "../services/endpoints.js";
import { MARKETS } from "../utils/constants.js";

export default function StockSearch() {
  const [params, setParams] = useSearchParams();
  const prefs = useAsync(preferenceService.get, []);
  const watch = useAsync(watchlistService.list, []);
  const [q, setQ] = useState(params.get("q") || "");
  const [market, setMarket] = useState("ALL");
  const [state, setState] = useState({ loading: false, error: null, results: null });
  const [note, setNote] = useState(null);

  useEffect(() => { if (prefs.data && market === "ALL" && !params.get("m")) setMarket(prefs.data.preferred_market); }, [prefs.data]); // eslint-disable-line

  const search = async (query = q, m = market) => {
    if (query.trim().length < 2) return setState({ loading: false, error: "Enter at least 2 characters.", results: null });
    setState({ loading: true, error: null, results: null });
    try {
      const res = await stockService.search(query.trim(), m === "ALL" ? undefined : m);
      setState({ loading: false, error: null, results: res.results });
    } catch (e) { setState({ loading: false, error: errorMessage(e), results: null }); }
  };

  // Run automatically when arriving from the header search bar.
  const urlQ = params.get("q");
  useEffect(() => { if (urlQ && prefs.data) { setQ(urlQ); search(urlQ, market === "ALL" ? prefs.data.preferred_market : market); } }, [urlQ, prefs.data]); // eslint-disable-line

  const saved = new Set((watch.data || []).map((s) => s.symbol));
  const save = async (r) => {
    setNote(null);
    try { await watchlistService.add({ symbol: r.symbol, market: r.market, name: r.name }); await watch.run(); setNote({ ok: `${r.symbol} saved to your watchlist.` }); }
    catch (e) { setNote({ err: errorMessage(e) }); }
  };
  const detailUrl = (r) => `/stocks/${r.symbol}?market=${r.market}&name=${encodeURIComponent(r.name || "")}`;

  return (
    <>
      <PageHeader title="Stock Search" subtitle="Search Yahoo Finance by company name or ticker symbol." />
      <Card>
        <form className="flex flex-col gap-3 sm:flex-row" onSubmit={(e) => { e.preventDefault(); setParams(q ? { q } : {}); search(); }}>
          <input className="input flex-1" placeholder="e.g. Reliance, TCS, Apple" value={q} onChange={(e) => setQ(e.target.value)} />
          <Select className="sm:w-40" value={market} onChange={setMarket} options={[{ value: "ALL", label: "All markets" }, ...MARKETS]} />
          <button className="btn-primary"><Search className="h-4 w-4" /> Search</button>
        </form>
      </Card>
      <div className="mt-4 space-y-3">
        <ErrorMessage message={state.error} />
        {note?.err && <ErrorMessage message={note.err} />}
        {note?.ok && <p className="rounded-lg bg-teal-50 p-3 text-sm text-teal-700 dark:bg-teal-500/10 dark:text-teal-300">{note.ok}</p>}
      </div>
      <Card className="mt-4" title="Results">
        {state.loading ? <Spinner label="Searching…" /> : state.results === null ? (
          <EmptyState icon={Search} title="Search for a company" hint="Results come live from Yahoo Finance." />
        ) : !state.results.length ? (
          <EmptyState title="No companies found" hint="Try another name, or choose “All markets”." />
        ) : (
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {state.results.map((r) => (
              <li key={r.symbol} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div><p className="font-medium">{r.name || r.symbol}</p><p className="text-sm text-slate-500">{r.symbol} · {r.exchange} · {r.market}</p></div>
                <div className="flex gap-2">
                  <button className="btn-ghost" disabled={saved.has(r.symbol)} onClick={() => save(r)}><Star className="h-4 w-4" /> {saved.has(r.symbol) ? "Saved" : "Save"}</button>
                  <Link className="btn-primary" to={detailUrl(r)}><Eye className="h-4 w-4" /> View Stock Details</Link>
                </div>
              </li>))}
          </ul>
        )}
      </Card>
    </>
  );
}
