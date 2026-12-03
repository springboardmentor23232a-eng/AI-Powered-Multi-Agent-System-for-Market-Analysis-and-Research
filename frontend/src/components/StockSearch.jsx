import React, { useState, useEffect } from 'react';
import { Search, Lightbulb, Plus, Check, Loader2, Sparkles, AlertTriangle, X, Activity } from 'lucide-react';
import { stockService, dashboardService } from '../services/api';

const QUICK_SUGGESTIONS = [
  {
    ticker: 'AAPL',
    name: 'Apple Inc.',
    market: 'NASDAQ',
    exchange: 'NASDAQ (US)',
    currency: 'USD',
    currency_symbol: '$',
    is_us_market: true,
  },
  {
    ticker: 'MSFT',
    name: 'Microsoft Corporation',
    market: 'NASDAQ',
    exchange: 'NASDAQ (US)',
    currency: 'USD',
    currency_symbol: '$',
    is_us_market: true,
  },
  {
    ticker: 'TSLA',
    name: 'Tesla, Inc.',
    market: 'NASDAQ',
    exchange: 'NASDAQ (US)',
    currency: 'USD',
    currency_symbol: '$',
    is_us_market: true,
  },
  {
    ticker: 'AMZN',
    name: 'Amazon.com Inc.',
    market: 'NASDAQ',
    exchange: 'NASDAQ (US)',
    currency: 'USD',
    currency_symbol: '$',
    is_us_market: true,
  },
  {
    ticker: 'GOOGL',
    name: 'Alphabet Inc. (Google)',
    market: 'NASDAQ',
    exchange: 'NASDAQ (US)',
    currency: 'USD',
    currency_symbol: '$',
    is_us_market: true,
  },
  {
    ticker: 'NVDA',
    name: 'NVIDIA Corporation',
    market: 'NASDAQ',
    exchange: 'NASDAQ (US)',
    currency: 'USD',
    currency_symbol: '$',
    is_us_market: true,
  },
  {
    ticker: 'META',
    name: 'Meta Platforms Inc.',
    market: 'NASDAQ',
    exchange: 'NASDAQ (US)',
    currency: 'USD',
    currency_symbol: '$',
    is_us_market: true,
  },
  {
    ticker: 'RELIANCE.NS',
    name: 'Reliance Industries Limited',
    market: 'NSE',
    exchange: 'NSE (India)',
    currency: 'INR',
    currency_symbol: '₹',
    is_us_market: false,
  },
  {
    ticker: 'TCS.NS',
    name: 'Tata Consultancy Services Limited',
    market: 'NSE',
    exchange: 'NSE (India)',
    currency: 'INR',
    currency_symbol: '₹',
    is_us_market: false,
  },
  {
    ticker: 'INFY.NS',
    name: 'Infosys Limited',
    market: 'NSE',
    exchange: 'NSE (India)',
    currency: 'INR',
    currency_symbol: '₹',
    is_us_market: false,
  },
  {
    ticker: 'HDFCBANK.NS',
    name: 'HDFC Bank Limited',
    market: 'NSE',
    exchange: 'NSE (India)',
    currency: 'INR',
    currency_symbol: '₹',
    is_us_market: false,
  },
  {
    ticker: 'ICICIBANK.NS',
    name: 'ICICI Bank Limited',
    market: 'NSE',
    exchange: 'NSE (India)',
    currency: 'INR',
    currency_symbol: '₹',
    is_us_market: false,
  },
  {
    ticker: 'WIPRO.NS',
    name: 'Wipro Limited',
    market: 'NSE',
    exchange: 'NSE (India)',
    currency: 'INR',
    currency_symbol: '₹',
    is_us_market: false,
  },
];

