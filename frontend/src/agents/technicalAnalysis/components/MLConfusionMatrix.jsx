import React from 'react';

export default function MLConfusionMatrix({ confusionMatrix }) {
  if (!confusionMatrix || !Array.isArray(confusionMatrix.matrix) || confusionMatrix.matrix.length === 0) {
    return null;
  }

  const { labels = [], matrix = [] } = confusionMatrix;
  const maxVal = Math.max(1, ...matrix.flat());

  return (
    <div className="p-3.5 rounded-xl bg-black/40 border border-white/[0.08] space-y-2.5">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-mono font-semibold text-zinc-300 uppercase tracking-wider">
          Out-of-Sample Confusion Matrix (Test Set)
        </span>
        <span className="text-[10px] font-mono text-zinc-500">Rows: Actual | Cols: Predicted</span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-[11px] font-mono border-collapse">
          <thead>
            <tr>
              <th className="p-1.5 text-left text-zinc-500 border-b border-white/[0.06]">Actual \ Pred</th>
              {labels.map((lbl, idx) => (
                <th
                  key={`col-${idx}`}
                  className="p-1.5 text-center text-zinc-300 border-b border-white/[0.06] font-semibold"
                >
                  {lbl}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {matrix.map((row, rIdx) => (
              <tr key={`row-${rIdx}`}>
                <td className="p-1.5 text-zinc-300 font-semibold border-r border-white/[0.06] whitespace-nowrap">
                  {labels[rIdx] || `Class ${rIdx}`}
                </td>
                {row.map((val, cIdx) => {
                  const isDiag = rIdx === cIdx;
                  const intensity = Math.min(0.45, (val / maxVal) * 0.45);
                  const bg = isDiag
                    ? `rgba(16, 185, 129, ${Math.max(0.08, intensity)})`
                    : val > 0
                    ? `rgba(244, 63, 94, ${Math.max(0.06, intensity * 0.8)})`
                    : 'rgba(255, 255, 255, 0.02)';

                  return (
                    <td
                      key={`cell-${rIdx}-${cIdx}`}
                      className={`p-2 text-center border border-white/[0.05] font-bold ${
                        isDiag ? 'text-emerald-300' : val > 0 ? 'text-rose-300' : 'text-zinc-500'
                      }`}
                      style={{ backgroundColor: bg }}
                    >
                      {val}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
