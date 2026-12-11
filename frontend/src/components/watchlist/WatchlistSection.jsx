import React, { useMemo, useState } from 'react';
import {
  Bookmark,
  TrendingUp,
  Trash2,
  RefreshCw,
  Star,
  ArrowUp,
  ArrowDown,
  Search,
  Plus,
  SlidersHorizontal,
} from 'lucide-react';
import Spinner from '../ui/Spinner';
import AlertBanner from '../ui/AlertBanner';
import PDFExportButton from '../ui/PDFExportButton';
import CompanyAutocompleteInput from '../ui/CompanyAutocompleteInput';

export default function WatchlistSection({
  watchlist = [],
  loading = false,
  error = null,
  success = null,
  onRefresh,
  onResearch,
  onSelect,
  onAdd,
  onRemove,
  actionLoadingId,
  userKey = 'default',
}) {
  const [removingId, setRemovingId] = useState(null);
  const [newTicker, setNewTicker] = useState('');
  const [localAdding, setLocalAdding] = useState(false);
  const [localError, setLocalError] = useState(null);
  const [query, setQuery] = useState('');
  const [onlyFavorites, setOnlyFavorites] = useState(false);
  const [showColumnsMenu, setShowColumnsMenu] = useState(false);

  const storageKey = `sai_watchlist_prefs_${userKey || 'default'}`;
  const [prefs, setPrefs] = useState(() => {
    try {
      const raw = localStorage.getItem(storageKey);
      const parsed = raw ? JSON.parse(raw) : {};
      return {
        favorites: Array.isArray(parsed.favorites) ? parsed.favorites : [],
        order: Array.isArray(parsed.order) ? parsed.order : [],
        showExchange: parsed.showExchange !== false,
        showDate: parsed.showDate !== false,
      };
    } catch {
      return { favorites: [], order: [], showExchange: true, showDate: true };
    }
  });

  const savePrefs = (next) => {
    setPrefs(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      // Ignore storage quota errors
    }
  };

  const handleResearchClick = (ticker) => {
    const fn = onResearch || onSelect;
    if (typeof fn === 'function') fn(ticker);
  };

  const handleAddSubmit = async (e) => {
    e.preventDefault();
    const clean = newTicker.trim().toUpperCase();
    if (!clean) return;
    setLocalError(null);
    setLocalAdding(true);
    try {
      if (typeof onAdd === 'function') {
        const ok = await onAdd(clean);
        if (ok !== false) setNewTicker('');
      } else {
        const res = await fetch('/api/watchlist', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ ticker: clean }),
        });
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(errData.detail || `Failed to add ${clean}`);
        }
        if (typeof onRefresh === 'function') await onRefresh();
        setNewTicker('');
      }
    } catch (err) {
      setLocalError(err?.message || 'Failed to add ticker.');
    } finally {
      setLocalAdding(false);
    }
  };

  const handleRemoveClick = async (savedStockId, ticker) => {
    setRemovingId(savedStockId);
    try {
      await onRemove?.(savedStockId, ticker);
    } finally {
      setRemovingId(null);
    }
  };

  const toggleFavorite = (ticker) => {
    const exists = prefs.favorites.includes(ticker);
    const favorites = exists
      ? prefs.favorites.filter((t) => t !== ticker)
      : [...prefs.favorites, ticker];
    savePrefs({ ...prefs, favorites });
  };

  const moveItem = (ticker, delta) => {
    const tickers = watchlist.map((i) => i.ticker);
    const ordered = [
      ...prefs.order.filter((t) => tickers.includes(t)),
      ...tickers.filter((t) => !prefs.order.includes(t)),
    ];
    const idx = ordered.indexOf(ticker);
    const target = idx + delta;
    if (idx < 0 || target < 0 || target >= ordered.length) return;
    const copy = [...ordered];
    const [removed] = copy.splice(idx, 1);
    copy.splice(target, 0, removed);
    savePrefs({ ...prefs, order: copy });
  };

  const visibleItems = useMemo(() => {
    const q = query.trim().toUpperCase();
    const orderMap = new Map(prefs.order.map((t, i) => [t, i]));
    return [...watchlist]
      .sort((a, b) => {
        const fa = prefs.favorites.includes(a.ticker) ? 0 : 1;
        const fb = prefs.favorites.includes(b.ticker) ? 0 : 1;
        if (fa !== fb) return fa - fb;
        const oa = orderMap.has(a.ticker) ? orderMap.get(a.ticker) : 9999;
        const ob = orderMap.has(b.ticker) ? orderMap.get(b.ticker) : 9999;
        return oa - ob;
      })
      .filter((item) => {
        if (onlyFavorites && !prefs.favorites.includes(item.ticker)) return false;
        if (q) {
          const matchTicker = (item.ticker || '').toUpperCase().includes(q);
          const matchName = (item.company_name || '').toUpperCase().includes(q);
          return matchTicker || matchName;
        }
        return true;
      });
  }, [watchlist, prefs, query, onlyFavorites]);

  return (
    <section className="neu-card p-5 flex flex-col gap-4">
      {/* ── Section Header ── */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3.5 border-b border-slate-200/80">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl neu-inset text-blue-600">
            <Bookmark className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-bold text-slate-900 tracking-tight">
                Saved Stocks & Watchlist
              </h3>
              <span className="px-2 py-0.5 text-[10px] font-mono font-semibold rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                {watchlist.length} saved
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Per-user watchlist persisted in PostgreSQL with custom ordering & favorites
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <PDFExportButton
            disabled={watchlist.length === 0}
            buildReport={() => ({
              title: 'Saved Stock Watchlist Report',
              sectionName: 'Module 1 — Personalized Watchlist',
              ticker: 'WATCHLIST',
              kpis: [
                { label: 'Total Saved Stocks', value: watchlist.length },
                { label: 'Pinned Favorites', value: prefs.favorites.length },
              ],
              sections: [
                {
                  heading: 'Saved Watchlist Holdings',
                  columns: ['Favorite', 'Ticker', 'Company Name', 'Exchange', 'Saved Date'],
                  rows: visibleItems.map((it) => [
                    prefs.favorites.includes(it.ticker) ? 'Yes' : 'No',
                    it.ticker,
                    it.company_name || it.ticker,
                    it.exchange || 'Unavailable',
                    it.created_at ? new Date(it.created_at).toLocaleDateString() : 'Recent',
                  ]),
                },
              ],
            })}
          />
          <button
            type="button"
            onClick={() => setShowColumnsMenu((v) => !v)}
            className="btn-secondary py-1 px-2.5 text-[11px]"
            title="Customize visible columns"
          >
            <SlidersHorizontal className="h-3 w-3 text-blue-600" />
            <span className="hidden sm:inline">Columns</span>
          </button>
          {typeof onRefresh === 'function' && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="btn-secondary py-1 px-2.5 text-[11px]"
              title="Refresh watchlist from database"
            >
              <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin text-blue-600' : 'text-slate-600'}`} />
              <span className="hidden sm:inline">Refresh</span>
            </button>
          )}
        </div>
      </div>

      {/* ── Column Customization Bar ── */}
      {showColumnsMenu && (
        <div className="flex flex-wrap items-center gap-4 rounded-xl neu-inset px-3.5 py-2 text-xs text-slate-700">
          <span className="font-mono text-[11px] text-slate-500 uppercase">Visible Columns:</span>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={prefs.showExchange}
              onChange={(e) => savePrefs({ ...prefs, showExchange: e.target.checked })}
              className="accent-blue-600"
            />
            <span>Exchange</span>
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input
              type="checkbox"
              checked={prefs.showDate}
              onChange={(e) => savePrefs({ ...prefs, showDate: e.target.checked })}
              className="accent-blue-600"
            />
            <span>Saved Date</span>
          </label>
        </div>
      )}

      {/* ── Add Ticker + Search & Favorite Filter ── */}
      <div className="flex flex-col sm:flex-row gap-2">
        <form onSubmit={handleAddSubmit} className="flex items-center gap-1.5">
          <CompanyAutocompleteInput
            value={newTicker}
            onChange={setNewTicker}
            onSelect={(item) => {
              setNewTicker(item.ticker);
            }}
            placeholder="Add company or ticker (e.g. NVIDIA)"
            ariaLabel="Add ticker to watchlist"
            inputClassName="input-base py-1.5 px-3 text-xs w-44 sm:w-52 font-mono"
          />
          <button
            type="submit"
            disabled={localAdding || !newTicker.trim()}
            className="btn-primary py-1.5 px-3 text-xs"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>{localAdding ? 'Adding...' : 'Add'}</span>
          </button>
        </form>

        <div className="flex flex-1 items-center gap-2">
          <div className="relative flex-1 min-w-[140px]">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search saved stocks..."
              aria-label="Search saved stocks"
              className="input-base py-1.5 pl-8 text-xs"
            />
          </div>
          <button
            type="button"
            onClick={() => setOnlyFavorites((v) => !v)}
            className={`btn-secondary py-1.5 px-3 text-xs ${
              onlyFavorites ? 'border-amber-400/60 bg-amber-500/15 text-amber-300' : ''
            }`}
          >
            <Star className={`h-3.5 w-3.5 ${onlyFavorites ? 'fill-amber-400 text-amber-400' : ''}`} />
            <span>Favorites</span>
          </button>
        </div>
      </div>

      {(error || localError) && <AlertBanner message={localError || error} variant="error" />}
      {success && <AlertBanner message={success} variant="success" />}

      {/* ── Loading State ── */}
      {loading && watchlist.length === 0 && (
        <div className="flex items-center justify-center py-10">
          <div className="flex flex-col items-center gap-2">
            <Spinner className="h-5 w-5 text-cyan-400" />
            <span className="text-xs text-slate-400">Loading saved stocks…</span>
          </div>
        </div>
      )}

      {/* ── Empty State ── */}
      {!loading && visibleItems.length === 0 && (
        <div className="text-center py-8 px-4 border border-dashed border-slate-700/70 rounded-xl bg-slate-900/30">
          <Bookmark className="h-7 w-7 text-slate-500 mx-auto mb-2 opacity-60" />
          <h4 className="text-xs font-semibold text-slate-300">
            {watchlist.length === 0 ? 'Your Watchlist is Empty' : 'No Matching Watchlist Stocks'}
          </h4>
          <p className="text-[11px] text-slate-400 mt-0.5 max-w-xs mx-auto">
            {watchlist.length === 0
              ? 'Add a ticker above or search for a stock to monitor companies here.'
              : 'Try clearing your search or favorites filter.'}
          </p>
        </div>
      )}

      {/* ── Watchlist Table ── */}
      {visibleItems.length > 0 && (
        <div className="overflow-x-auto rounded-2xl neu-inset p-1">
          <table className="w-full text-left text-xs font-mono">
            <thead className="text-slate-500 text-[10px] uppercase tracking-wider border-b border-slate-200/80">
              <tr>
                <th className="py-2.5 px-2.5 w-8">Fav</th>
                <th className="py-2.5 px-3">Ticker</th>
                <th className="py-2.5 px-3">Company Name</th>
                {prefs.showExchange && <th className="py-2.5 px-3 hidden sm:table-cell">Exchange</th>}
                {prefs.showDate && <th className="py-2.5 px-3 hidden md:table-cell">Saved Date</th>}
                <th className="py-2.5 px-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200/70 text-slate-800">
              {visibleItems.map((item) => {
                const isBusy = removingId === item.saved_stock_id || actionLoadingId === item.ticker;
                const isFav = prefs.favorites.includes(item.ticker);

                return (
                  <tr key={item.saved_stock_id || item.ticker} className="hover:bg-white/60 transition-colors group">
                    <td className="py-2.5 px-2.5">
                      <button
                        type="button"
                        onClick={() => toggleFavorite(item.ticker)}
                        title={isFav ? 'Unpin favorite' : 'Pin as favorite'}
                        aria-label={`Favorite ${item.ticker}`}
                        className="p-1 text-slate-400 hover:text-amber-500 transition-colors"
                      >
                        <Star className={`h-3.5 w-3.5 ${isFav ? 'fill-amber-400 text-amber-500' : ''}`} />
                      </button>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="font-mono text-xs font-bold text-blue-700 bg-blue-50 px-2 py-0.5 rounded-lg border border-blue-200">
                        {item.ticker}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-sans font-medium text-slate-800 max-w-[160px] truncate" title={item.company_name || item.ticker}>
                      {item.company_name || item.ticker}
                    </td>
                    {prefs.showExchange && (
                      <td className="py-2.5 px-3 hidden sm:table-cell">
                        {item.exchange ? (
                          <span className="text-[10px] font-semibold text-teal-700 uppercase bg-teal-50 px-1.5 py-0.5 rounded border border-teal-200">
                            {item.exchange}
                          </span>
                        ) : (
                          <span className="text-slate-400 text-[11px]">—</span>
                        )}
                      </td>
                    )}
                    {prefs.showDate && (
                      <td className="py-2.5 px-3 text-slate-500 text-[11px] hidden md:table-cell">
                        {item.created_at ? new Date(item.created_at).toLocaleDateString() : 'Recent'}
                      </td>
                    )}
                    <td className="py-2.5 px-3 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          type="button"
                          onClick={() => moveItem(item.ticker, -1)}
                          title="Move up"
                          aria-label={`Move ${item.ticker} up`}
                          className="p-1 rounded text-slate-500 hover:text-blue-600 hover:bg-white/80"
                        >
                          <ArrowUp className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => moveItem(item.ticker, 1)}
                          title="Move down"
                          aria-label={`Move ${item.ticker} down`}
                          className="p-1 rounded text-slate-500 hover:text-blue-600 hover:bg-white/80"
                        >
                          <ArrowDown className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleResearchClick(item.ticker)}
                          disabled={isBusy}
                          className="btn-primary py-1 px-2.5 text-[11px] flex items-center gap-1"
                          title={`Research ${item.ticker}`}
                        >
                          {actionLoadingId === item.ticker ? (
                            <Spinner className="h-3 w-3" />
                          ) : (
                            <TrendingUp className="h-3 w-3" />
                          )}
                          <span>Research</span>
                        </button>

                        <button
                          type="button"
                          onClick={() => handleRemoveClick(item.saved_stock_id, item.ticker)}
                          disabled={isBusy}
                          title={`Remove ${item.ticker}`}
                          className="p-1 rounded-lg text-slate-500 hover:text-red-600 hover:bg-red-50 transition-colors"
                          aria-label={`Remove ${item.ticker}`}
                        >
                          {removingId === item.saved_stock_id ? (
                            <Spinner className="h-3 w-3 text-red-600" />
                          ) : (
                            <Trash2 className="h-3 w-3" />
                          )}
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
    </section>
  );
}
