import React from 'react';

export default function MLFeatureImportance({ items = [] }) {
  if (!Array.isArray(items) || items.length === 0) {
    return null;
  }

  const maxVal = Math.max(0.0001, ...items.map((x) => x.importance || 0));

  return (
    <div className="p-3.5 rounded-xl bg-black/40 border border-white/[0.08] space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-mono font-semibold text-zinc-300 uppercase tracking-wider">
          Feature Importance / Model Weights
        </span>
        <span className="text-[10px] font-mono text-zinc-500">Normalized Share</span>
      </div>

      <div className="space-y-1.5">
        {items.slice(0, 8).map((item) => {
          const pct = Math.round((item.importance || 0) * 1000) / 10;
          const barWidth = Math.max(2, Math.round(((item.importance || 0) / maxVal) * 100));
          return (
            <div key={item.feature} className="flex items-center gap-2 text-[11px] font-mono">
              <span className="w-36 truncate text-zinc-300" title={item.feature}>
                {item.feature}
              </span>
              <div className="flex-1 h-2 bg-white/[0.05] rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 rounded-full"
                  style={{ width: `${barWidth}%` }}
                />
              </div>
              <span className="w-12 text-right text-cyan-300 font-semibold">{pct.toFixed(1)}%</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
