import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { SearchHit, WatchItem, WatchlistSheetsResponse } from "../api/types";
import Icon from "../components/Icon";
import { currency, shortDate } from "../lib/format";

export default function WatchlistPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<WatchItem[]>([]);
  const [sheets, setSheets] = useState<string[]>(["Sheet 1"]);
  const [activeSheet, setActiveSheet] = useState<string>("Sheet 1");
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Add stock state
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [searching, setSearching] = useState(false);

  // Sheet creation & rename state
  const [isAddingSheet, setIsAddingSheet] = useState(false);
  const [newSheetName, setNewSheetName] = useState("");
  const [editingSheet, setEditingSheet] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");

  const loadSheetsAndItems = useCallback(async (targetSheet?: string) => {
    try {
      setLoading(true);
      const sheetsRes: WatchlistSheetsResponse = await api.getWatchlistSheets();
      setSheets(sheetsRes.sheets);
      setCounts(sheetsRes.counts);
      const currentActive = targetSheet || sheetsRes.active || sheetsRes.sheets[0] || "Sheet 1";
      setActiveSheet(currentActive);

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
    loadSheetsAndItems();
  }, [loadSheetsAndItems]);

  const switchSheet = async (sheetName: string) => {
    if (sheetName === activeSheet) return;
    try {
      setActiveSheet(sheetName);
      setLoading(true);
      setError(null);
      await api.setActiveWatchlistSheet(sheetName).catch(() => {});
      const data = await api.watchlist(sheetName);
      setItems(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to switch to ${sheetName}`);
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
      await api.watch(ticker, activeSheet);
      setSuccess(`Added ${ticker} to ${activeSheet}`);
      setQuery("");
      setHits([]);
      await loadSheetsAndItems(activeSheet);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to add ${ticker}`);
    }
  }

  async function handleRemove(ticker: string) {
    try {
      setError(null);
      await api.unwatch(ticker, activeSheet);
      setSuccess(`Removed ${ticker} from ${activeSheet}`);
      await loadSheetsAndItems(activeSheet);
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

  async function handleCreateSheet(e: FormEvent) {
    e.preventDefault();
    const name = newSheetName.trim() || `Sheet ${sheets.length + 1}`;
    try {
      setError(null);
      const res = await api.createWatchlistSheet(name);
      setSheets(res.sheets);
      setActiveSheet(res.active);
      setCounts(res.counts);
      setIsAddingSheet(false);
      setNewSheetName("");
      setSuccess(`Created sheet "${name}"`);
      const data = await api.watchlist(res.active);
      setItems(data);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to create sheet`);
    }
  }

  async function handleRenameSubmit(oldName: string) {
    const nextName = renameValue.trim();
    if (!nextName || nextName === oldName) {
      setEditingSheet(null);
      return;
    }
    try {
      setError(null);
      const res = await api.renameWatchlistSheet(oldName, nextName);
      setSheets(res.sheets);
      setActiveSheet(res.active);
      setCounts(res.counts);
      setEditingSheet(null);
      setSuccess(`Renamed sheet to "${nextName}"`);
      const data = await api.watchlist(res.active);
      setItems(data);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to rename sheet`);
    }
  }

  async function handleDeleteSheet(sheetName: string, e: React.MouseEvent) {
    e.stopPropagation();
    if (sheets.length <= 1) {
      setError("Cannot delete the only watchlist sheet.");
      return;
    }
    if (!window.confirm(`Are you sure you want to delete sheet "${sheetName}"?`)) {
      return;
    }
    try {
      setError(null);
      const res = await api.deleteWatchlistSheet(sheetName);
      setSheets(res.sheets);
      setActiveSheet(res.active);
      setCounts(res.counts);
      setSuccess(`Deleted sheet "${sheetName}"`);
      const data = await api.watchlist(res.active);
      setItems(data);
      setTimeout(() => setSuccess(null), 3000);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Failed to delete sheet`);
    }
  }

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-navy-900">My Watchlists</h1>
          <p className="text-sm text-slate-500">
            Organize equities across sheets just like spreadsheet tabs. Daily market data as of the last completed session.
          </p>
        </div>
        <div className="text-xs text-slate-500">
          Showing <span className="font-semibold text-navy-900">{items.length}</span> stocks in <span className="font-semibold text-primary">{activeSheet}</span> ({sheets.length} {sheets.length === 1 ? "sheet" : "sheets"} total)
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
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
            Add Stock to <span className="text-primary font-bold">{activeSheet}</span>
          </h2>
          <span className="text-xs text-slate-400">
            Adding to current active sheet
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
                placeholder={`Search stock by ticker or name to add to ${activeSheet} (e.g. INFY, TCS)...`}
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
                Add to {activeSheet}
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
                      <span className="text-xs font-medium text-slate-400">In {activeSheet}</span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => handleAdd(hit.ticker)}
                        className="rounded-lg bg-primary/10 px-3 py-1 text-xs font-semibold text-primary hover:bg-primary hover:text-white transition"
                      >
                        + Add to {activeSheet}
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </form>
      </div>

      {/* Watchlist Container with Google Sheets-Style Tabs */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-card overflow-hidden">
        {/* Table Content */}
        {loading ? (
          <div className="p-12 text-center text-sm text-slate-500 animate-pulse">
            Loading {activeSheet}...
          </div>
        ) : items.length === 0 ? (
          <div className="p-12 text-center">
            <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-slate-100 text-slate-400">
              <Icon name="watchlist" size={24} />
            </div>
            <h3 className="text-base font-semibold text-navy-900">{activeSheet} is empty</h3>
            <p className="mt-1 text-sm text-slate-500">
              Search and add stocks above to start tracking prices in <span className="font-semibold">{activeSheet}</span>.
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
                            title={`Remove from ${activeSheet}`}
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

        {/* Spreadsheet Sheet Tab Bar (Google Sheets style) */}
        <div className="flex items-center border-t border-slate-200 bg-slate-100/90 px-3 py-2 overflow-x-auto">
          <div className="flex items-center gap-1.5">
            {sheets.map((sheetName) => {
              const isActive = sheetName === activeSheet;
              const count = counts[sheetName] ?? 0;
              const isEditing = editingSheet === sheetName;

              if (isEditing) {
                return (
                  <form
                    key={sheetName}
                    onSubmit={(e) => {
                      e.preventDefault();
                      handleRenameSubmit(sheetName);
                    }}
                    className="flex items-center"
                  >
                    <input
                      type="text"
                      autoFocus
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      onBlur={() => handleRenameSubmit(sheetName)}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") setEditingSheet(null);
                      }}
                      className="h-8 rounded-lg border border-primary bg-white px-2.5 text-xs font-bold text-slate-900 shadow-sm outline-none"
                    />
                  </form>
                );
              }

              return (
                <div
                  key={sheetName}
                  onClick={() => switchSheet(sheetName)}
                  onDoubleClick={() => {
                    setEditingSheet(sheetName);
                    setRenameValue(sheetName);
                  }}
                  title="Click to switch, double-click to rename"
                  className={`group relative flex cursor-pointer items-center gap-2 rounded-t-lg border-t-2 px-3.5 py-1.5 text-xs font-semibold transition select-none ${
                    isActive
                      ? "border-primary bg-white text-navy-900 shadow-sm"
                      : "border-transparent bg-slate-200/70 text-slate-600 hover:bg-slate-200 hover:text-slate-900"
                  }`}
                >
                  <span className="text-[13px] opacity-70">📑</span>
                  <span>{sheetName}</span>
                  <span
                    className={`rounded-full px-1.5 py-0.2 text-[10px] font-bold ${
                      isActive
                        ? "bg-primary/10 text-primary"
                        : "bg-slate-300/60 text-slate-600"
                    }`}
                  >
                    {count}
                  </span>

                  {/* Rename button on hover */}
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setEditingSheet(sheetName);
                      setRenameValue(sheetName);
                    }}
                    title="Rename sheet"
                    className="hidden size-4 items-center justify-center rounded text-slate-400 hover:text-primary group-hover:flex"
                  >
                    ✎
                  </button>

                  {/* Delete button (if more than 1 sheet) */}
                  {sheets.length > 1 && (
                    <button
                      type="button"
                      onClick={(e) => handleDeleteSheet(sheetName, e)}
                      title={`Delete ${sheetName}`}
                      className="hidden size-4 items-center justify-center rounded text-slate-400 hover:bg-red-50 hover:text-red-600 group-hover:flex"
                    >
                      ×
                    </button>
                  )}
                </div>
              );
            })}

            {/* Add New Sheet Button / Inline Input */}
            {isAddingSheet ? (
              <form onSubmit={handleCreateSheet} className="flex items-center gap-1 pl-1">
                <input
                  type="text"
                  autoFocus
                  value={newSheetName}
                  placeholder={`Sheet ${sheets.length + 1}`}
                  onChange={(e) => setNewSheetName(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") {
                      setIsAddingSheet(false);
                      setNewSheetName("");
                    }
                  }}
                  className="h-8 w-28 rounded-lg border border-primary bg-white px-2.5 text-xs font-medium text-slate-900 shadow-sm outline-none"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-primary px-2.5 py-1 text-xs font-semibold text-white shadow-sm hover:bg-primary-hover"
                >
                  Add
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setIsAddingSheet(false);
                    setNewSheetName("");
                  }}
                  className="rounded-lg px-1.5 py-1 text-xs text-slate-400 hover:text-slate-600"
                >
                  ✕
                </button>
              </form>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setIsAddingSheet(true);
                  setNewSheetName(`Sheet ${sheets.length + 1}`);
                }}
                title="Add new sheet (Watchlist tab)"
                className="flex items-center gap-1 rounded-lg border border-dashed border-slate-300 bg-white/60 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:border-primary hover:bg-white hover:text-primary transition shadow-sm ml-1"
              >
                <span className="text-sm font-bold leading-none">+</span>
                <span>New Sheet</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
