import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  TrendingUp,
  Activity,
  Layers,
  Search,
  RefreshCw,
  BarChart3,
  SlidersHorizontal,
  Sparkles,
  LineChart,
  CheckCircle2,
  Bookmark,
  Settings2,
  Download,
  Printer,
  Cpu,
} from 'lucide-react';
import HistoricalPriceChart from './components/HistoricalPriceChart';
import PDFExportButton from '../../components/ui/PDFExportButton';
import CompanyAutocompleteInput from '../../components/ui/CompanyAutocompleteInput';
import SMAChart from './components/SMAChart';
import EMAChart from './components/EMAChart';
import RSIChart from './components/RSIChart';
import MACDChart from './components/MACDChart';
import HistoricalVolatilityChart from './components/HistoricalVolatilityChart';
import TechnicalConditionsView from './components/TechnicalConditionsView';
import TechnicalOverviewCard from './components/TechnicalOverviewCard';
import IndicatorAgreementPanel from './components/IndicatorAgreementPanel';
import IndicatorConfigModal from './components/IndicatorConfigModal';
import MultiStockComparisonView from './components/MultiStockComparisonView';
import MLAnalysisPanel from './components/MLAnalysisPanel';
import {
  exportTechnicalAnalysisCSV,
  printTechnicalAnalysisReport,
} from './services/exportUtils';
import {
  fetchPriceTrend,
  fetchStockHistory,
  fetchSMA,
  fetchEMA,
  fetchRSI,
  fetchMACD,
  fetchHistoricalVolatility,
  fetchTechnicalConditions,
  fetchMLSummary,
  fetchMLPriceForecast,
  cleanTicker,
} from './services/technicalAnalysisService';

const STORAGE_PREFS_KEY = 'sai_technical_analysis_prefs';

const QUICK_TICKERS = ['INFY.NS', 'TCS.NS', 'RELIANCE.NS', 'AAPL', 'MSFT', 'NVDA'];
const PERIODS = ['1mo', '3mo', '6mo', '1y', '2y', '5y', 'max'];

const TABS = [
  { id: 'price', label: 'Price & Trend', icon: LineChart },
  { id: 'sma', label: 'SMA', icon: TrendingUp },
  { id: 'ema', label: 'EMA', icon: Activity },
  { id: 'rsi', label: 'RSI', icon: BarChart3 },
  { id: 'macd', label: 'MACD', icon: Layers },
  { id: 'volatility', label: 'Volatility', icon: Sparkles },
  { id: 'conditions', label: 'Conditions', icon: CheckCircle2 },
  { id: 'compare', label: 'Compare', icon: Layers },
  { id: 'ml', label: 'ML Insights', icon: Cpu },
  { id: 'all', label: 'Overview (All)', icon: SlidersHorizontal },
];

