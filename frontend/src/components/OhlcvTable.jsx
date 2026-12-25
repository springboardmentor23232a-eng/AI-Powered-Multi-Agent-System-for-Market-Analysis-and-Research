import { useState } from "react";
import { fmtNumber } from "../utils/format.js";

export default function OhlcvTable({ rows, pageSize = 15 }) {
  const [page, setPage] = useState(0);
  const sorted = [...rows].reverse(); // newest first
  const pages = Math.ceil(sorted.length / pageSize);
  const slice = sorted.slice(page * pageSize, (page + 1) * pageSize);
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead><tr className="border-b border-slate-200 dark:border-slate-800">
            {["Date", "Open", "High", "Low", "Close", "Volume"].map((h, i) => <th key={h} className={`th ${i ? "text-right" : ""}`}>{h}</th>)}
          </tr></thead>
          <tbody>
            {slice.map((r) => (
              <tr key={r.date} className="border-b border-slate-100 dark:border-slate-800/60">
                <td className="td">{r.date}</td>
                {["open", "high", "low", "close"].map((k) => <td key={k} className="td text-right tabular-nums">{fmtNumber(r[k])}</td>)}
                <td className="td text-right tabular-nums">{fmtNumber(r.volume, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="mt-3 flex items-center justify-between text-sm text-slate-500">
          <span>Page {page + 1} of {pages} · {rows.length} rows</span>
          <div className="flex gap-2">
            <button className="btn-ghost !py-1" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
            <button className="btn-ghost !py-1" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </div>
      )}
    </div>
  );
}
