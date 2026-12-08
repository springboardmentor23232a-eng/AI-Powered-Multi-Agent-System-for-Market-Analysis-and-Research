import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { SearchHit, WatchItem, WatchlistSheetsResponse } from "../api/types";
import Icon from "../components/Icon";
import { currency, shortDate } from "../lib/format";

export default function WatchlistPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<WatchItem[]>([]);
  const [watchlists, setWatchlists] = useState<string[]>(["Watchlist 1"]);
  const [activeWatchlist, setActiveWatchlist] = useState<string>("Watchlist 1");
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Add stock state
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);

  // Watchlist creation & rename state
  const [isAddingWatchlist, setIsAddingWatchlist] = useState(false);
  const [newWatchlistName, setNewWatchlistName] = useState("");
  const [editingWatchlist, setEditingWatchlist] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");

  const loadWatchlistsAndItems = useCallback(async (targetWatchlist?: string) => {
    try {
      setLoading(true);
      const res: WatchlistSheetsResponse = await api.getWatchlistSheets();
      setWatchlists(res.sheets);
      setCounts(res.counts);
      const currentActive = targetWatchlist || res.active || res.sheets[0] || "Watchlist 1";
      setActiveWatchlist(currentActive);

      const data = await api.watchlist(currentActive);
      setItems(data);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load watchlists");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWatchlistsAndItems();
  }, [loadWatchlistsAndItems]);

  const switchWatchlist = async (name: string) => {
    if (name === activeWatchlist) return;
    try {
      setActiveWatchlist(name);
      setLoading(true);
      setError(null);
      await api.setActiveWatchlistSheet(name).catch(() => {});
      const data = await api.watchlist(name);
      setItems(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to load ${name}`);
    } finally {
      setLoading(false);
    }
  };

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
      await api.watch(ticker, activeWatchlist);
      setQuery("");
      setHits([]);
      setSuccess(`Added ${ticker} to ${activeWatchlist}`);
      const data = await api.watchlist(activeWatchlist);
      setItems(data);
      setCounts((prev) => ({ ...prev, [activeWatchlist]: (prev[activeWatchlist] || 0) + 1 }));
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to add ${ticker}`);
    }
  }

  async function handleRemove(ticker: string) {
    try {
      setError(null);
      await api.unwatch(ticker, activeWatchlist);
      setItems((prev) => prev.filter((i) => i.ticker !== ticker));
      setCounts((prev) => ({ ...prev, [activeWatchlist]: Math.max(0, (prev[activeWatchlist] || 1) - 1) }));
      setSuccess(`Removed ${ticker} from ${activeWatchlist}`);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to remove ${ticker}`);
    }
  }

  async function handleSearchSubmit(e: FormEvent) {
    e.preventDefault();
    if (hits.length > 0) {
      await handleAdd(hits[0].ticker);
    }
  }

  async function handleCreateWatchlist(e: FormEvent) {
    e.preventDefault();
    const name = newWatchlistName.trim();
    if (!name) return;
    try {
      setError(null);
      const res = await api.createWatchlistSheet(name);
      setWatchlists(res.sheets);
      setActiveWatchlist(name);
      setCounts(res.counts);
      setIsAddingWatchlist(false);
      setNewWatchlistName("");
      setSuccess(`Created "${name}"`);
      const data = await api.watchlist(name);
      setItems(data);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to create watchlist`);
    }
  }

  async function handleRenameSubmit(oldName: string) {
    const nextName = renameValue.trim();
    if (!nextName || nextName === oldName) {
      setEditingWatchlist(null);
      return;
    }
    try {
      setError(null);
      const res = await api.renameWatchlistSheet(oldName, nextName);
      setWatchlists(res.sheets);
      setActiveWatchlist(res.active);
      setCounts(res.counts);
      setEditingWatchlist(null);
      setSuccess(`Renamed to "${nextName}"`);
      const data = await api.watchlist(res.active);
      setItems(data);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to rename watchlist`);
    }
  }

  async function handleDeleteWatchlist(name: string, e: React.MouseEvent) {
    e.stopPropagation();
    if (watchlists.length <= 1) {
      setError("Cannot delete the only watchlist.");
      return;
    }
    if (!window.confirm(`Are you sure you want to delete "${name}"?`)) {
      return;
    }
    try {
      setError(null);
      const res = await api.deleteWatchlistSheet(name);
      setWatchlists(res.sheets);
      setActiveWatchlist(res.active);
      setCounts(res.counts);
      setSuccess(`Deleted "${name}"`);
      const data = await api.watchlist(res.active);
      setItems(data);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to delete watchlist`);
    }
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Watchlists</h1>
          <p className="text-xs sm:text-sm text-zinc-400">
            Monitor custom watchlists with daily session closes and instant research access.
          </p>
        </div>
        <div className="text-xs text-zinc-400">
          Tracking <span className="font-semibold text-white">{items.length}</span> stocks in{" "}
          <span className="font-semibold text-[#E50914]">{activeWatchlist}</span> ({watchlists.length} lists total)
        </div>
      </div>

      {/* Notifications */}
      {error && (
        <div role="alert" className="rounded-xl border border-rose-900/60 bg-rose-950/20 p-4 text-xs font-semibold text-rose-400">
          {error}
        </div>
      )}
      {success && (
        <div role="status" className="rounded-xl border border-emerald-900/60 bg-emerald-950/20 p-4 text-xs font-semibold text-emerald-400">
          {success}
        </div>
      )}

      {/* Multi-Sheet Tabs Bar */}
      <div className="flex items-center gap-2 overflow-x-auto rounded-2xl border border-[#282D36] bg-[#111318] p-2 shadow-xl">
        <div className="flex items-center gap-2">
          {watchlists.map((name) => {
            const isActive = name === activeWatchlist;
            const count = counts[name] ?? 0;
            const isEditing = editingWatchlist === name;

            if (isEditing) {
              return (
                <form
                  key={name}
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleRenameSubmit(name);
                  }}
                  className="flex items-center"
                >
                  <input
                    type="text"
                    autoFocus
                    value={renameValue}
                    onChange={(e) => setRenameValue(e.target.value)}
                    onBlur={() => handleRenameSubmit(name)}
                    onKeyDown={(e) => {
                      if (e.key === "Escape") setEditingWatchlist(null);
                    }}
                    className="h-8 rounded-lg border border-[#E50914] bg-[#171A20] px-2.5 text-xs font-bold text-white outline-none"
                  />
                </form>
              );
            }

            return (
              <div
                key={name}
                onClick={() => switchWatchlist(name)}
                onDoubleClick={() => {
                  setEditingWatchlist(name);
                  setRenameValue(name);
                }}
                title="Click to view, double-click to rename"
                className={`group flex cursor-pointer items-center gap-2 rounded-xl px-3.5 py-1.5 text-xs font-semibold transition select-none ${
                  isActive
                    ? "bg-[#1C2028] text-white border border-[#282D36] shadow-sm"
                    : "bg-[#171A20] text-zinc-400 hover:text-white border border-transparent hover:border-[#282D36]"
                }`}
              >
                <span>{name}</span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[10px] font-mono font-bold ${
                    isActive ? "bg-[#111318] text-[#E50914] border border-[#282D36]" : "bg-[#111318] text-zinc-500"
                  }`}
                >
                  {count}
                </span>

                {/* Inline Rename Trigger */}
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setEditingWatchlist(name);
                    setRenameValue(name);
                  }}
                  title={`Rename ${name}`}
                  className="hidden size-4 items-center justify-center text-[10px] opacity-75 hover:opacity-100 group-hover:flex text-zinc-400 hover:text-white"
                >
                  ✎
                </button>

                {/* Inline Delete Button */}
                {watchlists.length > 1 && (
                  <button
                    type="button"
                    onClick={(e) => handleDeleteWatchlist(name, e)}
                    title={`Delete ${name}`}
                    className="hidden size-4 items-center justify-center text-sm font-bold opacity-75 hover:opacity-100 group-hover:flex text-zinc-400 hover:text-rose-400"
                  >
                    ×
                  </button>
                )}
              </div>
            );
          })}

          {/* Add New Watchlist Button / Input */}
          {isAddingWatchlist ? (
            <form onSubmit={handleCreateWatchlist} className="flex items-center gap-1.5 pl-1">
              <input
                type="text"
                autoFocus
                value={newWatchlistName}
                placeholder={`Watchlist ${watchlists.length + 1}`}
                onChange={(e) => setNewWatchlistName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    setIsAddingWatchlist(false);
                    setNewWatchlistName("");
                  }
                }}
                className="h-8 w-32 rounded-lg border border-[#E50914] bg-[#171A20] px-2 text-xs font-semibold text-white outline-none"
              />
              <button
                type="submit"
                className="rounded-lg bg-[#E50914] px-2.5 py-1 text-xs font-semibold text-white hover:bg-[#c40812]"
              >
                Add
              </button>
              <button
                type="button"
                onClick={() => {
                  setIsAddingWatchlist(false);
                  setNewWatchlistName("");
                }}
                className="rounded-lg px-2 py-1 text-xs text-zinc-400 hover:text-zinc-200"
              >
                ✕
              </button>
            </form>
          ) : (
            <button
              type="button"
              onClick={() => {
                setIsAddingWatchlist(true);
                setNewWatchlistName(`Watchlist ${watchlists.length + 1}`);
              }}
              title="Add new watchlist"
              className="flex items-center gap-1.5 rounded-xl border border-dashed border-[#282D36] bg-[#171A20] px-3 py-1.5 text-xs font-semibold text-zinc-400 hover:text-white hover:border-zinc-600 transition"
            >
              <span className="text-sm font-bold leading-none">+</span>
              <span>New List</span>
            </button>
          )}
        </div>
      </div>

      {/* Add Stock to Watchlist Card */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 shadow-xl">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-xs font-bold uppercase tracking-wider text-zinc-400">
            Add Stock to <span className="text-white font-bold">{activeWatchlist}</span>
          </h2>
          <span className="text-xs text-zinc-500">
            20 liquid NSE large caps supported
          </span>
        </div>
        <form onSubmit={handleSearchSubmit} className="relative">
          <div className="flex gap-2">
            <div className="relative flex-1">
              <span className="pointer-events-none absolute inset-y-0 left-0 flex items-center pl-3.5 text-zinc-400">
                <Icon name="search" size={16} />
              </span>
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={`Search stock by ticker or name to add to ${activeWatchlist} (e.g. INFY, TCS, BAJFINANCE)...`}
                className="w-full rounded-xl border border-[#282D36] bg-[#171A20] py-2.5 pl-10 pr-4 text-xs sm:text-sm text-white placeholder:text-zinc-500 focus:border-[#E50914] focus:outline-none"
              />
              {searching && (
                <span className="absolute inset-y-0 right-0 flex items-center pr-3.5 text-xs text-[#E50914]">
                  Searching...
                </span>
              )}
            </div>
            {hits.length > 0 && (
              <button
                type="submit"
                className="rounded-xl bg-[#E50914] px-4 py-2.5 text-xs sm:text-sm font-semibold text-white hover:bg-[#c40812] transition shadow-sm"
              >
                Add to {activeWatchlist}
              </button>
            )}
          </div>

          {/* Autocomplete Dropdown */}
          {hits.length > 0 && (
            <ul className="absolute z-20 mt-1.5 max-h-60 w-full overflow-y-auto rounded-xl border border-[#282D36] bg-[#171A20] p-1 shadow-2xl">
              {hits.map((hit) => {
                const alreadyAdded = items.some((i) => i.ticker === hit.ticker);
                return (
                  <li
                    key={hit.ticker}
                    className="flex items-center justify-between rounded-lg px-3.5 py-2.5 text-xs sm:text-sm hover:bg-[#1C2028] transition"
                  >
                    <div>
                      <span className="font-bold text-white">{hit.ticker}</span>
                      <span className="ml-2 text-xs text-zinc-400">{hit.name}</span>
                    </div>
                    {alreadyAdded ? (
                      <span className="text-xs font-medium text-zinc-500">In {activeWatchlist}</span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleAdd(hit.ticker)}
                        className="rounded-lg bg-[#E50914] px-3 py-1 text-xs font-semibold text-white hover:bg-[#c40812] transition"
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

      {/* Watchlist Content (Desktop Table & Mobile Cards) */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] shadow-xl overflow-hidden">
        {loading ? (
          <div className="p-12 text-center text-xs text-zinc-400 animate-pulse">
            Loading {activeWatchlist}...
          </div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center">
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-[#171A20] text-zinc-400 border border-[#282D36]">
              <Icon name="watchlist" size={22} />
            </div>
            <h3 className="text-base font-semibold text-white">{activeWatchlist} is empty</h3>
            <p className="mt-1 text-xs text-zinc-400">
              Search and add stocks above to start monitoring prices in <span className="font-semibold text-white">{activeWatchlist}</span>.
            </p>
          </div>
        ) : (
          <>
            {/* Desktop Table View */}
            <div className="hidden sm:block overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#282D36] bg-[#171A20] text-zinc-400">
                    <th className="px-6 py-3.5 font-bold uppercase tracking-wider">Stock</th>
                    <th className="px-6 py-3.5 text-right font-bold uppercase tracking-wider">Last Close</th>
                    <th className="px-6 py-3.5 text-right font-bold uppercase tracking-wider">Session Change</th>
                    <th className="px-6 py-3.5 text-right font-bold uppercase tracking-wider">As-Of Date</th>
                    <th className="px-6 py-3.5 text-right font-bold uppercase tracking-wider">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1F232B] font-mono">
                  {items.map((item) => {
                    const hasPrice = item.last_close != null;
                    const isUp = (item.change ?? 0) >= 0;
                    return (
                      <tr key={item.ticker} className="hover:bg-[#171A20]/50 transition font-sans">
                        <td className="px-6 py-4">
                          <Link
                            to={`/stocks/${item.ticker}?market=${encodeURIComponent(item.market || "NSE")}`}
                            className="font-bold text-white hover:text-[#E50914] transition text-sm"
                          >
                            {item.ticker}
                          </Link>
                          {item.name && (
                            <div className="text-xs text-zinc-400 line-clamp-1">{item.name}</div>
                          )}
                        </td>
                        <td className="px-6 py-4 text-right font-semibold font-mono text-zinc-200">
                          {hasPrice ? currency(item.last_close, item.market) : <span className="text-zinc-500">—</span>}
                        </td>
                        <td className="px-6 py-4 text-right">
                          {item.change != null ? (
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold font-mono ${
                                isUp
                                  ? "bg-emerald-950/40 text-emerald-400 border border-emerald-800/60"
                                  : "bg-rose-950/40 text-rose-400 border border-rose-800/60"
                              }`}
                            >
                              {isUp ? "▲ +" : "▼ "}
                              {currency(Math.abs(item.change), item.market)}
                              {item.change_pct != null && (
                                <span>({isUp ? "+" : ""}{item.change_pct.toFixed(2)}%)</span>
                              )}
                            </span>
                          ) : (
                            <span className="text-zinc-500">—</span>
                          )}
                        </td>
                        <td className="px-6 py-4 text-right text-xs text-zinc-400">
                          {shortDate(item.as_of)}
                        </td>
                        <td className="px-6 py-4 text-right">
                          <div className="flex items-center justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => navigate(`/stocks/${item.ticker}?market=${encodeURIComponent(item.market || "NSE")}`)}
                              className="rounded-lg border border-[#282D36] bg-[#171A20] px-3 py-1.5 text-xs font-semibold text-zinc-200 hover:bg-[#1C2028] transition"
                            >
                              Research
                            </button>
                            <button
                              type="button"
                              onClick={() => handleRemove(item.ticker)}
                              title={`Remove from ${activeWatchlist}`}
                              className="rounded-lg p-1.5 text-zinc-500 hover:text-rose-400 transition"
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

            {/* Mobile Cards View (Responsive) */}
            <div className="sm:hidden divide-y divide-[#282D36]">
              {items.map((item) => {
                const hasPrice = item.last_close != null;
                const isUp = (item.change ?? 0) >= 0;
                return (
                  <div key={item.ticker} className="p-4 space-y-3">
                    <div className="flex items-start justify-between">
                      <div>
                        <Link
                          to={`/stocks/${item.ticker}?market=${encodeURIComponent(item.market || "NSE")}`}
                          className="font-bold text-base text-white hover:text-[#E50914] transition"
                        >
                          {item.ticker}
                        </Link>
                        {item.name && (
                          <div className="text-xs text-zinc-400 line-clamp-1">{item.name}</div>
                        )}
                      </div>
                      <div className="text-right">
                        <div className="font-bold font-mono text-sm text-zinc-200">
                          {hasPrice ? currency(item.last_close, item.market) : "—"}
                        </div>
                        {item.change != null && (
                          <div className={`text-xs font-bold font-mono ${isUp ? "text-emerald-400" : "text-rose-400"}`}>
                            {isUp ? "▲ +" : "▼ "}{Math.abs(item.change).toFixed(2)} ({isUp ? "+" : ""}{item.change_pct?.toFixed(2)}%)
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center justify-between pt-1">
                      <span className="text-[11px] text-zinc-500">As-of: {shortDate(item.as_of)}</span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => navigate(`/stocks/${item.ticker}?market=${encodeURIComponent(item.market || "NSE")}`)}
                          className="rounded-lg border border-[#282D36] bg-[#171A20] px-3 py-1 text-xs font-semibold text-zinc-200"
                        >
                          Research
                        </button>
                        <button
                          type="button"
                          onClick={() => handleRemove(item.ticker)}
                          className="rounded-lg p-1 text-zinc-500 hover:text-rose-400"
                        >
                          <Icon name="trash" size={16} />
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
