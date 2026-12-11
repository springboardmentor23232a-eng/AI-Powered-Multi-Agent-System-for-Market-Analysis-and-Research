import React, { useState, useEffect, useRef } from 'react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import {
  marketAPI,
  stockService,
  watchlistAPI,
  preferencesAPI,
  researchAPI,
  agentsAPI,
} from '../services/api';
import {
  TrendingUp,
  TrendingDown,
  BarChart3,
  Search,
  Plus,
  Trash2,
  ExternalLink,
  Clock,
  CheckCircle2,
  AlertTriangle,
  SlidersHorizontal,
  Sparkles,
  RefreshCw,
  Database,
  Building2,
  Bookmark,
  History,
  FileSpreadsheet,
  Table2,
  LayoutDashboard,
  ShieldCheck,
  ChevronsRight,
  ChevronsLeft,
  Globe2,
  Newspaper,
} from 'lucide-react';
import StockPriceChart from '../components/StockPriceChart';
import FundamentalAnalysisView from '../components/FundamentalAnalysisView';
import TechnicalAnalysisView from '../components/TechnicalAnalysisView';
import NewsSentimentView from '../components/NewsSentimentView';

const SIDEBAR_SECTIONS = [
  { id: 'overview', label: 'Market Overview', icon: LayoutDashboard, desc: 'Live Quote, Chart & Profile' },
  { id: 'ohlcv', label: 'OHLCV & Validation', icon: Table2, desc: 'Open, High, Low, Close, Vol' },
  { id: 'financials', label: 'Financial Statements', icon: FileSpreadsheet, desc: 'Income, Balance, Cash Flow' },
  { id: 'fundamental', label: 'Fundamental Agent', icon: BarChart3, desc: 'Ratios, History & Peers' },
  { id: 'technical', label: 'Technical Agent', icon: TrendingUp, desc: 'SMA, EMA, RSI, MACD Charts' },
  { id: 'news', label: 'News & Sentiment', icon: Newspaper, desc: 'Events, Polarity & Conflicts' },
  { id: 'watchlist', label: 'Watchlist', icon: Bookmark, desc: 'Saved Stocks & Live Feed' },
  { id: 'history', label: 'Research History', icon: History, desc: 'Saved Research Tasks' },
  { id: 'preferences', label: 'Preferences', icon: SlidersHorizontal, desc: 'Market & Timeframe' },
];

const PERIOD_OPTIONS = ['1 Month', '3 Months', '6 Months', '1 Year', '5 Years'];

