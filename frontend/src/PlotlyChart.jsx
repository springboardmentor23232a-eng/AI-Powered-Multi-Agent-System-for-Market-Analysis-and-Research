import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

export function PlotlyChart({
  data,
  layout = {},
  config = {},
  height = 280,
  className = "",
  ariaLabel = "Interactive chart",
}) {
  const containerRef = useRef(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !data || data.length === 0) return;

    const mergedLayout = {
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: {
        color: "#c8d6e5",
        family: "inherit",
        size: 11,
      },
      margin: { t: 18, r: 16, b: 36, l: 54 },
      height,
      autosize: true,
      hovermode: "x unified",
      legend: {
        orientation: "h",
        y: -0.22,
        x: 0,
        font: { size: 11, color: "#c8d6e5" },
      },
      xaxis: {
        gridcolor: "rgba(148, 163, 184, 0.14)",
        zerolinecolor: "rgba(148, 163, 184, 0.22)",
        tickfont: { color: "#9fb3c8", size: 10 },
        ...layout.xaxis,
      },
      yaxis: {
        gridcolor: "rgba(148, 163, 184, 0.14)",
        zerolinecolor: "rgba(148, 163, 184, 0.22)",
        tickfont: { color: "#9fb3c8", size: 10 },
        ...layout.yaxis,
      },
      ...layout,
    };

    const mergedConfig = {
      responsive: true,
      displaylogo: false,
      modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"],
      ...config,
    };

    Plotly.newPlot(el, data, mergedLayout, mergedConfig);
    return () => {
      Plotly.purge(el);
    };
  }, [data, layout, config, height]);

  return (
    <div
      ref={containerRef}
      className={className}
      role="img"
      aria-label={ariaLabel}
      style={{ width: "100%", minHeight: `${height}px` }}
    />
  );
}
