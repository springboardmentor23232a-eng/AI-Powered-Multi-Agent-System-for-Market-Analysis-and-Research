import { Users } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, EmptyState, ErrorMessage, Select, Spinner } from "../ui.jsx";
import useAsync from "../../hooks/useAsync.js";
import { fundamentalService } from "../../services/fundamentalService.js";
import { fmtCompact } from "../../utils/format.js";
import { fmtRatio, NA } from "../../utils/fundamental.js";

const METRICS = [
  { key: "pe", label: "P/E", unit: "x" }, { key: "pb", label: "P/B", unit: "x" }, { key: "roe", label: "ROE", unit: "%" },
  { key: "net_margin", label: "Net margin", unit: "%" }, { key: "operating_margin", label: "Operating margin", unit: "%" },
  { key: "revenue_growth", label: "Revenue growth", unit: "%" }, { key: "debt_to_equity", label: "Debt-to-equity", unit: "x" },
  { key: "current_ratio", label: "Current ratio", unit: "x" },
];

export default function PeerComparison({ symbol, market }) {
  const [input, setInput] = useState("");
  const [metric, setMetric] = useState("roe");
  const peers = useAsync((p) => fundamentalService.peers(symbol, market, p), [symbol, market], { immediate: false });
  const m = METRICS.find((x) => x.key === metric);
  const data = peers.data;
  const chart = data?.rows.filter((r) => r[metric] != null).map((r) => ({ name: r.symbol, value: r[metric], subject: r.is_subject }));

  return (
    <Card title="Peer comparison">
      <form className="mb-4 flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); peers.run(input.trim()); }}>
        <input className="input flex-1" placeholder="Peer tickers, comma separated (e.g. INFY, WIPRO) — leave empty for Yahoo's suggestions" value={input} onChange={(e) => setInput(e.target.value)} />
        <button className="btn-primary" disabled={peers.loading}><Users className="h-4 w-4" /> Compare</button>
      </form>
      {peers.loading ? <Spinner label="Fetching peer data from Yahoo Finance…" /> : peers.error ? <ErrorMessage message={peers.error} /> : !data ? (
        <EmptyState icon={Users} title="Compare with similar companies" hint="Peers are loaded only when you ask, because each peer needs its own Yahoo Finance request." />
      ) : (
        <div className="space-y-5">
          {data.auto_suggested && data.rows.length > 1 && <p className="text-sm text-slate-500">Peers suggested by Yahoo Finance for the same industry: {data.suggested.join(", ")}.</p>}
          {data.rows.length < 2 && <EmptyState title="No comparable companies available" hint="Enter peer tickers above to compare." />}
          {data.rows.length >= 2 && (<>
            <div className="overflow-x-auto"><table className="w-full">
              <thead><tr className="border-b border-slate-200 dark:border-slate-800">
                <th className="th">Company</th><th className="th text-right">Market cap</th>
                {METRICS.map((x) => <th key={x.key} className="th text-right">{x.label}</th>)}</tr></thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.symbol} className={`border-b border-slate-100 dark:border-slate-800/60 ${r.is_subject ? "bg-brand-50 dark:bg-brand-500/10" : ""}`}>
                    <td className="td whitespace-nowrap font-medium">{r.symbol}<span className="ml-2 text-xs font-normal text-slate-500">{r.is_subject ? "(selected)" : r.name}</span></td>
                    <td className="td text-right tabular-nums">{r.market_cap ? `${fmtCompact(r.market_cap)} ${r.currency || ""}` : NA}</td>
                    {METRICS.map((x) => <td key={x.key} className="td text-right tabular-nums">{fmtRatio(r[x.key], x.unit)}</td>)}
                  </tr>))}
                <tr className="bg-slate-50 font-semibold dark:bg-slate-800/50"><td className="td">Peer median</td><td className="td" />
                  {METRICS.map((x) => <td key={x.key} className="td text-right tabular-nums">{fmtRatio(data.medians[x.key], x.unit)}</td>)}</tr>
              </tbody></table></div>
            <div>
              <div className="mb-2 flex items-center justify-between"><h3 className="text-sm font-semibold">Chart</h3>
                <Select className="w-48" value={metric} onChange={setMetric} options={METRICS.map((x) => ({ value: x.key, label: x.label }))} /></div>
              {chart.length ? (
                <div className="h-64"><ResponsiveContainer><BarChart data={chart}>
                  <CartesianGrid stroke="rgba(148,163,184,.25)" vertical={false} /><XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} width={50} />
                  <Tooltip formatter={(v) => fmtRatio(v, m.unit)} contentStyle={{ borderRadius: 8, fontSize: 12 }} />
                  <Bar dataKey="value" name={m.label} radius={[3, 3, 0, 0]}>{chart.map((c) => <Cell key={c.name} fill={c.subject ? "#2563eb" : "#14b8a6"} />)}</Bar>
                </BarChart></ResponsiveContainer></div>
              ) : <p className="text-sm text-slate-500">No company has a value for {m.label}.</p>}
            </div></>)}
          {data.unavailable.length > 0 && <ErrorMessage message={data.unavailable.map((u) => `${u.symbol}: ${u.reason}`).join(" ")} />}
          <ul className="list-inside list-disc text-xs text-slate-500">{data.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </div>)}
    </Card>
  );
}
