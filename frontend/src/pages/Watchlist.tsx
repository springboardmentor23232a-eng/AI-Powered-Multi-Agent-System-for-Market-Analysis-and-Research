import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bookmark, Play, Plus, RefreshCw, Trash2 } from 'lucide-react';
import { extractErrorMessage, preferenceApi, watchlistApi } from '../services/api';
import type { MarketOption, PeriodOption, WatchlistItem } from '../types';
import { coerceMarket, coercePeriod } from '../types';

export const Watchlist: React.FC = () => {
  const navigate = useNavigate();
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [newTicker, setNewTicker] = useState('');
  const [newMarket, setNewMarket] = useState<MarketOption>('US');
  const [preferredPeriod, setPreferredPeriod] = useState<PeriodOption>('1y');
  const [adding, setAdding] = useState(false);

  const loadWatchlist = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await watchlistApi.list(true);
      setItems(res.items);
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to load watchlist.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadWatchlist();
    preferenceApi
      .get()
      .then((prefs) => {
        setNewMarket(coerceMarket(prefs.preferred_market, 'US'));
        setPreferredPeriod(coercePeriod(prefs.preferred_analysis_period, '1y'));
      })
      .catch(() => {
        /* Preference loading is best-effort; the default market remains in place. */
      });
  }, []);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTicker.trim()) return;
    setAdding(true);
    setError(null);
    try {
      await watchlistApi.add(newTicker.trim().toUpperCase(), newMarket);
      setNewTicker('');
      await loadWatchlist();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to add ticker to watchlist.'));
    } finally {
      setAdding(false);
    }
  };

  const handleRemove = async (ticker: string) => {
    try {
      await watchlistApi.remove(ticker);
      setItems((prev) => prev.filter((item) => item.ticker !== ticker));
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to remove ticker.'));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <Bookmark className="w-6 h-6 text-purple-400" />
          <div>
            <h1 className="text-xl font-bold text-white">Saved Watchlist</h1>
            <p className="text-xs text-slate-400">
              Monitor tracked equities across US, NSE, and BSE exchanges
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={loadWatchlist}
          className="flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-medium bg-[#121a2d] hover:bg-slate-800 border border-slate-700 text-slate-200"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh Quotes
        </button>
      </div>

      <form
        onSubmit={handleAdd}
        className="bg-[#121a2d] border border-slate-800 rounded-xl p-4 flex flex-wrap items-end gap-3"
      >
        <div className="flex-1 min-w-[200px]">
          <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
            Add Ticker Symbol
          </label>
          <input
            type="text"
            value={newTicker}
            onChange={(e) => setNewTicker(e.target.value)}
            placeholder="e.g., AAPL, MSFT, RELIANCE.NS"
            className="w-full px-3 py-2 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white"
          />
        </div>
        <div className="w-40">
          <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
            Market
          </label>
          <select
            value={newMarket}
            onChange={(e) => setNewMarket(e.target.value as MarketOption)}
            className="w-full px-3 py-2 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white"
          >
            <option value="US">US</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
          </select>
        </div>
        <button
          type="submit"
          disabled={adding}
          className="flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-semibold bg-blue-600 hover:bg-blue-500 text-white disabled:opacity-50"
        >
          <Plus className="w-4 h-4" />
          {adding ? 'Adding...' : 'Save Stock'}
        </button>
      </form>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-8 text-center text-sm text-slate-400">
          Loading saved watchlist...
        </div>
      ) : items.length === 0 ? (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-8 text-center text-sm text-slate-400">
          No tickers saved yet. Add a ticker above to start tracking.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {items.map((item) => {
            const pct = item.price_change_percent;
            const positive = pct !== null && pct !== undefined && pct >= 0;
            return (
              <div
                key={item.saved_stock_id}
                className="bg-[#121a2d] border border-slate-800 rounded-xl p-4 flex flex-col justify-between gap-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-base text-white">
                        {item.ticker}
                      </span>
                      {item.market && (
                        <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-300">
                          {item.market}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400 mt-0.5">
                      {item.company_name || 'Company profile unavailable'}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono font-semibold text-sm text-white">
                      {item.latest_price !== null && item.latest_price !== undefined
                        ? `${item.currency || ''} ${item.latest_price.toFixed(2)}`
                        : 'Price N/A'}
                    </div>
                    {pct !== null && pct !== undefined && (
                      <div
                        className={`text-xs font-mono ${
                          positive ? 'text-emerald-400' : 'text-red-400'
                        }`}
                      >
                        {positive ? '+' : ''}
                        {pct.toFixed(2)}%
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-between pt-3 border-t border-slate-800/80">
                  <button
                    type="button"
                    onClick={() =>
                      navigate(
                        `/research?ticker=${encodeURIComponent(item.ticker)}&market=${
                          (item.market as MarketOption) || 'US'
                        }&period=${preferredPeriod}&autorun=1`
                      )
                    }
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-blue-600/20 hover:bg-blue-600/30 text-blue-300 border border-blue-500/30"
                  >
                    <Play className="w-3.5 h-3.5" /> Run Research
                  </button>
                  <button
                    type="button"
                    onClick={() => handleRemove(item.ticker)}
                    className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs text-slate-400 hover:text-red-300 hover:bg-red-500/10"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Remove
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
