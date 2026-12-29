import Plotly from "plotly.js-finance-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";
import { useMemo } from "react";
import { plotlyTheme } from "../plotlyTheme.js";
import { useTheme } from "../ThemeContext.jsx";

const Plot = createPlotlyComponent(Plotly);
const MONEY = new Set(["revenue", "net_income"]);

// Fundamental dashboard chart: revenue and net income as bars (left axis) with the net-margin line (right axis).
// Values come from the Fundamental agent; the Kaggle dataset stores millions, so `unit_multiplier` converts them first.
export default function FundamentalChart({ history, currency }) {
  const { theme } = useTheme();
  const t = useMemo(() => plotlyTheme(theme), [theme]);
  const mult = history.unit_multiplier || 1;
  const x = history.periods.map((p) => String(p).slice(0, 4));
  const s = history.series || {};
  const all = [...(s.revenue || []), ...(s.net_income || [])].filter((v) => v != null).map((v) => Math.abs(v * mult));
  const peak = all.length ? Math.max(...all) : 0;
  const [div, unit] = peak >= 1e12 ? [1e12, "trillions"] : peak >= 1e9 ? [1e9, "billions"] : peak >= 1e6 ? [1e6, "millions"] : [1, ""];
  const conv = (arr) => (arr || []).map((v) => (v == null ? null : (v * mult) / div));
  const data = [];
  if (s.revenue) data.push({ type: "bar", x, y: conv(s.revenue), name: "Revenue", marker: { color: t.line } });
  if (s.net_income) data.push({ type: "bar", x, y: conv(s.net_income), name: "Net income", marker: { color: t.accent } });
  if (s.net_margin) data.push({ type: "scatter", mode: "lines+markers", x, y: s.net_margin.map((v) => (v == null ? null : v * 100)), name: "Net margin %", yaxis: "y2", connectgaps: false, line: { color: t.up, width: 2 } });
  const layout = {
    autosize: true, height: 340, barmode: "group", margin: { t: 10, r: 55, b: 40, l: 60 }, paper_bgcolor: t.paper_bgcolor, plot_bgcolor: t.plot_bgcolor, font: t.font,
    legend: { orientation: "h", y: 1.12 }, xaxis: { type: "category", gridcolor: t.gridcolor },
    yaxis: { title: { text: `${currency || ""} ${unit}`.trim() }, gridcolor: t.gridcolor },
    yaxis2: { title: { text: "Net margin %" }, overlaying: "y", side: "right", showgrid: false },
  };
  return <Plot data={data} layout={layout} config={{ displaylogo: false, responsive: true }} style={{ width: "100%" }} useResizeHandler />;
}