const Dashboard = () => {
  const { user } = useAuth();
  const { isDark } = useTheme();

  // Collapsible Sidebar State (collapsed by default; expands on >> click)
  const [sidebarExpanded, setSidebarExpanded] = useState(false);
  const [activeSection, setActiveSection] = useState('overview');

  // Dynamic Company / Ticker Search State (Module 2)
  const [searchQuery, setSearchQuery] = useState('');
  const [searchMarketFilter, setSearchMarketFilter] = useState('ALL');
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [showSearchDropdown, setShowSearchDropdown] = useState(false);
  const searchRef = useRef(null);

  // Active Stock State
  const [activeStock, setActiveStock] = useState({
    ticker: 'RELIANCE',
    company_name: 'Connecting to Market Feed...',
    website: '',
    description: '',
    market: 'NSE',
    sector: 'Equities // Market',
    price: '--',
    change: '0.00',
    changePercent: '0.00%',
    isPositive: true,
    peRatio: 'N/A',
    pbRatio: 'N/A',
    roe: 'N/A',
    debtToEquity: 'N/A',
    marketCap: 'N/A',
    high52w: '--',
    low52w: '--',
    retrieved_at: new Date().toISOString(),
    data_source: 'Yahoo Finance (yfinance live feed)',
  });

  // Historical OHLCV + Data Validation + Profile + Financial Statements (Module 2)
  const [historicalCandles, setHistoricalCandles] = useState([]);
  const [ohlcvDetails, setOhlcvDetails] = useState(null);
  const [companyProfile, setCompanyProfile] = useState(null);
  const [financialStatements, setFinancialStatements] = useState(null);
  const [financialSubTab, setFinancialSubTab] = useState('income'); // income | balance | cashflow

  // Module 3: Fundamental Analysis Agent State
  const [fundamentalReport, setFundamentalReport] = useState(null);
  const [loadingFundamental, setLoadingFundamental] = useState(false);

  // Module 4: Technical Analysis Agent State
  const [technicalReport, setTechnicalReport] = useState(null);
  const [loadingTechnical, setLoadingTechnical] = useState(false);

  // Module 5: News & Sentiment Analysis Agent State
  const [newsReport, setNewsReport] = useState(null);
  const [loadingNews, setLoadingNews] = useState(false);

  // Loading states
  const [savingTask, setSavingTask] = useState(false);
  const [taskSavedNotice, setTaskSavedNotice] = useState(false);
  const [loadingActiveStock, setLoadingActiveStock] = useState(false);
  const [refreshingWatchlist, setRefreshingWatchlist] = useState(false);

  // User Preferences State (Module 1)
  const [preferences, setPreferences] = useState({
    market: 'NSE',
    analysis_period: '1 Year',
  });
  const [prefNotification, setPrefNotification] = useState(false);

  // Watchlist State (Module 1)
  const [watchlist, setWatchlist] = useState([]);
  const [watchlistError, setWatchlistError] = useState('');
  const [addingStock, setAddingStock] = useState(false);

  // Research History State (Module 1)
  const [researchHistory, setResearchHistory] = useState([]);

  // Close search dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        setShowSearchDropdown(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Debounced Dynamic Yahoo Finance Search (by Company Name or Ticker)
  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults([]);
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const results = await marketAPI.search(q, searchMarketFilter, 10);
        setSearchResults(results || []);
        setShowSearchDropdown(true);
      } catch (err) {
        console.warn('Live search notice:', err);
        setSearchResults([]);
      } finally {
        setSearching(false);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery, searchMarketFilter]);

  // Format currency helper
  const formatPrice = (val, currency = 'INR') => {
    if (val === null || val === undefined || val === '') return 'N/A';
    const symbol = currency === 'USD' ? '$' : '₹';
    return `${symbol}${Number(val).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  };

  const formatLargeNumber = (val, currency = 'INR') => {
    if (val === null || val === undefined || isNaN(val)) return 'N/A';
    const num = Number(val);
    const symbol = currency === 'USD' ? '$' : '₹';
    if (currency === 'USD') {
      if (Math.abs(num) >= 1e9) return `${symbol}${(num / 1e9).toFixed(2)}B`;
      if (Math.abs(num) >= 1e6) return `${symbol}${(num / 1e6).toFixed(2)}M`;
      return `${symbol}${num.toLocaleString()}`;
    }
    if (Math.abs(num) >= 1e7) return `${symbol}${(num / 1e7).toFixed(2)} Cr`;
    if (Math.abs(num) >= 1e5) return `${symbol}${(num / 1e5).toFixed(2)} L`;
    return `${symbol}${num.toLocaleString('en-IN')}`;
  };

  // Initial Workspace Load (Preferences, Watchlist, Research History)
  useEffect(() => {
    const initializeWorkspace = async () => {
      let initialMarket = 'NSE';
      let initialPeriod = '1 Year';
      try {
        const prefRes = await preferencesAPI.getPreferences();
        if (prefRes) {
          initialMarket = prefRes.market || 'NSE';
          initialPeriod = prefRes.analysis_period || '1 Year';
          setPreferences({ market: initialMarket, analysis_period: initialPeriod });
        }
      } catch (err) {
        console.warn('Preferences load error:', err);
      }

      let defaultTicker = 'RELIANCE';
      if (initialMarket === 'NASDAQ') defaultTicker = 'AAPL';
      else if (initialMarket === 'NYSE') defaultTicker = 'JPM';

      try {
        const savedRes = await watchlistAPI.getWatchlist();
        if (savedRes && savedRes.length > 0) {
          defaultTicker = savedRes[0].ticker;
          initialMarket = savedRes[0].market || initialMarket;
          const enrichedWatchlist = await Promise.all(
            savedRes.map(async (item) => {
              try {
                const quote = await marketAPI.getQuote(item.ticker, item.market || 'NSE');
                const isPositive = quote.change >= 0;
                const currency = quote.currency || (item.market === 'NSE' || item.market === 'BSE' ? 'INR' : 'USD');
                return {
                  saved_stock_id: item.saved_stock_id,
                  ticker: item.ticker,
                  name: quote.company_name || item.company_name || item.ticker,
                  market: item.market || 'NSE',
                  price: formatPrice(quote.price, currency),
                  change: `${isPositive ? '+' : ''}${quote.change_percent.toFixed(2)}%`,
                  isPositive,
                };
              } catch {
                return {
                  saved_stock_id: item.saved_stock_id,
                  ticker: item.ticker,
                  name: item.company_name || item.ticker,
                  market: item.market || 'NSE',
                  price: '--',
                  change: '0.00%',
                  isPositive: true,
                };
              }
            })
          );
          setWatchlist(enrichedWatchlist);
        }
      } catch (err) {
        console.warn('Watchlist load error:', err);
      }

      try {
        const historyRes = await researchAPI.getHistory();
        if (historyRes) setResearchHistory(historyRes);
      } catch (err) {
        console.warn('Research history load error:', err);
      }

      fetchCompleteAnalysis(defaultTicker, initialMarket, initialPeriod);
    };

    initializeWorkspace();
  }, []);

  // Fetch Complete Live Market Data for a Ticker (Module 2)
  const fetchCompleteAnalysis = async (ticker, market = preferences.market, period = preferences.analysis_period) => {
    setLoadingActiveStock(true);
    try {
      const quote = await marketAPI.getQuote(ticker, market);
      const isPositive = quote.change >= 0;
      const currency = quote.currency || (market === 'NSE' || market === 'BSE' ? 'INR' : 'USD');

      setActiveStock({
        ticker: quote.ticker,
        company_name: quote.company_name || ticker,
        website: quote.website || '',
        description: quote.description || '',
        market: quote.market || market,
        sector: `${quote.sector || 'Equities'} // ${quote.industry || 'Market'}`,
        price: formatPrice(quote.price, currency),
        change: `${isPositive ? '+' : ''}${quote.change.toFixed(2)}`,
        changePercent: `${isPositive ? '+' : ''}${quote.change_percent.toFixed(2)}%`,
        isPositive,
        peRatio: quote.pe_ratio ? quote.pe_ratio.toFixed(2) : 'N/A',
        pbRatio: quote.pb_ratio ? quote.pb_ratio.toFixed(2) : 'N/A',
        roe: quote.roe ? `${quote.roe.toFixed(2)}%` : 'N/A',
        debtToEquity: quote.debt_to_equity ? quote.debt_to_equity.toFixed(2) : 'N/A',
        marketCap: quote.market_cap ? formatLargeNumber(quote.market_cap, currency) : 'N/A',
        high52w: formatPrice(quote.fifty_two_week_high, currency),
        low52w: formatPrice(quote.fifty_two_week_low, currency),
        retrieved_at: quote.retrieved_at,
        data_source: quote.data_source || 'Yahoo Finance (yfinance live feed)',
      });

      // Fetch OHLCV + Data Validation + Chart Candles
      stockService.getHistorical(ticker, period, market)
        .then((histRes) => {
          if (histRes) {
            setOhlcvDetails(histRes);
            if (Array.isArray(histRes.ohlcv)) setHistoricalCandles(histRes.ohlcv);
          }
        })
        .catch((e) => {
          console.warn('OHLCV fetch notice:', e);
          marketAPI.getHistory(ticker, market, period).then((c) => {
            if (Array.isArray(c)) setHistoricalCandles(c);
          }).catch(() => {});
        });

      // Fetch Company Profile & Executives
      stockService.getProfile(ticker, market)
        .then((profRes) => setCompanyProfile(profRes))
        .catch((e) => console.warn('Profile fetch notice:', e));

      // Fetch Financial Statements (Income Statement, Balance Sheet, Cash Flow)
      stockService.getFinancials(ticker, market)
        .then((finRes) => setFinancialStatements(finRes))
        .catch((e) => console.warn('Financials fetch notice:', e));

      // Module 3: Fetch Fundamental Analysis Agent Report
      setLoadingFundamental(true);
      agentsAPI.getFundamental(ticker, market, period)
        .then((fundRes) => setFundamentalReport(fundRes))
        .catch((e) => console.warn('Fundamental agent notice:', e))
        .finally(() => setLoadingFundamental(false));

      // Module 4: Fetch Technical Analysis Agent Report
      setLoadingTechnical(true);
      agentsAPI.getTechnical(ticker, market, period)
        .then((techRes) => setTechnicalReport(techRes))
        .catch((e) => console.warn('Technical agent notice:', e))
        .finally(() => setLoadingTechnical(false));

      // Module 5: Fetch News & Sentiment Analysis Agent Report
      setLoadingNews(true);
      agentsAPI.getNews(ticker, market, period)
        .then((newsRes) => setNewsReport(newsRes))
        .catch((e) => console.warn('News agent notice:', e))
        .finally(() => setLoadingNews(false));
    } catch (err) {
      console.error('Failed to fetch live market data:', err);
    } finally {
      setLoadingActiveStock(false);
    }
  };

  // Add Stock to Watchlist (from Search Result or Active Stock)
  const handleAddToWatchlist = async (tickerToAdd, companyName = '', marketToUse = preferences.market) => {
    setWatchlistError('');
    const ticker = tickerToAdd.trim().toUpperCase();
    if (!ticker) return;

    if (watchlist.some((s) => s.ticker === ticker)) {
      setWatchlistError(`${ticker} is already in your watchlist.`);
      return;
    }

    setAddingStock(true);
    try {
      const quote = await marketAPI.getQuote(ticker, marketToUse);
      const isPositive = quote.change >= 0;
      const currency = quote.currency || (marketToUse === 'NSE' || marketToUse === 'BSE' ? 'INR' : 'USD');

      const savedRes = await watchlistAPI.addToWatchlist({
        ticker,
        company_name: companyName || quote.company_name || ticker,
        market: marketToUse,
      });

      const newItem = {
        saved_stock_id: savedRes?.saved_stock_id || Date.now(),
        ticker,
        name: companyName || quote.company_name || ticker,
        market: marketToUse,
        price: formatPrice(quote.price, currency),
        change: `${isPositive ? '+' : ''}${quote.change_percent.toFixed(2)}%`,
        isPositive,
      };

      setWatchlist([newItem, ...watchlist]);
    } catch (err) {
      setWatchlistError(err.response?.data?.detail || `Could not add '${ticker}' (${marketToUse}).`);
    } finally {
      setAddingStock(false);
    }
  };

  const handleRemoveStock = async (ticker, e) => {
    if (e) e.stopPropagation();
    try {
      await watchlistAPI.removeFromWatchlist(ticker);
    } catch (err) {
      console.warn('Remove watchlist notice:', err);
    }
    setWatchlist(watchlist.filter((s) => s.ticker !== ticker));
  };

  // Save Preferences to PostgreSQL & Refresh Active Analysis
  const handleSavePreferences = async (updatedMarket, updatedPeriod, keepCurrentTicker = false) => {
    const marketChanged = updatedMarket && updatedMarket !== preferences.market;
    const newMarket = updatedMarket || preferences.market;
    const newPeriod = updatedPeriod || preferences.analysis_period;

    const newPrefs = { market: newMarket, analysis_period: newPeriod };
    setPreferences(newPrefs);

    try {
      await preferencesAPI.updatePreferences(newPrefs);
      setPrefNotification(true);
      setTimeout(() => setPrefNotification(false), 2500);
    } catch (err) {
      console.warn('Could not persist preferences:', err);
    }

    let targetTicker = activeStock.ticker;
    let targetMarket = activeStock.market;
    if (marketChanged && !keepCurrentTicker) {
      targetMarket = newMarket;
      if (newMarket === 'NASDAQ') targetTicker = 'AAPL';
      else if (newMarket === 'NYSE') targetTicker = 'JPM';
      else targetTicker = 'RELIANCE';
    }
    await fetchCompleteAnalysis(targetTicker, targetMarket, newPeriod);
  };

  // Refresh Watchlist Live Prices
  const handleRefreshWatchlist = async () => {
    setRefreshingWatchlist(true);
    try {
      const refreshed = await Promise.all(
        watchlist.map(async (item) => {
          try {
            const quote = await marketAPI.getQuote(item.ticker, item.market || 'NSE');
            const isPositive = quote.change >= 0;
            const currency = quote.currency || (item.market === 'NSE' || item.market === 'BSE' ? 'INR' : 'USD');
            return {
              ...item,
              price: formatPrice(quote.price, currency),
              change: `${isPositive ? '+' : ''}${quote.change_percent.toFixed(2)}%`,
              isPositive,
            };
          } catch {
            return item;
          }
        })
      );
      setWatchlist(refreshed);
    } finally {
      setRefreshingWatchlist(false);
    }
  };

  // Save Research Task to PostgreSQL History (Module 1)
  const handleSaveResearchTask = async () => {
    setSavingTask(true);
    try {
      await researchAPI.startTask({
        ticker: activeStock.ticker,
        market: activeStock.market,
        requested_period: preferences.analysis_period,
      });
      const historyRes = await researchAPI.getHistory();
      if (historyRes) setResearchHistory(historyRes);
      setTaskSavedNotice(true);
      setTimeout(() => setTaskSavedNotice(false), 2500);
    } catch (err) {
      console.error('Save research task error:', err);
    } finally {
      setSavingTask(false);
    }
  };

  const activeCurrency = activeStock.market === 'NSE' || activeStock.market === 'BSE' ? 'INR' : 'USD';
  const isAlreadyInWatchlist = watchlist.some((s) => s.ticker === activeStock.ticker);

  // Render Financial Statement Table Helper
  const renderFinancialTable = (records) => {
    if (!records || records.length === 0) {
      return (
        <div className={`p-8 text-center text-xs font-mono ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>
          No financial statement records available for this symbol.
        </div>
      );
    }
    const dateCols = Object.keys(records[0]).filter((k) => k !== 'metric');
    return (
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs font-mono">
          <thead>
            <tr className={`border-b uppercase ${isDark ? 'border-slate-800 text-slate-400' : 'border-slate-200 text-slate-500'}`}>
              <th className="py-2.5 px-3">Line Item</th>
              {dateCols.map((d) => (
                <th key={d} className="py-2.5 px-3 text-right">{d}</th>
              ))}
            </tr>
          </thead>
          <tbody className={`divide-y ${isDark ? 'divide-slate-800/60' : 'divide-slate-100'}`}>
            {records.map((row, idx) => (
              <tr key={idx} className={isDark ? 'hover:bg-slate-800/30' : 'hover:bg-slate-50'}>
                <td className={`py-2.5 px-3 font-semibold ${isDark ? 'text-slate-200' : 'text-slate-800'}`}>{row.metric}</td>
                {dateCols.map((d) => (
                  <td key={d} className={`py-2.5 px-3 text-right ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
                    {row[d] !== null && row[d] !== undefined ? formatLargeNumber(row[d], financialStatements?.currency || activeCurrency) : 'N/A'}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  return (
    <div className={`min-h-[calc(100vh-5.5rem)] flex flex-col font-sans transition-colors duration-200 ${
      isDark ? 'bg-slate-950 text-slate-100' : 'bg-slate-50 text-slate-900'
    }`}>
      {/* 1. TOP COMMAND BAR: User Session + Prominent Live Search + Quick Actions */}
      <div className={`sticky top-0 z-30 border-b px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-4 backdrop-blur-md transition-colors ${
        isDark ? 'bg-slate-900/95 border-slate-800' : 'bg-white/95 border-slate-200 shadow-xs'
      }`}>
        {/* User Workspace Badge */}
        <div className="flex items-center space-x-3">
          <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-sky-600 to-indigo-600 flex items-center justify-center text-white font-bold text-xs uppercase shadow-sm">
            {user?.full_name?.charAt(0) || 'U'}
          </div>
          <div className="hidden sm:block">
            <div className="flex items-center space-x-2">
              <span className={`font-bold text-sm ${isDark ? 'text-white' : 'text-slate-900'}`}>
                {user?.full_name || 'Researcher'}
              </span>
              <span className="text-[10px] font-mono bg-emerald-500/10 text-emerald-500 border border-emerald-500/20 px-2 py-0.5 rounded-full font-semibold flex items-center space-x-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse"></span>
                <span>LIVE</span>
              </span>
            </div>
            <span className={`text-[11px] font-mono ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>
              {user?.email || ''}
            </span>
          </div>
        </div>

        {/* Prominent Global Stock Search Bar (Always Accessible Across All Sections) */}
        <div ref={searchRef} className="relative flex-1 min-w-[260px] max-w-2xl">
          <div className={`flex items-center rounded-xl border transition focus-within:ring-2 focus-within:ring-sky-500 ${
            isDark ? 'bg-slate-950 border-slate-700' : 'bg-slate-50 border-slate-300'
          }`}>
            <Search className="h-4 w-4 text-sky-500 ml-3 shrink-0" />
            <input
              type="text"
              value={searchQuery}
              onFocus={() => { if (searchResults.length > 0) setShowSearchDropdown(true); }}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search any company or ticker (e.g. Infosys, Tata Steel, Reliance, Nvidia, AAPL)..."
              className={`w-full bg-transparent px-3 py-2 text-xs font-mono focus:outline-none ${
                isDark ? 'text-slate-100 placeholder-slate-500' : 'text-slate-900 placeholder-slate-400'
              }`}
            />
            {searching && <RefreshCw className="h-3.5 w-3.5 animate-spin text-sky-400 mr-2 shrink-0" />}
            <select
              value={searchMarketFilter}
              onChange={(e) => setSearchMarketFilter(e.target.value)}
              className={`text-[11px] font-mono font-bold px-2.5 py-2 border-l bg-transparent focus:outline-none cursor-pointer ${
                isDark ? 'border-slate-800 text-sky-400' : 'border-slate-300 text-sky-600'
              }`}
              title="Filter search by exchange"
            >
              <option value="ALL">All Markets</option>
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
            </select>
          </div>

          {/* Live Yahoo Finance Search Dropdown */}
          {showSearchDropdown && searchResults.length > 0 && (
            <div className={`absolute left-0 right-0 mt-1.5 rounded-xl border shadow-2xl z-50 max-h-80 overflow-y-auto ${
              isDark ? 'bg-slate-900 border-slate-700' : 'bg-white border-slate-200'
            }`}>
              {searchResults.map((item) => (
                <div
                  key={item.resolved_symbol}
                  className={`px-3.5 py-2.5 flex items-center justify-between border-b last:border-b-0 transition ${
                    isDark ? 'border-slate-800 hover:bg-slate-800/70' : 'border-slate-100 hover:bg-slate-50'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      setShowSearchDropdown(false);
                      setSearchQuery('');
                      fetchCompleteAnalysis(item.ticker, item.market, preferences.analysis_period);
                    }}
                    className="flex-1 text-left cursor-pointer"
                  >
                    <div className="flex items-center space-x-2.5">
                      <span className="font-mono font-bold text-xs text-sky-500">{item.ticker}</span>
                      <span className={`text-[10px] font-mono px-1.5 py-0.5 rounded font-semibold ${
                        isDark ? 'bg-slate-800 text-slate-300' : 'bg-slate-100 text-slate-600'
                      }`}>
                        {item.market}
                      </span>
                      <span className={`text-xs font-medium truncate ${isDark ? 'text-slate-200' : 'text-slate-800'}`}>
                        {item.company_name}
                      </span>
                    </div>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleAddToWatchlist(item.ticker, item.company_name, item.market)}
                    className="ml-2 text-[10px] font-mono font-bold px-2.5 py-1 rounded-lg bg-sky-500/10 text-sky-500 hover:bg-sky-500/20 border border-sky-500/20 cursor-pointer shrink-0"
                  >
                    + Watchlist
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Save Research Task Button & Notifications */}
        <div className="flex items-center space-x-3">
          {(prefNotification || taskSavedNotice) && (
            <span className="text-[11px] font-mono text-emerald-500 flex items-center space-x-1">
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>{taskSavedNotice ? 'Task Saved' : 'Preferences Saved'}</span>
            </span>
          )}
          <button
            onClick={handleSaveResearchTask}
            disabled={savingTask}
            className={`font-bold text-xs px-4 py-2 rounded-xl shadow-md transition flex items-center space-x-2 cursor-pointer ${
              savingTask
                ? 'bg-slate-700 text-slate-300 cursor-not-allowed'
                : 'bg-gradient-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500 text-white'
            }`}
          >
            <Sparkles className={`h-3.5 w-3.5 ${savingTask ? 'animate-spin' : ''}`} />
            <span>{savingTask ? 'Saving...' : 'Save Research Task'}</span>
          </button>
        </div>
      </div>

      {/* 2. MAIN WORKSPACE: Collapsible Left Rail (>> / <<) + Polished Main Content */}
      <div className="flex-1 flex overflow-hidden">
        {/* COLLAPSIBLE LEFT SIDEBAR */}
        <aside
          className={`border-r flex flex-col justify-between transition-all duration-200 shrink-0 ${
            sidebarExpanded ? 'w-60' : 'w-16'
          } ${isDark ? 'bg-slate-900/90 border-slate-800' : 'bg-white border-slate-200'}`}
        >
          <div className="p-2 space-y-1.5">
            {/* Toggle >> / << Button */}
            <button
              type="button"
              onClick={() => setSidebarExpanded(!sidebarExpanded)}
              className={`w-full flex items-center ${
                sidebarExpanded ? 'justify-between px-3' : 'justify-center'
              } py-2.5 rounded-xl border transition cursor-pointer mb-2 ${
                isDark
                  ? 'bg-slate-950 border-slate-800 text-sky-400 hover:bg-slate-800'
                  : 'bg-slate-100 border-slate-200 text-sky-600 hover:bg-slate-200'
              }`}
              title={sidebarExpanded ? 'Collapse Sidebar' : 'Expand Sidebar (>>)'}
            >
              {sidebarExpanded && (
                <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-slate-400">
                  Navigation
                </span>
              )}
              {sidebarExpanded ? <ChevronsLeft className="h-4 w-4" /> : <ChevronsRight className="h-4 w-4" />}
            </button>

            {/* Section Buttons */}
            {SIDEBAR_SECTIONS.map((sec) => {
              const Icon = sec.icon;
              const isActive = activeSection === sec.id;
              return (
                <button
                  key={sec.id}
                  onClick={() => setActiveSection(sec.id)}
                  title={!sidebarExpanded ? `${sec.label} — ${sec.desc}` : undefined}
                  className={`w-full flex items-center ${
                    sidebarExpanded ? 'space-x-3 px-3' : 'justify-center px-0'
                  } py-2.5 rounded-xl text-left transition cursor-pointer ${
                    isActive
                      ? isDark
                        ? 'bg-sky-500/15 text-sky-400 border border-sky-500/30 shadow-xs'
                        : 'bg-sky-50 text-sky-700 border border-sky-200 font-semibold shadow-2xs'
                      : isDark
                      ? 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50 border border-transparent'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100 border border-transparent'
                  }`}
                >
                  <Icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-sky-500' : ''}`} />
                  {sidebarExpanded && (
                    <div className="flex flex-col overflow-hidden">
                      <span className="text-xs font-semibold truncate">{sec.label}</span>
                      <span className={`text-[10px] truncate ${isDark ? 'text-slate-500' : 'text-slate-400'}`}>
                        {sec.desc}
                      </span>
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          {sidebarExpanded && (
            <div className={`p-3 m-2 rounded-xl border text-[10px] font-mono ${
              isDark ? 'bg-slate-950 border-slate-800 text-slate-400' : 'bg-slate-50 border-slate-200 text-slate-500'
            }`}>
              <div className="font-bold text-emerald-500 flex items-center space-x-1">
                <Globe2 className="h-3 w-3" />
                <span>Live Market Feed</span>
              </div>
              <div className="mt-1">Yahoo Finance (yfinance)</div>
            </div>
          )}
        </aside>

        {/* MAIN CONTENT AREA */}
        <main className="flex-1 p-4 sm:p-6 lg:p-7 overflow-y-auto space-y-6">
          {/* Active Stock Hero Card (Polished FinTech Header + Quick Timeframe Pills) */}
          <div className={`border rounded-2xl p-5 shadow-sm flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4 transition-colors ${
            isDark
              ? 'bg-gradient-to-r from-slate-900 via-slate-900 to-slate-900/80 border-slate-800'
              : 'bg-white border-slate-200'
          }`}>
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className={`text-2xl sm:text-3xl font-black tracking-tight font-mono ${isDark ? 'text-white' : 'text-slate-900'}`}>
                  {activeStock.ticker}
                </h1>
                <span className="bg-sky-500/15 text-sky-500 border border-sky-500/30 text-xs font-mono font-bold px-2.5 py-0.5 rounded-lg">
                  {activeStock.market}
                </span>
                <span className={`text-sm font-semibold ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
                  {activeStock.company_name}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2.5 mt-2 text-[11px] font-mono">
                <span className={isDark ? 'text-slate-400' : 'text-slate-500'}>{activeStock.sector}</span>
                <span className="text-slate-500">•</span>
                <span className="text-emerald-500 flex items-center space-x-1 bg-emerald-500/10 px-2 py-0.5 rounded border border-emerald-500/20">
                  <Database className="h-3 w-3" />
                  <span>{activeStock.data_source}</span>
                </span>
                <span className="text-slate-500">•</span>
                <span className={`flex items-center space-x-1 ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>
                  <Clock className="h-3 w-3" />
                  <span>{activeStock.retrieved_at ? new Date(activeStock.retrieved_at).toLocaleString() : 'Live'}</span>
                </span>
                {activeStock.website && (
                  <>
                    <span className="text-slate-500">•</span>
                    <a
                      href={activeStock.website.startsWith('http') ? activeStock.website : `https://${activeStock.website}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sky-400 hover:text-sky-300 underline underline-offset-2 inline-flex items-center space-x-1"
                    >
                      <span>Official Website</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </>
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4">
              {/* Quick Timeframe Horizon Selector */}
              <div className={`inline-flex rounded-xl p-1 border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-100 border-slate-200'}`}>
                {PERIOD_OPTIONS.map((p) => {
                  const shortLabel = p.replace(' Month', 'M').replace(' Months', 'M').replace(' Year', 'Y').replace(' Years', 'Y');
                  const selected = preferences.analysis_period === p;
                  return (
                    <button
                      key={p}
                      type="button"
                      onClick={() => handleSavePreferences(preferences.market, p, true)}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-bold cursor-pointer transition ${
                        selected
                          ? 'bg-sky-600 text-white shadow-xs'
                          : isDark
                          ? 'text-slate-400 hover:text-white'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {shortLabel}
                    </button>
                  );
                })}
              </div>

              <div className="text-right">
                <span className={`text-2xl font-black font-mono block ${isDark ? 'text-white' : 'text-slate-900'}`}>
                  {loadingActiveStock ? 'Loading...' : activeStock.price}
                </span>
                <span className={`text-xs font-mono font-bold flex items-center justify-end space-x-1 ${
                  activeStock.isPositive ? 'text-emerald-500' : 'text-rose-500'
                }`}>
                  {activeStock.isPositive ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}
                  <span>{activeStock.changePercent} ({activeStock.change})</span>
                </span>
              </div>

              {!isAlreadyInWatchlist && (
                <button
                  onClick={() => handleAddToWatchlist(activeStock.ticker, activeStock.company_name, activeStock.market)}
                  disabled={addingStock}
                  className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-mono font-bold flex items-center space-x-1.5 shadow-sm cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5" />
                  <span>Save</span>
                </button>
              )}
            </div>
          </div>

          {/* SECTION 1: MARKET OVERVIEW */}
          {activeSection === 'overview' && (
            <div className="space-y-6">
              {/* Key Ratios Ribbon */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                {[
                  { label: 'P/E RATIO', val: activeStock.peRatio, sub: 'Trailing P/E' },
                  { label: 'P/B RATIO', val: activeStock.pbRatio, sub: 'Price to Book' },
                  { label: 'ROE', val: activeStock.roe, sub: 'Return on Equity', highlight: 'text-emerald-500' },
                  { label: 'DEBT / EQUITY', val: activeStock.debtToEquity, sub: 'Solvency Ratio' },
                  { label: '52W HIGH / LOW', val: `${activeStock.high52w} / ${activeStock.low52w}`, sub: '52-Week Range' },
                  { label: 'MARKET CAP', val: activeStock.marketCap, sub: 'Market Size' },
                ].map((card, i) => (
                  <div key={i} className={`border p-3.5 rounded-2xl shadow-2xs transition ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
                    <span className={`text-[10px] font-mono uppercase block ${isDark ? 'text-slate-400' : 'text-slate-500'}`}>{card.label}</span>
                    <span className={`text-sm font-bold font-mono mt-1 block truncate ${card.highlight || (isDark ? 'text-white' : 'text-slate-900')}`}>{card.val}</span>
                    <span className={`text-[10px] font-mono ${isDark ? 'text-slate-500' : 'text-slate-400'}`}>{card.sub}</span>
                  </div>
                ))}
              </div>

              {/* Interactive Plotly OHLCV + Volume Histogram */}
              <StockPriceChart
                candles={historicalCandles}
                ticker={activeStock.ticker}
                currency={activeCurrency}
                period={preferences.analysis_period}
                isDark={isDark}
              />

              {/* Company Profile & Executives */}
              <div className={`border rounded-2xl p-5 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
                <div className="flex items-center space-x-2 mb-3">
                  <Building2 className="h-4 w-4 text-sky-500" />
                  <h2 className="text-xs font-mono font-bold uppercase tracking-wider">Company Profile & Business Overview</h2>
                </div>
                <p className={`text-xs leading-relaxed ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>
                  {companyProfile?.summary || activeStock.description || 'Business summary unavailable for this symbol.'}
                </p>
                {companyProfile?.executives && companyProfile.executives.length > 0 && (
                  <div className="mt-4 pt-4 border-t border-slate-800/40">
                    <span className="text-[11px] font-mono font-bold uppercase text-slate-400 block mb-2">Key Leadership</span>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                      {companyProfile.executives.map((ex, i) => (
                        <div key={i} className={`p-2.5 rounded-xl border text-xs ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                          <div className="font-semibold">{ex.name}</div>
                          <div className="text-[11px] text-slate-400 truncate">{ex.title}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* SECTION 2: OHLCV & DATA VALIDATION */}
          {activeSection === 'ohlcv' && (
            <div className="space-y-6">
              <div className={`border rounded-2xl p-5 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center space-x-2">
                    <ShieldCheck className="h-4 w-4 text-emerald-500" />
                    <h2 className="text-xs font-mono font-bold uppercase tracking-wider">Market Data Validation Audit — {activeStock.ticker}</h2>
                  </div>
                  <span className="text-xs font-mono font-bold px-2.5 py-0.5 rounded bg-emerald-500/10 text-emerald-500 border border-emerald-500/20">
                    {ohlcvDetails?.data_validation?.validation_status || 'Verified & Clean'}
                  </span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs font-mono">
                  <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                    <span className="text-[10px] text-slate-400 block">RAW ROWS</span>
                    <span className="text-base font-bold">{ohlcvDetails?.data_validation?.total_raw_rows ?? historicalCandles.length}</span>
                  </div>
                  <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                    <span className="text-[10px] text-slate-400 block">VALID ROWS</span>
                    <span className="text-base font-bold text-emerald-500">{ohlcvDetails?.data_validation?.valid_rows ?? historicalCandles.length}</span>
                  </div>
                  <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                    <span className="text-[10px] text-slate-400 block">DUPLICATES REMOVED</span>
                    <span className="text-base font-bold">{ohlcvDetails?.data_validation?.duplicates_removed ?? 0}</span>
                  </div>
                  <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                    <span className="text-[10px] text-slate-400 block">MISSING (NaN) DROPPED</span>
                    <span className="text-base font-bold">{ohlcvDetails?.data_validation?.missing_values_dropped ?? 0}</span>
                  </div>
                  <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                    <span className="text-[10px] text-slate-400 block">INCONSISTENT FIXED</span>
                    <span className="text-base font-bold">{ohlcvDetails?.data_validation?.inconsistent_rows_dropped ?? 0}</span>
                  </div>
                </div>
              </div>

              <div className={`border rounded-2xl p-5 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
                <h2 className="text-xs font-mono font-bold uppercase tracking-wider mb-3">
                  Historical OHLCV Dataset ({historicalCandles.length} Trading Days)
                </h2>
                <div className="overflow-x-auto max-h-[480px] overflow-y-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className={`sticky top-0 ${isDark ? 'bg-slate-900' : 'bg-white'}`}>
                      <tr className={`border-b uppercase ${isDark ? 'border-slate-800 text-slate-400' : 'border-slate-200 text-slate-500'}`}>
                        <th className="py-2.5 px-3">Date</th>
                        <th className="py-2.5 px-3 text-right">Open</th>
                        <th className="py-2.5 px-3 text-right">High</th>
                        <th className="py-2.5 px-3 text-right">Low</th>
                        <th className="py-2.5 px-3 text-right">Close</th>
                        <th className="py-2.5 px-3 text-right">Volume</th>
                      </tr>
                    </thead>
                    <tbody className={`divide-y ${isDark ? 'divide-slate-800/60' : 'divide-slate-100'}`}>
                      {[...historicalCandles].reverse().map((row, idx) => (
                        <tr key={idx} className={isDark ? 'hover:bg-slate-800/30' : 'hover:bg-slate-50'}>
                          <td className="py-2 px-3 font-semibold">{row.date}</td>
                          <td className="py-2 px-3 text-right">{formatPrice(row.open, activeCurrency)}</td>
                          <td className="py-2 px-3 text-right text-emerald-500">{formatPrice(row.high, activeCurrency)}</td>
                          <td className="py-2 px-3 text-right text-rose-500">{formatPrice(row.low, activeCurrency)}</td>
                          <td className="py-2 px-3 text-right font-bold">{formatPrice(row.close, activeCurrency)}</td>
                          <td className="py-2 px-3 text-right text-slate-400">{Number(row.volume).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* SECTION 3: FINANCIAL STATEMENTS */}
          {activeSection === 'financials' && (
            <div className={`border rounded-2xl p-5 space-y-4 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-sm font-mono font-bold uppercase tracking-wider">Audited Financial Statements // {activeStock.ticker}</h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    Source: {financialStatements?.data_source || 'yfinance API'} • Retrieved: {financialStatements?.retrieved_at || 'Live'}
                  </p>
                </div>
                <div className="flex space-x-2">
                  {[
                    { id: 'income', label: 'Income Statement' },
                    { id: 'balance', label: 'Balance Sheet' },
                    { id: 'cashflow', label: 'Cash Flow' },
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      onClick={() => setFinancialSubTab(tab.id)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-mono font-bold cursor-pointer transition ${
                        financialSubTab === tab.id
                          ? 'bg-sky-600 text-white'
                          : isDark
                          ? 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                          : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
              </div>

              {financialSubTab === 'income' && renderFinancialTable(financialStatements?.income_statement)}
              {financialSubTab === 'balance' && renderFinancialTable(financialStatements?.balance_sheet)}
              {financialSubTab === 'cashflow' && renderFinancialTable(financialStatements?.cash_flow)}
            </div>
          )}

          {/* SECTION 4: FUNDAMENTAL ANALYSIS AGENT (Module 3) */}
          {activeSection === 'fundamental' && (
            <div className="space-y-6">
              {loadingFundamental && !fundamentalReport ? (
                <div className={`border rounded-2xl p-10 text-center font-mono text-xs ${isDark ? 'bg-slate-900 border-slate-800 text-slate-400' : 'bg-white border-slate-200 text-slate-500'}`}>
                  <RefreshCw className="h-6 w-6 animate-spin mx-auto mb-2 text-emerald-500" />
                  Running Fundamental Analysis Agent for {activeStock.ticker}...
                </div>
              ) : fundamentalReport ? (
                <FundamentalAnalysisView
                  report={fundamentalReport}
                  isDark={isDark}
                  formatLargeNumber={formatLargeNumber}
                />
              ) : (
                <div className="p-8 text-center text-xs font-mono text-slate-400">
                  Select a stock to run the Fundamental Analysis Agent.
                </div>
              )}
            </div>
          )}

          {/* SECTION 5: TECHNICAL ANALYSIS AGENT (Module 4) */}
          {activeSection === 'technical' && (
            <div className="space-y-6">
              {loadingTechnical && !technicalReport ? (
                <div className={`border rounded-2xl p-10 text-center font-mono text-xs ${isDark ? 'bg-slate-900 border-slate-800 text-slate-400' : 'bg-white border-slate-200 text-slate-500'}`}>
                  <RefreshCw className="h-6 w-6 animate-spin mx-auto mb-2 text-sky-500" />
                  Running Technical Analysis Agent for {activeStock.ticker}...
                </div>
              ) : technicalReport ? (
                <TechnicalAnalysisView
                  report={technicalReport}
                  currency={activeCurrency}
                  isDark={isDark}
                />
              ) : (
                <div className="p-8 text-center text-xs font-mono text-slate-400">
                  Select a stock to run the Technical Analysis Agent.
                </div>
              )}
            </div>
          )}

          {/* SECTION 5B: NEWS & SENTIMENT ANALYSIS AGENT (Module 5) */}
          {activeSection === 'news' && (
            <NewsSentimentView
              data={newsReport}
              loading={loadingNews}
              ticker={activeStock.ticker}
              isDark={isDark}
              onRefresh={() => {
                setLoadingNews(true);
                agentsAPI.getNews(activeStock.ticker, activeStock.market, preferences.analysis_period)
                  .then((newsRes) => setNewsReport(newsRes))
                  .catch((e) => console.warn('News agent refresh notice:', e))
                  .finally(() => setLoadingNews(false));
              }}
            />
          )}

          {/* SECTION 6: WATCHLIST */}
          {activeSection === 'watchlist' && (
            <div className={`border rounded-2xl p-5 space-y-4 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-mono font-bold uppercase tracking-wider">Personal Watchlist ({watchlist.length})</h2>
                  <p className="text-xs text-slate-400 mt-0.5">Use the search bar above to find any company by name or ticker and click "+ Watchlist".</p>
                </div>
                <button
                  onClick={handleRefreshWatchlist}
                  className="px-3 py-1.5 rounded-xl bg-sky-500/10 text-sky-500 border border-sky-500/20 text-xs font-mono font-bold flex items-center space-x-1.5 cursor-pointer"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${refreshingWatchlist ? 'animate-spin' : ''}`} />
                  <span>Refresh Live Feed</span>
                </button>
              </div>
              {watchlistError && (
                <p className="text-xs text-rose-500 font-mono">{watchlistError}</p>
              )}
              {watchlist.length === 0 ? (
                <div className="p-8 text-center text-xs font-mono text-slate-400">
                  Your watchlist is empty. Search any company name or ticker in the top search bar and click <strong>+ Watchlist</strong> to save it here.
                </div>
              ) : (
                <div className="divide-y divide-slate-800/40">
                  {watchlist.map((stock) => (
                    <div
                      key={stock.ticker}
                      onClick={() => {
                        fetchCompleteAnalysis(stock.ticker, stock.market || preferences.market, preferences.analysis_period);
                        setActiveSection('overview');
                      }}
                      className={`py-3 px-3 flex items-center justify-between rounded-xl cursor-pointer transition ${
                        isDark ? 'hover:bg-slate-800/50' : 'hover:bg-slate-50'
                      }`}
                    >
                      <div>
                        <div className="flex items-center space-x-2">
                          <span className="font-mono font-bold text-sm">{stock.ticker}</span>
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-sky-500/10 text-sky-400">{stock.market}</span>
                        </div>
                        <span className="text-xs text-slate-400">{stock.name}</span>
                      </div>
                      <div className="flex items-center space-x-4">
                        <div className="text-right font-mono">
                          <div className="text-sm font-bold">{stock.price}</div>
                          <div className={`text-xs font-bold ${stock.isPositive ? 'text-emerald-500' : 'text-rose-500'}`}>{stock.change}</div>
                        </div>
                        <button
                          onClick={(e) => handleRemoveStock(stock.ticker, e)}
                          className="p-1.5 text-slate-400 hover:text-rose-500 cursor-pointer"
                          title="Remove from Watchlist"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* SECTION 5: RESEARCH HISTORY */}
          {activeSection === 'history' && (
            <div className={`border rounded-2xl p-5 space-y-4 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-mono font-bold uppercase tracking-wider">User Research History</h2>
                <span className="text-xs font-mono text-slate-400">{researchHistory.length} Tasks Recorded</span>
              </div>
              {researchHistory.length === 0 ? (
                <div className="p-8 text-center text-xs font-mono text-slate-400">
                  No research tasks recorded yet. Click "Save Research Task" in the top bar to save a research task.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400 uppercase">
                        <th className="py-2.5 px-3">Task ID</th>
                        <th className="py-2.5 px-3">Ticker</th>
                        <th className="py-2.5 px-3">Market</th>
                        <th className="py-2.5 px-3">Period</th>
                        <th className="py-2.5 px-3">Status</th>
                        <th className="py-2.5 px-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/40">
                      {researchHistory.map((task) => (
                        <tr key={task.task_id}>
                          <td className="py-2.5 px-3 text-slate-400">#{task.task_id}</td>
                          <td className="py-2.5 px-3 font-bold">{task.ticker}</td>
                          <td className="py-2.5 px-3 text-sky-400">{task.market}</td>
                          <td className="py-2.5 px-3">{task.requested_period || '1 Year'}</td>
                          <td className="py-2.5 px-3">
                            <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-500 border border-emerald-500/20 text-[10px]">
                              {task.status}
                            </span>
                          </td>
                          <td className="py-2.5 px-3 text-right">
                            <button
                              onClick={() => {
                                fetchCompleteAnalysis(task.ticker, task.market, task.requested_period || preferences.analysis_period);
                                setActiveSection('overview');
                              }}
                              className="text-sky-400 hover:underline font-bold cursor-pointer inline-flex items-center space-x-1"
                            >
                              <span>Load in Workspace</span>
                              <ExternalLink className="h-3 w-3" />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* SECTION 6: PREFERENCES */}
          {activeSection === 'preferences' && (
            <div className={`border rounded-2xl p-6 max-w-xl space-y-5 shadow-sm ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
              <div>
                <h2 className="text-sm font-mono font-bold uppercase tracking-wider">Research Workspace Preferences</h2>
                <p className="text-xs text-slate-400 mt-1">Saved directly to your PostgreSQL profile (`user_preferences` table).</p>
              </div>
              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-mono font-bold mb-1.5">Default Stock Market</label>
                  <select
                    value={preferences.market}
                    onChange={(e) => handleSavePreferences(e.target.value, preferences.analysis_period)}
                    className={`w-full border rounded-xl px-3 py-2 text-xs font-mono ${
                      isDark ? 'bg-slate-950 border-slate-700 text-sky-400' : 'bg-white border-slate-300 text-slate-900'
                    }`}
                  >
                    <option value="NSE">NSE (India)</option>
                    <option value="BSE">BSE (India)</option>
                    <option value="NASDAQ">NASDAQ (US)</option>
                    <option value="NYSE">NYSE (US)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-mono font-bold mb-1.5">Default Analysis Period</label>
                  <select
                    value={preferences.analysis_period}
                    onChange={(e) => handleSavePreferences(preferences.market, e.target.value)}
                    className={`w-full border rounded-xl px-3 py-2 text-xs font-mono ${
                      isDark ? 'bg-slate-950 border-slate-700 text-slate-200' : 'bg-white border-slate-300 text-slate-900'
                    }`}
                  >
                    {PERIOD_OPTIONS.map((p) => (
                      <option key={p} value={p}>{p}</option>
                    ))}
                  </select>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
};

export default Dashboard;