export default function TechnicalAnalysisDashboard({
  ticker,
  initialTicker = 'INFY.NS',
  period: propPeriod,
  initialPeriod = '6mo',
} = {}) {
  // Read saved indicator preferences from localStorage
  const initialPrefs = useMemo(() => {
    try {
      const raw = localStorage.getItem(STORAGE_PREFS_KEY);
      if (raw) return JSON.parse(raw);
    } catch {
      // Fallback
    }
    return {};
  }, []);

  const resolvedTicker = ticker || initialTicker || 'INFY.NS';
  const resolvedPeriod = propPeriod || initialPrefs.period || initialPeriod || '6mo';

  const [tickerInput, setTickerInput] = useState(resolvedTicker);
  const [activeTicker, setActiveTicker] = useState(resolvedTicker);
  const [period, setPeriod] = useState(resolvedPeriod);
  const [activeTab, setActiveTab] = useState('price');

  const [prevTickerProp, setPrevTickerProp] = useState(ticker);
  if (ticker && ticker !== prevTickerProp) {
    setPrevTickerProp(ticker);
    setTickerInput(ticker);
    setActiveTicker(ticker);
  }

  // Indicator parameter states with localStorage hydration
  const [smaWindow, setSmaWindow] = useState(initialPrefs.smaWindow ?? 20);
  const [emaWindow, setEmaWindow] = useState(initialPrefs.emaWindow ?? 20);
  const [rsiWindow, setRsiWindow] = useState(initialPrefs.rsiWindow ?? 14);
  const [macdParams, setMacdParams] = useState({
    fast: initialPrefs.macdFast ?? 12,
    slow: initialPrefs.macdSlow ?? 26,
    signal: initialPrefs.macdSignal ?? 9,
  });
  const [volatilityWindow, setVolatilityWindow] = useState(initialPrefs.volatilityWindow ?? 20);

  // Modal & Watchlist states
  const [isConfigOpen, setIsConfigOpen] = useState(false);
  const [watchlist, setWatchlist] = useState([]);
  const [watchlistActionInProgress, setWatchlistActionInProgress] = useState(false);
  const [exportNotice, setExportNotice] = useState(null);

  // Data states
  const [trendData, setTrendData] = useState(null);
  const [historyData, setHistoryData] = useState(null);
  const [smaData, setSmaData] = useState(null);
  const [emaData, setEmaData] = useState(null);
  const [rsiData, setRsiData] = useState(null);
  const [macdData, setMacdData] = useState(null);
  const [volatilityData, setVolatilityData] = useState(null);
  const [conditionsData, setConditionsData] = useState(null);
  const [mlSummaryData, setMlSummaryData] = useState(null);
  const [mlPriceForecastData, setMlPriceForecastData] = useState(null);
  const [mlPeriod, setMlPeriod] = useState('2y');

  // Loading & Error states
  const [loadingMap, setLoadingMap] = useState({});
  const [errorMap, setErrorMap] = useState({});

  const setItemLoading = (key, val) => {
    setLoadingMap((prev) => ({ ...prev, [key]: val }));
  };

  const setItemError = (key, val) => {
    setErrorMap((prev) => ({ ...prev, [key]: val }));
  };

  // Determine currency based on active ticker
  const currency = useMemo(() => {
    const sym = activeTicker.toUpperCase();
    return sym.endsWith('.NS') || sym.endsWith('.BO') ? 'INR' : 'USD';
  }, [activeTicker]);

  // Fetch user's saved watchlist on mount
  const fetchUserWatchlist = useCallback(async () => {
    try {
      const res = await fetch('/api/watchlist', { credentials: 'include' });
      if (res.ok) {
        const json = await res.json();
        setWatchlist(Array.isArray(json.data) ? json.data : []);
      }
    } catch {
      // Non-blocking watchlist retrieval
    }
  }, []);

  useEffect(() => {
    fetchUserWatchlist();
  }, [fetchUserWatchlist]);

  // Check if active stock is in user's saved watchlist
  const isInWatchlist = useMemo(() => {
    const clean = cleanTicker(activeTicker).toUpperCase();
    return watchlist.some((item) => (item.ticker || '').toUpperCase() === clean);
  }, [watchlist, activeTicker]);

  // Toggle watchlist bookmark
  const handleToggleWatchlist = async () => {
    const clean = cleanTicker(activeTicker).toUpperCase();
    if (!clean || watchlistActionInProgress) return;
    setWatchlistActionInProgress(true);

    try {
      if (isInWatchlist) {
        // Remove from watchlist
        const found = watchlist.find((item) => (item.ticker || '').toUpperCase() === clean);
        if (found?.id) {
          const res = await fetch(`/api/watchlist/${found.id}`, {
            method: 'DELETE',
            credentials: 'include',
          });
          if (res.ok) {
            setWatchlist((prev) => prev.filter((item) => item.id !== found.id));
          }
        }
      } else {
        // Add to watchlist
        const res = await fetch('/api/watchlist', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ ticker: clean }),
        });
        if (res.ok) {
          const json = await res.json();
          if (json.data) {
            setWatchlist((prev) => [json.data, ...prev]);
          } else {
            fetchUserWatchlist();
          }
        }
      }
    } catch {
      // Non-blocking
    } finally {
      setWatchlistActionInProgress(false);
    }
  };

  // Fetch individual indicators
  const loadTrend = useCallback(async (sym, p) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('trend', true);
    setItemError('trend', null);
    try {
      const [trendRes, histRes] = await Promise.all([
        fetchPriceTrend(clean, p),
        fetchStockHistory(clean, p),
      ]);
      setTrendData(trendRes);
      setHistoryData(histRes);
    } catch (err) {
      setItemError('trend', err.message || 'Failed to load historical price trend data');
    } finally {
      setItemLoading('trend', false);
    }
  }, []);

  const loadSMA = useCallback(async (sym, p, w) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('sma', true);
    setItemError('sma', null);
    try {
      const res = await fetchSMA(clean, p, w);
      setSmaData(res);
    } catch (err) {
      setItemError('sma', err.message || 'Failed to calculate SMA');
    } finally {
      setItemLoading('sma', false);
    }
  }, []);

  const loadEMA = useCallback(async (sym, p, w) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('ema', true);
    setItemError('ema', null);
    try {
      const res = await fetchEMA(clean, p, w);
      setEmaData(res);
    } catch (err) {
      setItemError('ema', err.message || 'Failed to calculate EMA');
    } finally {
      setItemLoading('ema', false);
    }
  }, []);

  const loadRSI = useCallback(async (sym, p, w) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('rsi', true);
    setItemError('rsi', null);
    try {
      const res = await fetchRSI(clean, p, w);
      setRsiData(res);
    } catch (err) {
      setItemError('rsi', err.message || 'Failed to calculate RSI');
    } finally {
      setItemLoading('rsi', false);
    }
  }, []);

  const loadMACD = useCallback(async (sym, p, f, s, sig) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('macd', true);
    setItemError('macd', null);
    try {
      const res = await fetchMACD(clean, p, f, s, sig);
      setMacdData(res);
    } catch (err) {
      setItemError('macd', err.message || 'Failed to calculate MACD');
    } finally {
      setItemLoading('macd', false);
    }
  }, []);

  const loadVolatility = useCallback(async (sym, p, w) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('volatility', true);
    setItemError('volatility', null);
    try {
      const res = await fetchHistoricalVolatility(clean, p, w);
      setVolatilityData(res);
    } catch (err) {
      setItemError('volatility', err.message || 'Failed to calculate volatility');
    } finally {
      setItemLoading('volatility', false);
    }
  }, []);

  const loadConditions = useCallback(async (sym, p) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('conditions', true);
    setItemError('conditions', null);
    try {
      const res = await fetchTechnicalConditions(clean, p, {
        sma_window: smaWindow,
        ema_window: emaWindow,
        rsi_window: rsiWindow,
        fast_window: macdParams.fast,
        slow_window: macdParams.slow,
        signal_window: macdParams.signal,
        volatility_window: volatilityWindow,
      });
      setConditionsData(res);
    } catch (err) {
      setItemError('conditions', err.message || 'Failed to identify technical conditions');
    } finally {
      setItemLoading('conditions', false);
    }
  }, [smaWindow, emaWindow, rsiWindow, macdParams, volatilityWindow]);

  const loadMLSummary = useCallback(async (sym, p) => {
    const clean = cleanTicker(sym);
    if (!clean) return;
    setItemLoading('ml', true);
    setItemError('ml', null);
    try {
      const [res, forecastRes] = await Promise.all([
        fetchMLSummary(clean, p),
        fetchMLPriceForecast(clean, p),
      ]);
      setMlSummaryData(res);
      setMlPriceForecastData(forecastRes);
    } catch (err) {
      setItemError('ml', err.message || 'Failed to train and evaluate ML models');
    } finally {
      setItemLoading('ml', false);
    }
  }, []);

  // Fetch relevant data on active ticker / period / tab change
  useEffect(() => {
    let ignore = false;
    const fetchIndicators = async () => {
      if (!activeTicker || ignore) return;
      if (activeTab === 'price' || activeTab === 'all') {
        await loadTrend(activeTicker, period);
      }
      if (activeTab === 'sma' || activeTab === 'all') {
        await loadSMA(activeTicker, period, smaWindow);
      }
      if (activeTab === 'ema' || activeTab === 'all') {
        await loadEMA(activeTicker, period, emaWindow);
      }
      if (activeTab === 'rsi' || activeTab === 'all') {
        await loadRSI(activeTicker, period, rsiWindow);
      }
      if (activeTab === 'macd' || activeTab === 'all') {
        await loadMACD(activeTicker, period, macdParams.fast, macdParams.slow, macdParams.signal);
      }
      if (activeTab === 'volatility' || activeTab === 'all') {
        await loadVolatility(activeTicker, period, volatilityWindow);
      }
      if (activeTab === 'conditions' || activeTab === 'all') {
        await loadConditions(activeTicker, period);
      }
      if (activeTab === 'ml') {
        await loadMLSummary(activeTicker, mlPeriod);
      }
      // In compare mode, also load trend data for base ticker
      if (activeTab === 'compare') {
        await loadTrend(activeTicker, period);
      }
    };
    fetchIndicators();
    return () => {
      ignore = true;
    };
  }, [
    activeTicker,
    period,
    mlPeriod,
    activeTab,
    smaWindow,
    emaWindow,
    rsiWindow,
    macdParams,
    volatilityWindow,
    loadTrend,
    loadSMA,
    loadEMA,
    loadRSI,
    loadMACD,
    loadVolatility,
    loadConditions,
    loadMLSummary,
  ]);

  const handleTickerSubmit = (e) => {
    if (e && e.preventDefault) e.preventDefault();
    const clean = cleanTicker(tickerInput);
    if (clean) {
      setActiveTicker(clean);
    }
  };

  const handleQuickSelect = (sym) => {
    const clean = cleanTicker(sym);
    setTickerInput(clean);
    setActiveTicker(clean);
  };

  const handleRefreshAll = () => {
    loadTrend(activeTicker, period);
    loadSMA(activeTicker, period, smaWindow);
    loadEMA(activeTicker, period, emaWindow);
    loadRSI(activeTicker, period, rsiWindow);
    loadMACD(activeTicker, period, macdParams.fast, macdParams.slow, macdParams.signal);
    loadVolatility(activeTicker, period, volatilityWindow);
    loadConditions(activeTicker, period);
  };

  // Handle saving new indicator configuration
  const handleSaveConfig = (newConfig) => {
    if (newConfig.smaWindow) setSmaWindow(newConfig.smaWindow);
    if (newConfig.emaWindow) setEmaWindow(newConfig.emaWindow);
    if (newConfig.rsiWindow) setRsiWindow(newConfig.rsiWindow);
    if (newConfig.macdFast && newConfig.macdSlow && newConfig.macdSignal) {
      setMacdParams({
        fast: newConfig.macdFast,
        slow: newConfig.macdSlow,
        signal: newConfig.macdSignal,
      });
    }
    if (newConfig.volatilityWindow) setVolatilityWindow(newConfig.volatilityWindow);
    if (newConfig.period) setPeriod(newConfig.period);
  };

  // Handle Export CSV
  const handleExportCSV = () => {
    try {
      const fileName = exportTechnicalAnalysisCSV({
        ticker: activeTicker,
        period,
        currency,
        trendData,
        historyData,
        smaData,
        emaData,
        rsiData,
        macdData,
        volatilityData,
        conditionsData,
      });
      setExportNotice(`Exported ${fileName} successfully.`);
      setTimeout(() => setExportNotice(null), 4000);
    } catch {
      setExportNotice('Export failed. Please ensure data is loaded.');
      setTimeout(() => setExportNotice(null), 4000);
    }
  };

  // Handle Print Institutional Report
  const handlePrintReport = () => {
    printTechnicalAnalysisReport();
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto py-2" data-testid="technical-analysis-dashboard">
      {/* ── Top Header Search & Control Card ── */}
      <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                <BarChart3 className="h-4 w-4" />
              </div>
              <div>
                <h1 className="text-base font-bold text-white tracking-tight flex items-center gap-2">
                  <span>Technical Analysis Agent</span>
                  <span className="px-1.5 py-0.2 rounded text-[9px] font-mono font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    MODULE 4 ACTIVE
                  </span>
                </h1>
                <p className="text-[11px] text-zinc-400 font-mono">
                  Price Trends, Moving Averages (SMA/EMA), Momentum (RSI/MACD), Volatility & Conditions
                </p>
              </div>
            </div>
          </div>

          {/* Ticker Search & Execution Bar */}
          <div className="flex items-center gap-2 flex-wrap">
            <form onSubmit={handleTickerSubmit} className="flex items-center gap-2">
              <CompanyAutocompleteInput
                value={tickerInput}
                onChange={setTickerInput}
                onSelect={(item) => {
                  const chosen = cleanTicker(item.ticker) || item.ticker;
                  setTickerInput(chosen);
                  setActiveTicker(chosen);
                }}
                placeholder="Search company or ticker (e.g. Infosys, AAPL)"
                ariaLabel="Technical Analysis company or ticker search"
                inputClassName="input-base w-48 sm:w-60 py-1.5 px-3 text-xs font-mono"
              />
              <button
                type="submit"
                className="btn-primary py-1.5 px-3.5 text-xs font-mono flex items-center gap-1.5"
              >
                <Search className="h-3.5 w-3.5" />
                <span>Analyze</span>
              </button>
            </form>

            <button
              type="button"
              onClick={() => setIsConfigOpen(true)}
              title="Configure Indicators & Periods"
              className="btn-secondary p-1.5"
            >
              <Settings2 className="h-4 w-4 text-blue-600" />
            </button>

            <button
              type="button"
              onClick={handleExportCSV}
              title="Export Full Technical Analysis to CSV"
              className="p-1.5 rounded-xl border border-white/[0.1] text-zinc-400 hover:text-white hover:bg-white/[0.05] transition-colors"
            >
              <Download className="h-4 w-4 text-emerald-400" />
            </button>

            <button
              type="button"
              onClick={handlePrintReport}
              title="Print Clean Institutional Report"
              className="p-1.5 rounded-xl border border-white/[0.1] text-zinc-400 hover:text-white hover:bg-white/[0.05] transition-colors hidden sm:block"
            >
              <Printer className="h-4 w-4 text-zinc-300" />
            </button>

            <PDFExportButton
              disabled={!activeTicker}
              buildReport={() => {
                const indicatorRows = [
                  ['Trend Direction', trendData?.trend_direction || trendData?.direction || 'Unavailable', trendData?.total_return_pct !== undefined ? `${Number(trendData.total_return_pct).toFixed(2)}% return` : 'Unavailable'],
                  [`SMA (${smaWindow})`, smaData?.latest_sma !== undefined ? Number(smaData.latest_sma).toFixed(2) : 'Unavailable', smaData?.signal || 'Unavailable'],
                  [`EMA (${emaWindow})`, emaData?.latest_ema !== undefined ? Number(emaData.latest_ema).toFixed(2) : 'Unavailable', emaData?.signal || 'Unavailable'],
                  [`RSI (${rsiWindow})`, rsiData?.latest_rsi !== undefined ? Number(rsiData.latest_rsi).toFixed(2) : 'Unavailable', rsiData?.regime || rsiData?.signal || 'Unavailable'],
                  [`MACD (${macdParams.fast}/${macdParams.slow}/${macdParams.signal})`, macdData?.latest_macd !== undefined ? Number(macdData.latest_macd).toFixed(3) : 'Unavailable', macdData?.signal_interpretation || macdData?.signal || 'Unavailable'],
                  [`Volatility (${volatilityWindow}d)`, volatilityData?.annualized_volatility !== undefined ? `${(Number(volatilityData.annualized_volatility) * 100).toFixed(2)}%` : 'Unavailable', volatilityData?.regime || 'Unavailable'],
                ];
                const mlRows = mlSummaryData?.tasks
                  ? Object.entries(mlSummaryData.tasks).map(([k, v]) => [
                      k.toUpperCase(),
                      v?.prediction || v?.signal || 'Unavailable',
                      v?.confidence !== undefined ? `${(Number(v.confidence) * 100).toFixed(1)}%` : 'Unavailable',
                      v?.accuracy !== undefined ? `${(Number(v.accuracy) * 100).toFixed(1)}%` : 'Unavailable',
                    ])
                  : [];
                const forecastRows = Array.isArray(mlPriceForecastData?.forecast_points)
                  ? mlPriceForecastData.forecast_points.map((pt) => [
                      pt.date || pt.horizon || 'Forecast',
                      pt.predicted_price !== undefined ? Number(pt.predicted_price).toFixed(2) : 'Unavailable',
                      pt.lower_bound !== undefined ? Number(pt.lower_bound).toFixed(2) : 'N/A',
                      pt.upper_bound !== undefined ? Number(pt.upper_bound).toFixed(2) : 'N/A',
                    ])
                  : [];
                return {
                  title: 'Technical Analysis & ML Forecast Report',
                  sectionName: `Module 4 — Indicators & ML Forecasting (${activeTab})`,
                  ticker: activeTicker,
                  period,
                  dataSource: historyData?.data_source || 'Market OHLCV',
                  executiveSummary: conditionsData?.summary || conditionsData?.overall_assessment || '',
                  kpis: [
                    { label: 'Active Ticker', value: activeTicker },
                    { label: 'Currency', value: currency },
                    { label: 'Analysis Period', value: period },
                    { label: 'ML Horizon Period', value: mlPeriod },
                    { label: 'Overall Signal', value: conditionsData?.overall_signal || trendData?.trend_direction || 'Unavailable' },
                  ],
                  chartSelectors: [{ selector: 'main svg', title: `${activeTicker} Technical / ML Chart`, all: true }],
                  sections: [
                    { heading: 'Technical Indicators Summary', columns: ['Indicator', 'Latest Value', 'Signal / Regime'], rows: indicatorRows },
                    ...(mlRows.length > 0 ? [{ heading: 'ML Classification & Regime Predictions', columns: ['Task', 'Prediction', 'Confidence', 'CV Accuracy'], rows: mlRows }] : []),
                    ...(forecastRows.length > 0 ? [{ heading: 'ML Price Forecast Trajectory', columns: ['Date / Horizon', 'Predicted Price', 'Lower Bound', 'Upper Bound'], rows: forecastRows }] : []),
                  ],
                };
              }}
            />

            <button
              type="button"
              onClick={handleRefreshAll}
              title="Refresh All Indicator Telemetry"
              className="p-1.5 rounded-xl border border-white/[0.1] text-zinc-400 hover:text-white hover:bg-white/[0.05] transition-colors"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Watchlist Quick-Select Bar (if user has saved stocks) */}
        {watchlist.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap pt-2.5 border-t border-white/[0.06]">
            <span className="text-[10px] font-mono text-rose-400 font-semibold pr-1 flex items-center gap-1">
              <Bookmark className="h-3 w-3" />
              WATCHLIST:
            </span>
            {watchlist.slice(0, 8).map((item) => {
              const sym = item.ticker;
              const isSelected = activeTicker.toUpperCase() === sym.toUpperCase();
              return (
                <button
                  key={sym}
                  type="button"
                  onClick={() => handleQuickSelect(sym)}
                  className={`px-2 py-0.5 text-[10px] font-mono rounded-lg transition-colors border flex items-center gap-1 ${
                    isSelected
                      ? 'bg-rose-500/20 text-rose-300 font-bold border-rose-500/40 shadow-sm shadow-rose-950/20'
                      : 'bg-white/[0.02] text-zinc-400 border-white/[0.06] hover:text-white hover:bg-white/[0.06]'
                  }`}
                >
                  <span>{sym}</span>
                </button>
              );
            })}
          </div>
        )}

        {/* Quick Tickers & Period Selector */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2.5 border-t border-white/[0.06]">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-[10px] font-mono text-zinc-500 pr-1">BENCHMARK TICKERS:</span>
            {QUICK_TICKERS.map((sym) => (
              <button
                key={sym}
                type="button"
                onClick={() => handleQuickSelect(sym)}
                className={`px-2 py-0.5 text-[10px] font-mono rounded-lg transition-colors border ${
                  activeTicker === sym
                    ? 'bg-cyan-500/20 text-cyan-300 font-bold border-cyan-500/40'
                    : 'bg-white/[0.02] text-zinc-400 border-white/[0.06] hover:text-white hover:bg-white/[0.06]'
                }`}
              >
                {sym}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1">
            <span className="text-[10px] font-mono text-zinc-500 pr-1">PERIOD:</span>
            {PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPeriod(p)}
                className={`px-2 py-0.5 text-[10px] font-mono rounded transition-colors ${
                  period === p
                    ? 'bg-white/[0.15] text-white font-bold'
                    : 'text-zinc-400 hover:text-white hover:bg-white/[0.05]'
                }`}
              >
                {p.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        {/* Export Notification Banner */}
        {exportNotice && (
          <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs font-mono flex items-center justify-between">
            <span>{exportNotice}</span>
            <button
              type="button"
              onClick={() => setExportNotice(null)}
              className="text-[10px] text-zinc-400 hover:text-white"
            >
              Dismiss
            </button>
          </div>
        )}
      </div>

      {/* ── Institutional Technical Overview Card ── */}
      <TechnicalOverviewCard
        ticker={activeTicker}
        companyName={trendData?.company_name || activeTicker}
        period={period}
        currency={currency}
        trendData={trendData}
        historyData={historyData}
        smaData={smaData}
        emaData={emaData}
        rsiData={rsiData}
        macdData={macdData}
        volatilityData={volatilityData}
        conditionsData={conditionsData}
        loading={Boolean(
          loadingMap.trend ||
          loadingMap.sma ||
          loadingMap.ema ||
          loadingMap.rsi ||
          loadingMap.macd ||
          loadingMap.volatility
        )}
        onOpenConfig={() => setIsConfigOpen(true)}
        onExportCSV={handleExportCSV}
        onPrintReport={handlePrintReport}
        isInWatchlist={isInWatchlist}
        onToggleWatchlist={handleToggleWatchlist}
      />

      {/* ── Navigation Sub-Tabs ── */}
      <div className="flex items-center gap-1.5 overflow-x-auto pb-1 border-b border-white/[0.06]">
        {TABS.map((tab) => {
          const IconComponent = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-mono transition-all whitespace-nowrap ${
                isActive
                  ? 'bg-cyan-500/10 text-cyan-300 font-bold border border-cyan-500/30 shadow-lg shadow-cyan-950/20'
                  : 'text-zinc-400 hover:text-white hover:bg-white/[0.04] border border-transparent'
              }`}
            >
              <IconComponent className="h-3.5 w-3.5" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* ── Active Chart Panel View ── */}
      <div className="space-y-6">
        {/* A. Historical Price & Trend Chart */}
        {(activeTab === 'price' || activeTab === 'all') && (
          <div className="space-y-6">
            <HistoricalPriceChart
              data={trendData}
              historyData={historyData}
              loading={loadingMap.trend}
              error={errorMap.trend}
              period={period}
              onPeriodChange={setPeriod}
              currency={currency}
              ticker={activeTicker}
              onRefresh={() => loadTrend(activeTicker, period)}
            />

            {/* Indicator Agreement Matrix under Price Chart */}
            <IndicatorAgreementPanel
              trendData={trendData}
              smaData={smaData}
              emaData={emaData}
              rsiData={rsiData}
              macdData={macdData}
              volatilityData={volatilityData}
              ticker={activeTicker}
              period={period}
            />
          </div>
        )}

        {/* B. Simple Moving Average (SMA) */}
        {(activeTab === 'sma' || activeTab === 'all') && (
          <SMAChart
            data={smaData}
            loading={loadingMap.sma}
            error={errorMap.sma}
            window={smaWindow}
            onWindowChange={setSmaWindow}
            currency={currency}
            ticker={activeTicker}
            onRefresh={() => loadSMA(activeTicker, period, smaWindow)}
          />
        )}

        {/* C. Exponential Moving Average (EMA) */}
        {(activeTab === 'ema' || activeTab === 'all') && (
          <EMAChart
            data={emaData}
            loading={loadingMap.ema}
            error={errorMap.ema}
            window={emaWindow}
            onWindowChange={setEmaWindow}
            currency={currency}
            ticker={activeTicker}
            onRefresh={() => loadEMA(activeTicker, period, emaWindow)}
          />
        )}

        {/* D. Relative Strength Index (RSI) */}
        {(activeTab === 'rsi' || activeTab === 'all') && (
          <RSIChart
            data={rsiData}
            loading={loadingMap.rsi}
            error={errorMap.rsi}
            window={rsiWindow}
            onWindowChange={setRsiWindow}
            ticker={activeTicker}
            onRefresh={() => loadRSI(activeTicker, period, rsiWindow)}
          />
        )}

        {/* E. MACD Oscillator */}
        {(activeTab === 'macd' || activeTab === 'all') && (
          <MACDChart
            data={macdData}
            loading={loadingMap.macd}
            error={errorMap.macd}
            fastWindow={macdParams.fast}
            slowWindow={macdParams.slow}
            signalWindow={macdParams.signal}
            onParamsChange={(f, s, sig) => setMacdParams({ fast: f, slow: s, signal: sig })}
            ticker={activeTicker}
            onRefresh={() => loadMACD(activeTicker, period, macdParams.fast, macdParams.slow, macdParams.signal)}
          />
        )}

        {/* F. Historical Volatility */}
        {(activeTab === 'volatility' || activeTab === 'all') && (
          <HistoricalVolatilityChart
            data={volatilityData}
            loading={loadingMap.volatility}
            error={errorMap.volatility}
            window={volatilityWindow}
            onWindowChange={setVolatilityWindow}
            currency={currency}
            ticker={activeTicker}
            onRefresh={() => loadVolatility(activeTicker, period, volatilityWindow)}
          />
        )}

        {/* G. Predefined Technical Conditions */}
        {(activeTab === 'conditions' || activeTab === 'all') && (
          <TechnicalConditionsView
            data={conditionsData}
            loading={loadingMap.conditions}
            error={errorMap.conditions}
            period={period}
            ticker={activeTicker}
            onRefresh={() => loadConditions(activeTicker, period)}
          />
        )}

        {/* H. Multi-Stock Relative Comparison View */}
        {activeTab === 'compare' && (
          <MultiStockComparisonView
            baseTicker={activeTicker}
            period={period}
            currency={currency}
          />
        )}

        {/* I. Machine Learning Insights Layer (Tasks 1–6 & 8) */}
        {activeTab === 'ml' && (
          <MLAnalysisPanel
            data={mlSummaryData}
            priceForecastData={mlPriceForecastData}
            currency={currency}
            loading={loadingMap.ml}
            error={errorMap.ml}
            ticker={activeTicker}
            mlPeriod={mlPeriod}
            onMlPeriodChange={setMlPeriod}
            onRefresh={() => loadMLSummary(activeTicker, mlPeriod)}
          />
        )}
      </div>

      {/* ── Indicator Configuration Modal ── */}
      <IndicatorConfigModal
        isOpen={isConfigOpen}
        onClose={() => setIsConfigOpen(false)}
        initialParams={{
          smaWindow,
          emaWindow,
          rsiWindow,
          macdFast: macdParams.fast,
          macdSlow: macdParams.slow,
          macdSignal: macdParams.signal,
          volatilityWindow,
          period,
        }}
        onSave={handleSaveConfig}
      />
    </div>
  );
}
