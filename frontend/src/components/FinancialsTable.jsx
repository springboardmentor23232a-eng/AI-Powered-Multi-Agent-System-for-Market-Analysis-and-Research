import { useState } from "react";
import { fmtCompact } from "../utils/format.js";
import { EmptyState, Tabs } from "./ui.jsx";

const LABELS = { income_statement: "Income Statement", balance_sheet: "Balance Sheet", cash_flow: "Cash Flow" };

export default function FinancialsTable({ data }) {
  const [tab, setTab] = useState(data.available[0] || "income_statement");
  if (!data.available.length)
    return <EmptyState title="No financial statements available" hint="Yahoo Finance returned no statements for this symbol." />;
  const st = data.statements[tab];
  return (
    <div className="space-y-3">
      <Tabs tabs={data.available.map((k) => ({ value: k, label: LABELS[k] }))} value={tab} onChange={setTab} />
      <div className="max-h-[28rem] overflow-auto">
        <table className="w-full">
          <thead className="sticky top-0 bg-white dark:bg-slate-900"><tr className="border-b border-slate-200 dark:border-slate-800">
            <th className="th">Item</th>{st.columns.map((c) => <th key={c} className="th text-right">{c}</th>)}
          </tr></thead>
          <tbody>
            {st.rows.map((r) => (
              <tr key={r.item} className="border-b border-slate-100 dark:border-slate-800/60">
                <td className="td">{r.item}</td>
                {r.values.map((v, i) => <td key={i} className="td text-right tabular-nums">{fmtCompact(v)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-500">Source: {data.source}</p>
    </div>
  );
}