export const StockSearch = ({ onWatchlistUpdated, onStartResearch, onSelectStock, watchlists: propWatchlists = [] }) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [addedMap, setAddedMap] = useState({});
  const [pendingUsAction, setPendingUsAction] = useState(null); // { type: 'research'|'watchlist'|'analytics', item, watchlistId? }
  const [watchlistMenuTicker, setWatchlistMenuTicker] = useState(null);
  const [localWatchlists, setLocalWatchlists] = useState([]);

  const availableWatchlists = propWatchlists.length > 0 ? propWatchlists : localWatchlists;

  useEffect(() => {
    if (propWatchlists.length === 0) {
      dashboardService.getWatchlists()
        .then((lists) => setLocalWatchlists(lists || []))
        .catch(() => {});
    }
  }, [propWatchlists]);

  // Instant live search as-you-type (suggests Apple when typing "app")
  useEffect(() => {
    const q = searchTerm.trim().toLowerCase();
    if (!q) {
      setResults([]);
      setHasSearched(false);
      return;
    }

    setHasSearched(true);

    // Instant local matches for 0ms immediate response
    const localMatches = QUICK_SUGGESTIONS.filter(
      (s) =>
        s.ticker.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q)
    );
    if (localMatches.length > 0) {
      setResults(localMatches);
    }

    // Debounced live API fetch for full catalog coverage
    const timer = setTimeout(async () => {
      try {
        setLoading(true);
        const res = await stockService.search(q);
        if (res.results && res.results.length > 0) {
          const combined = [...res.results];
          localMatches.forEach((lm) => {
            if (!combined.some((c) => c.ticker === lm.ticker)) {
              combined.push(lm);
            }
          });
          setResults(combined);
        } else if (localMatches.length === 0) {
          setResults([]);
        }
      } catch (e) {
        console.error('Auto-suggest error:', e);
      } finally {
        setLoading(false);
      }
    }, 200);

    return () => clearTimeout(timer);
  }, [searchTerm]);

  const handleSearch = async (termToSearch = searchTerm) => {
    const query = termToSearch.trim();
    if (!query) return;

    try {
      setLoading(true);
      setHasSearched(true);
      const res = await stockService.search(query);
      const found = res.results || [];
      setResults(found);
      if (found.length > 0 && onSelectStock) {
        if (!found[0].is_us_market && found[0].currency !== 'USD') {
          onSelectStock(found[0].ticker);
        }
      }
    } catch (err) {
      console.error('Stock search error:', err);
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleSearch();
    }
  };

  const handleExampleClick = (example) => {
    const sym = example.includes('(') ? example.split('(')[1].replace(')', '') : example;
    setSearchTerm(sym);
    handleSearch(sym);
    if (onSelectStock) {
      onSelectStock(sym);
    }
  };

  const executeAddToWatchlist = async (ticker, watchlistId = null) => {
    try {
      await dashboardService.addToWatchlist(ticker, watchlistId);
      setAddedMap((prev) => ({ ...prev, [ticker]: true }));
      setWatchlistMenuTicker(null);
      if (onWatchlistUpdated) {
        onWatchlistUpdated(watchlistId);
      }
    } catch (err) {
      console.error('Failed to add to watchlist:', err);
    }
  };

  const handleSelectWatchlistOption = (item, watchlistId) => {
    setWatchlistMenuTicker(null);
    if (item.is_us_market || item.currency === 'USD') {
      setPendingUsAction({ type: 'watchlist', item, watchlistId });
    } else {
      executeAddToWatchlist(item.ticker, watchlistId);
    }
  };

  const handleWatchlistClick = (item) => {
    setWatchlistMenuTicker((prev) => (prev === item.ticker ? null : item.ticker));
  };

  const handleAnalyticsClick = (item) => {
    if (item.is_us_market || item.currency === 'USD') {
      setPendingUsAction({ type: 'analytics', item });
    } else if (onSelectStock) {
      onSelectStock(item.ticker);
    }
  };

  const handleResearchClick = (item) => {
    if (item.is_us_market || item.currency === 'USD') {
      setPendingUsAction({ type: 'research', item });
    } else if (onStartResearch) {
      onStartResearch(item.ticker, item.name, item.market);
    }
  };

  const handleConfirmUsAction = () => {
    if (!pendingUsAction) return;
    const { type, item, watchlistId } = pendingUsAction;
    setPendingUsAction(null);
    if (type === 'watchlist') {
      executeAddToWatchlist(item.ticker, watchlistId || null);
    } else if (type === 'research' && onStartResearch) {
      onStartResearch(item.ticker, item.name, item.market);
    } else if (type === 'analytics' && onSelectStock) {
      onSelectStock(item.ticker);
    }
  };

  return (
    <div className="w-full relative">
      {/* Section Header */}
      <div className="flex items-center gap-2 mb-3">
        <Search className="w-5 h-5 text-white" />
        <h2 className="text-xl font-bold text-white tracking-tight">Stock Search</h2>
      </div>

      {/* Search Input Bar + Search Button */}
      <div className="relative flex items-center gap-3">
        <div className="relative flex-1">
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search for companies by name or ticker (e.g. AAPL, RELIANCE, TCS, TSLA)..."
            className="w-full px-4 py-3 pr-10 bg-[#0b0f15] border border-[#1c2533] focus:border-emerald-500/70 rounded-xl text-sm text-white placeholder-slate-500 focus:outline-none transition-colors shadow-inner"
          />
          {searchTerm && (
            <button
              type="button"
              onClick={() => {
                setSearchTerm('');
                setResults([]);
                setHasSearched(false);
              }}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white p-1"
              title="Clear search"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <button
          onClick={() => handleSearch()}
          disabled={loading}
          className="flex items-center gap-2 px-6 py-3 rounded-xl bg-[#00a86b] hover:bg-[#00ba77] text-white font-semibold text-sm transition-all shadow-lg shadow-emerald-900/30 disabled:opacity-60 shrink-0"
        >
          {loading ? (
            <Loader2 className="w-4 h-4 animate-spin" />
          ) : (
            <Search className="w-4 h-4" />
          )}
          <span>Search</span>
        </button>
      </div>

      {/* Examples Row matching Reference Image 2 */}
      <div className="flex items-center flex-wrap gap-1.5 mt-3 text-xs text-slate-400">
        <Lightbulb className="w-3.5 h-3.5 text-amber-400/90 shrink-0 mr-1" />
        <span className="text-slate-400">Verified Tickers:</span>
        {['RELIANCE', 'TCS', 'INFY', 'HDFCBANK', 'Apple (AAPL)', 'Microsoft (MSFT)', 'Tesla (TSLA)'].map((ex, idx, arr) => (
          <React.Fragment key={ex}>
            <button
              onClick={() => handleExampleClick(ex.includes('(') ? ex.split('(')[1].replace(')', '') : ex)}
              className="text-slate-300 hover:text-emerald-400 transition-colors underline-offset-2 hover:underline cursor-pointer"
            >
              {ex}
            </button>
            {idx < arr.length - 1 && <span className="text-slate-600">,</span>}
          </React.Fragment>
        ))}
      </div>

      {/* Search Results Dropdown/Card if active */}
      {hasSearched && (
        <div className="mt-4 p-3 bg-[#0b0f15] border border-[#1c2533] rounded-xl shadow-lg">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-400 px-2 py-1 uppercase tracking-wider">
            <span>Search Results ({results.length})</span>
          </div>
          {results.length === 0 ? (
            <p className="text-xs text-slate-500 px-2 py-2">
              No matching tickers found. Try searching by company name or symbol.
            </p>
          ) : (
            <div className="divide-y divide-[#161d28] mt-1">
              {results.map((item) => (
                <div
                  key={item.ticker}
                  className="flex items-center justify-between py-3 px-3 hover:bg-[#111722] rounded-lg transition-colors gap-3"
                >
                  <div
                    onClick={() => handleAnalyticsClick(item)}
                    className="min-w-0 flex-1 cursor-pointer group"
                    title="Click to view Market Analytics & Financial Intelligence"
                  >
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-bold text-white text-sm group-hover:text-emerald-400 transition-colors">
                        {item.ticker}
                      </span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#18212e] text-slate-300 border border-[#243144]">
                        {item.exchange || item.market}
                      </span>

                      {/* US Market Alert Badge */}
                      {item.is_us_market ? (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-300 border border-amber-500/30 flex items-center gap-1 font-semibold">
                          <AlertTriangle className="w-2.5 h-2.5" />
                          <span>USD ($)</span>
                        </span>
                      ) : (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-300 border border-emerald-500/30 font-medium">
                          INR (₹)
                        </span>
                      )}

                      {/* Real Price Display */}
                      {item.current_price != null && (
                        <span className="text-xs font-semibold text-white ml-auto sm:ml-2">
                          {item.currency_symbol || '$'}{item.current_price.toLocaleString()}
                        </span>
                      )}

                      {item.change_percent != null && (
                        <span className={`text-[11px] font-medium ${item.change_percent >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {item.change_percent >= 0 ? '+' : ''}{item.change_percent}%
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-400 mt-1 truncate group-hover:text-slate-200 transition-colors">
                      {item.name}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {/* Launch Research button */}
                    {onStartResearch && (
                      <button
                        onClick={() => handleResearchClick(item)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/40 transition-all shadow-sm"
                        title="Start Multi-Agent Research"
                      >
                        <Sparkles className="w-3.5 h-3.5 text-emerald-400" />
                        <span>Research</span>
                      </button>
                    )}

                    {/* Add to Watchlist dropdown button */}
                    <div className="relative">
                      <button
                        type="button"
                        onClick={() => handleWatchlistClick(item)}
                        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                          addedMap[item.ticker]
                            ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/40'
                            : 'bg-[#151c27] hover:bg-[#1d2737] text-slate-200 border border-[#222e40] hover:border-slate-500'
                        }`}
                      >
                        {addedMap[item.ticker] ? (
                          <>
                            <Check className="w-3.5 h-3.5" />
                            <span>Saved</span>
                          </>
                        ) : (
                          <>
                            <Plus className="w-3.5 h-3.5" />
                            <span>Watchlist ▾</span>
                          </>
                        )}
                      </button>

                      {watchlistMenuTicker === item.ticker && (
                        <div className="absolute right-0 mt-1.5 w-52 bg-[#0b0f15] border border-[#232f42] rounded-xl shadow-2xl z-50 overflow-hidden">
                          <div className="px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 border-b border-[#1c2533]">
                            Add to Watchlist
                          </div>
                          {availableWatchlists.length === 0 ? (
                            <button
                              type="button"
                              onClick={() => handleSelectWatchlistOption(item, null)}
                              className="w-full text-left px-3 py-2 text-xs text-slate-200 hover:bg-[#151c27] transition-colors"
                            >
                              Default Watchlist
                            </button>
                          ) : (
                            availableWatchlists.map((wl) => (
                              <button
                                key={wl.watchlist_id}
                                type="button"
                                onClick={() => handleSelectWatchlistOption(item, wl.watchlist_id)}
                                className="w-full text-left px-3 py-2 text-xs text-slate-200 hover:bg-[#151c27] flex items-center justify-between border-b border-[#1c2533]/50 last:border-0 transition-colors"
                              >
                                <span className="truncate">{wl.name}</span>
                                <span className="text-[10px] text-slate-500">{wl.stock_count ?? 0}</span>
                              </button>
                            ))
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* US Market Confirmation Alert Modal */}
      {pendingUsAction && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/85 backdrop-blur-sm animate-fade-in">
          <div className="w-full max-w-md bg-[#0b0f15] border border-amber-500/40 rounded-2xl p-6 shadow-2xl relative space-y-4">
            <button
              onClick={() => setPendingUsAction(null)}
              className="absolute top-4 right-4 text-slate-400 hover:text-white"
            >
              <X className="w-4 h-4" />
            </button>

            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-400 shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">US Market Currency Notice</h3>
                <p className="text-xs text-amber-300/90 font-medium">{pendingUsAction.item.name} ({pendingUsAction.item.ticker})</p>
              </div>
            </div>

            <div className="p-3.5 bg-amber-950/20 border border-amber-900/40 rounded-xl text-xs text-slate-300 leading-relaxed space-y-2">
              <p>
                ⚠️ <strong>Currency Notice:</strong> This stock is listed on a US exchange (<strong>{pendingUsAction.item.exchange || 'NASDAQ/NYSE'}</strong>) and priced strictly in <strong>US Dollars ($ USD)</strong>.
              </p>
              <p className="text-amber-200">
                All valuation multiples, historical prices, and agent metrics will be processed in USD ($) rather than Indian Rupees (₹ INR).
              </p>
              <p className="font-semibold text-white pt-1">
                Are you sure you want to proceed with this US stock {pendingUsAction.type === 'research' ? 'research' : 'watchlist item'}?
              </p>
            </div>

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                onClick={() => setPendingUsAction(null)}
                className="px-4 py-2 rounded-lg text-xs font-medium text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmUsAction}
                className="px-5 py-2 rounded-lg text-xs font-semibold text-black bg-amber-400 hover:bg-amber-300 transition-all shadow-md shadow-amber-900/30"
              >
                Yes, I am Sure (Proceed in USD)
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default StockSearch;
