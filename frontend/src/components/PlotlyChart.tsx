import Plotly from "plotly.js-basic-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";
import type { Data, Layout } from "plotly.js";
import { useTheme } from "../theme/ThemeContext";

const Plot = createPlotlyComponent(Plotly);

export default function PlotlyChart({ data, layout, height = 280 }: { data: Data[]; layout?: Partial<Layout>; height?: number }) {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const grid = isDark ? "#1f232b" : "#e2e8f0";
  const zero = isDark ? "#282d36" : "#cbd5e1";
  const text = isDark ? "#a1a1aa" : "#475569";

  return (
    <Plot
      data={data}
      layout={{
        autosize: true,
        height,
        margin: { l: 50, r: 20, t: 20, b: 40 },
        legend: { orientation: "h", y: 1.12, font: { color: text, size: 11 } },
        font: { color: text, family: "IBM Plex Mono, monospace", size: 11 },
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        xaxis: { gridcolor: grid, zerolinecolor: zero, tickfont: { color: text } },
        yaxis: { gridcolor: grid, zerolinecolor: zero, tickfont: { color: text } },
        ...layout,
      }}
      config={{ displayModeBar: false, responsive: true }}
      useResizeHandler
      style={{ width: "100%" }}
    />
  );
}
