import React from 'react';
import { computeYRange, buildDiscontinuousLinePath } from './chartUtils';

export default function MLPredictionChart({ testSeries = [], isRegression = false, taskName = '' }) {
  if (!Array.isArray(testSeries) || testSeries.length < 2) {
    return null;
  }

  const width = 620;
  const height = 170;
  const pad = { top: 18, right: 16, bottom: 26, left: 42 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  if (isRegression) {
    const vals = testSeries.flatMap((d) => [d.actual, d.predicted, d.baseline]).filter((v) => typeof v === 'number');
    const yRange = computeYRange(vals, 0.08, 2);

    const mapX = (i) => pad.left + (i / Math.max(1, testSeries.length - 1)) * plotW;
    const mapY = (v) => pad.top + ((yRange.max - v) / yRange.span) * plotH;

    const actualPts = testSeries.map((d, i) => ({ x: mapX(i), y: mapY(d.actual), value: d.actual }));
    const predPts = testSeries.map((d, i) => ({ x: mapX(i), y: mapY(d.predicted), value: d.predicted }));
    const basePts = testSeries.map((d, i) => ({ x: mapX(i), y: mapY(d.baseline), value: d.baseline }));

    const actualPath = buildDiscontinuousLinePath(actualPts);
    const predPath = buildDiscontinuousLinePath(predPts);
    const basePath = buildDiscontinuousLinePath(basePts);

    return (
      <div className="p-3.5 rounded-xl bg-black/40 border border-white/[0.08] space-y-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <span className="text-[10px] font-mono font-semibold text-zinc-300 uppercase tracking-wider">
            Out-of-Sample Test Set: Actual vs. ML Forecast ({taskName})
          </span>
          <div className="flex items-center gap-3 text-[10px] font-mono">
            <span className="flex items-center gap-1 text-emerald-400">
              <span className="w-2.5 h-0.5 bg-emerald-400 inline-block" /> Actual Realized
            </span>
            <span className="flex items-center gap-1 text-cyan-400">
              <span className="w-2.5 h-0.5 bg-cyan-400 inline-block" /> ML Predicted
            </span>
            <span className="flex items-center gap-1 text-amber-400">
              <span className="w-2.5 h-0.5 bg-amber-400 inline-block" /> Persistence
            </span>
          </div>
        </div>

        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-auto">
          {[0, 0.5, 1].map((pct, i) => {
            const y = pad.top + pct * plotH;
            const val = yRange.max - pct * yRange.span;
            return (
              <g key={i}>
                <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="rgba(255,255,255,0.06)" />
                <text x={pad.left - 6} y={y + 3} textAnchor="end" className="text-[9px] font-mono fill-zinc-500">
                  {val.toFixed(1)}%
                </text>
              </g>
            );
          })}
          <path d={basePath} fill="none" stroke="#f59e0b" strokeWidth={1.2} strokeDasharray="3 3" opacity={0.75} />
          <path d={actualPath} fill="none" stroke="#10b981" strokeWidth={2} />
          <path d={predPath} fill="none" stroke="#22d3ee" strokeWidth={2} strokeDasharray="4 2" />

          <text x={pad.left} y={height - 6} className="text-[9px] font-mono fill-zinc-500">
            {testSeries[0]?.date}
          </text>
          <text x={width - pad.right} y={height - 6} textAnchor="end" className="text-[9px] font-mono fill-zinc-500">
            {testSeries[testSeries.length - 1]?.date}
          </text>
        </svg>
      </div>
    );
  }

  // Classification timeline: Hit (emerald) vs Miss (rose) across chronological test observations
  const hits = testSeries.filter((d) => d.correct).length;
  return (
    <div className="p-3.5 rounded-xl bg-black/40 border border-white/[0.08] space-y-2">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <span className="text-[10px] font-mono font-semibold text-zinc-300 uppercase tracking-wider">
          Out-of-Sample Test Set Timeline ({hits}/{testSeries.length} Correct)
        </span>
        <div className="flex items-center gap-3 text-[10px] font-mono">
          <span className="text-emerald-400">■ Match</span>
          <span className="text-rose-400">■ Mismatch</span>
        </div>
      </div>

      <div className="flex items-center gap-0.5 h-5">
        {testSeries.map((pt, idx) => (
          <div
            key={`${pt.date}-${idx}`}
            title={`${pt.date} | Actual: ${pt.actual} | Predicted: ${pt.predicted}`}
            className={`flex-1 h-full rounded-[2px] ${
              pt.correct ? 'bg-emerald-500/75 hover:bg-emerald-400' : 'bg-rose-500/70 hover:bg-rose-400'
            }`}
          />
        ))}
      </div>
      <div className="flex justify-between text-[9px] font-mono text-zinc-500">
        <span>{testSeries[0]?.date}</span>
        <span>{testSeries[testSeries.length - 1]?.date}</span>
      </div>
    </div>
  );
}
