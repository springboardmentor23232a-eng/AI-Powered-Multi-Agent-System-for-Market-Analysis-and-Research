import React, { useState, useMemo, useRef } from 'react';
import {
  RefreshCw,
  Info,
} from 'lucide-react';
import Spinner from '../../../components/ui/Spinner';
import AlertBanner from '../../../components/ui/AlertBanner';
import {
  buildDiscontinuousLinePath,
  formatAxisDate,
} from './chartUtils';

const COMMON_RSI_WINDOWS = [7, 14, 21, 28];

export default function RSIChart({
  data,
  loading = false,
  error = null,
  window = 14,
  onWindowChange,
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
      rsi: typeof pt.rsi === 'number' && Number.isFinite(pt.rsi) ? pt.rsi : null,
    }));
  }, [data]);

  const width = 800;
  const height = 280;
  const padding = { top: 25, bottom: 45, left: 50, right: 25 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;

  // Fixed RSI scale 0 to 100
  const yMin = 0;
  const ySpan = 100;

  const points = useMemo(() => {
    const n = series.length;
    if (n === 0) return [];
    return series.map((pt, i) => {
      const x = padding.left + (i / Math.max(n - 1, 1)) * chartWidth;
      const yRsi = pt.rsi !== null
        ? padding.top + (1 - (pt.rsi - yMin) / ySpan) * chartHeight
        : null;
      return {
        ...pt,
        x,
        y: yRsi,
        value: pt.rsi,
      };
    });
  }, [series, chartWidth, chartHeight, padding.left, padding.top]);

  const rsiPath = useMemo(() => buildDiscontinuousLinePath(points), [points]);

  const y70 = padding.top + (1 - (70 - yMin) / ySpan) * chartHeight;
  const y50 = padding.top + (1 - (50 - yMin) / ySpan) * chartHeight;
  const y30 = padding.top + (1 - (30 - yMin) / ySpan) * chartHeight;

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
    if (!Number.isNaN(parsed) && parsed >= 2 && parsed <= 100 && onWindowChange) {
      onWindowChange(parsed);
      setCustomWindowInput('');
    }
  };

  const rsiCategory = useMemo(() => {
    const val = activePt?.rsi;
    if (val === null || val === undefined) return { label: 'Warm-up', color: 'text-zinc-500', bg: 'bg-zinc-500/10' };
    if (val >= 70) return { label: 'Overbought (≥70)', color: 'text-rose-400', bg: 'bg-rose-500/10 border-rose-500/20' };
    if (val <= 30) return { label: 'Oversold (≤30)', color: 'text-emerald-400', bg: 'bg-emerald-500/10 border-emerald-500/20' };
    return { label: 'Neutral (30–70)', color: 'text-sky-400', bg: 'bg-sky-500/10 border-sky-500/20' };
  }, [activePt]);

  if (loading) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col items-center justify-center min-h-[340px] gap-3">
        <Spinner className="h-6 w-6 text-sky-400" />
        <span className="text-xs font-mono text-zinc-400">Computing Relative Strength Index ({window} RSI)…</span>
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
            <span>Retry RSI Data</span>
          </button>
        )}
      </div>
    );
  }

  if (series.length === 0) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl text-center flex flex-col items-center justify-center min-h-[260px] gap-2">
        <Info className="h-6 w-6 text-zinc-500" />
        <p className="text-xs font-mono text-zinc-400">No RSI observations available for {ticker || 'this symbol'}.</p>
      </div>
    );
  }

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-4 relative overflow-hidden" data-testid="rsi-chart">
      {/* Header Bar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-bold text-white tracking-tight">
              {ticker ? `${ticker} Relative Strength Index (RSI ${window})` : `Relative Strength Index (RSI ${window})`}
            </h3>
            <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold border ${rsiCategory.bg} ${rsiCategory.color}`}>
              {rsiCategory.label}
            </span>
          </div>
          <span className="text-[11px] font-mono text-zinc-500">
            {data?.valid_rsi_count ?? 0} Valid Sessions
          </span>
        </div>

        {/* Window Controls */}
        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center gap-1 bg-white/[0.03] p-1 rounded-lg border border-white/[0.06]">
            <span className="text-[10px] font-mono text-zinc-500 px-1">WINDOW:</span>
            {COMMON_RSI_WINDOWS.map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => onWindowChange && onWindowChange(w)}
                className={`px-2 py-0.5 text-[11px] font-mono rounded transition-colors ${
                  window === w
                    ? 'bg-sky-500/20 text-sky-300 font-bold border border-sky-500/30'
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
              max="100"
              placeholder="Custom"
              value={customWindowInput}
              onChange={(e) => setCustomWindowInput(e.target.value)}
              className="w-16 px-2 py-1 text-[11px] font-mono bg-black/40 border border-white/[0.1] rounded text-white focus:outline-none focus:border-sky-400"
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

      {/* Region Indicators & Telemetry */}
      <div className="flex items-center justify-between text-xs font-mono px-1 flex-wrap gap-2">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-rose-500/20 border border-rose-500/40 inline-block" />
            <span className="text-zinc-400 text-[11px]">Overbought (≥70)</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-sky-500/20 border border-sky-500/40 inline-block" />
            <span className="text-zinc-400 text-[11px]">Neutral (30–70)</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500/20 border border-emerald-500/40 inline-block" />
            <span className="text-zinc-400 text-[11px]">Oversold (≤30)</span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <span className="text-zinc-500 text-[11px]">DATE: <span className="text-zinc-300">{activePt?.date ?? 'N/A'}</span></span>
          <span className="text-zinc-500 text-[11px]">RSI: <span className="text-white font-bold">{activePt?.rsi !== null && activePt?.rsi !== undefined ? activePt.rsi.toFixed(2) : 'Warm-up'}</span></span>
        </div>
      </div>

      {/* SVG Canvas with Shaded Regions */}
      <div className="relative w-full overflow-hidden select-none" style={{ aspectRatio: '800/280' }}>
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-full"
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
        >
          {/* Shaded Region: Overbought (70 to 100) */}
          <rect
            x={padding.left}
            y={padding.top}
            width={chartWidth}
            height={y70 - padding.top}
            fill="rgba(244, 63, 94, 0.05)"
          />

          {/* Shaded Region: Oversold (0 to 30) */}
          <rect
            x={padding.left}
            y={y30}
            width={chartWidth}
            height={height - padding.bottom - y30}
            fill="rgba(16, 185, 129, 0.05)"
          />

          {/* Reference Line: 70 Overbought */}
          <line
            x1={padding.left}
            y1={y70}
            x2={width - padding.right}
            y2={y70}
            stroke="rgba(244, 63, 94, 0.4)"
            strokeDasharray="4 4"
            strokeWidth="1.2"
          />
          <text
            x={padding.left - 6}
            y={y70 + 3}
            textAnchor="end"
            fill="rgba(244, 63, 94, 0.8)"
            fontSize="10"
            fontFamily="monospace"
            fontWeight="bold"
          >
            70
          </text>

          {/* Reference Line: 50 Center */}
          <line
            x1={padding.left}
            y1={y50}
            x2={width - padding.right}
            y2={y50}
            stroke="rgba(255, 255, 255, 0.08)"
            strokeDasharray="2 2"
            strokeWidth="1"
          />
          <text
            x={padding.left - 6}
            y={y50 + 3}
            textAnchor="end"
            fill="rgba(161, 161, 170, 0.4)"
            fontSize="10"
            fontFamily="monospace"
          >
            50
          </text>

          {/* Reference Line: 30 Oversold */}
          <line
            x1={padding.left}
            y1={y30}
            x2={width - padding.right}
            y2={y30}
            stroke="rgba(16, 185, 129, 0.4)"
            strokeDasharray="4 4"
            strokeWidth="1.2"
          />
          <text
            x={padding.left - 6}
            y={y30 + 3}
            textAnchor="end"
            fill="rgba(16, 185, 129, 0.8)"
            fontSize="10"
            fontFamily="monospace"
            fontWeight="bold"
          >
            30
          </text>

          {/* RSI Curve */}
          {rsiPath && (
            <path
              d={rsiPath}
              fill="none"
              stroke="#38bdf8"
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
                fill="#38bdf8"
                stroke="#0d0d13"
                strokeWidth="2"
              />
            </g>
          )}
        </svg>
      </div>

      {/* Governance & Analytical Disclaimer */}
      <div className="p-3 bg-white/[0.02] border border-white/[0.05] rounded-xl flex items-start gap-2.5">
        <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
        <p className="text-[11px] font-mono text-zinc-400 leading-relaxed">
          {data?.explanation || 'Relative Strength Index (RSI) is an algorithmic momentum oscillator measuring the speed and magnitude of recent price changes. RSI reference thresholds (30/70) are historical metrics and do not constitute guaranteed trading signals, timing indications, or financial advice.'}
        </p>
      </div>
    </div>
  );
}
