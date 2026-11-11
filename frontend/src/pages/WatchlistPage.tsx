import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { SearchHit, WatchItem } from "../api/types";
import Icon from "../components/Icon";
import { currency, shortDate } from "../lib/format";

export default function WatchlistPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<WatchItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Add stock state
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);

  const loadWatchlist = useCallback(async () => {
    try {
      setLoading(true);
      const data = await api.watchlist();
      setItems(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load watchlist");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWatchlist();
  }, [loadWatchlist]);

  // Debounced search for adding stock
  useEffect(() => {
    if (!query.trim()) {
      setHits([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    const timer = setTimeout(() => {
      api.search(query.trim())
        .then((res) => {
          setHits(res.results);
          setSearching(false);
        })
        .catch(() => {
          setHits([]);
          setSearching(false);
        });
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);

  async function handleAdd(ticker: string) {
    try {
      setError(null);
      await api.watch(ticker);
      setSuccess(`Added ${ticker} to your watchlist`);
      setQuery("");
      setHits([]);
      await loadWatchlist();
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to add ${ticker}`);
    }
  }

  async function handleRemove(ticker: string) {
    try {
      setError(null);
      await api.unwatch(ticker);
      setSuccess(`Removed ${ticker} from your watchlist`);
      await loadWatchlist();
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to remove ${ticker}`);
    }
  }

  function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    if (hits.length > 0) {
      handleAdd(hits[0].ticker);
    }
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">My Watchlist</h1>
          <p className="text-sm text-slate-500">
            Daily market data, as of the last completed session.
          </p>
        </div>
        <div className="text-xs text-slate-500">
          Tracking <span className="font-semibold text-navy-900">{items.length}</span> stocks
        </div>
      </div>

      {/* Notifications */}
      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}
      {success && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
          {success}
        </div>
      )}

      {/* Add Stock Card */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-500">
          Add Stock to Watchlist
        </h2>
        <form onSubmit={handleSearchSubmit} className="relative">
          <div className="flex gap-2">
            <div className="relative flex-1">
              <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3.5 text-slate-400">
                <Icon name="search" size={18} />
              </span>
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search NSE stock by symbol or company name (e.g. INFY, TCS)..."
                className="w-full rounded-xl border border-slate-300 bg-slate-50/50 py-2.5 pl-10 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:border-primary focus:bg-white focus:outline-none focus:ring-2 focus:ring-primary/20"
              />
              {searching && (
                <span className="absolute inset-y-0 right-0 flex items-center pr-3.5 text-xs text-slate-400">
                  Searching...
                </span>
              )}
            </div>
            {hits.length > 0 && (
              <button
                type="submit"
                className="rounded-xl bg-primary px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-primary-hover shadow-sm"
              >
                Add
              </button>
            )}
          </div>

          {/* Autocomplete Dropdown */}
          {hits.length > 0 && (
            <ul className="absolute z-20 mt-2 max-h-60 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg">
              {hits.map((hit) => {
                const alreadyAdded = items.some((i) => i.ticker === hit.ticker);
                return (
                  <li
                    key={hit.ticker}
                    className="flex items-center justify-between px-4 py-2.5 text-sm hover:bg-slate-50 transition"
                  >
                    <div>
                      <span className="font-semibold text-navy-900">{hit.ticker}</span>
                      <span className="ml-2 text-xs text-slate-500">{hit.name}</span>
                    </div>
                    {alreadyAdded ? (
                      <span className="text-xs font-medium text-slate-400">In Watchlist</span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleAdd(hit.ticker)}
                        className="rounded-lg bg-primary/10 px-3 py-1 text-xs font-semibold text-primary hover:bg-primary hover:text-white transition"
                      >
                        + Add
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </form>
      </div>

      {/* Watchlist Table */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-card overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading your watchlist...</div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center">
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-slate-100 text-slate-400">
              <Icon name="watchlist" size={24} />
            </div>
            <h3 className="text-base font-semibold text-navy-900">Your watchlist is empty</h3>
            <p className="mt-1 text-sm text-slate-500">
              Search and add NSE stocks above to monitor their last completed close prices and quickly launch deep research.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 bg-slate-50/75 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3.5">Stock</th>
                  <th className="px-6 py-3.5 text-right">Last Close</th>
                  <th className="px-6 py-3.5 text-right">Change</th>
                  <th className="hidden px-6 py-3.5 text-right sm:table-cell">As-Of Date</th>
                  <th className="px-6 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => {
                  const hasPrice = item.last_close != null;
                  const isUp = (item.change ?? 0) >= 0;
                  return (
                    <tr key={item.ticker} className="hover:bg-slate-50/60 transition">
                      <td className="px-6 py-4">
                        <Link
                          to={`/stocks/${item.ticker}`}
                          className="font-bold text-navy-900 hover:text-primary transition"
                        >
                          {item.ticker}
                        </Link>
                        {item.name && (
                          <div className="text-xs text-slate-500 line-clamp-1">{item.name}</div>
                        )}
                      </td>
                      <td className="px-6 py-4 text-right font-medium text-slate-900">
                        {hasPrice ? currency(item.last_close) : <span className="text-slate-400">—</span>}
                      </td>
                      <td className="px-6 py-4 text-right">
                        {item.change != null ? (
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                              isUp
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-red-50 text-red-700"
                            }`}
                          >
                            {isUp ? "+" : ""}
                            {currency(item.change)}
                            {item.change_pct != null && (
                              <span className="text-[11px] opacity-80">
                                ({isUp ? "+" : ""}{item.change_pct.toFixed(2)}%)
                              </span>
                            )}
                          </span>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="hidden px-6 py-4 text-right text-xs text-slate-500 sm:table-cell">
                        {shortDate(item.as_of)}
                      </td>
                      <td className="px-6 py-4 text-right">
                        <div className="flex items-center justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => navigate(`/stocks/${item.ticker}`)}
                            className="rounded-lg bg-navy-900 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-slate-800 transition"
                          >
                            Research
                          </button>
                          <button
                            type="button"
                            onClick={() => handleRemove(item.ticker)}
                            title="Remove from watchlist"
                            className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600 transition"
                          >
                            <Icon name="trash" size={16} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

