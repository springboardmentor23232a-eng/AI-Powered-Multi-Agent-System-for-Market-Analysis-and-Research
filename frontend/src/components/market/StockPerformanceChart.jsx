import React, { useState, useMemo } from 'react';
import { ZoomIn, ZoomOut, RotateCcw, CandlestickChart, LineChart as LineChartIcon } from 'lucide-react';
import {
  normalizeCandles,
  formatNumericPrice,
  formatNumericVolume,
} from './chartHelpers';

// ── Chart Error Boundary Protection ─────────────────────────────────────────
export class ChartErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  componentDidCatch(error, info) {
    console.error('Chart visualization error caught by boundary:', error, info);
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="neu-card p-6 flex flex-col items-center justify-center min-h-[260px] text-center gap-2">
          <p className="text-xs font-mono font-semibold text-red-600">
            Stock chart visualization currently unavailable for this dataset format.
          </p>
          <p className="text-xs text-slate-500">
            Telemetry data and validation records remain accessible below.
          </p>
        </div>
      );
    }
    return this.props.children;
  }
}

// ── Interactive High-Definition Stock Performance Chart ─────────────────────
export default function StockPerformanceChart({
  history,
  period,
  onPeriodChange,
  currency = 'USD',
  loading = false,
  error = null,
}) {
  const allCandles = useMemo(() => normalizeCandles(history?.candles), [history?.candles]);
  const [hoveredIndex, setHoveredIndex] = useState(null);
  const [zoomCount, setZoomCount] = useState(null);
  const [chartMode, setChartMode] = useState('candles'); // 'candles' | 'line'

  const hasOHLC = useMemo(
    () =>
      allCandles.some(
        (c) =>
          typeof c.open === 'number' &&
          typeof c.high === 'number' &&
          typeof c.low === 'number' &&
          typeof c.close === 'number' &&
          c.high !== c.low
      ),
    [allCandles]
  );

  const effectiveMode = hasOHLC ? chartMode : 'line';

  const candles = useMemo(() => {
    if (!zoomCount || zoomCount >= allCandles.length) return allCandles;
    return allCandles.slice(allCandles.length - Math.max(15, zoomCount));
  }, [allCandles, zoomCount]);

  if (loading && allCandles.length === 0) {
    return (
      <div className="neu-card p-6 flex items-center justify-center min-h-[340px] text-sm text-slate-500">
        Loading historical price chart...
      </div>
    );
  }

  if (error && allCandles.length === 0) {
    return (
      <div className="neu-card p-6 flex items-center justify-center min-h-[340px] text-sm text-red-600">
        {error}
      </div>
    );
  }

  if (candles.length === 0) {
    return (
      <div className="neu-card p-6 flex flex-col items-center justify-center min-h-[340px] text-center gap-1">
        <p className="text-sm font-semibold text-slate-700">No Historical Price Data</p>
        <p className="text-xs text-slate-500">Select or search a stock ticker above to view its OHLCV chart.</p>
      </div>
    );
  }

  const allPriceVals = candles.flatMap((c) =>
    effectiveMode === 'candles'
      ? [c.high, c.low, c.open, c.close].filter((v) => typeof v === 'number' && Number.isFinite(v))
      : [c.close].filter((v) => typeof v === 'number' && Number.isFinite(v))
  );
  const minPrice = allPriceVals.length > 0 ? Math.min(...allPriceVals) : 0;
  const maxPrice = allPriceVals.length > 0 ? Math.max(...allPriceVals) : 1;
  const priceRange = maxPrice - minPrice || 1;

  const validVolumes = candles
    .map((c) => c.volume)
    .filter((v) => typeof v === 'number' && Number.isFinite(v));
  const maxVolume = validVolumes.length > 0 ? Math.max(...validVolumes) : 1;

  const width = 960;
  const height = 360;
  const paddingTop = 24;
  const paddingBottom = 56;
  const paddingLeft = 18;
  const paddingRight = 64;
  const plotWidth = width - paddingLeft - paddingRight;
  const chartHeight = height - paddingTop - paddingBottom;

  const toY = (val) => paddingTop + (1 - (val - minPrice) / priceRange) * chartHeight;

  const points = candles.map((c, i) => {
    const x = paddingLeft + (i / Math.max(candles.length - 1, 1)) * plotWidth;
    const closeVal = typeof c.close === 'number' ? c.close : minPrice;
    const openVal = typeof c.open === 'number' ? c.open : closeVal;
    const highVal = typeof c.high === 'number' ? c.high : closeVal;
    const lowVal = typeof c.low === 'number' ? c.low : closeVal;
    return {
      ...c,
      x,
      y: toY(closeVal),
      yOpen: toY(openVal),
      yHigh: toY(highVal),
      yLow: toY(lowVal),
      yClose: toY(closeVal),
      isBullish: closeVal >= openVal,
    };
  });

  const lineD = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)},${p.y.toFixed(1)}`)
    .join(' ');
  const lastPointX = points[points.length - 1]?.x ?? (width - paddingRight);
  const firstPointX = points[0]?.x ?? paddingLeft;
  const areaD = lineD
    ? `${lineD} L ${lastPointX.toFixed(1)},${(height - paddingBottom).toFixed(1)} L ${firstPointX.toFixed(1)},${(height - paddingBottom).toFixed(1)} Z`
    : '';

  const step = Math.max(Math.floor(candles.length / 6), 1);
  const dateIndices = [0, step, step * 2, step * 3, step * 4, step * 5, candles.length - 1].filter(
    (idx, i, arr) => arr.indexOf(idx) === i && idx < candles.length
  );

  const activeCandle = hoveredIndex !== null && points[hoveredIndex] ? points[hoveredIndex] : points[points.length - 1];
  const isUp = activeCandle?.isBullish ?? true;
  const candleWidth = Math.max(Math.min((plotWidth / candles.length) * 0.62, 12), 2.5);

  const periods = [
    { label: '1M', value: '1mo' },
    { label: '3M', value: '3mo' },
    { label: '6M', value: '6mo' },
    { label: '1Y', value: '1y' },
    { label: '5Y', value: '5y' },
  ];

  const handleZoomIn = () => {
    const current = zoomCount || allCandles.length;
    setZoomCount(Math.max(15, Math.floor(current * 0.65)));
  };

  const handleZoomOut = () => {
    if (!zoomCount) return;
    const next = Math.ceil(zoomCount * 1.5);
    setZoomCount(next >= allCandles.length ? null : next);
  };

  return (
    <div className="neu-card p-5 sm:p-6 flex flex-col gap-4 relative">
      {/* Chart Header Bar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-slate-300/70">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h3 className="text-base font-bold text-slate-900 tracking-tight">
              Primary Stock Price & Volume Chart
            </h3>
            <span className="text-xs font-mono font-semibold text-blue-700 bg-blue-50 px-2.5 py-0.5 rounded-full border border-blue-200">
              {candles.length} Trading Days
            </span>
            {!hasOHLC && (
              <span className="text-xs font-mono text-amber-700 bg-amber-50 px-2 py-0.5 rounded-full border border-amber-200">
                Close-only data
              </span>
            )}
          </div>
          <p className="text-xs text-slate-600 mt-0.5">
            Historical market trajectory • Source: <span className="text-slate-900 font-mono font-medium">{history?.data_source || 'Market API'}</span>
          </p>
        </div>

        {/* Controls: Mode Toggle + Zoom + Timeframe Pills */}
        <div className="flex flex-wrap items-center gap-2">
          {hasOHLC && (
            <div className="flex items-center gap-1 neu-inset p-1">
              <button
                type="button"
                onClick={() => setChartMode('candles')}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium flex items-center gap-1 transition-all ${
                  effectiveMode === 'candles' ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
                title="Candlestick OHLC view"
              >
                <CandlestickChart className="h-3.5 w-3.5" />
                <span>OHLC</span>
              </button>
              <button
                type="button"
                onClick={() => setChartMode('line')}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium flex items-center gap-1 transition-all ${
                  effectiveMode === 'line' ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
                title="Line view"
              >
                <LineChartIcon className="h-3.5 w-3.5" />
                <span>Line</span>
              </button>
            </div>
          )}

          <div className="flex items-center gap-1 neu-inset p-1">
            <button
              type="button"
              onClick={handleZoomIn}
              disabled={candles.length <= 15}
              className="p-1.5 rounded-lg text-slate-600 hover:text-blue-600 disabled:opacity-40"
              title="Zoom in"
              aria-label="Zoom in chart"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleZoomOut}
              disabled={!zoomCount}
              className="p-1.5 rounded-lg text-slate-600 hover:text-blue-600 disabled:opacity-40"
              title="Zoom out"
              aria-label="Zoom out chart"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            {zoomCount && (
              <button
                type="button"
                onClick={() => setZoomCount(null)}
                className="p-1.5 rounded-lg text-slate-600 hover:text-blue-600"
                title="Reset zoom"
                aria-label="Reset chart zoom"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            )}
          </div>

          <div className="flex items-center gap-1 neu-inset p-1">
            {periods.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => {
                  setZoomCount(null);
                  onPeriodChange?.(p.value);
                }}
                className={`px-3 py-1 text-xs font-mono font-semibold rounded-lg transition-all ${
                  period === p.value
                    ? 'bg-blue-600 text-white shadow-sm'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-white/60'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Active Candle Readout Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono px-3 py-2 neu-inset">
        <div className="flex flex-wrap items-center gap-4">
          <span className="text-slate-600">Date: <strong className="text-slate-900">{activeCandle?.date || 'N/A'}</strong></span>
          <span className="text-slate-600">
            Close:{' '}
            <strong className={isUp ? 'text-teal-700' : 'text-red-600'}>
              {typeof activeCandle?.close === 'number'
                ? `${currency === 'INR' ? '₹' : '$'}${activeCandle.close.toFixed(2)}`
                : 'N/A'}
            </strong>
          </span>
          <span className="text-slate-600">Open: <strong className="text-slate-900">{formatNumericPrice(activeCandle?.open, 2)}</strong></span>
          <span className="text-slate-600">High: <strong className="text-teal-700">{formatNumericPrice(activeCandle?.high, 2)}</strong></span>
          <span className="text-slate-600">Low: <strong className="text-red-600">{formatNumericPrice(activeCandle?.low, 2)}</strong></span>
        </div>
        <div className="text-slate-600">
          Volume: <strong className="text-slate-900">{formatNumericVolume(activeCandle?.volume)}</strong>
        </div>
      </div>

      {/* SVG Canvas Area */}
      <div className="relative w-full overflow-hidden">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-[320px] sm:h-[360px] overflow-visible select-none"
          preserveAspectRatio="none"
          onMouseLeave={() => setHoveredIndex(null)}
        >
          <defs>
            <linearGradient id="chartGradientMain" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#2563eb" stopOpacity="0.24" />
              <stop offset="65%" stopColor="#3b82f6" stopOpacity="0.06" />
              <stop offset="100%" stopColor="#E9EDF3" stopOpacity="0" />
            </linearGradient>
            <linearGradient id="volBarGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#0d9488" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#14b8a6" stopOpacity="0.12" />
            </linearGradient>
          </defs>

          {/* Horizontal Grid lines & Y-Axis Labels */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct, idx) => {
            const y = paddingTop + pct * chartHeight;
            const price = maxPrice - pct * priceRange;
            return (
              <g key={idx}>
                <line
                  x1={paddingLeft}
                  y1={y}
                  x2={width - paddingRight}
                  y2={y}
                  stroke="rgba(15, 23, 42, 0.08)"
                  strokeDasharray="4 4"
                />
                <text
                  x={width - paddingRight + 8}
                  y={y + 4}
                  fill="#475569"
                  fontSize="11"
                  fontFamily="monospace"
                  textAnchor="start"
                >
                  {typeof price === 'number' && Number.isFinite(price)
                    ? `${currency === 'INR' ? '₹' : '$'}${price.toFixed(0)}`
                    : ''}
                </text>
              </g>
            );
          })}

          {/* Volume Bars at Bottom */}
          {points.map((p, i) => {
            const volNum = typeof p.volume === 'number' && Number.isFinite(p.volume) ? p.volume : 0;
            const barHeight = Math.max((volNum / (maxVolume || 1)) * 42, 2);
            const y = height - paddingBottom - barHeight;
            const barWidth = Math.max(plotWidth / candles.length - 2, 2);
            return (
              <rect
                key={`vol-${i}`}
                x={p.x - barWidth / 2}
                y={y}
                width={barWidth}
                height={barHeight}
                fill={p.isBullish ? 'rgba(13, 148, 136, 0.32)' : 'rgba(220, 38, 38, 0.28)'}
                className="animate-chart-bar"
              />
            );
          })}

          {/* Main Price Visualization: OHLC Candlesticks or Line */}
          {effectiveMode === 'candles' ? (
            points.map((p, i) => {
              const color = p.isBullish ? '#0d9488' : '#dc2626';
              const bodyTop = Math.min(p.yOpen, p.yClose);
              const bodyHeight = Math.max(Math.abs(p.yClose - p.yOpen), 2);
              return (
                <g key={`candle-${i}`}>
                  <line
                    x1={p.x}
                    y1={p.yHigh}
                    x2={p.x}
                    y2={p.yLow}
                    stroke={color}
                    strokeWidth="1.4"
                  />
                  <rect
                    x={p.x - candleWidth / 2}
                    y={bodyTop}
                    width={candleWidth}
                    height={bodyHeight}
                    rx="1"
                    fill={color}
                  />
                </g>
              );
            })
          ) : (
            <>
              {areaD && <path d={areaD} fill="url(#chartGradientMain)" />}
              {lineD && (
                <path
                  d={lineD}
                  pathLength="1000"
                  fill="none"
                  stroke="#2563eb"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="animate-chart-line"
                />
              )}
            </>
          )}

          {/* Interactive Crosshair */}
          {hoveredIndex !== null && points[hoveredIndex] && (
            <g>
              <line
                x1={points[hoveredIndex].x}
                y1={paddingTop}
                x2={points[hoveredIndex].x}
                y2={height - paddingBottom}
                stroke="#2563eb"
                strokeWidth="1"
                strokeDasharray="3 3"
              />
              <circle
                cx={points[hoveredIndex].x}
                cy={points[hoveredIndex].y}
                r="5"
                fill="#ffffff"
                stroke="#2563eb"
                strokeWidth="2.5"
              />
            </g>
          )}

          {/* Transparent Hover Hitboxes */}
          {points.map((p, i) => {
            const hitWidth = Math.max(plotWidth / candles.length, 4);
            return (
              <rect
                key={`hit-${i}`}
                x={p.x - hitWidth / 2}
                y={0}
                width={hitWidth}
                height={height}
                fill="transparent"
                className="cursor-crosshair"
                onMouseEnter={() => setHoveredIndex(i)}
              />
            );
          })}

          {/* X-axis Date Labels */}
          {dateIndices.map((idx) => {
            const p = points[idx];
            if (!p) return null;
            return (
              <text
                key={`date-${idx}`}
                x={p.x}
                y={height - 14}
                fill="#475569"
                fontSize="11"
                fontFamily="monospace"
                textAnchor="middle"
              >
                {p.date}
              </text>
            );
          })}
        </svg>

        {/* Floating Hover Tooltip */}
        {hoveredIndex !== null && points[hoveredIndex] && (
          <div
            className="pointer-events-none absolute top-3 z-20 rounded-xl bg-white/95 border border-slate-200 px-3 py-2 text-xs font-mono shadow-lg text-slate-800"
            style={{
              left: points[hoveredIndex].x > width * 0.65 ? '16px' : undefined,
              right: points[hoveredIndex].x <= width * 0.65 ? '72px' : undefined,
            }}
          >
            <div className="font-bold text-slate-900 mb-1">{points[hoveredIndex].date}</div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-0.5">
              <span className="text-slate-500">Open:</span>
              <span className="text-right font-semibold">{formatNumericPrice(points[hoveredIndex].open, 2)}</span>
              <span className="text-slate-500">High:</span>
              <span className="text-right font-semibold text-teal-700">{formatNumericPrice(points[hoveredIndex].high, 2)}</span>
              <span className="text-slate-500">Low:</span>
              <span className="text-right font-semibold text-red-600">{formatNumericPrice(points[hoveredIndex].low, 2)}</span>
              <span className="text-slate-500">Close:</span>
              <span className="text-right font-semibold">{formatNumericPrice(points[hoveredIndex].close, 2)}</span>
              <span className="text-slate-500">Vol:</span>
              <span className="text-right font-semibold">{formatNumericVolume(points[hoveredIndex].volume)}</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
