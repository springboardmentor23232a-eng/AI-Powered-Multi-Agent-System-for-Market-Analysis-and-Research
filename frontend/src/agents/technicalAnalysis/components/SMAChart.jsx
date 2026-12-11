import React, { useState, useMemo, useRef } from 'react';
import {
  RefreshCw,
  Info,
} from 'lucide-react';
import Spinner from '../../../components/ui/Spinner';
import AlertBanner from '../../../components/ui/AlertBanner';
import {
  buildDiscontinuousLinePath,
  computeYRange,
  formatCurrencyValue,
  formatAxisDate,
} from './chartUtils';

const COMMON_WINDOWS = [5, 10, 20, 50, 100, 200];

export default function SMAChart({
  data,
  loading = false,
  error = null,
  window = 20,
  onWindowChange,
  currency = 'USD',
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
      sma: typeof pt.sma === 'number' && Number.isFinite(pt.sma) ? pt.sma : null,
    }));
  }, [data]);

  // Extract all numeric prices and SMAs for Y-axis scale
  const allValues = useMemo(() => {
    const list = [];
    series.forEach((s) => {
      if (typeof s.close === 'number') list.push(s.close);
      if (typeof s.sma === 'number') list.push(s.sma);
    });
    return list;
  }, [series]);

  const width = 800;
  const height = 300;
  const padding = { top: 25, bottom: 45, left: 60, right: 25 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;

  const yRange = useMemo(() => computeYRange(allValues, 0.08), [allValues]);

  // Compute coordinate points
  const points = useMemo(() => {
    const n = series.length;
    if (n === 0) return [];
    return series.map((pt, i) => {
      const x = padding.left + (i / Math.max(n - 1, 1)) * chartWidth;
      const yClose = pt.close !== null
        ? padding.top + (1 - (pt.close - yRange.min) / yRange.span) * chartHeight
        : null;
      const ySma = pt.sma !== null
        ? padding.top + (1 - (pt.sma - yRange.min) / yRange.span) * chartHeight
        : null;
      return {
        ...pt,
        x,
        yClose,
        ySma,
      };
    });
  }, [series, yRange, chartWidth, chartHeight, padding.left, padding.top]);

  // Build separate paths
  const pricePoints = useMemo(() => points.map((p) => ({ x: p.x, y: p.yClose, value: p.close })), [points]);
  const smaPoints = useMemo(() => points.map((p) => ({ x: p.x, y: p.ySma, value: p.sma })), [points]);

  const pricePath = useMemo(() => buildDiscontinuousLinePath(pricePoints), [pricePoints]);
  const smaPath = useMemo(() => buildDiscontinuousLinePath(smaPoints), [smaPoints]);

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
    if (!Number.isNaN(parsed) && parsed >= 2 && parsed <= 500 && onWindowChange) {
      onWindowChange(parsed);
      setCustomWindowInput('');
    }
  };

  if (loading) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col items-center justify-center min-h-[360px] gap-3">
        <Spinner className="h-6 w-6 text-amber-400" />
        <span className="text-xs font-mono text-zinc-400">Computing Simple Moving Average ({window} SMA)…</span>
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
            <span>Retry SMA Data</span>
          </button>
        )}
      </div>
    );
  }

  if (series.length === 0) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl text-center flex flex-col items-center justify-center min-h-[280px] gap-2">
        <Info className="h-6 w-6 text-zinc-500" />
        <p className="text-xs font-mono text-zinc-400">No SMA observations available for {ticker || 'this symbol'}.</p>
      </div>
    );
  }

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-4 relative overflow-hidden" data-testid="sma-chart">
      {/* Chart Header Bar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-bold text-white tracking-tight">
              {ticker ? `${ticker} Price & ${window}-Session SMA` : `Price & ${window}-Session SMA`}
            </h3>
            {data?.is_sufficient_data === false && (
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-amber-500/10 text-amber-400 border border-amber-500/20">
                WARM-UP INCOMPLETE
              </span>
            )}
          </div>
          <span className="text-[11px] font-mono text-zinc-500">
            {data?.valid_sma_count ?? 0} Valid SMA Points
          </span>
        </div>

        {/* SMA Window Controls */}
        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center gap-1 bg-white/[0.03] p-1 rounded-lg border border-white/[0.06]">
            <span className="text-[10px] font-mono text-zinc-500 px-1">WINDOW:</span>
            {COMMON_WINDOWS.map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => onWindowChange && onWindowChange(w)}
                className={`px-2 py-0.5 text-[11px] font-mono rounded transition-colors ${
                  window === w
                    ? 'bg-amber-500/20 text-amber-300 font-bold border border-amber-500/30'
                    : 'text-zinc-400 hover:text-white hover:bg-white/[0.05]'
                }`}
              >
                {w}
              </button>
            ))}
          </div>

          <form onSubmit={handleCustomWindowSubmit} className="flex items-center gap-1">
            <input
              type="number"
              min="2"
              max="500"
              placeholder="Custom"
              value={customWindowInput}
              onChange={(e) => setCustomWindowInput(e.target.value)}
              className="w-16 px-2 py-1 text-[11px] font-mono bg-black/40 border border-white/[0.1] rounded text-white focus:outline-none focus:border-amber-400"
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

      {/* Legend & Hover Telemetry */}
      <div className="flex items-center justify-between text-xs font-mono px-1 flex-wrap gap-2">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-slate-400 inline-block rounded-full" />
            <span className="text-zinc-400 text-[11px]">Close: </span>
            <span className="text-white font-semibold">{formatCurrencyValue(activePt?.close, currency)}</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-1 bg-amber-400 inline-block rounded-full" />
            <span className="text-amber-300 text-[11px]">{window} SMA: </span>
            <span className="text-white font-semibold">
              {activePt?.sma !== null && activePt?.sma !== undefined
                ? formatCurrencyValue(activePt.sma, currency)
                : <span className="text-zinc-500 italic">Warm-up (null)</span>}
            </span>
          </div>
        </div>

        <div className="text-[11px] text-zinc-400">
          <span className="text-zinc-500">DATE: </span>
          <span className="text-zinc-300">{activePt?.date ?? 'N/A'}</span>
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
          {/* Grid lines */}
          {[0, 0.25, 0.5, 0.75, 1].map((pct) => {
            const y = padding.top + pct * chartHeight;
            const priceVal = yRange.max - pct * yRange.span;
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
                  {formatCurrencyValue(priceVal, currency, 1)}
                </text>
              </g>
            );
          })}

          {/* Price Line (Slate/Zinc) */}
          {pricePath && (
            <path
              d={pricePath}
              pathLength="1000"
              fill="none"
              stroke="#94a3b8"
              strokeWidth="1.5"
              strokeOpacity="0.75"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="animate-chart-line"
            />
          )}

          {/* SMA Line (Amber / Vibrant Gold) */}
          {smaPath && (
            <path
              d={smaPath}
              pathLength="1000"
              fill="none"
              stroke="#f59e0b"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="animate-chart-line"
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

          {/* Hover Crosshair & Dots */}
          {activePt && (
            <g>
              <line
                x1={activePt.x}
                y1={padding.top}
                x2={activePt.x}
                y2={height - padding.bottom}
                stroke="rgba(255, 255, 255, 0.25)"
                strokeDasharray="2 2"
              />
              {activePt.yClose !== null && (
                <circle cx={activePt.x} cy={activePt.yClose} r="3.5" fill="#94a3b8" stroke="#0d0d13" strokeWidth="1.5" />
              )}
              {activePt.ySma !== null && (
                <circle cx={activePt.x} cy={activePt.ySma} r="5" fill="#f59e0b" stroke="#0d0d13" strokeWidth="2" />
              )}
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
