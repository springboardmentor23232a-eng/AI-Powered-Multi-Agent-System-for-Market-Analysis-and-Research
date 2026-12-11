import React, { useState, useMemo, useRef } from 'react';
import {
  TrendingUp,
  TrendingDown,
  Minus,
  RefreshCw,
  Info,
  CandlestickChart,
  LineChart as LineChartIcon,
} from 'lucide-react';
import Spinner from '../../../components/ui/Spinner';
import AlertBanner from '../../../components/ui/AlertBanner';
import {
  buildDiscontinuousLinePath,
  buildAreaPath,
  computeYRange,
  formatCurrencyValue,
  formatPercentageValue,
  formatVolumeValue,
  formatAxisDate,
} from './chartUtils';

const PERIODS = [
  { label: '1M', value: '1mo' },
  { label: '3M', value: '3mo' },
  { label: '6M', value: '6mo' },
  { label: '1Y', value: '1y' },
  { label: '2Y', value: '2y' },
  { label: '5Y', value: '5y' },
  { label: 'MAX', value: 'max' },
];

export default function HistoricalPriceChart({
  data,
  historyData,
  loading = false,
  error = null,
  period = '6mo',
  onPeriodChange,
  currency = 'USD',
  ticker = '',
  onRefresh,
}) {
  const [chartMode, setChartMode] = useState('candles'); // 'candles' | 'line'
  const [showVolume, setShowVolume] = useState(true);
  const [hoveredIdx, setHoveredIdx] = useState(null);
  const svgRef = useRef(null);

  // Normalize chronological OHLCV candle series
  const candles = useMemo(() => {
    const rawList = historyData?.candles || data?.candles || data?.series;
    if (!rawList || !Array.isArray(rawList)) return [];

    const sorted = [...rawList].sort((a, b) => (a.date || '').localeCompare(b.date || ''));

    return sorted.map((pt, i) => {
      const isValidClose = typeof pt.close === 'number' && Number.isFinite(pt.close) && pt.close > 0;
      const isValidOpen = typeof pt.open === 'number' && Number.isFinite(pt.open) && pt.open > 0;
      const isValidHigh = typeof pt.high === 'number' && Number.isFinite(pt.high) && pt.high > 0;
      const isValidLow = typeof pt.low === 'number' && Number.isFinite(pt.low) && pt.low > 0;

      const close = isValidClose ? pt.close : null;
      const open = isValidOpen ? pt.open : close;
      const high = isValidHigh ? pt.high : (close !== null ? Math.max(close, open || close) : null);
      const low = isValidLow ? pt.low : (close !== null ? Math.min(close, open || close) : null);
      const volume = typeof pt.volume === 'number' && Number.isFinite(pt.volume) && pt.volume >= 0 ? pt.volume : 0;

      return {
        date: pt.date || `Day-${i + 1}`,
        open,
        high,
        low,
        close,
        volume,
        isBullish: (close ?? 0) >= (open ?? 0),
        isValid: close !== null,
      };
    });
  }, [historyData, data]);

  // Extract all valid numeric price points for Y-scale
  const numericPrices = useMemo(() => {
    const vals = [];
    candles.forEach((c) => {
      if (c.high !== null) vals.push(c.high);
      if (c.low !== null) vals.push(c.low);
      if (c.close !== null) vals.push(c.close);
      if (c.open !== null) vals.push(c.open);
    });
    return vals;
  }, [candles]);

  const maxVolume = useMemo(() => {
    const vols = candles.map((c) => c.volume).filter((v) => typeof v === 'number' && v > 0);
    return vols.length > 0 ? Math.max(...vols) : 1000;
  }, [candles]);

  // Dimensions & layout
  const width = 850;
  const height = showVolume ? 360 : 300;
  const padding = { top: 25, bottom: 40, left: 65, right: 25 };
  const volumeHeight = showVolume ? 60 : 0;
  const volumeGap = showVolume ? 15 : 0;

  const priceChartHeight = height - padding.top - padding.bottom - volumeHeight - volumeGap;
  const priceChartWidth = width - padding.left - padding.right;

  // Price Y-range
  const yRange = useMemo(() => computeYRange(numericPrices, 0.06), [numericPrices]);

  // Calculate coordinates for candles and line points
  const points = useMemo(() => {
    const n = candles.length;
    if (n === 0) return [];

    return candles.map((c, i) => {
      const x = padding.left + (i / Math.max(n - 1, 1)) * priceChartWidth;

      const yClose = c.close !== null
        ? padding.top + (1 - (c.close - yRange.min) / yRange.span) * priceChartHeight
        : null;

      const yOpen = c.open !== null
        ? padding.top + (1 - (c.open - yRange.min) / yRange.span) * priceChartHeight
        : null;

      const yHigh = c.high !== null
        ? padding.top + (1 - (c.high - yRange.min) / yRange.span) * priceChartHeight
        : null;

      const yLow = c.low !== null
        ? padding.top + (1 - (c.low - yRange.min) / yRange.span) * priceChartHeight
        : null;

      // Volume bar y and height
      const volPct = maxVolume > 0 ? (c.volume / maxVolume) : 0;
      const vHeight = Math.max(2, volPct * volumeHeight);
      const vY = height - padding.bottom - vHeight;

      return {
        ...c,
        x,
        y: yClose,
        yOpen,
        yHigh,
        yLow,
        vY,
        vHeight,
        value: c.close,
      };
    });
  }, [candles, yRange, maxVolume, priceChartWidth, priceChartHeight, volumeHeight, padding.left, padding.top, padding.bottom, height]);

  // Line paths for alternative line view
  const linePath = useMemo(() => buildDiscontinuousLinePath(points), [points]);
  const areaPath = useMemo(
    () => buildAreaPath(points, padding.top + priceChartHeight),
    [points, padding.top, priceChartHeight]
  );

  // Dynamic candle body width based on density
  const candleWidth = useMemo(() => {
    const n = points.length;
    if (n === 0) return 6;
    const availablePerBar = priceChartWidth / Math.max(n, 1);
    return Math.max(2, Math.min(10, availablePerBar * 0.7));
  }, [points.length, priceChartWidth]);

  // Trend metadata
  const trendText = data?.trend_classification || data?.trend || '';
  const isUpward = trendText.toLowerCase().includes('upward');
  const isDownward = trendText.toLowerCase().includes('downward');
  const isSideways = trendText.toLowerCase().includes('sideways');
  const themeColor = isUpward ? '#10b981' : isDownward ? '#f43f5e' : '#38bdf8';

  const pctChange = data?.price_change_pct ?? data?.percentage_price_change;
  const rSquared = data?.r_squared ?? data?.r2;
  const slope = data?.regression_slope;
  const observationsCount = data?.observations_count ?? historyData?.count ?? candles.length;

  // Active hover point
  const activePt = hoveredIdx !== null && points[hoveredIdx] ? points[hoveredIdx] : points[points.length - 1];

  const handleMouseMove = (e) => {
    if (!svgRef.current || points.length === 0) return;
    const rect = svgRef.current.getBoundingClientRect();
    const clientX = e.clientX - rect.left;
    const scaleX = width / rect.width;
    const svgX = clientX * scaleX;

    const boundedX = Math.max(padding.left, Math.min(width - padding.right, svgX));
    const ratio = (boundedX - padding.left) / priceChartWidth;
    const nearestIdx = Math.round(ratio * (points.length - 1));
    setHoveredIdx(Math.max(0, Math.min(points.length - 1, nearestIdx)));
  };

  const handleMouseLeave = () => {
    setHoveredIdx(null);
  };

  if (loading) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col items-center justify-center min-h-[360px] gap-3">
        <Spinner className="h-6 w-6 text-cyan-400" />
        <span className="text-xs font-mono text-zinc-400">Loading Historical Price & Volume Telemetry…</span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="glass-card p-6 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl space-y-4">
        <AlertBanner type="warning" message={error} />
        {onRefresh && (
          <button
            type="button"
            onClick={onRefresh}
            className="btn-secondary py-1.5 px-3 text-xs flex items-center gap-1.5"
          >
            <RefreshCw className="h-3.5 w-3.5 text-zinc-400" />
            <span>Retry Historical Price Data</span>
          </button>
        )}
      </div>
    );
  }

  if (candles.length === 0) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl text-center flex flex-col items-center justify-center min-h-[280px] gap-2">
        <Info className="h-6 w-6 text-zinc-500" />
        <p className="text-xs font-mono text-zinc-400">No historical price observations available for {ticker || 'this symbol'}.</p>
      </div>
    );
  }

  // 5 evenly spaced X-axis labels
  const xAxisTicks = (() => {
    const n = points.length;
    if (n <= 5) return points;
    const step = (n - 1) / 4;
    return [0, 1, 2, 3, 4].map((s) => points[Math.round(s * step)]);
  })();

  // 4 evenly spaced Y-axis grid lines
  const yAxisTicks = [0, 0.33, 0.66, 1].map((pct) => {
    const val = yRange.min + (1 - pct) * yRange.span;
    const y = padding.top + pct * priceChartHeight;
    return { val, y };
  });

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-4 relative overflow-hidden" data-testid="historical-price-chart">
      {/* Top Controls Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-3 flex-wrap">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-bold text-white tracking-tight flex items-center gap-2">
              <span>{ticker ? `${ticker} Price Action` : 'Price Action'}</span>
            </h3>
            {trendText && (
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${
                  isUpward
                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    : isDownward
                    ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                    : 'bg-sky-500/10 text-sky-400 border-sky-500/20'
                }`}
              >
                {isUpward && <TrendingUp className="h-3 w-3" />}
                {isDownward && <TrendingDown className="h-3 w-3" />}
                {isSideways && <Minus className="h-3 w-3" />}
                {trendText}
              </span>
            )}
          </div>
          <span className="text-[11px] font-mono text-zinc-500">
            {observationsCount} Sessions ({currency})
          </span>
        </div>

        {/* View Toggles & Period Tabs */}
        <div className="flex items-center gap-2 flex-wrap">
          {/* Candle vs Line Toggle */}
          <div className="flex items-center bg-white/[0.03] p-0.5 rounded-lg border border-white/[0.08]">
            <button
              type="button"
              onClick={() => setChartMode('candles')}
              className={`flex items-center gap-1 px-2 py-1 text-[11px] font-mono rounded transition-colors ${
                chartMode === 'candles'
                  ? 'bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/30'
                  : 'text-zinc-400 hover:text-white'
              }`}
              title="Candlestick Chart"
            >
              <CandlestickChart className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Candles</span>
            </button>
            <button
              type="button"
              onClick={() => setChartMode('line')}
              className={`flex items-center gap-1 px-2 py-1 text-[11px] font-mono rounded transition-colors ${
                chartMode === 'line'
                  ? 'bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/30'
                  : 'text-zinc-400 hover:text-white'
              }`}
              title="Close Price Line Chart"
            >
              <LineChartIcon className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Line</span>
            </button>
          </div>

          {/* Volume toggle */}
          <button
            type="button"
            onClick={() => setShowVolume((prev) => !prev)}
            className={`px-2 py-1 text-[11px] font-mono rounded border transition-colors ${
              showVolume
                ? 'bg-white/[0.08] text-zinc-200 border-white/[0.15]'
                : 'bg-transparent text-zinc-500 border-white/[0.04] hover:text-zinc-300'
            }`}
            title="Toggle Volume Bars"
          >
            VOL
          </button>

          {/* Period Selector Tabs */}
          {onPeriodChange && (
            <div className="flex items-center gap-0.5 bg-white/[0.03] p-0.5 rounded-lg border border-white/[0.08]">
              {PERIODS.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => onPeriodChange(p.value)}
                  className={`px-2 py-1 text-[10px] font-mono rounded transition-colors ${
                    period === p.value
                      ? 'bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/30'
                      : 'text-zinc-400 hover:text-white hover:bg-white/[0.04]'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Interactive OHLCV Inspection Strip / Crosshair HUD */}
      <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 text-xs font-mono p-2.5 rounded-xl bg-black/40 border border-white/[0.06]">
        <div>
          <span className="text-[9px] uppercase tracking-wider text-zinc-500 block">Date</span>
          <span className="text-zinc-200 font-semibold truncate block">{activePt?.date || '—'}</span>
        </div>
        <div>
          <span className="text-[9px] uppercase tracking-wider text-zinc-500 block">Open</span>
          <span className="text-zinc-200 block">{formatCurrencyValue(activePt?.open, currency)}</span>
        </div>
        <div>
          <span className="text-[9px] uppercase tracking-wider text-zinc-500 block">High</span>
          <span className="text-emerald-400 block">{formatCurrencyValue(activePt?.high, currency)}</span>
        </div>
        <div>
          <span className="text-[9px] uppercase tracking-wider text-zinc-500 block">Low</span>
          <span className="text-rose-400 block">{formatCurrencyValue(activePt?.low, currency)}</span>
        </div>
        <div>
          <span className="text-[9px] uppercase tracking-wider text-zinc-500 block">Close</span>
          <span className="text-white font-bold block">{formatCurrencyValue(activePt?.close, currency)}</span>
        </div>
        <div>
          <span className="text-[9px] uppercase tracking-wider text-zinc-500 block">Volume</span>
          <span className="text-zinc-300 block">{formatVolumeValue(activePt?.volume)}</span>
        </div>
      </div>

      {/* SVG Canvas Container */}
      <div className="w-full overflow-hidden select-none relative">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-auto cursor-crosshair overflow-visible"
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
        >
          <defs>
            <linearGradient id="priceLineGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={themeColor} stopOpacity="0.25" />
              <stop offset="100%" stopColor={themeColor} stopOpacity="0.0" />
            </linearGradient>
          </defs>

          {/* Grid lines */}
          {yAxisTicks.map((tick, i) => (
            <g key={`y-grid-${i}`}>
              <line
                x1={padding.left}
                y1={tick.y}
                x2={width - padding.right}
                y2={tick.y}
                stroke="rgba(255, 255, 255, 0.05)"
                strokeDasharray="3 3"
              />
              <text
                x={padding.left - 8}
                y={tick.y + 3.5}
                textAnchor="end"
                className="text-[9px] font-mono fill-zinc-500"
              >
                {tick.val.toFixed(1)}
              </text>
            </g>
          ))}

          {/* Volume baseline separator */}
          {showVolume && (
            <line
              x1={padding.left}
              y1={height - padding.bottom - volumeHeight}
              x2={width - padding.right}
              y2={height - padding.bottom - volumeHeight}
              stroke="rgba(255, 255, 255, 0.08)"
              strokeDasharray="2 2"
            />
          )}

          {/* Volume Bars */}
          {showVolume &&
            points.map((pt, i) => {
              if (!pt.isValid) return null;
              const barColor = pt.isBullish ? 'rgba(16, 185, 129, 0.45)' : 'rgba(244, 63, 94, 0.45)';
              return (
                <rect
                  key={`vol-${i}`}
                  x={pt.x - candleWidth / 2}
                  y={pt.vY}
                  width={candleWidth}
                  height={pt.vHeight}
                  fill={barColor}
                  className="transition-opacity hover:opacity-100"
                />
              );
            })}

          {/* Chart Mode: Candlesticks */}
          {chartMode === 'candles' &&
            points.map((pt, i) => {
              if (!pt.isValid) return null;
              const isBull = pt.isBullish;
              const color = isBull ? '#10b981' : '#f43f5e';
              const topY = Math.min(pt.yOpen, pt.y);
              const bodyHeight = Math.max(1.5, Math.abs(pt.y - pt.yOpen));

              return (
                <g key={`candle-${i}`}>
                  {/* High - Low Wick */}
                  <line
                    x1={pt.x}
                    y1={pt.yHigh}
                    x2={pt.x}
                    y2={pt.yLow}
                    stroke={color}
                    strokeWidth={1.2}
                    strokeLinecap="round"
                  />
                  {/* Candle Body */}
                  <rect
                    x={pt.x - candleWidth / 2}
                    y={topY}
                    width={candleWidth}
                    height={bodyHeight}
                    fill={isBull ? color : color}
                    stroke={color}
                    strokeWidth={1}
                    rx={0.5}
                  />
                </g>
              );
            })}

          {/* Chart Mode: Line & Gradient Area */}
          {chartMode === 'line' && (
            <>
              {areaPath && <path d={areaPath} fill="url(#priceLineGrad)" />}
              {linePath && (
                <path
                  d={linePath}
                  pathLength="1000"
                  fill="none"
                  stroke={themeColor}
                  strokeWidth={2.2}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="animate-chart-line"
                />
              )}
            </>
          )}

          {/* Crosshair on Hover */}
          {activePt && hoveredIdx !== null && (
            <g>
              {/* Vertical crosshair */}
              <line
                x1={activePt.x}
                y1={padding.top}
                x2={activePt.x}
                y2={height - padding.bottom}
                stroke="rgba(255, 255, 255, 0.3)"
                strokeDasharray="2 2"
                strokeWidth={1}
              />
              {/* Horizontal price crosshair */}
              {activePt.y !== null && (
                <line
                  x1={padding.left}
                  y1={activePt.y}
                  x2={width - padding.right}
                  y2={activePt.y}
                  stroke="rgba(255, 255, 255, 0.25)"
                  strokeDasharray="2 2"
                  strokeWidth={1}
                />
              )}
              {/* Active Point Circle */}
              {activePt.y !== null && (
                <circle
                  cx={activePt.x}
                  cy={activePt.y}
                  r={4}
                  fill="#ffffff"
                  stroke={themeColor}
                  strokeWidth={2}
                />
              )}
            </g>
          )}

          {/* X-Axis Ticks & Labels */}
          {xAxisTicks.map((pt, i) => {
            if (!pt) return null;
            return (
              <text
                key={`x-axis-${i}`}
                x={pt.x}
                y={height - padding.bottom + 18}
                textAnchor="middle"
                className="text-[10px] font-mono fill-zinc-500"
              >
                {formatAxisDate(pt.date)}
              </text>
            );
          })}
        </svg>
      </div>

      {/* Regression & Trend Footer Bar */}
      <div className="pt-3 border-t border-white/[0.06] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs font-mono">
        <div className="flex items-center gap-4 flex-wrap text-zinc-400">
          <div>
            <span className="text-zinc-500 text-[10px] uppercase">Period Return: </span>
            <span className={`font-bold ${pctChange >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {formatPercentageValue(pctChange)}
            </span>
          </div>
          {slope !== undefined && slope !== null && (
            <div>
              <span className="text-zinc-500 text-[10px] uppercase">Trend Slope: </span>
              <span className="text-zinc-200">{slope >= 0 ? '+' : ''}{slope.toFixed(4)}/session</span>
            </div>
          )}
          {rSquared !== undefined && rSquared !== null && (
            <div>
              <span className="text-zinc-500 text-[10px] uppercase">Linear Fit (R²): </span>
              <span className="text-cyan-300 font-bold">{rSquared.toFixed(4)}</span>
            </div>
          )}
        </div>

        <div className="text-[10px] text-zinc-500 italic">
          Data source: Historical OHLCV • Missing observations unbridged
        </div>
      </div>
    </div>
  );
}
