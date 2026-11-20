import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { SearchHit, TaskSummary, WatchItem } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import Icon from "../components/Icon";
import { formatTaskStatus, shortDate } from "../lib/format";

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
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [h, w] = await Promise.allSettled([
        api.history(),
        api.watchlist(),
      ]);
      if (h.status === "fulfilled") setHistory(h.value);
      if (w.status === "fulfilled") setWatch(w.value);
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

  const displayName = profile?.full_name?.trim() || "Chandu!";

  const formatTimeAgo = (isoDate: string) => {
    try {
      const diffMs = Date.now() - new Date(isoDate).getTime();
      const diffHours = Math.floor(diffMs / (1000 * 60 * 60));
      if (diffHours < 1) return "Just now";
      if (diffHours < 24) return `${diffHours}h ago`;
      const diffDays = Math.floor(diffHours / 24);
      if (diffDays === 1) return "1d ago";
      return shortDate(isoDate);
    } catch {
      return shortDate(isoDate);
    }
  };

  return (
    <div className="space-y-6">
      {/* 1. Hero Welcome Card (Matching Panel 2) */}
      <section className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-blue-700 via-blue-600 to-indigo-700 p-7 text-white shadow-lg">
        {/* Subtle ambient lighting circles */}
        <div className="pointer-events-none absolute -right-12 -top-12 h-64 w-64 rounded-full bg-blue-400/20 blur-3xl" />
        <div className="pointer-events-none absolute left-1/3 -bottom-16 h-48 w-48 rounded-full bg-indigo-500/20 blur-2xl" />

        <div className="relative z-10 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-6">
          <div className="max-w-xl">
            <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Welcome back, {displayName}
            </h1>
            <p className="mt-1.5 text-sm text-blue-100/90 leading-relaxed">
              Explore, analyze and make informed investment.
            </p>
            <div className="mt-5">
              <button
                type="button"
                onClick={focusSearch}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-blue-500 px-5 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-900/30 transition hover:from-indigo-400 hover:to-blue-400 focus-visible:outline-2 focus-visible:outline-white"
              >
                <span>Start Research</span>
                <span className="text-base leading-none">→</span>
              </button>
            </div>
          </div>

          {/* Futuristic Glowing AI Chip (Matching Panel 2) */}
          <div className="hidden sm:flex items-center justify-center pr-2">
            <div className="relative flex h-24 w-24 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-400/30 via-indigo-500/20 to-blue-600/40 p-[2px] shadow-[0_0_35px_rgba(59,130,246,0.45)] ring-1 ring-blue-300/40 backdrop-blur-md">
              <div className="flex h-full w-full flex-col items-center justify-center rounded-[14px] bg-[#0A163B]/80 border border-blue-400/30">
                <div className="relative">
                  <span className="text-2xl font-black tracking-widest text-transparent bg-clip-text bg-gradient-to-b from-white via-blue-100 to-blue-300 drop-shadow-[0_0_10px_rgba(96,165,250,0.8)]">
                    AI
                  </span>
                  <div className="absolute -top-1 -right-2 h-2 w-2 rounded-full bg-emerald-400 animate-ping" />
                  <div className="absolute -top-1 -right-2 h-2 w-2 rounded-full bg-emerald-400" />
                </div>
                <div className="mt-1 flex items-center gap-1">
                  <span className="h-1 w-1 rounded-full bg-blue-400" />
                  <span className="h-1 w-3 rounded-full bg-blue-400/60" />
                  <span className="h-1 w-1 rounded-full bg-blue-400" />
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. Company Search Card */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm">
        <div className="relative">
          <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3.5 text-slate-400">
            <Icon name="search" size={18} />
          </span>
          <input
            ref={searchInputRef}
            type="text"
            aria-label="Search by company name or ticker"
            placeholder="Search for a company (e.g. INFY, TCS, RELIANCE)..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-slate-50/70 py-2.5 pl-10 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:border-primary focus:bg-white focus:outline-none focus:ring-2 focus:ring-primary/20 transition"
          />
          {searching && (
            <span className="absolute inset-y-0 right-0 flex items-center pr-4 text-xs text-slate-400">
              Searching...
            </span>
          )}
        </div>
        <p className="mt-1 text-[11px] text-slate-400">
          Supported universe: 20 liquid NSE equities (e.g. INFY, TCS, RELIANCE). US equities (AAPL, TSLA) are out of scope.
        </p>

        {/* Autocomplete Dropdown */}
        {hits.length > 0 && (
          <ul className="mt-2 max-h-72 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white py-1.5 shadow-xl">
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

        {/* Out-of-scope or empty results message */}
        {query.trim().length > 0 && hits.length === 0 && !searching && (
          <div className="mt-2 rounded-xl border border-slate-200 bg-slate-50/80 p-4 text-xs text-slate-600">
            <p className="font-semibold text-navy-900">
              No matching company found in the research universe.
            </p>
            <p className="mt-1 leading-relaxed">
              Veritas supports a fixed universe of <strong>20 liquid NSE companies</strong> (e.g., TCS, INFY, RELIANCE, HDFCBANK).
              US equities (such as AAPL, TSLA, or MSFT) and other exchanges are not in scope.
            </p>
          </div>
        )}

        {/* Replay Option */}
        <div className="mt-2.5 flex items-center justify-between text-xs">
          <button
            type="button"
            onClick={() => setShowReplay(!showReplay)}
            className="text-slate-500 hover:text-primary transition font-medium"
          >
            {showReplay ? "− Hide historical replay options" : "+ Replay research as of a past date"}
          </button>
          <span className="text-[11px] text-slate-400">Completed-session data only</span>
        </div>
        {showReplay && (
          <div className="mt-2 rounded-xl bg-slate-50 p-3 text-xs text-slate-600 border border-slate-200">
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

        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      </section>

      {/* 3. Supported Universe Quick Directory */}
      <section className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
          <div>
            <h2 className="text-sm font-bold text-navy-900">Supported Market Universe</h2>
            <p className="text-xs text-slate-500">Fixed 20 liquid NSE companies with verified historical data snapshots.</p>
          </div>
          <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-bold text-primary">
            NSE · 20 Equities
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-5 text-xs">
          {[
            { ticker: "TCS", name: "Tata Consultancy", sector: "IT" },
            { ticker: "INFY", name: "Infosys", sector: "IT" },
            { ticker: "RELIANCE", name: "Reliance Ind.", sector: "Energy" },
            { ticker: "HDFCBANK", name: "HDFC Bank", sector: "Finance" },
            { ticker: "ICICIBANK", name: "ICICI Bank", sector: "Finance" },
            { ticker: "SBIN", name: "SBI", sector: "Finance" },
            { ticker: "BHARTIARTL", name: "Bharti Airtel", sector: "Telecom" },
            { ticker: "ITC", name: "ITC Ltd", sector: "Consumer" },
            { ticker: "HINDUNILVR", name: "Hindustan Unilever", sector: "Consumer" },
            { ticker: "LT", name: "Larsen & Toubro", sector: "Industrial" },
            { ticker: "BAJFINANCE", name: "Bajaj Finance", sector: "Finance" },
            { ticker: "KOTAKBANK", name: "Kotak Mahindra", sector: "Finance" },
            { ticker: "AXISBANK", name: "Axis Bank", sector: "Finance" },
            { ticker: "TATAMOTORS", name: "Tata Motors", sector: "Auto" },
            { ticker: "MARUTI", name: "Maruti Suzuki", sector: "Auto" },
            { ticker: "NTPC", name: "NTPC Ltd", sector: "Power" },
            { ticker: "POWERGRID", name: "Power Grid", sector: "Power" },
            { ticker: "ONGC", name: "ONGC", sector: "Energy" },
            { ticker: "ULTRACEMCO", name: "UltraTech Cement", sector: "Materials" },
            { ticker: "NESTLEIND", name: "Nestle India", sector: "Consumer" },
          ].map((item) => (
            <Link
              key={item.ticker}
              to={`/stocks/${item.ticker}`}
              className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/60 p-2.5 transition hover:bg-blue-50/50 hover:border-blue-200"
            >
              <div>
                <span className="font-bold text-navy-900">{item.ticker}</span>
                <span className="block text-[11px] text-slate-500 truncate max-w-[100px]">{item.name}</span>
              </div>
              <span className="text-[10px] font-semibold text-slate-400 uppercase">{item.sector}</span>
            </Link>
          ))}
        </div>
      </section>

      {/* 4. Bottom Grid: 60/40 Split (Matching Panel 2) */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Column: Your Recent Research (~60%, 7 cols) */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm lg:col-span-7 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h2 className="text-sm font-bold text-navy-900">Your Recent Research</h2>
            <Link to="/history" className="text-xs font-semibold text-primary hover:underline flex items-center gap-1">
              <span>View All</span>
              <span>→</span>
            </Link>
          </div>

          {history.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">
              No recent research evaluations yet.
            </div>
          ) : (
            <div className="space-y-3">
              {history.slice(0, 4).map((t) => (
                <div
                  key={t.task_id}
                  className="flex items-center justify-between rounded-xl border border-slate-100 bg-slate-50/50 p-3.5 transition hover:bg-slate-50 hover:border-slate-200"
                >
                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-100/70 text-primary font-bold text-xs uppercase shadow-sm">
                      {t.ticker.slice(0, 3)}
                    </div>
                    <div>
                      <Link
                        to={`/stocks/${t.ticker}`}
                        className="font-bold text-sm text-navy-900 hover:text-primary transition"
                      >
                        {t.company_name ? `${t.company_name} (${t.ticker})` : t.ticker}
                      </Link>
                      <div className="flex items-center gap-1.5 text-xs text-slate-400">
                        <span className="font-medium text-slate-600">{formatTaskStatus(t.status)}</span>
                        <span>·</span>
                        <span>{formatTimeAgo(t.created_at)}</span>
                      </div>
                    </div>
                  </div>

                  <Link
                    to={`/research/${t.task_id}`}
                    className="inline-flex items-center justify-center rounded-full bg-emerald-50 hover:bg-emerald-100 text-emerald-700 px-3.5 py-1.5 text-xs font-bold transition shadow-xs"
                  >
                    View Report
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Right Column: Watchlist (~40%, 5 cols) */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-5 shadow-sm lg:col-span-5 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <h2 className="text-sm font-bold text-navy-900">Watchlist</h2>
            <Link to="/watchlist" className="text-xs font-semibold text-primary hover:underline flex items-center gap-1">
              <span>View All</span>
              <span>→</span>
            </Link>
          </div>

          {watch.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400">
              Your watchlist is empty. Add stocks above.
            </div>
          ) : (
            <div className="space-y-2.5">
              {watch.slice(0, 5).map((w) => {
                const isUp = (w.change ?? 0) >= 0;
                return (
                  <Link
                    key={w.ticker}
                    to={`/stocks/${w.ticker}`}
                    className="flex items-center justify-between rounded-lg p-2.5 hover:bg-slate-50 transition"
                  >
                    <span className="font-bold text-sm text-navy-900">
                      {w.ticker}
                    </span>
                    <div className="text-right">
                      <span className="font-semibold text-sm text-slate-800">
                        {w.last_close != null
                          ? w.last_close.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
                          : "—"}
                      </span>
                      {w.change != null && (
                        <span className={`ml-2 text-xs font-bold ${isUp ? "text-emerald-600" : "text-red-600"}`}>
                          {isUp ? "▲" : "▼"}
                        </span>
                      )}
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
