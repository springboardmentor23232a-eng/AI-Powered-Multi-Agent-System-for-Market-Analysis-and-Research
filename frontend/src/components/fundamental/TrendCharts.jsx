import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { EmptyState } from "../ui.jsx";
import { fmtCompact, fmtNumber } from "../../utils/format.js";
import { periodLabel } from "../../utils/fundamental.js";

const GRID = "rgba(148,163,184,.25)";
const tip = { borderRadius: 8, fontSize: 12 };

function ChartBox({ title, note, children }) {
  return (
    <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-800">
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      <div className="h-64">{children}</div>
      {note && <p className="mt-2 text-xs text-slate-500">{note}</p>}
    </div>
  );
}

export default function TrendCharts({ periods, freq }) {
  if (!periods.length) return <EmptyState title={`No ${freq} data available`} hint="The data source has no statements for this period type." />;
  const data = periods.map((p) => ({ ...p, label: periodLabel(p.period_end, freq) }));
  const has = (k) => data.some((d) => d[k] != null);
  const bars = (keys) => keys.filter(([k]) => has(k)).map(([k, name, fill]) => <Bar key={k} dataKey={k} name={name} fill={fill} radius={[3, 3, 0, 0]} />);
  const axis = (fmt) => (<><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="label" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} width={56} tickFormatter={fmt} /></>);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <ChartBox title="Revenue and earnings" note="Bars show reported amounts in the statement currency.">
        <ResponsiveContainer><BarChart data={data}>{axis(fmtCompact)}<Tooltip formatter={(v) => fmtCompact(v)} contentStyle={tip} /><Legend />
          {bars([["revenue", "Revenue", "#2563eb"], ["operating_income", "Operating income", "#14b8a6"], ["net_income", "Net income", "#f59e0b"]])}</BarChart></ResponsiveContainer>
      </ChartBox>
      <ChartBox title="Margins (%)" note="Gaps in a line mean the inputs were not reported for that period.">
        <ResponsiveContainer><LineChart data={data}>{axis((v) => `${v}%`)}<Tooltip formatter={(v) => `${fmtNumber(v, 1)}%`} contentStyle={tip} /><Legend />
          {[["gross_margin", "Gross", "#2563eb"], ["operating_margin", "Operating", "#14b8a6"], ["net_margin", "Net", "#f59e0b"]].filter(([k]) => has(k))
            .map(([k, n, c]) => <Line key={k} type="monotone" dataKey={k} name={n} stroke={c} strokeWidth={2} dot connectNulls={false} />)}</LineChart></ResponsiveContainer>
      </ChartBox>
      <ChartBox title="Debt and cash" note="Compare total debt with cash and shareholders' equity.">
        <ResponsiveContainer><BarChart data={data}>{axis(fmtCompact)}<Tooltip formatter={(v) => fmtCompact(v)} contentStyle={tip} /><Legend />
          {bars([["total_debt", "Total debt", "#ef4444"], ["cash", "Cash", "#14b8a6"], ["total_equity", "Equity", "#2563eb"]])}</BarChart></ResponsiveContainer>
      </ChartBox>
      <ChartBox title={freq === "annual" ? "Growth, year over year (%)" : "Growth, year over year (%)"} note="Growth is shown only where the prior period exists and its value was positive.">
        <ResponsiveContainer><BarChart data={data}>{axis((v) => `${v}%`)}<Tooltip formatter={(v) => `${fmtNumber(v, 1)}%`} contentStyle={tip} /><Legend />
          {bars([["revenue_growth", "Revenue", "#2563eb"], ["net_income_growth", "Net income", "#f59e0b"]])}</BarChart></ResponsiveContainer>
      </ChartBox>
    </div>
  );
}
