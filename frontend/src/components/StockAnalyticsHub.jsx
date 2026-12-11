import React, { useState, useEffect } from 'react';
import {
  TrendingUp,
  TrendingDown,
  Activity,
  Clock,
  Database,
  Download,
  Building2,
  FileSpreadsheet,
  BarChart3,
  ExternalLink,
  AlertTriangle,
  X,
  Sparkles,
  Plus,
  RefreshCw,
  Loader2,
  CheckCircle2,
  Users
} from 'lucide-react';
import { stockService } from '../services/api';
import { useTheme } from '../context/ThemeContext';

export const StockAnalyticsHub = ({
  ticker,
  initialPeriod = '1y',
  onClose,
  onAddToWatchlist,
  onOpenResearch,
}) => {
  const { isDark } = useTheme();
  const [activeTab, setActiveTab] = useState('charts'); // 'charts' | 'ohlcv' | 'profile' | 'financials'
  const [financialSubTab, setFinancialSubTab] = useState('income'); // 'income' | 'balance' | 'cashflow'
  const [period, setPeriod] = useState(initialPeriod || '1y');
  
  // Data states
  const [historicalData, setHistoricalData] = useState(null);
  const [profileData, setProfileData] = useState(null);
  const [financialsData, setFinancialsData] = useState(null);

  // Loading and error states
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Fetch Historical + TSA
  const fetchHistorical = async (targetTicker, targetPeriod) => {
    try {
      setLoading(true);
      setError(null);
      const data = await stockService.getHistorical(targetTicker, targetPeriod);
      setHistoricalData(data);
    } catch (err) {
      console.error('Error fetching historical stock data:', err);
      setError(err?.response?.data?.detail || 'Failed to retrieve historical stock data from yfinance.');
    } finally {
      setLoading(false);
    }
  };

  // Fetch Profile & Financials asynchronously
  const fetchSupplementary = async (targetTicker) => {
    try {
      const [prof, fin] = await Promise.allSettled([
        stockService.getProfile(targetTicker),
        stockService.getFinancials(targetTicker),
      ]);
      if (prof.status === 'fulfilled') setProfileData(prof.value);
      if (fin.status === 'fulfilled') setFinancialsData(fin.value);
    } catch (e) {
      console.warn('Error fetching supplementary profile or financials:', e);
    }
  };

  useEffect(() => {
    if (ticker) {
      fetchHistorical(ticker, period);
      fetchSupplementary(ticker);
    }
  }, [ticker, period]);

  // Export OHLCV as CSV
  const handleExportCSV = () => {
    if (!historicalData || !historicalData.ohlcv) return;
    const headers = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'Daily Change %'];
    const rows = historicalData.ohlcv.map((r) => [
      r.date,
      r.open,
      r.high,
      r.low,
      r.close,
      r.volume,
      r.change_percent != null ? `${r.change_percent}%` : 'N/A',
    ]);
    const csvContent =
      'data:text/csv;charset=utf-8,' +
      [headers.join(','), ...rows.map((e) => e.join(','))].join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `${historicalData.ticker}_OHLCV_${historicalData.period}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  if (!ticker) return null;

  const currencySymbol = historicalData?.currency_symbol || '₹';
  const tsa = historicalData?.time_series_analysis || {};
  const histogram = tsa?.histogram || [];
  const priceSeries = tsa?.price_series || [];

  // =========================================================================
  // Pure SVG Price Chart Generation
  // =========================================================================
  const renderPriceChart = () => {
    if (!priceSeries || priceSeries.length < 2) {
      return (
        <div className="h-64 flex items-center justify-center text-slate-500 text-sm">
          Insufficient data points to render price chart
        </div>
      );
    }

    const width = 640;
    const height = 240;
    const padding = { top: 20, right: 20, bottom: 30, left: 60 };
    const chartW = width - padding.left - padding.right;
    const chartH = height - padding.top - padding.bottom;

    const allPrices = priceSeries.map((p) => p.close);
    const minP = Math.min(...allPrices);
    const maxP = Math.max(...allPrices);
    const priceRange = maxP - minP || 1;

    const getX = (i) => padding.left + (i / (priceSeries.length - 1)) * chartW;
    const getY = (val) => padding.top + chartH - ((val - minP) / priceRange) * chartH;

    // Price line path
    const pricePath = priceSeries
      .map((p, i) => `${i === 0 ? 'M' : 'L'} ${getX(i).toFixed(1)} ${getY(p.close).toFixed(1)}`)
      .join(' ');

    // SMA 20 path
    const sma20Path = priceSeries
      .map((p, i) => `${i === 0 ? 'M' : 'L'} ${getX(i).toFixed(1)} ${getY(p.sma_20).toFixed(1)}`)
      .join(' ');

    // SMA 50 path
    const sma50Path = priceSeries
      .map((p, i) => `${i === 0 ? 'M' : 'L'} ${getX(i).toFixed(1)} ${getY(p.sma_50).toFixed(1)}`)
      .join(' ');

    const lastP = priceSeries[priceSeries.length - 1];
    const isBull = lastP.close >= priceSeries[0].close;

    return (
      <div className="w-full overflow-hidden">
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-auto">
          {/* Grid lines */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct, idx) => {
            const y = padding.top + chartH * pct;
            const val = maxP - priceRange * pct;
            return (
              <g key={idx}>
                <line
                  x1={padding.left}
                  y1={y}
                  x2={width - padding.right}
                  y2={y}
                  stroke={isDark ? '#1e293b' : '#e2e8f0'}
                  strokeDasharray="4 4"
                />
                <text
                  x={padding.left - 8}
                  y={y + 4}
                  textAnchor="end"
                  fontSize="10"
                  fill={isDark ? '#64748b' : '#94a3b8'}
                  fontFamily="monospace"
                >
                  {currencySymbol}{val >= 1000 ? `${(val / 1000).toFixed(1)}k` : val.toFixed(0)}
                </text>
              </g>
            );
          })}

          {/* SMA 50 line (Amber) */}
          <path d={sma50Path} fill="none" stroke="#f59e0b" strokeWidth="1.5" opacity="0.8" />

          {/* SMA 20 line (Sky Blue) */}
          <path d={sma20Path} fill="none" stroke="#38bdf8" strokeWidth="1.5" opacity="0.9" />

          {/* Main Close Price line (Emerald or Rose) */}
          <path
            d={pricePath}
            fill="none"
            stroke={isBull ? '#10b981' : '#f43f5e'}
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* End point marker */}
          <circle
            cx={getX(priceSeries.length - 1)}
            cy={getY(lastP.close)}
            r="4"
            fill={isBull ? '#10b981' : '#f43f5e'}
          />
        </svg>

        {/* Legend */}
        <div className="flex items-center justify-between mt-2 pt-2 border-t border-slate-700/40 text-xs font-mono">
          <div className="flex items-center gap-4">
            <span className="flex items-center gap-1.5">
              <span className={`w-3 h-0.5 rounded ${isBull ? 'bg-emerald-500' : 'bg-rose-500'}`} />
              <span className={isDark ? 'text-slate-300' : 'text-slate-700'}>Close Price</span>
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-0.5 rounded bg-sky-400" />
              <span className={isDark ? 'text-slate-300' : 'text-slate-700'}>SMA 20</span>
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-3 h-0.5 rounded bg-amber-400" />
              <span className={isDark ? 'text-slate-300' : 'text-slate-700'}>SMA 50</span>
            </span>
          </div>
          <span className="text-[11px] text-slate-400">
            {priceSeries[0]?.date} → {lastP?.date}
          </span>
        </div>
      </div>
    );
  };

  return (
    <section className={`rounded-2xl border p-5 mb-8 shadow-xl transition-all ${
      isDark ? 'bg-slate-900/90 border-slate-800' : 'bg-white border-slate-200'
    }`}>
      {/* Header */}
      <div className="flex items-start justify-between flex-wrap gap-4 pb-4 border-b border-slate-800/60">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-sky-500/10 border border-sky-500/20 flex items-center justify-center text-sky-400">
            <Activity className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className={`text-lg font-bold ${isDark ? 'text-white' : 'text-slate-900'}`}>
                {historicalData?.company_name || ticker}
              </h3>
              <span className="px-2 py-0.5 rounded text-xs font-mono font-bold bg-sky-500/15 text-sky-400 border border-sky-500/30">
                {historicalData?.ticker || ticker}
              </span>
              <span className="px-2 py-0.5 rounded text-[11px] font-mono text-slate-400 border border-slate-700/50">
                {historicalData?.exchange || 'Live Exchange'}
              </span>
            </div>
            <p className="text-xs text-slate-400 flex items-center gap-2 mt-0.5">
              <span>{profileData?.sector || 'Equities'}</span>
              <span>•</span>
              <span className="flex items-center gap-1 font-mono">
                <Database className="w-3 h-3 text-emerald-400" />
                {historicalData?.data_source || 'yfinance API'} ({historicalData?.retrieved_at || 'Recent'})
              </span>
            </p>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2">
          {onAddToWatchlist && (
            <button
              onClick={() => onAddToWatchlist(historicalData?.ticker || ticker)}
              className={`px-3 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition ${
                isDark
                  ? 'bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700'
                  : 'bg-slate-100 hover:bg-slate-200 text-slate-800 border border-slate-300'
              }`}
            >
              <Plus className="w-3.5 h-3.5 text-sky-400" />
              <span>Watchlist</span>
            </button>
          )}

          <button
            onClick={handleExportCSV}
            disabled={!historicalData?.ohlcv}
            className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1.5 transition shadow-sm cursor-pointer disabled:opacity-50"
            title="Download complete OHLCV candlestick records as a CSV file"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export CSV</span>
          </button>

          {onClose && (
            <button
              onClick={onClose}
              className="p-1.5 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800 transition"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Tabs Bar */}
      <div className="flex items-center justify-between flex-wrap gap-2 mt-4 pb-3 border-b border-slate-800/40">
        <div className="flex items-center gap-1.5">
          {[
            { id: 'charts', label: 'Price Chart & Histogram', icon: BarChart3 },
            { id: 'ohlcv', label: 'OHLCV Historical Table', icon: FileSpreadsheet },
            { id: 'profile', label: 'Company Profile & Officers', icon: Building2 },
            { id: 'financials', label: 'Financial Statements', icon: Activity },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`px-3.5 py-2 rounded-xl text-xs font-semibold flex items-center gap-2 transition-all cursor-pointer ${
                  isActive
                    ? 'bg-sky-500/20 text-sky-400 border border-sky-500/40 shadow-sm'
                    : isDark
                    ? 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* Timeframe Selector (Only relevant for charts & OHLCV) */}
        {(activeTab === 'charts' || activeTab === 'ohlcv') && (
          <div className="flex items-center gap-1 bg-slate-950/60 p-1 rounded-xl border border-slate-800">
            {['1mo', '3mo', '6mo', '1y', '5y'].map((p) => (
              <button
                key={p}
                onClick={() => setPeriod(p)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-bold transition ${
                  period === p
                    ? 'bg-sky-500 text-white shadow-sm'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {p.toUpperCase()}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Loading & Error States */}
      {loading && (
        <div className="h-64 flex flex-col items-center justify-center space-y-3">
          <Loader2 className="w-7 h-7 text-sky-400 animate-spin" />
          <p className="text-xs text-slate-400 font-mono">
            Fetching real-time financial statements & OHLCV data from yfinance...
          </p>
        </div>
      )}

      {error && !loading && (
        <div className="my-6 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 1: CHARTS & RETURN HISTOGRAM                                   */}
      {/* =================================================================== */}
      {!loading && !error && activeTab === 'charts' && (
        <div className="mt-4 space-y-6">
          {/* Key TSA Metrics Bar */}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3 font-mono">
            <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-slate-400 block uppercase">Current Close</span>
              <span className={`text-base font-bold ${isDark ? 'text-white' : 'text-slate-900'}`}>
                {currencySymbol}{tsa?.current_price ?? '—'}
              </span>
            </div>
            <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-sky-400 block uppercase">SMA 20 Day</span>
              <span className="text-base font-bold text-sky-400">
                {currencySymbol}{tsa?.sma_20 ?? '—'}
              </span>
            </div>
            <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-amber-400 block uppercase">SMA 50 Day</span>
              <span className="text-base font-bold text-amber-400">
                {currencySymbol}{tsa?.sma_50 ?? '—'}
              </span>
            </div>
            <div className={`p-3 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-slate-400 block uppercase">Rolling Volatility</span>
              <span className="text-base font-bold text-emerald-400">
                {tsa?.volatility_annualized_percent != null ? `${tsa.volatility_annualized_percent}%` : '—'}
              </span>
            </div>
            <div className={`p-3 rounded-xl border col-span-2 ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <span className="text-[10px] text-slate-400 block uppercase">Trend Signal</span>
              <div className="flex items-center gap-1.5 mt-0.5">
                <span className={`text-xs font-bold px-2 py-0.5 rounded ${
                  tsa?.trend === 'Bullish' ? 'bg-emerald-500/20 text-emerald-400' : (tsa?.trend === 'Bearish' ? 'bg-rose-500/20 text-rose-400' : 'bg-slate-500/20 text-slate-300')
                }`}>
                  {tsa?.trend || 'Neutral'}
                </span>
                <span className="text-[11px] text-slate-400 truncate">{tsa?.trend_signal}</span>
              </div>
            </div>
          </div>

          {/* SVG Price Chart */}
          <div className={`p-4 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-mono font-bold text-slate-400 uppercase">
                OHLCV Close Price & Moving Average Trends ({period.toUpperCase()})
              </span>
              <span className="text-[10px] font-mono text-slate-500">Sampled for High-Precision SVG</span>
            </div>
            {renderPriceChart()}
          </div>

          {/* Return Distribution Frequency Histogram */}
          {histogram && histogram.length > 0 && (
            <div className={`p-4 rounded-xl border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <div className="flex items-center justify-between mb-3">
                <div>
                  <h4 className={`text-xs font-bold uppercase font-mono ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
                    Daily Return Distribution Frequency Histogram
                  </h4>
                  <p className="text-[11px] text-slate-400">Statistical distribution of daily price percentage swings across 10 frequency bins</p>
                </div>
                <span className="text-[10px] font-mono text-emerald-400">Normal Bell Curve Analysis</span>
              </div>

              <div className="grid grid-cols-5 sm:grid-cols-10 gap-2 font-mono text-center">
                {histogram.map((bin, idx) => (
                  <div key={idx} className="flex flex-col items-center">
                    {/* Bar visualization */}
                    <div className="w-full h-24 bg-slate-800/40 rounded-lg flex items-end justify-center p-1">
                      <div
                        className={`w-full rounded-md transition-all ${
                          bin.tone === 'green' ? 'bg-emerald-500' : (bin.tone === 'red' ? 'bg-rose-500' : 'bg-slate-500')
                        }`}
                        style={{ height: `${Math.max(8, Math.min(100, bin.frequency_percent * 2.5))}%` }}
                        title={`${bin.count} trading sessions (${bin.frequency_percent}%)`}
                      />
                    </div>
                    <span className="text-[10px] font-bold mt-1 text-slate-300">{bin.frequency_percent}%</span>
                    <span className="text-[9px] text-slate-500 truncate w-full" title={bin.label}>{bin.label}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 2: OHLCV HISTORICAL TABLE                                      */}
      {/* =================================================================== */}
      {!loading && !error && activeTab === 'ohlcv' && (
        <div className="mt-4 space-y-3">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span>Displaying {historicalData?.record_count || 0} Historical OHLCV Trading Sessions</span>
            <span>Values reported in {currencySymbol} ({historicalData?.currency})</span>
          </div>

          <div className="rounded-xl border border-slate-800 overflow-hidden max-h-96 overflow-y-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className={`sticky top-0 border-b border-slate-800 uppercase text-[11px] ${
                isDark ? 'bg-slate-950 text-slate-400' : 'bg-slate-100 text-slate-600'
              }`}>
                <tr>
                  <th className="py-2.5 px-3">Date</th>
                  <th className="py-2.5 px-3 text-right">Open</th>
                  <th className="py-2.5 px-3 text-right">High</th>
                  <th className="py-2.5 px-3 text-right">Low</th>
                  <th className="py-2.5 px-3 text-right">Close</th>
                  <th className="py-2.5 px-3 text-right">Volume</th>
                  <th className="py-2.5 px-3 text-right">Daily Change</th>
                </tr>
              </thead>
              <tbody className={`divide-y divide-slate-800/60 ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
                {(historicalData?.ohlcv || []).slice(-100).reverse().map((row, idx) => (
                  <tr key={idx} className={isDark ? 'hover:bg-slate-800/40' : 'hover:bg-slate-100'}>
                    <td className="py-2 px-3 font-bold">{row.date}</td>
                    <td className="py-2 px-3 text-right">{currencySymbol}{row.open}</td>
                    <td className="py-2 px-3 text-right text-emerald-400">{currencySymbol}{row.high}</td>
                    <td className="py-2 px-3 text-right text-rose-400">{currencySymbol}{row.low}</td>
                    <td className="py-2 px-3 text-right font-bold">{currencySymbol}{row.close}</td>
                    <td className="py-2 px-3 text-right text-slate-400">{row.volume.toLocaleString()}</td>
                    <td className={`py-2 px-3 text-right font-bold ${
                      row.change_percent != null
                        ? row.change_percent >= 0 ? 'text-emerald-400' : 'text-rose-400'
                        : 'text-slate-500'
                    }`}>
                      {row.change_percent != null ? `${row.change_percent >= 0 ? '+' : ''}${row.change_percent}%` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 3: COMPANY PROFILE & EXECUTIVES                                */}
      {/* =================================================================== */}
      {!loading && !error && activeTab === 'profile' && (
        <div className="mt-4 space-y-5">
          {/* Company Summary Card */}
          <div className={`p-4 rounded-xl border space-y-3 ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
            <div className="flex items-center justify-between">
              <h4 className={`text-sm font-bold ${isDark ? 'text-white' : 'text-slate-900'}`}>
                Business Overview & Enterprise Profile
              </h4>
              {profileData?.website && (
                <a
                  href={profileData.website}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs text-sky-400 hover:text-sky-300 flex items-center gap-1 underline font-mono"
                >
                  <span>Official Website</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
            <p className={`text-xs leading-relaxed ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
              {profileData?.summary || 'Company overview details currently in ingestion.'}
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 text-xs font-mono">
              <div>
                <span className="text-slate-400 block text-[10px]">Sector</span>
                <span className="font-bold text-sky-400">{profileData?.sector || '—'}</span>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px]">Industry</span>
                <span className="font-bold text-sky-400">{profileData?.industry || '—'}</span>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px]">Country</span>
                <span className="font-bold">{profileData?.country || '—'}</span>
              </div>
              <div>
                <span className="text-slate-400 block text-[10px]">Market Cap</span>
                <span className="font-bold text-emerald-400">{profileData?.market_cap_formatted || '—'}</span>
              </div>
            </div>
          </div>

          {/* Key Executives & Officers */}
          {profileData?.executives && profileData.executives.length > 0 && (
            <div className={`p-4 rounded-xl border space-y-3 ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
              <div className="flex items-center gap-2">
                <Users className="w-4 h-4 text-sky-400" />
                <h4 className={`text-sm font-bold ${isDark ? 'text-white' : 'text-slate-900'}`}>
                  Key Corporate Officers & Leadership
                </h4>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {profileData.executives.map((exec, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-lg border ${
                      isDark ? 'bg-slate-900/60 border-slate-800' : 'bg-white border-slate-200'
                    }`}
                  >
                    <span className={`text-xs font-bold block ${isDark ? 'text-white' : 'text-slate-900'}`}>
                      {exec.name}
                    </span>
                    <span className="text-[11px] text-sky-400 block mt-0.5 truncate" title={exec.title}>
                      {exec.title}
                    </span>
                    {exec.age && (
                      <span className="text-[10px] text-slate-500 font-mono block mt-0.5">
                        Age: {exec.age}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* =================================================================== */}
      {/* TAB 4: FINANCIAL STATEMENTS                                         */}
      {/* =================================================================== */}
      {!loading && !error && activeTab === 'financials' && (
        <div className="mt-4 space-y-4">
          {/* Sub-tab selection */}
          <div className="flex items-center gap-2">
            {[
              { id: 'income', label: 'Income Statement' },
              { id: 'balance', label: 'Balance Sheet' },
              { id: 'cashflow', label: 'Cash Flow' },
            ].map((st) => (
              <button
                key={st.id}
                onClick={() => setFinancialSubTab(st.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all cursor-pointer ${
                  financialSubTab === st.id
                    ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 shadow-sm'
                    : isDark
                    ? 'text-slate-400 hover:text-white bg-slate-950 border border-slate-800'
                    : 'text-slate-600 hover:text-slate-900 bg-slate-100 border border-slate-300'
                }`}
              >
                {st.label}
              </button>
            ))}
          </div>

          {/* Statements Table */}
          <div className="rounded-xl border border-slate-800 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead className={`uppercase text-[11px] border-b border-slate-800 ${
                  isDark ? 'bg-slate-950 text-slate-400' : 'bg-slate-100 text-slate-600'
                }`}>
                  <tr>
                    <th className="py-2.5 px-4">Financial Metric</th>
                    <th className="py-2.5 px-4 text-right">Reported Value ({currencySymbol})</th>
                  </tr>
                </thead>
                <tbody className={`divide-y divide-slate-800/60 ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
                  {(() => {
                    const activeRecords =
                      financialSubTab === 'income'
                        ? financialsData?.income_statement
                        : financialSubTab === 'balance'
                        ? financialsData?.balance_sheet
                        : financialsData?.cash_flow;

                    if (!activeRecords || activeRecords.length === 0) {
                      return (
                        <tr>
                          <td colSpan="2" className="py-6 text-center text-slate-500">
                            No reported statement figures available for this period.
                          </td>
                        </tr>
                      );
                    }

                    return activeRecords.map((item, idx) => {
                      const valKey = Object.keys(item).find((k) => k !== 'metric') || 'Latest';
                      const numVal = item[valKey];
                      return (
                        <tr key={idx} className={isDark ? 'hover:bg-slate-800/30' : 'hover:bg-slate-100'}>
                          <td className={`py-2.5 px-4 font-semibold ${isDark ? 'text-white' : 'text-slate-900'}`}>
                            {item.metric}
                          </td>
                          <td className="py-2.5 px-4 text-right font-bold text-emerald-400">
                            {numVal != null && !isNaN(numVal)
                              ? numVal >= 1e7
                                ? `${(numVal / 1e7).toLocaleString(undefined, { maximumFractionDigits: 2 })} Cr`
                                : (numVal >= 1e5
                                  ? `${(numVal / 1e5).toLocaleString(undefined, { maximumFractionDigits: 2 })} Lakh`
                                  : numVal.toLocaleString(undefined, { maximumFractionDigits: 2 }))
                              : '—'}
                          </td>
                        </tr>
                      );
                    });
                  })()}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </section>
  );
};

export default StockAnalyticsHub;
