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

export default function MACDChart({
  data,
  loading = false,
  error = null,
  fastWindow = 12,
  slowWindow = 26,
  signalWindow = 9,
  onParamsChange,
  ticker = '',
  onRefresh,
}) {
  const [hoveredIdx, setHoveredIdx] = useState(null);
  const [paramsInput, setParamsInput] = useState({
    fast: fastWindow,
    slow: slowWindow,
    signal: signalWindow,
  });
  const svgRef = useRef(null);

  // Normalize series
  const series = useMemo(() => {
    if (!data?.series || !Array.isArray(data.series)) return [];
    return data.series.map((pt, i) => ({
      date: pt.date || data?.dates?.[i] || `Day-${i + 1}`,
      macd: typeof pt.macd === 'number' && Number.isFinite(pt.macd) ? pt.macd : null,
      signal: typeof pt.signal === 'number' && Number.isFinite(pt.signal) ? pt.signal : null,
      histogram: typeof pt.histogram === 'number' && Number.isFinite(pt.histogram) ? pt.histogram : null,
    }));
  }, [data]);

  // Extract all values for symmetric/centered Y-scale
  const allValues = useMemo(() => {
    const list = [0]; // baseline included
    series.forEach((s) => {
      if (typeof s.macd === 'number') list.push(s.macd);
      if (typeof s.signal === 'number') list.push(s.signal);
      if (typeof s.histogram === 'number') list.push(s.histogram);
    });
    return list;
  }, [series]);

  const width = 800;
  const height = 300;
  const padding = { top: 25, bottom: 45, left: 55, right: 25 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;

  // Symmetric Y-range around zero for balanced MACD oscillator presentation
  const yRange = useMemo(() => {
    const minVal = Math.min(...allValues);
    const maxVal = Math.max(...allValues);
    const maxAbs = Math.max(Math.abs(minVal), Math.abs(maxVal), 0.5);
    const paddedAbs = maxAbs * 1.15;
    return {
      min: -paddedAbs,
      max: paddedAbs,
      span: paddedAbs * 2,
    };
  }, [allValues]);

  const zeroY = padding.top + (1 - (0 - yRange.min) / yRange.span) * chartHeight;

  const points = useMemo(() => {
    const n = series.length;
    if (n === 0) return [];
    return series.map((pt, i) => {
      const x = padding.left + (i / Math.max(n - 1, 1)) * chartWidth;
      const yMacd = pt.macd !== null
        ? padding.top + (1 - (pt.macd - yRange.min) / yRange.span) * chartHeight
        : null;
      const ySignal = pt.signal !== null
        ? padding.top + (1 - (pt.signal - yRange.min) / yRange.span) * chartHeight
        : null;
      const yHist = pt.histogram !== null
        ? padding.top + (1 - (pt.histogram - yRange.min) / yRange.span) * chartHeight
        : null;
      return {
        ...pt,
        x,
        yMacd,
        ySignal,
        yHist,
      };
    });
  }, [series, yRange, chartWidth, chartHeight, padding.left, padding.top]);

  // Build line paths
  const macdPoints = useMemo(() => points.map((p) => ({ x: p.x, y: p.yMacd, value: p.macd })), [points]);
  const signalPoints = useMemo(() => points.map((p) => ({ x: p.x, y: p.ySignal, value: p.signal })), [points]);

  const macdPath = useMemo(() => buildDiscontinuousLinePath(macdPoints), [macdPoints]);
  const signalPath = useMemo(() => buildDiscontinuousLinePath(signalPoints), [signalPoints]);

  const barWidth = useMemo(() => {
    const n = points.length;
    if (n === 0) return 2;
    const slot = chartWidth / Math.max(n, 1);
    return Math.max(1.5, Math.min(6, slot * 0.7));
  }, [points.length, chartWidth]);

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

  const handleParamsSubmit = (e) => {
    e.preventDefault();
    const f = parseInt(paramsInput.fast, 10);
    const s = parseInt(paramsInput.slow, 10);
    const sig = parseInt(paramsInput.signal, 10);
    if (f >= 2 && s > f && sig >= 2 && onParamsChange) {
      onParamsChange(f, s, sig);
    }
  };

  if (loading) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col items-center justify-center min-h-[360px] gap-3">
        <Spinner className="h-6 w-6 text-cyan-400" />
        <span className="text-xs font-mono text-zinc-400">Computing MACD ({fastWindow}, {slowWindow}, {signalWindow})…</span>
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
            <span>Retry MACD Data</span>
          </button>
        )}
      </div>
    );
  }

  if (series.length === 0) {
    return (
      <div className="glass-card p-8 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl text-center flex flex-col items-center justify-center min-h-[280px] gap-2">
        <Info className="h-6 w-6 text-zinc-500" />
        <p className="text-xs font-mono text-zinc-400">No MACD observations available for {ticker || 'this symbol'}.</p>
      </div>
    );
  }

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-4 relative overflow-hidden" data-testid="macd-chart">
      {/* Header Bar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-bold text-white tracking-tight">
              {ticker ? `${ticker} MACD Oscillator` : 'MACD Oscillator'}
            </h3>
            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              ({fastWindow}, {slowWindow}, {signalWindow})
            </span>
          </div>
          <span className="text-[11px] font-mono text-zinc-500">
            {data?.valid_histogram_count ?? 0} Valid Oscillations
          </span>
        </div>

        {/* MACD Parameters Form */}
        <form onSubmit={handleParamsSubmit} className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center gap-1 text-[11px] font-mono text-zinc-400">
            <span>Fast:</span>
            <input
              type="number"
              min="2"
              value={paramsInput.fast}
              onChange={(e) => setParamsInput({ ...paramsInput, fast: e.target.value })}
              className="w-12 px-1.5 py-0.5 text-[11px] font-mono bg-black/40 border border-white/[0.1] rounded text-white text-center"
            />
          </div>
          <div className="flex items-center gap-1 text-[11px] font-mono text-zinc-400">
            <span>Slow:</span>
            <input
              type="number"
              min="3"
              value={paramsInput.slow}
              onChange={(e) => setParamsInput({ ...paramsInput, slow: e.target.value })}
              className="w-12 px-1.5 py-0.5 text-[11px] font-mono bg-black/40 border border-white/[0.1] rounded text-white text-center"
            />
          </div>
          <div className="flex items-center gap-1 text-[11px] font-mono text-zinc-400">
            <span>Signal:</span>
            <input
              type="number"
              min="2"
              value={paramsInput.signal}
              onChange={(e) => setParamsInput({ ...paramsInput, signal: e.target.value })}
              className="w-12 px-1.5 py-0.5 text-[11px] font-mono bg-black/40 border border-white/[0.1] rounded text-white text-center"
            />
          </div>
          <button
            type="submit"
            className="px-2.5 py-0.5 text-[11px] font-mono bg-white/[0.05] hover:bg-white/[0.1] text-zinc-300 rounded border border-white/[0.08]"
          >
            Apply
          </button>
        </form>
      </div>

      {/* Legend & Hover Telemetry */}
      <div className="flex items-center justify-between text-xs font-mono px-1 flex-wrap gap-3">
        <div className="flex items-center gap-4 flex-wrap">
          <div className="flex items-center gap-1.5">
            <span className="w-3 h-1 bg-cyan-400 inline-block rounded-full" />
            <span className="text-cyan-300 text-[11px]">MACD Line: </span>
            <span className="text-white font-semibold">
              {activePt?.macd !== null && activePt?.macd !== undefined ? activePt.macd.toFixed(3) : 'Warm-up'}
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            <span className="w-3 h-1 bg-amber-400 inline-block rounded-full" />
            <span className="text-amber-300 text-[11px]">Signal Line: </span>
            <span className="text-white font-semibold">
              {activePt?.signal !== null && activePt?.signal !== undefined ? activePt.signal.toFixed(3) : 'Warm-up'}
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 bg-emerald-500/80 inline-block rounded-sm" />
            <span className="text-zinc-400 text-[11px]">Histogram: </span>
            <span className={`font-semibold ${
              (activePt?.histogram ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
            }`}>
              {activePt?.histogram !== null && activePt?.histogram !== undefined ? (activePt.histogram >= 0 ? '+' : '') + activePt.histogram.toFixed(3) : 'Warm-up'}
            </span>
          </div>
        </div>

        <div className="text-[11px] text-zinc-400">
          <span className="text-zinc-500">DATE: </span>
          <span className="text-zinc-300">{activePt?.date ?? 'N/A'}</span>
        </div>
      </div>

      {/* SVG Canvas with Zero Line, Bars, and Dual Lines */}
      <div className="relative w-full overflow-hidden select-none" style={{ aspectRatio: '800/300' }}>
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-full"
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
        >
          {/* Zero Center Baseline */}
          <line
            x1={padding.left}
            y1={zeroY}
            x2={width - padding.right}
            y2={zeroY}
            stroke="rgba(255, 255, 255, 0.2)"
            strokeWidth="1.2"
          />
          <text
            x={padding.left - 6}
            y={zeroY + 3}
            textAnchor="end"
            fill="rgba(161, 161, 170, 0.6)"
            fontSize="10"
            fontFamily="monospace"
          >
            0.0
          </text>

          {/* Histogram Bars */}
          {points.map((pt, i) => {
            if (pt.histogram === null || pt.yHist === null) return null;
            const barHeight = Math.abs(pt.yHist - zeroY);
            const barY = pt.histogram >= 0 ? pt.yHist : zeroY;
            const barColor = pt.histogram >= 0 ? '#10b981' : '#f43f5e';
            return (
              <rect
                key={i}
                x={pt.x - barWidth / 2}
                y={barY}
                width={barWidth}
                height={Math.max(barHeight, 1)}
                fill={barColor}
                opacity={activePt === pt ? 1 : 0.75}
              />
            );
          })}

          {/* MACD Line (Cyan) */}
          {macdPath && (
            <path
              d={macdPath}
              fill="none"
              stroke="#06b6d4"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

          {/* Signal Line (Amber) */}
          {signalPath && (
            <path
              d={signalPath}
              fill="none"
              stroke="#f59e0b"
              strokeWidth="2"
              strokeDasharray="4 2"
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

          {/* Hover Crosshair */}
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
              {activePt.yMacd !== null && (
                <circle cx={activePt.x} cy={activePt.yMacd} r="4" fill="#06b6d4" stroke="#0d0d13" strokeWidth="1.5" />
              )}
              {activePt.ySignal !== null && (
                <circle cx={activePt.x} cy={activePt.ySignal} r="4" fill="#f59e0b" stroke="#0d0d13" strokeWidth="1.5" />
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
