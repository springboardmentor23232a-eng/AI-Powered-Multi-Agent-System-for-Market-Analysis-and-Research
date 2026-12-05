import React, { useState, useMemo, useRef } from 'react';
import {
  RefreshCw,
  Info,
} from 'lucide-react';
import Spinner from '../../../components/ui/Spinner';
import AlertBanner from '../../../components/ui/AlertBanner';
import {
  buildDiscontinuousLinePath,
  buildAreaPath,
  computeYRange,
  formatPercentageValue,
  formatAxisDate,
} from './chartUtils';

const COMMON_VOLATILITY_WINDOWS = [10, 20, 30, 60];

export default function HistoricalVolatilityChart({
  data,
  loading = false,
  error = null,
  window = 20,
  onWindowChange,
  currency: _currency = 'USD',
  ticker = '',
  onRefresh,
}) {
  const [hoveredIdx, setHoveredIdx] = useState(null);
  const [customWindowInput, setCustomWindowInput] = useState('');
  const svgRef = useRef(null);

  // Normalize series
  const series = useMemo(() => {
    if (!data?.series || !Array.isArray(data.series)) return [];
    return data.series.map((pt, i) => ({
      date: pt.date || data?.dates?.[i] || `Day-${i + 1}`,
      close: typeof pt.close === 'number' && Number.isFinite(pt.close) ? pt.close : null,
      log_return: typeof pt.log_return === 'number' && Number.isFinite(pt.log_return) ? pt.log_return : null,
      rolling_volatility: typeof pt.rolling_volatility === 'number' && Number.isFinite(pt.rolling_volatility)
        ? pt.rolling_volatility
        : null,
    }));
  }, [data]);

  const numericVolatilities = useMemo(() => {
    return series
      .map((s) => s.rolling_volatility)
      .filter((v) => typeof v === 'number');
  }, [series]);

  const width = 800;
  const height = 300;
  const padding = { top: 25, bottom: 45, left: 60, right: 25 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;

  // Compute Y range for rolling volatility (%)
  const yRange = useMemo(() => {
    if (numericVolatilities.length === 0) {
      return { min: 0, max: 50, span: 50 };
    }
    const computed = computeYRange(numericVolatilities, 0.1, 5);
    return {
      min: Math.max(0, computed.min),
      max: computed.max,
      span: computed.max - Math.max(0, computed.min),
    };
  }, [numericVolatilities]);

  const points = useMemo(() => {
    const n = series.length;
    if (n === 0) return [];
    return series.map((pt, i) => {
      const x = padding.left + (i / Math.max(n - 1, 1)) * chartWidth;
      const y = pt.rolling_volatility !== null
        ? padding.top + (1 - (pt.rolling_volatility - yRange.min) / yRange.span) * chartHeight
        : null;
      return {
        ...pt,
        x,
        y,
        value: pt.rolling_volatility,
      };
    });
  }, [series, yRange, chartWidth, chartHeight, padding.left, padding.top]);

  // Build discontinuous line path (strictly does not bridge across null/missing observations)
  const volPath = useMemo(() => buildDiscontinuousLinePath(points), [points]);
  const areaPath = useMemo(() => buildAreaPath(points, height - padding.bottom), [points, height, padding.bottom]);

  const activePt = hoveredIdx !== null && points[hoveredIdx] ? points[hoveredIdx] : points[points.length - 1];

  const xAxisTicks = useMemo(() => {
    const n = points.length;
    if (n === 0) return [];
    if (n <= 5) return points;
    const step = (n - 1) / 4;
    return [0, 1, 2, 3, 4].map((stepIdx) => points[Math.round(stepIdx * step)]);
  }, [points]);

  const handleMouseMove = (e) => {
    if (!svgRef.current || points.length === 0) return;
    const rect = svgRef.current.getBoundingClientRect();
    const clientX = e.clientX - rect.left;
    const scaleX = width / rect.width;
    const svgX = clientX * scaleX;
    const boundedX = Math.max(padding.left, Math.min(width - padding.right, svgX));
    const ratio = (boundedX - padding.left) / chartWidth;
    const nearestIdx = Math.round(ratio * (points.length - 1));
    setHoveredIdx(Math.max(0, Math.min(points.length - 1, nearestIdx)));
  };

  const handleMouseLeave = () => {
    setHoveredIdx(null);
  };

  const handleCustomWindowSubmit = (e) => {
    e.preventDefault();
    const parsed = parseInt(customWindowInput, 10);
    if (!Number.isNaN(parsed) && parsed >= 2 && parsed <= 252 && onWindowChange) {
      onWindowChange(parsed);
      setCustomWindowInput('');
    }
  };

  const tierBadge = useMemo(() => {
    const ann = data?.annualized_volatility;
    if (ann === null || ann === undefined) return null;
    if (ann < 15.0) {
      return { label: 'Lower Volatility (<15%)', color: 'text-emerald-400', bg: 'bg-emerald-500/10 border-emerald-500/20' };
    }
    if (ann <= 35.0) {
      return { label: 'Moderate Volatility (15–35%)', color: 'text-sky-400', bg: 'bg-sky-500/10 border-sky-500/20' };
    }
    return { label: 'Higher Volatility (>35%)', color: 'text-rose-400', bg: 'bg-rose-500/10 border-rose-500/20' };
  }, [data?.annualized_volatility]);

  if (loading) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col items-center justify-center min-h-[360px] gap-3">
        <Spinner className="h-6 w-6 text-orange-400" />
        <span className="text-xs font-mono text-zinc-400">Computing Historical Volatility ({window}-Day Rolling Window)…</span>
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
            <span>Retry Volatility Calculation</span>
          </button>
        )}
      </div>
    );
  }

  if (series.length === 0) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl text-center flex flex-col items-center justify-center min-h-[280px] gap-2">
        <Info className="h-6 w-6 text-zinc-500" />
        <p className="text-xs font-mono text-zinc-400">No historical volatility observations available for {ticker || 'this symbol'}.</p>
      </div>
    );
  }

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-4 relative overflow-hidden" data-testid="volatility-chart">
      {/* Header Bar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-bold text-white tracking-tight">
              {ticker ? `${ticker} Rolling Annualized Historical Volatility` : 'Rolling Annualized Historical Volatility'}
            </h3>
            {tierBadge && (
              <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${tierBadge.bg} ${tierBadge.color}`}>
                {tierBadge.label}
              </span>
            )}
          </div>
          <span className="text-[11px] font-mono text-zinc-500">
            {data?.valid_returns_count ?? 0} Daily Returns (Annualized via √252)
          </span>
        </div>

        {/* Window Selector */}
        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center gap-1 bg-white/[0.03] p-1 rounded-lg border border-white/[0.06]">
            <span className="text-[10px] font-mono text-zinc-500 px-1">WINDOW:</span>
            {COMMON_VOLATILITY_WINDOWS.map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => onWindowChange && onWindowChange(w)}
                className={`px-2 py-0.5 text-[11px] font-mono rounded transition-colors ${
                  window === w
                    ? 'bg-orange-500/20 text-orange-300 font-bold border border-orange-500/30'
                    : 'text-zinc-400 hover:text-white hover:bg-white/[0.05]'
                }`}
              >
                {w}D
              </button>
            ))}
          </div>

          <form onSubmit={handleCustomWindowSubmit} className="flex items-center gap-1">
            <input
              type="number"
              min="2"
              max="252"
              placeholder="Days"
              value={customWindowInput}
              onChange={(e) => setCustomWindowInput(e.target.value)}
              className="w-16 px-2 py-1 text-[11px] font-mono bg-black/40 border border-white/[0.1] rounded text-white focus:outline-none focus:border-orange-400"
            />
            <button
              type="submit"
              className="px-2 py-1 text-[11px] font-mono bg-white/[0.05] hover:bg-white/[0.1] text-zinc-300 rounded border border-white/[0.08]"
            >
              Set
            </button>
          </form>
        </div>
      </div>

      {/* KPI Stats Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1">
        <div className="p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.05]">
          <span className="text-[10px] font-mono text-zinc-500 block">DAILY VOLATILITY (σ)</span>
          <span className="text-sm font-bold font-mono text-white">
            {formatPercentageValue(data?.daily_volatility)}
          </span>
        </div>

        <div className="p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.05]">
          <span className="text-[10px] font-mono text-zinc-500 block">ANNUALIZED VOLATILITY</span>
          <span className="text-sm font-bold font-mono text-orange-400">
            {formatPercentageValue(data?.annualized_volatility)}
          </span>
        </div>

        <div className="p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.05]">
          <span className="text-[10px] font-mono text-zinc-500 block">LATEST {window}D ROLLING</span>
          <span className="text-sm font-bold font-mono text-white">
            {formatPercentageValue(data?.latest_rolling_volatility)}
          </span>
        </div>

        <div className="p-2.5 rounded-xl bg-white/[0.02] border border-white/[0.05]">
          <span className="text-[10px] font-mono text-zinc-500 block">ACTIVE HOVER VALUE</span>
          <span className="text-sm font-bold font-mono text-cyan-300">
            {activePt?.rolling_volatility !== null && activePt?.rolling_volatility !== undefined
              ? formatPercentageValue(activePt.rolling_volatility)
              : <span className="text-zinc-500 text-xs">Warm-up / Gap</span>}
          </span>
        </div>
      </div>

      {/* Interactive SVG Canvas */}
      <div className="relative w-full overflow-hidden select-none" style={{ aspectRatio: '800/300' }}>
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-full"
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
        >
          <defs>
            <linearGradient id="volAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#f97316" stopOpacity="0.2" />
              <stop offset="100%" stopColor="#f97316" stopOpacity="0.0" />
            </linearGradient>
          </defs>

          {/* Grid lines */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct) => {
            const y = padding.top + pct * chartHeight;
            const volVal = yRange.max - pct * yRange.span;
            return (
              <g key={pct}>
                <line
                  x1={padding.left}
                  y1={y}
                  x2={width - padding.right}
                  y2={y}
                  stroke="rgba(255, 255, 255, 0.05)"
                  strokeDasharray="3 3"
                />
                <text
                  x={padding.left - 8}
                  y={y + 3}
                  textAnchor="end"
                  fill="rgba(161, 161, 170, 0.6)"
                  fontSize="10"
                  fontFamily="monospace"
                >
                  {formatPercentageValue(volVal, 1)}
                </text>
              </g>
            );
          })}

          {/* Area Fill */}
          {areaPath && <path d={areaPath} fill="url(#volAreaGrad)" />}

          {/* Rolling Volatility Line (Vibrant Orange / Amber) */}
          {volPath && (
            <path
              d={volPath}
              fill="none"
              stroke="#f97316"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

          {/* X-Axis Ticks */}
          {xAxisTicks.map((pt, i) => (
            <text
              key={i}
              x={pt.x}
              y={height - padding.bottom + 18}
              textAnchor="middle"
              fill="rgba(161, 161, 170, 0.6)"
              fontSize="10"
              fontFamily="monospace"
            >
              {formatAxisDate(pt.date)}
            </text>
          ))}

          {/* Hover Crosshair & Dot */}
          {activePt && activePt.y !== null && (
            <g>
              <line
                x1={activePt.x}
                y1={padding.top}
                x2={activePt.x}
                y2={height - padding.bottom}
                stroke="rgba(255, 255, 255, 0.25)"
                strokeDasharray="2 2"
              />
              <circle
                cx={activePt.x}
                cy={activePt.y}
                r="5"
                fill="#f97316"
                stroke="#0d0d13"
                strokeWidth="2"
              />
            </g>
          )}
        </svg>
      </div>

      {/* Explanation Banner */}
      {data?.explanation && (
        <div className="p-3 bg-white/[0.02] border border-white/[0.05] rounded-xl text-[11px] font-mono text-zinc-400 leading-relaxed">
          {data.explanation}
        </div>
      )}
    </div>
  );
}
