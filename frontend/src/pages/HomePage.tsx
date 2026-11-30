import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { SearchHit, TaskSummary, WatchItem } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import Icon from "../components/Icon";
import { StatusPill } from "../components/Badges";
import { shortDate } from "../lib/format";

const UNIVERSE_TICKERS = [
  { ticker: "RELIANCE", name: "Reliance Industries", sector: "Energy" },
  { ticker: "TCS", name: "Tata Consultancy Services", sector: "Technology" },
  { ticker: "HDFCBANK", name: "HDFC Bank", sector: "Banking" },
  { ticker: "INFY", name: "Infosys", sector: "Technology" },
  { ticker: "ICICIBANK", name: "ICICI Bank", sector: "Banking" },
  { ticker: "HINDUNILVR", name: "Hindustan Unilever", sector: "Consumer" },
  { ticker: "ITC", name: "ITC Ltd", sector: "Consumer" },
  { ticker: "SBIN", name: "State Bank of India", sector: "Banking" },
  { ticker: "BHARTIARTL", name: "Bharti Airtel", sector: "Telecom" },
  { ticker: "KOTAKBANK", name: "Kotak Mahindra Bank", sector: "Banking" },
  { ticker: "LT", name: "Larsen & Toubro", sector: "Industrials" },
  { ticker: "AXISBANK", name: "Axis Bank", sector: "Banking" },
  { ticker: "ASIANPAINT", name: "Asian Paints", sector: "Consumer" },
  { ticker: "MARUTI", name: "Maruti Suzuki", sector: "Automobile" },
  { ticker: "SUNPHARMA", name: "Sun Pharma", sector: "Healthcare" },
  { ticker: "TITAN", name: "Titan Company", sector: "Consumer" },
  { ticker: "BAJFINANCE", name: "Bajaj Finance", sector: "NBFC" },
  { ticker: "NESTLEIND", name: "Nestle India", sector: "Consumer" },
  { ticker: "WIPRO", name: "Wipro", sector: "Technology" },
  { ticker: "ULTRACEMCO", name: "UltraTech Cement", sector: "Materials" },
];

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
  const [selectedMarket, setSelectedMarket] = useState("NSE");
  const [supportedMarkets, setSupportedMarkets] = useState<string[]>(["NSE", "BSE", "NASDAQ", "NYSE"]);
  const [universeItems, setUniverseItems] = useState<{ ticker: string; name: string; sector: string }[]>(UNIVERSE_TICKERS);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [h, w, m, p] = await Promise.allSettled([
        api.history(),
        api.watchlist(),
        api.markets(),
        api.preferences(),
      ]);
      if (h.status === "fulfilled") setHistory(h.value);
      if (w.status === "fulfilled") setWatch(w.value);
      if (m.status === "fulfilled") {
        const codes = m.value.markets.filter((x) => x.status === "supported").map((x) => x.code);
        if (codes.length) setSupportedMarkets(codes);
      }
      if (p.status === "fulfilled" && p.value.market) {
        setSelectedMarket(p.value.market);
      }
    } catch {
      setError("Could not load your workspace data");
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    api.universe(selectedMarket)
      .then((res) => setUniverseItems(res.items))
      .catch(() => {});
  }, [selectedMarket]);

  useEffect(() => {
    if (!query.trim()) {
      setHits([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    const t = setTimeout(() => {
      api.search(query.trim(), selectedMarket)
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
  }, [query, selectedMarket]);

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
      const res = await api.startResearch(ticker, asOf || undefined, selectedMarket);
      navigate(`/research/${res.task_id}`);
    });

  const focusSearch = () => {
    searchInputRef.current?.focus();
    searchInputRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const displayName = profile?.full_name?.trim() || "Analyst";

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

  const completedCount = history.filter((h) => h.status === "completed").length;

  return (
    <div className="space-y-6">
      {/* 1. Executive Workspace Banner */}
      <section className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-900/60 bg-emerald-950/30 px-3 py-1 text-xs font-semibold text-emerald-400">
              <span className="size-1.5 rounded-full bg-emerald-400 animate-pulse" aria-hidden="true" />
              <span>NSE / BSE Session Data · As of 15:30 IST</span>
            </div>
            <h1 className="mt-3 text-2xl font-bold tracking-tight text-white sm:text-3xl">
              Welcome back, {displayName}
            </h1>
            <p className="mt-1 text-xs sm:text-sm text-zinc-400">
              Explore, analyze, and verify Indian large-cap equities with auditable multi-agent intelligence.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={focusSearch}
              className="inline-flex items-center gap-2 rounded-xl bg-[#E50914] px-5 py-2.5 text-xs sm:text-sm font-semibold text-white shadow-md shadow-red-950/50 hover:bg-[#c40812] transition"
            >
              <Icon name="search" size={16} />
              <span>Start Research</span>
            </button>
            <Link
              to="/research"
              className="inline-flex items-center gap-2 rounded-xl border border-[#282D36] bg-[#171A20] px-4 py-2.5 text-xs sm:text-sm font-semibold text-zinc-200 hover:bg-[#1C2028] hover:border-zinc-700 transition"
            >
              <span>Research Hub</span>
              <span>→</span>
            </Link>
          </div>
        </div>

        {/* 4 Quantitative Metric Cards */}
        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4 border-t border-[#282D36] pt-5">
          <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
            <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">Universe Scope</span>
            <div className="mt-1 text-xl sm:text-2xl font-bold text-white font-mono">20</div>
            <span className="text-[11px] text-zinc-500">Liquid NSE Large Caps</span>
          </div>

          <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
            <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">Active Watchlist</span>
            <div className="mt-1 text-xl sm:text-2xl font-bold text-white font-mono">{watch.length}</div>
            <span className="text-[11px] text-zinc-500">Equities Monitored</span>
          </div>

          <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
            <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">Completed Dossiers</span>
            <div className="mt-1 text-xl sm:text-2xl font-bold text-white font-mono">{completedCount}</div>
            <span className="text-[11px] text-zinc-500">Evidence Reports</span>
          </div>

          <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
            <span className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">Verification Engine</span>
            <div className="mt-1 text-xl sm:text-2xl font-bold text-emerald-400 font-mono">100%</div>
            <span className="text-[11px] text-zinc-500">Auditable Claims</span>
          </div>
        </div>
      </section>

      {/* 2. Company Search & Quick Research Card */}
      <section className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 shadow-xl">
        <div className="relative">
          <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3.5 text-zinc-400">
            <Icon name="search" size={18} />
          </span>
          <input
            ref={searchInputRef}
            type="text"
            aria-label="Search by company name or ticker"
            placeholder="Search by company name or ticker (e.g. INFY, TCS, RELIANCE, BAJFINANCE)..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-xl border border-[#282D36] bg-[#171A20] py-2.5 pl-10 pr-4 text-sm text-white placeholder:text-zinc-500 focus:border-[#E50914] focus:bg-[#111318] focus:outline-none transition"
          />
          {searching && (
            <span className="absolute inset-y-0 right-0 flex items-center pr-4 text-xs font-semibold text-[#E50914]">
              Searching...
            </span>
          )}
        </div>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
          <p className="text-[11px] text-zinc-400">
            Search any listed company on {selectedMarket} (NSE, BSE, NASDAQ, NYSE supported).
          </p>
          <button
            type="button"
            onClick={() => setShowReplay(!showReplay)}
            className="text-xs font-semibold text-zinc-400 hover:text-[#E50914] transition"
          >
            {showReplay ? "− Hide historical replay options" : "+ Replay research as of a past date"}
          </button>
        </div>

        {/* Replay Date Picker */}
        {showReplay && (
          <div className="mt-3 rounded-xl border border-[#282D36] bg-[#171A20] p-4 text-xs">
            <label className="block font-semibold mb-1 text-zinc-300">Historical As-Of Date:</label>
            <input
              type="date"
              value={asOf}
              max={new Date().toISOString().slice(0, 10)}
              onChange={(e) => setAsOf(e.target.value)}
              className="rounded-lg border border-[#282D36] bg-[#111318] px-3 py-1.5 text-xs text-white"
            />
            <p className="mt-1 text-[11px] text-zinc-500">
              Prices and technical indicators as of the selected date will be evaluated. News analysis is skipped in historical replay mode.
            </p>
          </div>
        )}

        {/* Autocomplete Dropdown */}
        {hits.length > 0 && (
          <ul className="mt-2 max-h-72 w-full overflow-y-auto rounded-xl border border-[#282D36] bg-[#171A20] p-1 shadow-2xl">
            {hits.map((h) => (
              <li
                key={h.ticker}
                className="flex items-center justify-between rounded-lg px-3.5 py-2.5 hover:bg-[#1C2028] transition text-sm"
              >
                <Link
                  to={`/stocks/${h.ticker}?market=${encodeURIComponent(h.market || "NSE")}`}
                  className="flex flex-col hover:text-[#E50914] transition"
                >
                  <span className="font-bold text-white">{h.ticker}</span>
                  <span className="text-xs text-zinc-400 line-clamp-1">{h.name}</span>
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
                    className="rounded-lg border border-[#282D36] bg-[#111318] px-3 py-1 text-xs font-semibold text-zinc-300 hover:bg-[#1C2028] transition"
                  >
                    {watching.has(h.ticker) ? "Unwatch" : "Watch"}
                  </button>
                  <button
                    type="button"
                    onClick={() => startResearch(h.ticker)}
                    className="rounded-lg bg-[#E50914] px-3.5 py-1 text-xs font-semibold text-white shadow-sm hover:bg-[#c40812] transition"
                  >
                    Research
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        {error && <p role="alert" className="mt-3 text-xs text-rose-400 font-semibold">{error}</p>}
      </section>

      {/* 3. Supported Market Universe (Categorized by Sector) */}
      <section className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 shadow-xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#282D36] pb-3">
          <div>
            <h2 className="text-sm font-bold text-white">Supported Market Universe</h2>
            <p className="text-xs text-zinc-400">
              Featured {selectedMarket} equities · Use the search bar above for any listed company on {selectedMarket}.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {supportedMarkets.map((mkt) => (
              <button
                key={mkt}
                type="button"
                onClick={() => setSelectedMarket(mkt)}
                className={`rounded-full px-3 py-1 text-xs font-semibold border transition ${
                  selectedMarket === mkt
                    ? "bg-[#E50914] text-white border-[#E50914]"
                    : "bg-[#171A20] text-zinc-300 border-[#282D36] hover:border-zinc-500"
                }`}
              >
                {mkt}
              </button>
            ))}
            <span className="rounded-full bg-[#171A20] px-3 py-1 text-xs font-semibold text-zinc-300 border border-[#282D36]">
              {selectedMarket} · {universeItems.length} Equities
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-5 text-xs">
          {universeItems.map((item) => (
            <Link
              key={item.ticker}
              to={`/stocks/${item.ticker}?market=${selectedMarket}`}
              className="flex items-center justify-between rounded-xl border border-[#282D36] bg-[#171A20] p-3 transition hover:border-zinc-600 hover:bg-[#1C2028] group"
            >
              <div>
                <span className="font-bold text-white group-hover:text-[#E50914] transition">
                  {item.ticker}
                </span>
                <span className="block text-[11px] text-zinc-400 truncate max-w-[110px]">
                  {item.name}
                </span>
              </div>
              <span className="text-[10px] font-semibold text-zinc-500 uppercase">
                {item.sector}
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* 4. Bottom Grid: Recent Research & Watchlist Snapshot */}
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Recent Research (7 cols) */}
        <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 shadow-xl lg:col-span-7 space-y-4">
          <div className="flex items-center justify-between border-b border-[#282D36] pb-3">
            <h2 className="text-sm font-bold text-white">Recent Research Dossiers</h2>
            <Link to="/history" className="text-xs font-semibold text-[#E50914] hover:underline flex items-center gap-1">
              <span>View All</span>
              <span>→</span>
            </Link>
          </div>

          {history.length === 0 ? (
            <div className="py-8 text-center text-xs text-zinc-500">
              No recent research evaluations yet. Select a stock above to initiate research.
            </div>
          ) : (
            <div className="space-y-2.5">
              {history.slice(0, 5).map((t) => (
                <div
                  key={t.task_id}
                  className="flex items-center justify-between rounded-xl border border-[#282D36] bg-[#171A20] p-3 transition hover:border-zinc-700"
                >
                  <div className="flex items-center gap-3">
                    <div className="flex size-9 items-center justify-center rounded-lg bg-[#111318] border border-[#282D36] text-white font-bold text-xs uppercase">
                      {t.ticker.slice(0, 3)}
                    </div>
                    <div>
                      <Link
                        to={`/stocks/${t.ticker}?market=${encodeURIComponent(t.market || "NSE")}`}
                        className="font-bold text-xs sm:text-sm text-white hover:text-[#E50914] transition"
                      >
                        {t.company_name ? `${t.company_name} (${t.ticker})` : t.ticker}
                      </Link>
                      <div className="flex items-center gap-2 text-[11px] text-zinc-500">
                        <StatusPill status={t.status} />
                        <span>·</span>
                        <span>{formatTimeAgo(t.created_at)}</span>
                      </div>
                    </div>
                  </div>

                  <Link
                    to={`/research/${t.task_id}`}
                    className="inline-flex items-center justify-center rounded-lg bg-[#111318] hover:bg-[#E50914] text-white px-3 py-1.5 text-xs font-semibold border border-[#282D36] transition shadow-xs"
                  >
                    View Dossier
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Watchlist Snapshot (5 cols) */}
        <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 shadow-xl lg:col-span-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[#282D36] pb-3">
            <h2 className="text-sm font-bold text-white">Watchlist Snapshot</h2>
            <Link to="/watchlist" className="text-xs font-semibold text-[#E50914] hover:underline flex items-center gap-1">
              <span>View All</span>
              <span>→</span>
            </Link>
          </div>

          {watch.length === 0 ? (
            <div className="py-8 text-center text-xs text-zinc-500">
              Your watchlist is empty. Search and add stocks above.
            </div>
          ) : (
            <div className="space-y-2">
              {watch.slice(0, 5).map((w) => {
                const isUp = (w.change ?? 0) >= 0;
                return (
                  <Link
                    key={w.ticker}
                    to={`/stocks/${w.ticker}?market=${encodeURIComponent(w.market || "NSE")}`}
                    className="flex items-center justify-between rounded-lg p-2.5 hover:bg-[#171A20] transition border border-transparent hover:border-[#282D36]"
                  >
                    <div>
                      <span className="font-bold text-xs sm:text-sm text-white">
                        {w.ticker}
                      </span>
                      <span className="block text-[10px] text-zinc-500">{w.market || "NSE"} · Equities</span>
                    </div>
                    <div className="text-right">
                      <span className="font-semibold text-xs sm:text-sm text-zinc-200 font-mono">
                        {w.last_close != null
                          ? `₹${w.last_close.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                          : "—"}
                      </span>
                      {w.change != null && (
                        <span className={`block text-[11px] font-bold ${isUp ? "text-emerald-400" : "text-rose-400"}`}>
                          {isUp ? "▲ +" : "▼ "}{Math.abs(w.change).toFixed(2)}%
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
