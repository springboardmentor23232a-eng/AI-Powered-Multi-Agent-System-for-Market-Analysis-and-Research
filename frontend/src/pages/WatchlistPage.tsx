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
      setError(err instanceof ApiError ? err.message : `Failed to switch to ${name}`);
    } finally {
      setLoading(false);
    }
  };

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
      await api.watch(ticker, activeWatchlist);
      setSuccess(`Added ${ticker} to ${activeWatchlist}`);
      setQuery("");
      setHits([]);
      await loadWatchlistsAndItems(activeWatchlist);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to add ${ticker}`);
    }
  }

  async function handleRemove(ticker: string) {
    try {
      setError(null);
      await api.unwatch(ticker, activeWatchlist);
      setSuccess(`Removed ${ticker} from ${activeWatchlist}`);
      await loadWatchlistsAndItems(activeWatchlist);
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

  async function handleCreateWatchlist(e: FormEvent) {
    e.preventDefault();
    const name = newWatchlistName.trim() || `Watchlist ${watchlists.length + 1}`;
    try {
      setError(null);
      const res = await api.createWatchlistSheet(name);
      setWatchlists(res.sheets);
      setActiveWatchlist(res.active);
      setCounts(res.counts);
      setIsAddingWatchlist(false);
      setNewWatchlistName("");
      setSuccess(`Created "${name}"`);
      const data = await api.watchlist(res.active);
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
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">Watchlists</h1>
          <p className="text-sm text-slate-500">
            Monitor multiple custom watchlists with real-time session closes and instant research access.
          </p>
        </div>
        <div className="text-xs text-slate-500">
          Tracking <span className="font-semibold text-navy-900">{items.length}</span> stocks in <span className="font-semibold text-primary">{activeWatchlist}</span> ({watchlists.length} {watchlists.length === 1 ? "list" : "lists"} total)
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

      {/* Trading Platform Watchlist Tabs Bar */}
      <div className="flex items-center gap-2 overflow-x-auto rounded-2xl border border-slate-200 bg-slate-50/80 p-2 shadow-sm">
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
                    className="h-9 rounded-xl border-2 border-primary bg-white px-3 text-xs font-bold text-navy-900 shadow-sm outline-none"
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
                className={`group flex cursor-pointer items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold transition select-none ${
                  isActive
                    ? "bg-navy-900 text-white shadow-md shadow-navy-900/20"
                    : "bg-white border border-slate-200/80 text-slate-700 hover:border-slate-300 hover:bg-slate-100/60 hover:text-navy-900"
                }`}
              >
                <span>{name}</span>
                <span
                  className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                    isActive
                      ? "bg-white/20 text-white"
                      : "bg-slate-100 text-slate-600 group-hover:bg-slate-200"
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
                  className={`hidden size-4 items-center justify-center rounded text-[11px] opacity-75 hover:opacity-100 group-hover:flex ${
                    isActive ? "text-slate-300 hover:text-white" : "text-slate-400 hover:text-primary"
                  }`}
                >
                  ✎
                </button>

                {/* Inline Delete Button (if more than 1 watchlist) */}
                {watchlists.length > 1 && (
                  <button
                    type="button"
                    onClick={(e) => handleDeleteWatchlist(name, e)}
                    title={`Delete ${name}`}
                    className={`hidden size-4 items-center justify-center rounded text-sm font-bold opacity-75 hover:opacity-100 group-hover:flex ${
                      isActive ? "text-slate-300 hover:text-red-300" : "text-slate-400 hover:text-red-600"
                    }`}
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
                className="h-9 w-36 rounded-xl border border-primary bg-white px-3 text-xs font-semibold text-slate-900 shadow-sm outline-none"
              />
              <button
                type="submit"
                className="rounded-xl bg-primary px-3 py-2 text-xs font-bold text-white shadow-sm hover:bg-primary-hover"
              >
                Add
              </button>
              <button
                type="button"
                onClick={() => {
                  setIsAddingWatchlist(false);
                  setNewWatchlistName("");
                }}
                className="rounded-xl px-2 py-2 text-xs font-bold text-slate-400 hover:text-slate-600"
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
              className="flex items-center gap-1.5 rounded-xl border border-dashed border-slate-300 bg-white/70 px-3.5 py-2 text-xs font-bold text-slate-600 hover:border-primary hover:bg-white hover:text-primary transition shadow-sm"
            >
              <span className="text-sm font-bold leading-none">+</span>
              <span>New Watchlist</span>
            </button>
          )}
        </div>
      </div>

      {/* Add Stock Card */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
            Add Stock to <span className="text-primary font-bold">{activeWatchlist}</span>
          </h2>
          <span className="text-xs text-slate-400">
            Adding to selected watchlist
          </span>
        </div>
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
                placeholder={`Search stock by ticker or name to add to ${activeWatchlist} (e.g. INFY, TCS)...`}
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
                Add to {activeWatchlist}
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
                      <span className="text-xs font-medium text-slate-400">In {activeWatchlist}</span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleAdd(hit.ticker)}
                        className="rounded-lg bg-primary/10 px-3 py-1 text-xs font-semibold text-primary hover:bg-primary hover:text-white transition"
                      >
                        + Add to {activeWatchlist}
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
          <div className="p-12 text-center text-sm text-slate-500 animate-pulse">
            Loading {activeWatchlist}...
          </div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center">
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-slate-100 text-slate-400">
              <Icon name="watchlist" size={24} />
            </div>
            <h3 className="text-base font-semibold text-navy-900">{activeWatchlist} is empty</h3>
            <p className="mt-1 text-sm text-slate-500">
              Search and add stocks above to start monitoring prices in <span className="font-semibold text-navy-900">{activeWatchlist}</span>.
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
                            title={`Remove from ${activeWatchlist}`}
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
