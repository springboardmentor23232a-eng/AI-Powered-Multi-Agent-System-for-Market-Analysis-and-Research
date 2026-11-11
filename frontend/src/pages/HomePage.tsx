import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { MarketIndex, SearchHit, TaskSummary, WatchItem } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { StatusPill } from "../components/Badges";
import Icon from "../components/Icon";
import { currency, shortDate } from "../lib/format";

export default function HomePage() {
  const navigate = useNavigate();
  const { profile } = useAuth();
  const searchInputRef = useRef<HTMLInputElement>(null);

  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [asOf, setAsOf] = useState("");
  const [showReplay, setShowReplay] = useState(false);

  const [history, setHistory] = useState<TaskSummary[]>([]);
  const [watch, setWatch] = useState<WatchItem[]>([]);
  const [indices, setIndices] = useState<MarketIndex[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [h, w, ind] = await Promise.allSettled([
        api.history(),
        api.watchlist(),
        api.indices(),
      ]);
      if (h.status === "fulfilled") setHistory(h.value);
      if (w.status === "fulfilled") setWatch(w.value);
      if (ind.status === "fulfilled") setIndices(ind.value);
    } catch {
      setError("Could not load your workspace data");
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (!query.trim()) {
      setHits([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    const t = setTimeout(() => {
      api.search(query.trim())
        .then((r) => {
          setHits(r.results);
          setSearching(false);
        })
        .catch(() => {
          setHits([]);
          setSearching(false);
        });
    }, 250);
    return () => clearTimeout(t);
  }, [query]);

  const watching = new Set(watch.map((w) => w.ticker));

  const runAction = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Request failed");
    }
  };

  const startResearch = (ticker: string) =>
    runAction(async () => {
      const res = await api.startResearch(ticker, asOf || undefined);
      navigate(`/research/${res.task_id}`);
    });

  const focusSearch = () => {
    searchInputRef.current?.focus();
    searchInputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const displayName = profile?.full_name?.trim() || "Analyst";

  return (
    <div className="space-y-8">
      {/* 1. Hero Welcome Banner */}
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-navy-900 via-navy-800 to-primary p-8 text-white shadow-xl">
        <div className="relative z-10 max-w-2xl">
          <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-blue-200 backdrop-blur-sm">
            <span>Research Smarter. Verify Everything.</span>
          </div>
          <h1 className="mt-4 text-3xl font-extrabold tracking-tight sm:text-4xl">
            Welcome back, {displayName}!
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-blue-100 sm:text-base">
            Autonomous multi-agent equity research platform for the National Stock Exchange. Run verifiable financial evaluations powered by specialized agents.
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={focusSearch}
              className="inline-flex min-h-11 items-center justify-center rounded-xl bg-white px-6 text-sm font-bold text-navy-900 shadow-md transition hover:bg-blue-50 focus-visible:outline-2 focus-visible:outline-white"
            >
              Start Research
            </button>
            <Link
              to="/watchlist"
              className="inline-flex min-h-11 items-center justify-center rounded-xl border border-white/20 bg-white/10 px-5 text-sm font-semibold text-white backdrop-blur-sm transition hover:bg-white/20"
            >
              View Watchlist ({watch.length})
            </Link>
          </div>
        </div>
      </section>

      {/* 2. Benchmark Market Tiles (only displayed when cached index snapshots exist) */}
      {indices.length > 0 && (
        <section className="grid gap-4 sm:grid-cols-3">
          {indices.map((idx) => {
            const isUp = (idx.change ?? 0) >= 0;
            return (
              <div
                key={idx.symbol}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card transition hover:shadow-md"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    {idx.label}
                  </span>
                  <span className="text-[10px] text-slate-400">As of last session</span>
                </div>
                <div className="mt-2 flex items-baseline justify-between">
                  <span className="text-xl font-extrabold text-navy-900">
                    {currency(idx.last_close)}
                  </span>
                  {idx.change != null && (
                    <span
                      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-bold ${
                        isUp ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                      }`}
                    >
                      {isUp ? "+" : ""}{idx.change_pct != null ? `${idx.change_pct.toFixed(2)}%` : ""}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </section>
      )}

      {/* 3. Company Search Card */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
        <h2 className="text-base font-bold text-navy-900">Research an NSE Stock</h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Discover NSE listed equities and launch autonomous multi-agent analysis.
        </p>

        <div className="mt-4 relative">
          <div className="relative">
            <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3.5 text-slate-400">
              <Icon name="search" size={20} />
            </span>
            <input
              ref={searchInputRef}
              type="text"
              aria-label="Search by company name or ticker"
              placeholder="Search NSE company name or ticker (e.g. Infosys, TCS, Reliance, HDFC)..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-slate-50/50 py-3 pl-11 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:border-primary focus:bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
            />
            {searching && (
              <span className="absolute inset-y-0 right-0 flex items-center pr-4 text-xs text-slate-400">
                Searching...
              </span>
            )}
          </div>

          {/* Autocomplete Dropdown */}
          {hits.length > 0 && (
            <ul className="absolute z-20 mt-2 max-h-72 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white py-1.5 shadow-xl">
              {hits.map((h) => (
                <li
                  key={h.ticker}
                  className="flex items-center justify-between px-4 py-2.5 hover:bg-slate-50 transition text-sm"
                >
                  <Link
                    to={`/stocks/${h.ticker}`}
                    className="flex flex-col hover:text-primary transition"
                  >
                    <span className="font-bold text-navy-900">{h.ticker}</span>
                    <span className="text-xs text-slate-500 line-clamp-1">{h.name}</span>
                  </Link>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        runAction(async () => {
                          if (watching.has(h.ticker)) {
                            await api.unwatch(h.ticker);
                          } else {
                            await api.watch(h.ticker);
                          }
                          await refresh();
                        })
                      }
                      className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100 transition"
                    >
                      {watching.has(h.ticker) ? "Unwatch" : "Watch"}
                    </button>
                    <button
                      type="button"
                      onClick={() => startResearch(h.ticker)}
                      className="rounded-lg bg-navy-900 px-3.5 py-1 text-xs font-semibold text-white shadow-sm hover:bg-slate-800 transition"
                    >
                      Research
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Replay Option */}
        <div className="mt-3">
          <button
            type="button"
            onClick={() => setShowReplay(!showReplay)}
            className="text-xs font-medium text-slate-500 hover:text-primary transition"
          >
            {showReplay ? "− Hide historical replay options" : "+ Replay research as of a past date"}
          </button>
          {showReplay && (
            <div className="mt-2 rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
              <label className="block font-semibold mb-1 text-slate-700">As-Of Date:</label>
              <input
                type="date"
                value={asOf}
                max={new Date().toISOString().slice(0, 10)}
                onChange={(e) => setAsOf(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-800"
              />
              <p className="mt-1 text-[11px] text-slate-400">
                Prices up to selected date will be evaluated. News analysis is skipped in replay mode.
              </p>
            </div>
          )}
        </div>

        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      </section>

      {/* 4. Split Cards: Recent Research & Mini Watchlist */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Recent Research Card (2 cols) */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-navy-900">Recent Research</h2>
            <Link to="/history" className="text-xs font-semibold text-primary hover:underline">
              View all history →
            </Link>
          </div>

          {history.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">
              No research tasks run yet. Search for a company above to begin.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-100 text-xs font-semibold uppercase tracking-wider text-slate-400">
                    <th className="py-2.5">Stock</th>
                    <th>Status</th>
                    <th className="hidden sm:table-cell text-right">Evidence</th>
                    <th className="text-right">Date</th>
                    <th className="text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {history.slice(0, 5).map((t) => (
                    <tr key={t.task_id} className="hover:bg-slate-50/60 transition">
                      <td className="py-3 font-semibold text-navy-900">
                        <Link to={`/stocks/${t.ticker}`} className="hover:text-primary transition">
                          {t.ticker}
                        </Link>
                        {t.company_name && (
                          <div className="text-xs font-normal text-slate-500 line-clamp-1">{t.company_name}</div>
                        )}
                      </td>
                      <td className="py-3">
                        <StatusPill status={t.status} />
                      </td>
                      <td className="hidden sm:table-cell py-3 text-right text-xs font-medium text-slate-600">
                        {t.evidence_percent != null
                          ? `${t.evidence_percent.toFixed(1)}%`
                          : t.status === "completed"
                          ? "100.0%"
                          : "—"}
                      </td>
                      <td className="py-3 text-right text-xs text-slate-500">
                        {shortDate(t.created_at)}
                      </td>
                      <td className="py-3 text-right">
                        <Link
                          to={`/research/${t.task_id}`}
                          className="rounded-lg bg-slate-100 px-3 py-1 text-xs font-semibold text-primary hover:bg-primary hover:text-white transition"
                        >
                          View
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Mini Watchlist Card (1 col) */}
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-navy-900">Watchlist</h2>
            <Link to="/watchlist" className="text-xs font-semibold text-primary hover:underline">
              View all ({watch.length}) →
            </Link>
          </div>

          {watch.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">
              No stocks saved yet. Search and add stocks to track them.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {watch.slice(0, 5).map((w) => {
                const isUp = (w.change ?? 0) >= 0;
                return (
                  <li key={w.ticker} className="flex items-center justify-between py-2.5 text-sm">
                    <div>
                      <Link to={`/stocks/${w.ticker}`} className="font-bold text-navy-900 hover:text-primary transition">
                        {w.ticker}
                      </Link>
                      {w.last_close != null ? (
                        <div className="text-xs text-slate-600">
                          {currency(w.last_close)}
                          {w.change_pct != null && (
                            <span className={`ml-1 font-semibold ${isUp ? "text-emerald-700" : "text-red-700"}`}>
                              ({isUp ? "+" : ""}{w.change_pct.toFixed(1)}%)
                            </span>
                          )}
                        </div>
                      ) : (
                        <div className="text-xs text-slate-400">Daily data</div>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => startResearch(w.ticker)}
                      className="rounded-lg bg-navy-900/10 px-2.5 py-1 text-xs font-semibold text-navy-900 hover:bg-navy-900 hover:text-white transition"
                    >
                      Research
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
