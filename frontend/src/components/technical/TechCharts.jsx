import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtCompact, fmtNumber } from "../../utils/format.js";

const GRID = "rgba(148,163,184,.25)";
const tip = { borderRadius: 8, fontSize: 12 };
const OVERLAYS = [
  { key: "sma20", label: "SMA 20", color: "#f59e0b" }, { key: "sma50", label: "SMA 50", color: "#14b8a6" },
  { key: "sma200", label: "SMA 200", color: "#ef4444" }, { key: "ema12", label: "EMA 12", color: "#8b5cf6" },
  { key: "ema26", label: "EMA 26", color: "#ec4899" },
];

function Box({ title, note, height = "h-64", children }) {
  return (
    <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      <div className={height}>{children}</div>
      {note && <p className="mt-2 text-xs text-slate-500">{note}</p>}
    </div>
  );
}

const X = <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={50} />;
const grid = <CartesianGrid stroke={GRID} vertical={false} />;

export default function TechCharts({ series }) {
  const [on, setOn] = useState({ sma20: true, sma50: true, sma200: false, ema12: false, ema26: false });
  const has = (k) => series.some((r) => r[k] != null);
  const common = { data: series, syncId: "tech", margin: { top: 8, right: 8, left: 0, bottom: 0 } };
  return (
    <div className="space-y-4">
      <Box title="Price and moving averages" height="h-80" note="Gaps at the start of a line mean there was not yet enough history to compute it.">
        <div className="mb-2 flex flex-wrap gap-3 text-xs">
          {OVERLAYS.map((o) => (
            <label key={o.key} className={`flex items-center gap-1.5 ${has(o.key) ? "" : "opacity-40"}`}>
              <input type="checkbox" disabled={!has(o.key)} checked={on[o.key] && has(o.key)} onChange={(e) => setOn({ ...on, [o.key]: e.target.checked })} />
              <span className="h-2 w-4 rounded" style={{ background: o.color }} /> {o.label}
            </label>))}
        </div>
        <ResponsiveContainer height="88%"><LineChart {...common}>{grid}{X}
          <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11 }} width={56} tickFormatter={(v) => fmtNumber(v, 0)} />
          <Tooltip formatter={(v, n) => [fmtNumber(v), n]} contentStyle={tip} /><Legend />
          <Line type="monotone" dataKey="close" name="Close" stroke="#2563eb" strokeWidth={2} dot={false} isAnimationActive={false} />
          {OVERLAYS.filter((o) => on[o.key] && has(o.key)).map((o) => (
            <Line key={o.key} type="monotone" dataKey={o.key} name={o.label} stroke={o.color} strokeWidth={1.5} dot={false} isAnimationActive={false} connectNulls={false} />))}
        </LineChart></ResponsiveContainer>
      </Box>
      <div className="grid gap-4 lg:grid-cols-2">
        <Box title="RSI (14)" note="Above 70 is conventionally called overbought, below 30 oversold. These are historical conditions, not signals to act.">
          <ResponsiveContainer><LineChart {...common}>{grid}{X}<YAxis domain={[0, 100]} ticks={[0, 30, 50, 70, 100]} tick={{ fontSize: 11 }} width={40} />
            <Tooltip formatter={(v) => fmtNumber(v, 1)} contentStyle={tip} />
            <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="4 4" /><ReferenceLine y={30} stroke="#14b8a6" strokeDasharray="4 4" />
            <Line type="monotone" dataKey="rsi" name="RSI" stroke="#8b5cf6" strokeWidth={2} dot={false} isAnimationActive={false} /></LineChart></ResponsiveContainer>
        </Box>
        <Box title="MACD (12, 26, 9)" note="Bars show the histogram (MACD minus signal line): teal above zero, red below.">
          <ResponsiveContainer><ComposedChart {...common}>{grid}{X}<YAxis tick={{ fontSize: 11 }} width={50} tickFormatter={(v) => fmtNumber(v, 1)} />
            <Tooltip formatter={(v, n) => [fmtNumber(v, 3), n]} contentStyle={tip} /><Legend /><ReferenceLine y={0} stroke="#94a3b8" />
            <Bar dataKey="macd_hist" name="Histogram" isAnimationActive={false}>{series.map((r, i) => <Cell key={i} fill={(r.macd_hist ?? 0) >= 0 ? "#14b8a6" : "#ef4444"} />)}</Bar>
            <Line type="monotone" dataKey="macd" name="MACD" stroke="#2563eb" strokeWidth={1.5} dot={false} isAnimationActive={false} />
            <Line type="monotone" dataKey="macd_signal" name="Signal" stroke="#f59e0b" strokeWidth={1.5} dot={false} isAnimationActive={false} /></ComposedChart></ResponsiveContainer>
        </Box>
        <Box title="Historical volatility (20-day, annualised %)" note="Standard deviation of daily log returns over 20 sessions, scaled to a year.">
          <ResponsiveContainer><LineChart {...common}>{grid}{X}<YAxis tick={{ fontSize: 11 }} width={44} tickFormatter={(v) => `${fmtNumber(v, 0)}%`} />
            <Tooltip formatter={(v) => `${fmtNumber(v, 1)}%`} contentStyle={tip} />
            <Line type="monotone" dataKey="hv20" name="Volatility" stroke="#ef4444" strokeWidth={2} dot={false} isAnimationActive={false} /></LineChart></ResponsiveContainer>
        </Box>
        <Box title="Volume">
          <ResponsiveContainer><BarChart {...common}>{grid}{X}<YAxis tick={{ fontSize: 11 }} width={50} tickFormatter={fmtCompact} />
            <Tooltip formatter={(v) => fmtCompact(v)} contentStyle={tip} /><Bar dataKey="volume" name="Volume" fill="#14b8a6" isAnimationActive={false} /></BarChart></ResponsiveContainer>
        </Box>
      </div>
    </div>
  );
}
