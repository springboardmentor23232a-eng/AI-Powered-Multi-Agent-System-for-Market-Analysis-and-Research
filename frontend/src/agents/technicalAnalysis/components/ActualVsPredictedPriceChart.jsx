import React, { useState, useMemo } from 'react';
import {
  ShieldAlert,
  TrendingUp,
  Cpu,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Eye,
  EyeOff,
} from 'lucide-react';
import { computeYRange, formatCurrencyValue, formatAxisDate } from './chartUtils';

const HORIZON_OPTIONS = [5, 10, 20, 30];

export default function ActualVsPredictedPriceChart({ forecastData, currency = 'USD' }) {
  const [selectedHorizon, setSelectedHorizon] = useState(30);
  const [actualWindow, setActualWindow] = useState(45); // zoom: 15, 30, 45, 60
  const [showActual, setShowActual] = useState(true);
  const [showPredicted, setShowPredicted] = useState(true);
  const [hoveredPoint, setHoveredPoint] = useState(null);

  const rawActual = useMemo(
    () => (Array.isArray(forecastData?.actual_series) ? forecastData.actual_series : []),
    [forecastData]
  );
  const allForecasts = useMemo(
    () => (Array.isArray(forecastData?.forecast_points) ? forecastData.forecast_points : []),
    [forecastData]
  );

  // Filter forecast points up to selectedHorizon
  const visibleForecasts = useMemo(
    () => allForecasts.filter((fp) => fp.horizon <= selectedHorizon),
    [allForecasts, selectedHorizon]
  );

  const actualSeries = useMemo(
    () => rawActual.slice(-actualWindow),
    [rawActual, actualWindow]
  );

  if (!forecastData) return null;

  const isSufficient = Boolean(forecastData.is_sufficient_data) && actualSeries.length >= 2 && allForecasts.length > 0;

  if (!isSufficient) {
    return (
      <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/95 rounded-2xl space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-emerald-400" />
            <span>Actual vs. Predicted Stock Price (5, 10, 20, 30 Sessions)</span>
          </h3>
          <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-zinc-800 text-zinc-300 border border-white/[0.1]">
            Insufficient Data
          </span>
        </div>
        <p className="text-xs font-mono text-zinc-400">
          {forecastData.message || 'Insufficient historical observations for RandomForestRegressor price forecasting.'}
        </p>
      </div>
    );
  }

  // Active target forecast for selectedHorizon (fallback to last available)
  const activeForecast =
    visibleForecasts.find((fp) => fp.horizon === selectedHorizon) ||
    visibleForecasts[visibleForecasts.length - 1] ||
    allForecasts[allForecasts.length - 1];

  const evalMap = forecastData.evaluations || {};
  const activeEval = evalMap[String(activeForecast?.horizon)] || null;

  const width = 780;
  const height = 285;
  const pad = { top: 36, right: 32, bottom: 34, left: 66 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const totalCount = actualSeries.length + visibleForecasts.length;
  const allPrices = [
    ...(showActual ? actualSeries.map((p) => p.close) : []),
    ...(showPredicted ? visibleForecasts.flatMap((p) => [p.predicted_close, p.band_low, p.band_high].filter((v) => typeof v === 'number')) : []),
  ];
  const yRange = computeYRange(allPrices.length ? allPrices : [forecastData.latest_close || 100], 0.08, 1);

  const mapX = (idx) => pad.left + (idx / Math.max(1, totalCount - 1)) * plotW;
  const mapY = (val) => pad.top + ((yRange.max - val) / yRange.span) * plotH;

  const dividerIdx = actualSeries.length - 1;
  const dividerX = mapX(dividerIdx);
  const latestActual = actualSeries[dividerIdx];

  const actualPath = actualSeries
    .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${mapX(i).toFixed(1)},${mapY(pt.close).toFixed(1)}`)
    .join(' ');

  const forecastLinePoints = [
    { x: dividerX, y: mapY(latestActual.close) },
    ...visibleForecasts.map((fp, idx) => ({
      x: mapX(actualSeries.length + idx),
      y: mapY(fp.predicted_close),
    })),
  ];
  const forecastPath = forecastLinePoints
    .map((pt, i) => `${i === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)},${pt.y.toFixed(1)}`)
    .join(' ');

  // Ensemble uncertainty band polygon if statistically supported by RandomForest trees
  const hasBand = visibleForecasts.every((fp) => typeof fp.band_low === 'number' && typeof fp.band_high === 'number');
  const bandPath = hasBand
    ? (() => {
        const upper = [
          `${dividerX.toFixed(1)},${mapY(latestActual.close).toFixed(1)}`,
          ...visibleForecasts.map((fp, idx) => `${mapX(actualSeries.length + idx).toFixed(1)},${mapY(fp.band_high).toFixed(1)}`),
        ];
        const lower = [
          ...visibleForecasts
            .map((fp, idx) => `${mapX(actualSeries.length + idx).toFixed(1)},${mapY(fp.band_low).toFixed(1)}`)
            .reverse(),
          `${dividerX.toFixed(1)},${mapY(latestActual.close).toFixed(1)}`,
        ];
        return `M ${upper.join(' L ')} L ${lower.join(' L ')} Z`;
      })()
    : '';

  const isPositive = (activeForecast?.predicted_return_pct ?? 0) >= 0;
  const beatsBaseline = Boolean(activeEval?.beats_baseline);
  const statusLabel = !beatsBaseline
    ? 'No Reliable Predictive Edge'
    : isPositive
    ? 'Positive Forecast'
    : 'Negative Forecast';

  const statusBadgeStyle = !beatsBaseline
    ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
    : isPositive
    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
    : 'bg-rose-500/15 text-rose-300 border-rose-500/30';

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/95 rounded-2xl flex flex-col gap-4">
      {/* Header + Controls */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-white/[0.06] pb-3.5">
        <div>
          <h3 className="text-sm font-bold text-white tracking-tight flex items-center gap-2 flex-wrap">
            <Cpu className="h-4 w-4 text-blue-400" />
            <span>Actual vs. Predicted Stock Price ({forecastData.ticker})</span>
            <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-blue-500/15 text-blue-300 border border-blue-500/30">
              Horizon: +{activeForecast?.horizon} Sessions
            </span>
          </h3>
          <p className="text-[11px] font-mono text-zinc-400 mt-0.5">
            Left: Historical Market Data (Green) | Right: ML Prediction (Blue) | Divider: Today / Forecast Start (Amber)
          </p>
        </div>

        {/* Horizon Selector, Line Toggles & Zoom */}
        <div className="flex items-center gap-2 flex-wrap">
          {/* Horizon Selector */}
          <div className="flex items-center gap-1 bg-black/40 p-1 rounded-xl border border-white/[0.08]">
            <span className="text-[10px] font-mono text-zinc-500 px-1">HORIZON:</span>
            {HORIZON_OPTIONS.map((h) => (
              <button
                key={h}
                type="button"
                onClick={() => setSelectedHorizon(h)}
                className={`px-2 py-0.5 rounded-lg text-[10px] font-mono transition-colors ${
                  selectedHorizon === h
                    ? 'bg-blue-500/25 text-blue-300 font-bold border border-blue-500/40'
                    : 'text-zinc-400 hover:text-white'
                }`}
              >
                {h}D
              </button>
            ))}
          </div>

          {/* Show/Hide Toggles */}
          <button
            type="button"
            onClick={() => setShowActual((v) => !v)}
            className={`flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-mono border transition-colors ${
              showActual
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                : 'bg-white/[0.02] text-zinc-500 border-white/[0.08]'
            }`}
          >
            {showActual ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
            <span>Actual</span>
          </button>

          <button
            type="button"
            onClick={() => setShowPredicted((v) => !v)}
            className={`flex items-center gap-1 px-2 py-1 rounded-lg text-[10px] font-mono border transition-colors ${
              showPredicted
                ? 'bg-blue-500/15 text-blue-300 border-blue-500/30'
                : 'bg-white/[0.02] text-zinc-500 border-white/[0.08]'
            }`}
          >
            {showPredicted ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
            <span>Predicted</span>
          </button>

          {/* Zoom Controls */}
          <div className="flex items-center gap-1 bg-black/40 p-1 rounded-xl border border-white/[0.08]">
            <button
              type="button"
              onClick={() => setActualWindow((w) => Math.max(15, w - 15))}
              title="Zoom In"
              className="p-1 text-zinc-400 hover:text-white"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setActualWindow((w) => Math.min(60, w + 15))}
              title="Zoom Out"
              className="p-1 text-zinc-400 hover:text-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => {
                setActualWindow(45);
                setSelectedHorizon(30);
                setShowActual(true);
                setShowPredicted(true);
              }}
              title="Reset View"
              className="p-1 text-zinc-400 hover:text-white"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Interactive Hover Tooltip Bar */}
      <div className="flex items-center justify-between px-3 py-1.5 rounded-lg bg-black/40 border border-white/[0.06] text-[11px] font-mono min-h-[30px]">
        {hoveredPoint ? (
          <div className="flex items-center gap-4 flex-wrap">
            <span className="text-zinc-400">Date: <strong className="text-white">{hoveredPoint.date}</strong></span>
            <span className="text-zinc-400">
              Price: <strong className={hoveredPoint.isPrediction ? 'text-blue-300' : 'text-emerald-300'}>
                {formatCurrencyValue(hoveredPoint.price, currency)}
              </strong>
            </span>
            <span className={`px-1.5 py-0.2 rounded text-[10px] ${hoveredPoint.isPrediction ? 'bg-blue-500/20 text-blue-300' : 'bg-emerald-500/20 text-emerald-300'}`}>
              {hoveredPoint.isPrediction ? `ML Predicted (+${hoveredPoint.horizon}d)` : 'Actual Market Close'}
            </span>
            {hoveredPoint.isPrediction && (
              <span className={hoveredPoint.retPct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                Change vs. Today: {hoveredPoint.retPct >= 0 ? '+' : ''}{hoveredPoint.retPct.toFixed(2)}%
              </span>
            )}
          </div>
        ) : (
          <span className="text-zinc-500">Hover over any point on the chart to inspect date, price, and actual/predicted status.</span>
        )}
      </div>

      {/* SVG Chart */}
      <div className="relative w-full overflow-hidden select-none">
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-auto" onMouseLeave={() => setHoveredPoint(null)}>
          {/* Shaded Forecast Region with Dashed Boundary */}
          <rect
            x={dividerX}
            y={pad.top}
            width={Math.max(0, width - pad.right - dividerX)}
            height={plotH}
            fill="rgba(59, 130, 246, 0.06)"
            stroke="rgba(59, 130, 246, 0.25)"
            strokeDasharray="4 4"
          />

          {/* Section Labels */}
          <text x={pad.left + 8} y={pad.top - 12} className="text-[10px] font-mono font-bold fill-emerald-400">
            ACTUAL MARKET DATA
          </text>
          <text x={width - pad.right} y={pad.top - 12} textAnchor="end" className="text-[10px] font-mono font-bold fill-blue-400">
            ML PREDICTION — NOT ACTUAL DATA
          </text>

          {/* Y-Axis Grid */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct, i) => {
            const y = pad.top + pct * plotH;
            const val = yRange.max - pct * yRange.span;
            return (
              <g key={i}>
                <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="rgba(255,255,255,0.06)" />
                <text x={pad.left - 8} y={y + 3} textAnchor="end" className="text-[9px] font-mono fill-zinc-400">
                  {formatCurrencyValue(val, currency)}
                </text>
              </g>
            );
          })}

          {/* Vertical Divider: TODAY / FORECAST START */}
          <line
            x1={dividerX}
            y1={pad.top}
            x2={dividerX}
            y2={height - pad.bottom}
            stroke="#f59e0b"
            strokeWidth={1.6}
            strokeDasharray="4 3"
          />
          <text x={dividerX} y={pad.top + 13} textAnchor="middle" className="text-[9px] font-mono font-bold fill-amber-300">
            TODAY / FORECAST START
          </text>

          {/* Model-Derived Tree Uncertainty Band */}
          {showPredicted && bandPath && (
            <path d={bandPath} fill="rgba(59, 130, 246, 0.12)" stroke="none" />
          )}

          {/* Actual Solid Teal Line */}
          {showActual && (
            <path d={actualPath} pathLength="1000" fill="none" stroke="#14b8a6" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" className="animate-chart-line" />
          )}

          {/* ML Predicted Dashed Violet Line */}
          {showPredicted && (
            <path d={forecastPath} fill="none" stroke="#8b5cf6" strokeWidth={2.5} strokeDasharray="6 4" strokeLinecap="round" />
          )}

          {/* Interactive Actual Points */}
          {showActual && actualSeries.map((pt, i) => (
            <circle
              key={`act-${pt.date}`}
              cx={mapX(i)}
              cy={mapY(pt.close)}
              r={i === dividerIdx ? 4.5 : 3}
              fill={i === dividerIdx ? '#10b981' : 'transparent'}
              stroke={i === dividerIdx ? '#0d0d13' : 'transparent'}
              className="cursor-pointer hover:fill-emerald-300"
              onMouseEnter={() => setHoveredPoint({ date: pt.date, price: pt.close, isPrediction: false })}
            />
          ))}

          {/* Interactive Forecast Points */}
          {showPredicted && visibleForecasts.map((fp, idx) => {
            const cx = mapX(actualSeries.length + idx);
            const cy = mapY(fp.predicted_close);
            return (
              <g key={`fp-${fp.horizon}`}>
                <circle
                  cx={cx}
                  cy={cy}
                  r={4.5}
                  fill="#3b82f6"
                  stroke="#ffffff"
                  strokeWidth={1.5}
                  className="cursor-pointer"
                  onMouseEnter={() =>
                    setHoveredPoint({
                      date: fp.date,
                      price: fp.predicted_close,
                      isPrediction: true,
                      horizon: fp.horizon,
                      retPct: fp.predicted_return_pct,
                    })
                  }
                />
                <text x={cx} y={cy - 10} textAnchor="middle" className="text-[10px] font-mono font-bold fill-blue-300">
                  +{fp.horizon}d: {formatCurrencyValue(fp.predicted_close, currency)}
                </text>
              </g>
            );
          })}

          {/* X-Axis Dates */}
          <text x={pad.left} y={height - 10} className="text-[9px] font-mono fill-zinc-500">
            {formatAxisDate(actualSeries[0]?.date)}
          </text>
          <text x={dividerX} y={height - 10} textAnchor="middle" className="text-[9px] font-mono fill-amber-300">
            {formatAxisDate(latestActual.date)}
          </text>
          <text x={width - pad.right} y={height - 10} textAnchor="end" className="text-[9px] font-mono fill-blue-400">
            {formatAxisDate(visibleForecasts[visibleForecasts.length - 1]?.date)}
          </text>
        </svg>
      </div>

      {/* 6 Compact Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 text-xs font-mono">
        <div className="p-3 rounded-xl bg-emerald-500/[0.06] border border-emerald-500/20">
          <span className="text-[9px] text-emerald-400 uppercase block">Latest Actual Price</span>
          <span className="text-sm font-bold text-white mt-0.5 block">
            {formatCurrencyValue(latestActual.close, currency)}
          </span>
          <span className="text-[9px] text-zinc-400">{latestActual.date}</span>
        </div>

        <div className="p-3 rounded-xl bg-blue-500/[0.06] border border-blue-500/25">
          <span className="text-[9px] text-blue-300 uppercase block">Predicted Price</span>
          <span className="text-sm font-bold text-white mt-0.5 block">
            {formatCurrencyValue(activeForecast?.predicted_close, currency)}
          </span>
          <span className="text-[9px] text-zinc-400">{activeForecast?.date}</span>
        </div>

        <div className={`p-3 rounded-xl border ${isPositive ? 'bg-emerald-500/[0.06] border-emerald-500/25' : 'bg-rose-500/[0.06] border-rose-500/25'}`}>
          <span className="text-[9px] text-zinc-400 uppercase block">Expected Change (%)</span>
          <span className={`text-sm font-bold mt-0.5 block ${isPositive ? 'text-emerald-400' : 'text-rose-400'}`}>
            {isPositive ? '+' : ''}{activeForecast?.predicted_return_pct?.toFixed(2)}%
          </span>
          <span className="text-[9px] text-zinc-400">vs. Latest Close</span>
        </div>

        <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.08]">
          <span className="text-[9px] text-zinc-400 uppercase block">Forecast Horizon</span>
          <span className="text-sm font-bold text-white mt-0.5 block">+{activeForecast?.horizon} Sessions</span>
          <span className="text-[9px] text-zinc-400">Trading Days</span>
        </div>

        <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.08]">
          <span className="text-[9px] text-zinc-400 uppercase block">Model Algorithm</span>
          <span className="text-xs font-bold text-cyan-300 mt-1 block truncate" title={forecastData.algorithm_name}>
            {forecastData.algorithm_name}
          </span>
          <span className="text-[9px] text-zinc-400">
            RMSE: {activeEval?.metrics?.rmse ?? 'N/A'}
          </span>
        </div>

        <div className={`p-3 rounded-xl border ${statusBadgeStyle}`}>
          <span className="text-[9px] uppercase block opacity-80">Evaluation Status</span>
          <span className="text-xs font-bold mt-1 block">{statusLabel}</span>
          <span className="text-[9px] opacity-75">vs. Random Walk</span>
        </div>
      </div>

      {/* All 5, 10, 20, 30-Session Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] font-mono">
        {allForecasts.map((fp) => {
          const pos = fp.predicted_return_pct >= 0;
          return (
            <button
              key={fp.horizon}
              type="button"
              onClick={() => setSelectedHorizon(fp.horizon)}
              className={`p-2.5 rounded-xl border text-left transition-colors ${
                selectedHorizon === fp.horizon
                  ? 'bg-blue-500/15 border-blue-500/40'
                  : 'bg-black/30 border-white/[0.06] hover:bg-white/[0.04]'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-zinc-400">+{fp.horizon}d ({fp.date})</span>
                <span className={pos ? 'text-emerald-400 font-semibold' : 'text-rose-400 font-semibold'}>
                  {pos ? '+' : ''}{fp.predicted_return_pct.toFixed(2)}%
                </span>
              </div>
              <div className="text-white font-bold mt-0.5">
                {formatCurrencyValue(fp.predicted_close, currency)}
              </div>
            </button>
          );
        })}
      </div>

      {/* Experimental Warning */}
      <div className="p-3 rounded-xl bg-amber-500/[0.05] border border-amber-500/25 text-[11px] font-mono text-amber-200 flex items-start gap-2">
        <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
        <span>
          <strong>Warning:</strong> ML forecasts are experimental estimates, not guaranteed future prices or investment advice.
        </span>
      </div>
    </div>
  );
}
