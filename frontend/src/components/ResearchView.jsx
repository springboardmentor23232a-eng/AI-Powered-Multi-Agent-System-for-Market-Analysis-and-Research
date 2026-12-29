import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  Sparkles,
  Search,
  CheckCircle2,
  Clock,
  AlertTriangle,
  ArrowRight,
  TrendingUp,
  ShieldCheck,
  BarChart2,
  Database,
  LineChart,
  MessageSquareText,
  Layers,
  Loader2,
  Check,
  ChevronDown,
  Globe2,
  Bookmark,
  RotateCw,
  XCircle,
} from 'lucide-react';
import { api } from '../api/client';
import StockLogo from './StockLogo';
import {
  MARKETS,
  US_STOCKS,
  INDIAN_STOCKS,
  ALL_STOCKS,
  QUICK_PICK_INDIAN_TICKERS,
  getStockCurrency,
  formatMoney,
} from '../constants/markets';

export default function ResearchView({
  initialSessionId = null,
  initialTicker = null,
  resetSignal = 0,
  onViewReport,
}) {
  const [selectedMarket, setSelectedMarket] = useState('US'); // 'US' | 'IN'
  const [analysisPeriod, setAnalysisPeriod] = useState('1y'); // '6mo' | '1y' | '2y'
  const [ticker, setTicker] = useState('AAPL');
  const [searchQuery, setSearchQuery] = useState('');
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [activeSession, setActiveSession] = useState(null);
  const [loading, setLoading] = useState(false);
  const [polling, setPolling] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [errorMessage, setErrorMessage] = useState(null);

  // Live Yahoo Finance search & user watchlist state
  const [liveResults, setLiveResults] = useState([]);
  const [searchingLive, setSearchingLive] = useState(false);
  const [watchlist, setWatchlist] = useState([]);
  const [togglingWatchlist, setTogglingWatchlist] = useState(false);

  const pollIntervalRef = useRef(null);
  const dropdownRef = useRef(null);

  // Reset form to initial clean state when "Reset Form" is triggered from header
  useEffect(() => {
    if (!resetSignal) return;
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    setTicker('');
    setSearchQuery('');
    setIsDropdownOpen(false);
    setLiveResults([]);
    setActiveSession(null);
    setPolling(false);
    setLoading(false);
    setRetrying(false);
    setErrorMessage(null);
  }, [resetSignal]);

  // Load saved watchlist & user preferences on mount
  useEffect(() => {
    api.getWatchlist()
      .then((res) => setWatchlist(res?.items || []))
      .catch(() => {});

    api.getPreferences()
      .then((prefs) => {
        if (prefs?.analysis_period) {
          setAnalysisPeriod(prefs.analysis_period);
        }
        if (!initialTicker && !initialSessionId && prefs?.default_market) {
          const m = prefs.default_market === 'IN' ? 'IN' : 'US';
          setSelectedMarket(m);
          setTicker((MARKETS[m] || MARKETS.US).defaultTicker);
        }
      })
      .catch(() => {});
  }, []);

  // Sync pre-selected ticker (e.g. opened from Dashboard Watchlist)
  useEffect(() => {
    if (initialTicker) {
      const clean = initialTicker.trim().toUpperCase();
      setTicker(clean);
      setSearchQuery('');
      setSelectedMarket(clean.endsWith('.NS') || clean.endsWith('.BO') ? 'IN' : 'US');
    }
  }, [initialTicker]);

  // Debounced live stock search via GET /api/stocks/search
  useEffect(() => {
    const q = searchQuery.trim();
    if (!q || q.length < 2) {
      setLiveResults([]);
      setSearchingLive(false);
      return;
    }

    let cancelled = false;
    setSearchingLive(true);
    const timer = setTimeout(async () => {
      try {
        const res = await api.searchStocks(q, selectedMarket, 12);
        if (!cancelled) {
          setLiveResults(res?.results || []);
        }
      } catch {
        if (!cancelled) setLiveResults([]);
      } finally {
        if (!cancelled) setSearchingLive(false);
      }
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [searchQuery, selectedMarket]);

  // Close dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setIsDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // When switching markets, update default selection and persist user preference
  const handleMarketChange = (marketKey) => {
    setSelectedMarket(marketKey);
    const targetMarket = MARKETS[marketKey];
    setTicker(targetMarket.defaultTicker);
    setSearchQuery('');
    setIsDropdownOpen(false);
    setErrorMessage(null);
    api.updatePreferences({ default_market: marketKey }).catch(() => {});
  };

  const handlePeriodChange = (periodKey) => {
    setAnalysisPeriod(periodKey);
    api.updatePreferences({ analysis_period: periodKey }).catch(() => {});
  };

  // Stock list for currently selected market (all 20 Indian or 10 US remain searchable)
  const currentMarketStocks = useMemo(() => {
    return selectedMarket === 'IN' ? INDIAN_STOCKS : US_STOCKS;
  }, [selectedMarket]);

  // Quick Picks show only the 5 popular Indian companies (full 20 remain searchable above)
  const quickPickStocks = useMemo(() => {
    if (selectedMarket === 'IN') {
      const quickSet = new Set(QUICK_PICK_INDIAN_TICKERS);
      return INDIAN_STOCKS.filter((s) => quickSet.has(s.ticker));
    }
    return US_STOCKS;
  }, [selectedMarket]);

  // Autocomplete suggestions combining curated catalog + live Yahoo Finance search
  const filteredSuggestions = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const curatedMatches = !query
      ? currentMarketStocks
      : currentMarketStocks.filter((stock) => {
          const matchTicker = stock.ticker.toLowerCase().includes(query);
          const matchName = stock.name.toLowerCase().includes(query);
          const matchShort = stock.shortName.toLowerCase().includes(query);
          const matchAliases = (stock.aliases || []).some((a) =>
            a.toLowerCase().includes(query)
          );
          return matchTicker || matchName || matchShort || matchAliases;
        });

    if (query.length < 2 || liveResults.length === 0) {
      return curatedMatches;
    }

    const seen = new Set(curatedMatches.map((s) => s.ticker.toUpperCase()));
    const merged = [...curatedMatches];
    for (const item of liveResults) {
      const sym = (item.ticker || '').toUpperCase();
      if (sym && !seen.has(sym)) {
        seen.add(sym);
        merged.push({
          ticker: sym,
          name: item.name || sym,
          shortName: item.name || sym,
          market: item.market || (sym.endsWith('.NS') || sym.endsWith('.BO') ? 'IN' : 'US'),
          exchange: item.exchange || (sym.endsWith('.NS') ? 'NSE' : sym.endsWith('.BO') ? 'BSE' : 'US'),
          sector: item.sector || item.exchange || 'Equities',
          isLive: true,
        });
      }
    }
    return merged;
  }, [currentMarketStocks, searchQuery, liveResults]);

  // Saved watchlist item matching current ticker
  const cleanCurrentTicker = ticker.trim().toUpperCase();
  const savedWatchlistItem = useMemo(() => {
    return watchlist.find((w) => w.ticker?.toUpperCase() === cleanCurrentTicker) || null;
  }, [watchlist, cleanCurrentTicker]);

  const handleToggleWatchlist = async () => {
    if (!cleanCurrentTicker || togglingWatchlist) return;
    if (!/^[A-Z0-9.-]{1,30}$/.test(cleanCurrentTicker)) {
      setErrorMessage('Enter a valid ticker symbol before saving to your watchlist.');
      return;
    }

    setTogglingWatchlist(true);
    try {
      if (savedWatchlistItem) {
        await api.removeFromWatchlist(savedWatchlistItem.id);
        setWatchlist((prev) => prev.filter((w) => w.id !== savedWatchlistItem.id));
      } else {
        const matched =
          filteredSuggestions.find((s) => s.ticker === cleanCurrentTicker) ||
          ALL_STOCKS.find((s) => s.ticker === cleanCurrentTicker);
        const market = cleanCurrentTicker.endsWith('.NS') || cleanCurrentTicker.endsWith('.BO')
          ? 'IN'
          : selectedMarket;
        const created = await api.addToWatchlist(
          cleanCurrentTicker,
          matched?.name || cleanCurrentTicker,
          market
        );
        setWatchlist((prev) => [created, ...prev]);
      }
    } catch (err) {
      setErrorMessage(err.message || 'Could not update watchlist.');
    } finally {
      setTogglingWatchlist(false);
    }
  };

  // Find info of currently selected stock
  const selectedStockInfo = useMemo(() => {
    const clean = ticker.trim().toUpperCase();
    return (
      ALL_STOCKS.find((s) => s.ticker === clean) || {
        ticker: clean,
        name: clean,
        shortName: clean,
        market: clean.endsWith('.NS') || clean.endsWith('.BO') ? 'IN' : 'US',
      }
    );
  }, [ticker]);

  // Load initial session if provided from dashboard/history
  useEffect(() => {
    if (initialSessionId) {
      loadSession(initialSessionId);
    }
    return () => {
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    };
  }, [initialSessionId]);

  const loadSession = async (sessionId) => {
    try {
      const session = await api.getSession(sessionId);
      setActiveSession(session);
      if (session.ticker) {
        setTicker(session.ticker);
        if (session.ticker.endsWith('.NS') || session.ticker.endsWith('.BO')) {
          setSelectedMarket('IN');
        } else {
          setSelectedMarket('US');
        }
      }
      if (session.status === 'PENDING' || session.status === 'IN_PROGRESS') {
        startPolling(sessionId);
      }
    } catch (err) {
      setErrorMessage(err.message || 'Failed to load research session.');
    }
  };

  const startPolling = (sessionId) => {
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    setPolling(true);

    pollIntervalRef.current = setInterval(async () => {
      try {
        const session = await api.getSession(sessionId);

        if (session.status === 'COMPLETED') {
          clearInterval(pollIntervalRef.current);

          // Confirm the report record is persisted before showing View Research Report button
          let verifiedReport = session.report;
          if (!verifiedReport) {
            try {
              verifiedReport = await api.getReport(session.id);
            } catch {
              verifiedReport = null;
            }
          }

          if (verifiedReport) {
            setActiveSession({ ...session, report: verifiedReport });
          } else {
            setActiveSession({
              ...session,
              status: 'FAILED',
              error_message: 'Analysis completed, but the generated research report could not be retrieved.',
            });
          }
          setPolling(false);
          return;
        }

        if (session.status === 'FAILED') {
          clearInterval(pollIntervalRef.current);
          setActiveSession(session);
          setPolling(false);
          return;
        }

        setActiveSession(session);
      } catch (err) {
        clearInterval(pollIntervalRef.current);
        setPolling(false);
        setErrorMessage(err?.message || 'Lost connection while tracking analysis progress.');
      }
    }, 1500);
  };

  const handleStartAnalysis = async (customTicker = null) => {
    if (isInProgress) return;
    const targetTicker = (customTicker || ticker).trim().toUpperCase();

    if (!targetTicker) {
      setErrorMessage('Please enter a valid stock ticker symbol.');
      return;
    }

    if (!/^[A-Z0-9.-]{1,30}$/.test(targetTicker)) {
      setErrorMessage(
        'Invalid ticker format. Please enter 1-30 alphanumeric characters (e.g. AAPL, RELIANCE.NS, TATAMOTORS.NS).'
      );
      return;
    }

    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    setActiveSession(null);
    setErrorMessage(null);
    setLoading(true);
    setIsDropdownOpen(false);

    try {
      // Initiate analysis via POST /api/research/analyze with saved/chosen period
      const session = await api.startAnalysis(targetTicker, false, analysisPeriod);
      setActiveSession(session);
      setLoading(false);
      startPolling(session.id);
    } catch (err) {
      setErrorMessage(err.message || 'Failed to initiate research analysis.');
      setLoading(false);
    }
  };

  const handleRetryActiveSession = async () => {
    if (!activeSession || retrying) return;
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    setErrorMessage(null);
    setRetrying(true);

    try {
      const updated = await api.retrySession(activeSession.id, false);
      setActiveSession({ ...updated, report: null });
      setRetrying(false);
      startPolling(updated.id);
    } catch (err) {
      setErrorMessage(err.message || 'Failed to retry research analysis.');
      setRetrying(false);
    }
  };

  const isCompleted = activeSession?.status === 'COMPLETED' && Boolean(activeSession?.report);
  const isFailed = activeSession?.status === 'FAILED';
  const isInProgress =
    polling ||
    loading ||
    retrying ||
    activeSession?.status === 'IN_PROGRESS' ||
    activeSession?.status === 'PENDING';

  // 5 Specialist Agents specification
  const specialistAgents = [
    {
      id: 'market',
      supervisorKey: 'market_research',
      name: 'Market Research',
      subtitle: 'Price, volume, market trend',
      icon: BarChart2,
      cardBg: 'bg-[#F2FAF4]',
      border: 'border-[#E0F2E4]',
      iconColor: 'text-emerald-700',
    },
    {
      id: 'financial',
      supervisorKey: 'financial_analysis',
      name: 'Financial Valuation',
      subtitle: 'Statements, ROE, P/E, P/B, peers',
      icon: Database,
      cardBg: 'bg-[#F0F6FE]',
      border: 'border-[#D9E8FC]',
      iconColor: 'text-blue-700',
    },
    {
      id: 'technical',
      supervisorKey: 'technical_analysis',
      name: 'Technical Signals',
      subtitle: 'SMA, EMA, Wilder RSI, MACD, vol',
      icon: LineChart,
      cardBg: 'bg-[#F5F3FF]',
      border: 'border-[#E9E5FC]',
      iconColor: 'text-purple-700',
    },
    {
      id: 'sentiment',
      supervisorKey: 'sentiment_analysis',
      name: 'Sentiment Catalysts',
      subtitle: 'News, earnings, M&A, conflicts',
      icon: MessageSquareText,
      cardBg: 'bg-[#FDF8EE]',
      border: 'border-[#FDEECF]',
      iconColor: 'text-amber-700',
    },
    {
      id: 'risk',
      supervisorKey: 'risk_analysis',
      name: 'Risk Severity',
      subtitle: 'Volatility, drawdown, stress test',
      icon: ShieldCheck,
      cardBg: 'bg-[#FDF2F4]',
      border: 'border-[#FCDCE1]',
      iconColor: 'text-rose-700',
    },
    {
      id: 'supervisor',
      supervisorKey: 'supervisor',
      name: 'Supervisor Agent',
      subtitle: 'LangGraph validation & consensus',
      icon: Layers,
      cardBg: 'bg-[#F8FAFC]',
      border: 'border-[#CBD5E1]',
      iconColor: 'text-[#111318]',
    },
  ];

  const activeMarketConfig = MARKETS[selectedMarket] || MARKETS.US;
  const supervisorData = activeSession?.report?.supervisor_data || activeSession?.workflow_telemetry || null;

  return (
    <div className="space-y-6 select-none animate-fadeIn">
      {/* 1. STOCK EQUITY RESEARCH PIPELINE CARD */}
      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-[#DCE7F6] shadow-xs space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-2xl sm:text-3xl font-black text-[#111318] tracking-tight">
              Stock Equity Research Pipeline
            </h2>
            <p className="text-xs text-gray-500 font-medium mt-1">
              Analyze US and Indian equities with institutional multi-agent AI committees.
            </p>
          </div>

          {/* Market Selector & Persisted Analysis Period Toggle */}
          <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto shrink-0">
            <div className="flex items-center gap-1 p-1 rounded-2xl bg-[#F1F5F9] border border-[#E2E8F0] shadow-2xs" title="Default Analysis Period (persisted)">
              {[
                { id: '6mo', label: '6M' },
                { id: '1y', label: '1Y' },
                { id: '2y', label: '2Y' },
              ].map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => handlePeriodChange(p.id)}
                  className={`px-2.5 py-1.5 rounded-xl text-[11px] font-black transition-all cursor-pointer ${
                    analysisPeriod === p.id
                      ? 'bg-[#17191F] text-[#C5F500] shadow-xs'
                      : 'text-gray-500 hover:text-[#111318]'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1.5 p-1 rounded-2xl bg-[#F1F5F9] border border-[#E2E8F0] shadow-2xs">
              <button
                type="button"
                onClick={() => handleMarketChange('IN')}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-black transition-all flex items-center gap-2 cursor-pointer ${
                  selectedMarket === 'IN'
                    ? 'bg-white text-[#111318] shadow-xs border border-gray-200/60'
                    : 'text-gray-500 hover:text-[#111318]'
                }`}
              >
                <span className="text-sm">🇮🇳</span>
                <span>Indian Market</span>
                <span className="text-[10px] text-gray-400 font-bold hidden sm:inline">(₹)</span>
              </button>

              <button
                type="button"
                onClick={() => handleMarketChange('US')}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-black transition-all flex items-center gap-2 cursor-pointer ${
                  selectedMarket === 'US'
                    ? 'bg-white text-[#111318] shadow-xs border border-gray-200/60'
                    : 'text-gray-500 hover:text-[#111318]'
                }`}
              >
                <span className="text-sm">🇺🇸</span>
                <span>US Market</span>
                <span className="text-[10px] text-gray-400 font-bold hidden sm:inline">($)</span>
              </button>
            </div>
          </div>
        </div>

        {/* Ticker Search & Analyze Input Group */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleStartAnalysis();
          }}
          className="space-y-4"
        >
          <div className="relative" ref={dropdownRef}>
            <div className="flex items-center justify-between mb-2">
              <label
                htmlFor="stock-ticker"
                className="text-[11px] font-bold text-[#64748B] uppercase tracking-wider block"
              >
                {selectedMarket === 'IN'
                  ? 'Indian Stock Search or Ticker (NSE / BSE)'
                  : 'US Stock Ticker Symbol'}
              </label>

              {/* Currency Badge */}
              <span className="text-[11px] font-bold text-gray-500 flex items-center gap-1.5">
                <span>Currency:</span>
                <span className="px-2 py-0.5 rounded-md bg-gray-100 text-gray-800 font-mono font-bold">
                  {activeMarketConfig.currency} ({activeMarketConfig.symbol})
                </span>
              </span>
            </div>

            <div className="flex flex-col sm:flex-row items-stretch gap-3">
              <div className="relative flex-1">
                {cleanCurrentTicker && !searchQuery ? (
                  <div className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none">
                    <StockLogo ticker={cleanCurrentTicker} size="sm" />
                  </div>
                ) : (
                  <Search className="w-5 h-5 text-gray-400 absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                )}
                <input
                  id="stock-ticker"
                  type="text"
                  placeholder={
                    selectedMarket === 'IN'
                      ? 'Search company or ticker (e.g. Reliance, TCS, INFY.NS, Zomato)'
                      : 'Enter ticker or name (e.g. AAPL, NVDA, MSFT)'
                  }
                  value={searchQuery || ticker}
                  onFocus={() => setIsDropdownOpen(true)}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSearchQuery(val);
                    setTicker(val.toUpperCase());
                    setIsDropdownOpen(true);
                  }}
                  disabled={isInProgress}
                  className="w-full h-12 sm:h-13 pl-14 pr-12 rounded-full border border-[#DCE7F6] bg-white text-base sm:text-lg font-black text-[#111318] placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-[#C5F500] shadow-xs disabled:opacity-50 tracking-wider"
                />

                <button
                  type="button"
                  onClick={() => setIsDropdownOpen((prev) => !prev)}
                  className="absolute right-4 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 p-1.5 rounded-full cursor-pointer"
                  title="Browse Company Catalog"
                >
                  <ChevronDown className="w-4 h-4" />
                </button>
              </div>

              <button
                type="submit"
                disabled={isInProgress || !ticker.trim()}
                className="h-12 sm:h-13 px-7 rounded-full bg-[#C5F500] hover:bg-[#b8e600] active:scale-98 text-[#111318] font-black text-sm flex items-center justify-center gap-2 shadow-sm transition-all cursor-pointer disabled:opacity-50 shrink-0"
              >
                {isInProgress ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin stroke-[2.5]" />
                    <span>Analyzing...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-4 h-4 stroke-[2.5]" />
                    <span>Analyze Stock</span>
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={handleToggleWatchlist}
                disabled={togglingWatchlist || !ticker.trim()}
                title={savedWatchlistItem ? 'Remove from Watchlist' : 'Save Stock to Watchlist'}
                className={`h-12 sm:h-13 px-5 rounded-full border font-black text-xs sm:text-sm flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-50 shrink-0 ${
                  savedWatchlistItem
                    ? 'bg-[#17191F] border-[#17191F] text-[#C5F500] shadow-xs'
                    : 'bg-white border-[#DCE7F6] hover:border-gray-300 text-[#111318] shadow-xs'
                }`}
              >
                <Bookmark className={`w-4 h-4 ${savedWatchlistItem ? 'fill-[#C5F500]' : ''}`} />
                <span className="hidden sm:inline">{savedWatchlistItem ? 'Saved' : 'Save'}</span>
              </button>
            </div>

            {/* Dropdown Menu for Stock Search & Selection */}
            {isDropdownOpen && (
              <div className="absolute left-0 right-0 top-full mt-2 bg-white rounded-2xl border border-gray-200/90 shadow-xl max-h-72 overflow-y-auto z-40 p-2 divide-y divide-gray-100 animate-fadeIn">
                <div className="px-3 py-2 text-[10px] font-black uppercase tracking-wider text-gray-400 flex items-center justify-between">
                  <span className="flex items-center gap-2">
                    <span>
                      {selectedMarket === 'IN' ? 'Indian Stock Catalog & Live Search' : 'US Equities Catalog & Live Search'}
                    </span>
                    {searchingLive && <Loader2 className="w-3 h-3 animate-spin text-emerald-600" />}
                  </span>
                  <span>{filteredSuggestions.length} matching</span>
                </div>

                {filteredSuggestions.length > 0 ? (
                  filteredSuggestions.map((item) => (
                    <button
                      key={item.ticker}
                      type="button"
                      onClick={() => {
                        setTicker(item.ticker);
                        setSearchQuery('');
                        setIsDropdownOpen(false);
                        setErrorMessage(null);
                      }}
                      className="w-full px-3 py-2.5 rounded-xl hover:bg-[#F8FAFC] text-left flex items-center justify-between gap-3 transition cursor-pointer group"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <StockLogo ticker={item.ticker} size="md" />
                        <div className="min-w-0">
                          <div className="text-sm font-black text-[#111318] group-hover:text-emerald-700 truncate">
                            {item.name}
                          </div>
                          <div className="text-xs font-mono font-bold text-gray-500 group-hover:text-emerald-600 flex items-center gap-2">
                            <span>{item.ticker}</span>
                            <span className="text-[10px] text-gray-400 font-semibold font-sans">
                              • {item.exchange || (item.market === 'IN' ? 'NSE' : 'US')} • {item.market === 'IN' ? 'India (INR ₹)' : 'US (USD $)'} • {item.sector || 'Equities'}
                            </span>
                          </div>
                        </div>
                      </div>

                      <span className="text-[11px] font-black px-2.5 py-1 rounded-full bg-gray-100 group-hover:bg-[#C5F500] text-gray-700 group-hover:text-[#111318] transition shrink-0">
                        Select
                      </span>
                    </button>
                  ))
                ) : searchingLive ? (
                  <div className="p-4 text-center text-xs text-gray-500 flex items-center justify-center gap-2">
                    <Loader2 className="w-3.5 h-3.5 animate-spin text-emerald-600" />
                    <span>Searching Yahoo Finance for &ldquo;{searchQuery}&rdquo;...</span>
                  </div>
                ) : (
                  <div className="p-4 text-center text-xs text-gray-500">
                    No matching stock found for &ldquo;{searchQuery}&rdquo; in {selectedMarket === 'IN' ? 'Indian' : 'US'} equities. Check ticker spelling or press{' '}
                    <strong className="text-[#111318]">Analyze Stock</strong> to validate directly via Yahoo Finance.
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Quick Picks Row */}
          <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
            <span className="font-bold text-[#64748B] mr-1">
              {selectedMarket === 'IN' ? 'Quick Picks (NSE):' : 'Quick Picks (US):'}
            </span>
            {quickPickStocks.map((stock) => {
              const isSelected = ticker.toUpperCase() === stock.ticker;
              return (
                <button
                  key={stock.ticker}
                  type="button"
                  onClick={() => {
                    setTicker(stock.ticker);
                    setSearchQuery('');
                    setIsDropdownOpen(false);
                    setErrorMessage(null);
                  }}
                  className={`px-3.5 py-1.5 rounded-full text-xs font-black transition-all flex items-center gap-2 cursor-pointer ${
                    isSelected
                      ? 'bg-[#C5F500] text-[#111318] shadow-xs'
                      : 'bg-gray-100 hover:bg-gray-200/80 text-gray-700'
                  }`}
                  title={`${stock.name} (${stock.ticker})`}
                >
                  <StockLogo ticker={stock.ticker} size="xs" />
                  <span>{stock.shortName || stock.ticker}</span>
                  <span className="text-[10px] opacity-75 font-mono">
                    ({stock.ticker.replace('.NS', '')})
                  </span>
                </button>
              );
            })}
          </div>
        </form>

        {/* Error message banner */}
        {errorMessage && (
          <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2.5 animate-fadeIn">
            <AlertTriangle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
            <span className="font-semibold">{errorMessage}</span>
          </div>
        )}
      </div>

      {/* 2. MULTI-AGENT ANALYSIS WORKFLOW CARD */}
      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-[#DCE7F6] shadow-xs space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Layers className="w-5 h-5 text-[#111318]" />
            <h3 className="text-lg font-black text-[#111318] tracking-tight">
              Multi-Agent Analysis Workflow
            </h3>
          </div>

          {/* Status Chip */}
          {isInProgress && (
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-xs font-bold text-amber-800 animate-pulse">
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
              <span>
                {supervisorData?.current_node
                  ? `LangGraph: ${supervisorData.current_node.replace(/_/g, ' ')} (#${activeSession?.id})`
                  : `Agents Dispatched (Session #${activeSession?.id})`}
              </span>
            </div>
          )}

          {isCompleted && (
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-xs font-bold text-emerald-800">
              <Check className="w-3.5 h-3.5 text-emerald-600 stroke-[3]" />
              <span>Consensus Synthesized</span>
            </div>
          )}

          {isFailed && (
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-rose-50 border border-rose-200 text-xs font-bold text-rose-800">
              <XCircle className="w-3.5 h-3.5 text-rose-600" />
              <span>Analysis Failed</span>
            </div>
          )}
        </div>

        {/* 6 Workflow Agent Cards Grid (5 Specialists + Supervisor) using live LangGraph telemetry */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3.5">
          {specialistAgents.map((agent) => {
            const Icon = agent.icon;
            const rawStatus = supervisorData?.agent_status?.[agent.supervisorKey];
            const agentMs = supervisorData?.agent_timings_ms?.[agent.supervisorKey];
            const agentRetries = supervisorData?.agent_retry_counts?.[agent.supervisorKey] || 0;
            const resolvedStatus = rawStatus
              ? rawStatus
              : isCompleted
              ? 'COMPLETED'
              : isFailed
              ? 'FAILED'
              : isInProgress && agent.supervisorKey === 'supervisor'
              ? 'RUNNING'
              : 'PENDING';
            const isAgentDegraded = resolvedStatus === 'FAILED_DEGRADED';
            const isAgentFailed = resolvedStatus === 'FAILED' || isAgentDegraded;
            const agentRunning = resolvedStatus === 'RUNNING' && isInProgress;
            const agentDone = resolvedStatus === 'COMPLETED';

            return (
              <div
                key={agent.id}
                className={`p-5 rounded-2xl border ${agent.border} ${agent.cardBg} flex flex-col justify-between space-y-4 shadow-2xs transition-all ${
                  agentRunning ? 'ring-2 ring-[#C5F500]' : ''
                }`}
              >
                <div className="flex items-start justify-between">
                  <div className={`p-2.5 rounded-xl bg-white shadow-xs ${agent.iconColor}`}>
                    <Icon className="w-5 h-5" />
                  </div>

                  {/* Genuine Telemetry Status Badge */}
                  {isAgentFailed ? (
                    <div className="w-6 h-6 rounded-full bg-rose-500 text-white flex items-center justify-center shadow-xs" title={isAgentDegraded ? 'Degraded fallback output' : 'Failed'}>
                      <AlertTriangle className="w-3.5 h-3.5 text-white" />
                    </div>
                  ) : agentRunning ? (
                    <div className="w-6 h-6 rounded-full bg-[#17191F] text-[#C5F500] flex items-center justify-center shadow-xs" title="Running">
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    </div>
                  ) : agentDone ? (
                    <div className="w-6 h-6 rounded-full bg-[#16A34A] text-white flex items-center justify-center shadow-xs" title="Completed">
                      <Check className="w-3.5 h-3.5 stroke-[3] text-white" />
                    </div>
                  ) : (
                    <div className="w-6 h-6 rounded-full bg-white border border-gray-200 text-gray-400 flex items-center justify-center shadow-2xs" title="Pending">
                      <Clock className="w-3.5 h-3.5" />
                    </div>
                  )}
                </div>

                <div className="space-y-1">
                  <h4 className="text-sm font-black text-[#111318]">
                    {agent.name}
                  </h4>
                  <p className="text-xs text-[#64748B] font-medium leading-relaxed">
                    {agent.subtitle}
                  </p>
                  {supervisorData && (
                    <div className="pt-1 flex items-center gap-1.5 flex-wrap text-[10px] font-bold">
                      <span
                        className={`px-1.5 py-0.5 rounded bg-white/80 ${
                          isAgentFailed
                            ? 'text-rose-700'
                            : agentRunning
                            ? 'text-amber-700'
                            : agentDone
                            ? 'text-emerald-700'
                            : 'text-gray-500'
                        }`}
                      >
                        {agentDone && agentMs ? `${agentMs}ms` : resolvedStatus.replace('_', ' ')}
                      </span>
                      {agentRetries > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                          {agentRetries} retry
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {/* Pipeline Failure Banner & Retry Analysis Action */}
        {isFailed && activeSession && (
          <div className="p-5 sm:p-6 rounded-2xl bg-rose-50 border border-rose-200 flex flex-col sm:flex-row sm:items-center justify-between gap-4 animate-fadeIn">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-rose-100 text-rose-700 flex items-center justify-center shrink-0">
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <div className="text-sm font-black text-rose-900">
                  Analysis Failed for {activeSession.ticker}
                </div>
                <p className="text-xs text-rose-800 leading-relaxed font-medium">
                  {activeSession.error_message ||
                    'Market data could not be retrieved or the research pipeline encountered an unexpected error.'}
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={handleRetryActiveSession}
              disabled={retrying}
              className="h-11 px-6 rounded-full bg-[#17191F] hover:bg-black active:scale-98 text-white font-black text-xs sm:text-sm inline-flex items-center justify-center gap-2 transition shadow-sm cursor-pointer disabled:opacity-50 shrink-0"
            >
              {retrying ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin text-[#C5F500]" />
                  <span>Retrying...</span>
                </>
              ) : (
                <>
                  <RotateCw className="w-4 h-4 text-[#C5F500]" />
                  <span>Retry Analysis</span>
                </>
              )}
            </button>
          </div>
        )}

        {/* Pipeline Completion Banner & Prominent View Research Report Button */}
        {isCompleted && activeSession?.report && (
          <div className="p-6 rounded-2xl bg-gradient-to-r from-[#17191F] to-[#232731] text-white flex flex-col sm:flex-row sm:items-center justify-between gap-4 animate-fadeIn shadow-md">
            <div className="flex items-center gap-4">
              <StockLogo ticker={activeSession.ticker} size="lg" />
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-xl font-black text-white">
                    {activeSession.ticker}
                  </span>
                  <span className="text-xs text-gray-400 font-medium">
                    {activeSession.company_name}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full bg-[#C5F500] text-[#111318] text-xs font-black">
                    {activeSession.report.recommendation?.replace('_', ' ')}
                  </span>
                </div>
                <div className="text-xs text-gray-300 mt-1 flex items-center gap-3 flex-wrap">
                  <span>
                    Price: {formatMoney(activeSession.report.current_price, activeSession.ticker)}
                  </span>
                  <span>•</span>
                  <span>
                    Target: {formatMoney(activeSession.report.target_price, activeSession.ticker)}
                  </span>
                  <span>•</span>
                  <span>
                    Confidence: {Math.round((activeSession.report.confidence_score || 0) * 100)}%
                  </span>
                  <span>•</span>
                  <span className="px-2 py-0.5 rounded bg-white/10 text-[10px] font-bold text-gray-300">
                    {activeSession.ticker.endsWith('.NS') || activeSession.ticker.endsWith('.BO') ? '🇮🇳 INR' : '🇺🇸 USD'}
                  </span>
                </div>
              </div>
            </div>

            <button
              type="button"
              onClick={() => onViewReport(activeSession.id)}
              className="h-11 px-6 rounded-full bg-[#C5F500] hover:bg-[#b8e600] active:scale-98 text-[#111318] font-black text-xs sm:text-sm flex items-center justify-center gap-2 transition-all shadow-md cursor-pointer shrink-0"
            >
              <span>View Research Report</span>
              <ArrowRight className="w-4 h-4 stroke-[2.5]" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
