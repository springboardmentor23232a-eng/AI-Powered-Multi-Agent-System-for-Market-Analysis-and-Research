import React from 'react';
import {
  TrendingUp,
  TrendingDown,
  Activity,
  Layers,
  Sparkles,
  BarChart3,
  CheckCircle2,
  SlidersHorizontal,
  Download,
  Bookmark,
  Calendar,
  Clock,
} from 'lucide-react';
import { formatCurrencyValue, formatPercentageValue } from './chartUtils';

export default function TechnicalOverviewCard({
  ticker,
  period = '6mo',
  currency = 'USD',
  companyName = '',
  trendData,
  historyData,
  smaData,
  emaData: _emaData,
  rsiData,
  macdData,
  volatilityData,
  conditionsData,
  onOpenConfig,
  onOpenExport,
  onSelectTab,
  isInWatchlist = false,
  onToggleWatchlist,
  savingWatchlist = false,
}) {
  // Derive latest available closing price and date
  const latestCandle = historyData?.candles && historyData.candles.length > 0
    ? historyData.candles[historyData.candles.length - 1]
    : null;

  const previousCandle = historyData?.candles && historyData.candles.length > 1
    ? historyData.candles[historyData.candles.length - 2]
    : null;

  const latestClose = latestCandle?.close ?? trendData?.latest_close ?? smaData?.latest_close;
  const prevClose = previousCandle?.close ?? trendData?.first_close;
  const sessionChange = (latestClose !== null && latestClose !== undefined && prevClose)
    ? latestClose - prevClose
    : null;
  const sessionChangePct = (sessionChange !== null && prevClose && prevClose > 0)
    ? (sessionChange / prevClose) * 100
    : null;

  const latestDate = latestCandle?.date || trendData?.end_date || 'Latest Available';

  // Trend
  const trendClassification = trendData?.trend_classification || 'Loading...';
  const isUpward = trendClassification.toLowerCase().includes('upward');
  const isDownward = trendClassification.toLowerCase().includes('downward');

  // RSI
  const latestRsi = rsiData?.latest_rsi;
  const rsiTier = latestRsi !== null && latestRsi !== undefined
    ? latestRsi >= 70
      ? 'Overbought'
      : latestRsi <= 30
      ? 'Oversold'
      : 'Neutral'
    : 'N/A';

  // MACD
  const latestMacd = macdData?.latest_macd;
  const latestSignal = macdData?.latest_signal;
  const latestHist = macdData?.latest_histogram;

  // Volatility
  const latestVol = volatilityData?.latest_rolling_volatility ?? volatilityData?.annualized_volatility;
  const volTier = latestVol !== null && latestVol !== undefined
    ? latestVol < 15
      ? 'Low'
      : latestVol < 30
      ? 'Moderate'
      : latestVol <= 50
      ? 'High'
      : 'Extreme'
    : 'N/A';

  // Moving Average relations
  const latestSma = smaData?.latest_sma;
  const priceVsSma = latestClose !== null && latestClose !== undefined && latestSma
    ? ((latestClose - latestSma) / latestSma) * 100
    : null;

  // Conditions count
  const detectedConditions = conditionsData?.detected_count ?? 0;
  const totalConditions = conditionsData?.total_conditions ?? 25;

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/95 rounded-2xl flex flex-col gap-5 shadow-xl relative overflow-hidden" data-testid="technical-overview-card">
      {/* Top Banner: Ticker, Price, Actions */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-white/[0.06]">
        {/* Left Ticker & Price Block */}
        <div className="flex items-start sm:items-center gap-4 flex-wrap">
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-xl sm:text-2xl font-bold font-mono text-white tracking-tight">
                {ticker || 'NO TICKER'}
              </h2>
              {companyName && (
                <span className="text-xs text-zinc-400 font-sans hidden sm:inline truncate max-w-xs">
                  • {companyName}
                </span>
              )}
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                HISTORICAL
              </span>
            </div>

            <div className="flex items-center gap-2 mt-1 text-xs font-mono text-zinc-500">
              <span className="flex items-center gap-1">
                <Calendar className="h-3 w-3" />
                <span>Session: {latestDate}</span>
              </span>
              <span>•</span>
              <span className="flex items-center gap-1">
                <Clock className="h-3 w-3" />
                <span>Window: {period.toUpperCase()}</span>
              </span>
            </div>
          </div>

          {/* Primary Price Badge */}
          <div className="sm:border-l sm:border-white/[0.08] sm:pl-4">
            <div className="flex items-baseline gap-2">
              <span className="text-2xl sm:text-3xl font-extrabold font-mono text-white">
                {formatCurrencyValue(latestClose, currency)}
              </span>
              {sessionChangePct !== null && (
                <span
                  className={`text-xs font-mono font-bold flex items-center gap-0.5 ${
                    sessionChangePct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                >
                  {sessionChangePct >= 0 ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}
                  <span>{formatPercentageValue(sessionChangePct)}</span>
                  {sessionChange !== null && (
                    <span className="text-[10px] text-zinc-500">
                      ({sessionChange >= 0 ? '+' : ''}{sessionChange.toFixed(2)})
                    </span>
                  )}
                </span>
              )}
            </div>
            <div className="text-[10px] font-mono text-zinc-500 uppercase tracking-wider">
              Latest Closing Observation
            </div>
          </div>
        </div>

        {/* Right Action Buttons */}
        <div className="flex items-center gap-2 flex-wrap self-start md:self-center">
          {onToggleWatchlist && (
            <button
              type="button"
              onClick={onToggleWatchlist}
              disabled={savingWatchlist}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-mono border transition-colors ${
                isInWatchlist
                  ? 'bg-rose-500/15 text-rose-300 border-rose-500/30 hover:bg-rose-500/25'
                  : 'bg-white/[0.03] text-zinc-300 border-white/[0.08] hover:bg-white/[0.06] hover:text-white'
              }`}
              title={isInWatchlist ? 'Remove from Watchlist' : 'Save to Watchlist'}
            >
              <Bookmark className={`h-3.5 w-3.5 ${isInWatchlist ? 'fill-current text-rose-400' : ''}`} />
              <span className="hidden sm:inline">{isInWatchlist ? 'Watching' : 'Watch'}</span>
            </button>
          )}

          {onOpenConfig && (
            <button
              type="button"
              onClick={onOpenConfig}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-mono bg-white/[0.03] text-zinc-300 border border-white/[0.08] hover:bg-white/[0.06] hover:text-white transition-colors"
              title="Configure Indicator Parameters"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-cyan-400" />
              <span>Config</span>
            </button>
          )}

          {onOpenExport && (
            <button
              type="button"
              onClick={onOpenExport}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-mono bg-cyan-500/10 text-cyan-300 border border-cyan-500/20 hover:bg-cyan-500/20 transition-colors"
              title="Export Technical Analysis Report"
            >
              <Download className="h-3.5 w-3.5" />
              <span>Export</span>
            </button>
          )}
        </div>
      </div>

      {/* 6 Key Technical Domain KPI Tiles */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {/* 1. Trend */}
        <button
          type="button"
          onClick={() => onSelectTab && onSelectTab('price')}
          className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-cyan-500/30 transition-all text-left flex flex-col justify-between group"
        >
          <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-zinc-500">
            <span>OLS Trend</span>
            <TrendingUp className="h-3 w-3 text-zinc-600 group-hover:text-cyan-400 transition-colors" />
          </div>
          <div className="mt-1.5">
            <span
              className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-mono font-bold border ${
                isUpward
                  ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                  : isDownward
                  ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                  : 'bg-sky-500/10 text-sky-400 border-sky-500/20'
              }`}
            >
              {isUpward ? '▲ UP' : isDownward ? '▼ DOWN' : '— SIDEWAYS'}
            </span>
            <span className="block text-[10px] font-mono text-zinc-400 mt-1 truncate">
              {trendData?.price_change_pct !== undefined ? `${trendData.price_change_pct >= 0 ? '+' : ''}${trendData.price_change_pct}%` : '—'}
            </span>
          </div>
        </button>

        {/* 2. Moving Averages */}
        <button
          type="button"
          onClick={() => onSelectTab && onSelectTab('sma')}
          className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-amber-500/30 transition-all text-left flex flex-col justify-between group"
        >
          <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-zinc-500">
            <span>SMA / EMA</span>
            <Activity className="h-3 w-3 text-zinc-600 group-hover:text-amber-400 transition-colors" />
          </div>
          <div className="mt-1.5">
            <span className="text-xs font-mono font-bold text-white block">
              {latestSma !== null && latestSma !== undefined ? formatCurrencyValue(latestSma, currency, 1) : '—'}
            </span>
            <span className={`text-[10px] font-mono block mt-0.5 ${priceVsSma !== null && priceVsSma >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {priceVsSma !== null ? `${priceVsSma >= 0 ? '+' : ''}${priceVsSma.toFixed(1)}% vs SMA` : 'Warm-up'}
            </span>
          </div>
        </button>

        {/* 3. RSI Momentum */}
        <button
          type="button"
          onClick={() => onSelectTab && onSelectTab('rsi')}
          className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-purple-500/30 transition-all text-left flex flex-col justify-between group"
        >
          <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-zinc-500">
            <span>RSI (14)</span>
            <BarChart3 className="h-3 w-3 text-zinc-600 group-hover:text-purple-400 transition-colors" />
          </div>
          <div className="mt-1.5">
            <span className="text-xs font-mono font-bold text-white block">
              {latestRsi !== null && latestRsi !== undefined ? latestRsi.toFixed(1) : '—'}
            </span>
            <span
              className={`text-[9px] font-mono px-1 py-0.2 rounded border inline-block mt-0.5 ${
                rsiTier === 'Overbought'
                  ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                  : rsiTier === 'Oversold'
                  ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                  : 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20'
              }`}
            >
              {rsiTier.toUpperCase()}
            </span>
          </div>
        </button>

        {/* 4. MACD */}
        <button
          type="button"
          onClick={() => onSelectTab && onSelectTab('macd')}
          className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-cyan-500/30 transition-all text-left flex flex-col justify-between group"
        >
          <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-zinc-500">
            <span>MACD Hist</span>
            <Layers className="h-3 w-3 text-zinc-600 group-hover:text-cyan-400 transition-colors" />
          </div>
          <div className="mt-1.5">
            <span className={`text-xs font-mono font-bold block ${latestHist !== null && latestHist !== undefined && latestHist >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {latestHist !== null && latestHist !== undefined ? `${latestHist >= 0 ? '+' : ''}${latestHist.toFixed(2)}` : '—'}
            </span>
            <span className="text-[10px] font-mono text-zinc-400 block mt-0.5 truncate">
              {latestMacd !== null && latestSignal !== null && latestMacd !== undefined && latestSignal !== undefined
                ? `M:${latestMacd.toFixed(1)} S:${latestSignal.toFixed(1)}`
                : 'Warm-up'}
            </span>
          </div>
        </button>

        {/* 5. Volatility */}
        <button
          type="button"
          onClick={() => onSelectTab && onSelectTab('volatility')}
          className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.06] hover:border-amber-500/30 transition-all text-left flex flex-col justify-between group"
        >
          <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-zinc-500">
            <span>Volatility</span>
            <Sparkles className="h-3 w-3 text-zinc-600 group-hover:text-amber-400 transition-colors" />
          </div>
          <div className="mt-1.5">
            <span className="text-xs font-mono font-bold text-white block">
              {latestVol !== null && latestVol !== undefined ? `${latestVol.toFixed(1)}%` : '—'}
            </span>
            <span className="text-[9px] font-mono text-amber-400 bg-amber-500/10 px-1 py-0.2 rounded border border-amber-500/20 inline-block mt-0.5">
              {volTier.toUpperCase()}
            </span>
          </div>
        </button>

        {/* 6. Technical Conditions */}
        <button
          type="button"
          onClick={() => onSelectTab && onSelectTab('conditions')}
          className="p-3 rounded-xl bg-emerald-500/[0.03] border border-emerald-500/20 hover:border-emerald-500/40 transition-all text-left flex flex-col justify-between group"
        >
          <div className="flex items-center justify-between text-[10px] font-mono uppercase tracking-wider text-emerald-400">
            <span>Conditions</span>
            <CheckCircle2 className="h-3 w-3 text-emerald-400" />
          </div>
          <div className="mt-1.5">
            <span className="text-xs font-mono font-bold text-emerald-300 block">
              {detectedConditions} / {totalConditions}
            </span>
            <span className="text-[10px] font-mono text-emerald-400/80 block mt-0.5">
              Detected (View)
            </span>
          </div>
        </button>
      </div>
    </div>
  );
}
