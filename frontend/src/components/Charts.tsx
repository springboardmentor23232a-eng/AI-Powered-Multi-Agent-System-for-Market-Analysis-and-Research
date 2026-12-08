import { lazy, Suspense, useMemo, useState } from "react";
import type { ChartSeries } from "../api/types";
import { currency, currencySymbol } from "../lib/format";
import { computePriceProjection } from "../lib/projection";
import { useTheme } from "../theme/ThemeContext";

const PlotlyChart = lazy(() => import("./PlotlyChart"));
const fallback = <div className="h-64 animate-pulse rounded bg-[#171A20]" />;

const RANGES: { id: "1W" | "1M" | "3M" | "6M" | "1Y" | "5Y"; sessions: number }[] = [
  { id: "1W", sessions: 5 },
  { id: "1M", sessions: 21 },
  { id: "3M", sessions: 63 },
  { id: "6M", sessions: 126 },
  { id: "1Y", sessions: 252 },
  { id: "5Y", sessions: 260 },
];

export function TechnicalCharts({ chart, market }: { chart: ChartSeries; market?: string }) {
  const { theme } = useTheme();
  const cSym = currencySymbol(market);
  const isDark = theme === "dark";
  const closeColor = isDark ? "#f5f5f6" : "#0f172a";
  const [range, setRange] = useState<"1W" | "1M" | "3M" | "6M" | "1Y" | "5Y">("1Y");
  const [chartMode, setChartMode] = useState<"line" | "candlestick">("line");
  const [horizonDays, setHorizonDays] = useState<10 | 20 | 30>(20);
  const [overlays, setOverlays] = useState({ sma20: false, ema20: true, sma50: true, ema50: false, sma200: true });

  const limit = RANGES.find((r) => r.id === range)?.sessions ?? 260;
  const start = Math.max(0, chart.dates.length - limit);
  const sl = <T,>(arr?: T[]): T[] => (arr ? arr.slice(start) : []);
  const x = sl(chart.dates);
  const hasOhlc = Boolean(chart.open?.length && chart.high?.length && chart.low?.length);

  const latestAnnualVol = useMemo(() => {
    const arr = chart.rolling_vol20 ?? [];
    for (let i = arr.length - 1; i >= 0; i -= 1) {
      if (arr[i] != null && Number.isFinite(arr[i] as number)) return arr[i] as number;
    }
    return null;
  }, [chart.rolling_vol20]);

  const projection = useMemo(
    () => computePriceProjection(chart.dates, chart.close, horizonDays, latestAnnualVol),
    [chart.dates, chart.close, horizonDays, latestAnnualVol],
  );

  const histTailCount = Math.min(chart.dates.length, 60);
  const histTailDates = chart.dates.slice(-histTailCount);
  const histTailCloses = chart.close.slice(-histTailCount);

  const projBounds = useMemo(() => {
    if (!projection) return null;
    const allVals = [
      ...histTailCloses,
      ...projection.upper2Sigma,
      ...projection.lower2Sigma,
    ].filter((v) => Number.isFinite(v));
    const minV = Math.min(...allVals);
    const maxV = Math.max(...allVals);
    const pad = Math.max((maxV - minV) * 0.08, 1);
    return { yMin: minV - pad, yMax: maxV + pad };
  }, [projection, histTailCloses]);

  if (!x.length) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-xs text-slate-500">
        No historical price series available for charting.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#282D36] bg-[#111318] p-3">
        <div className="flex flex-wrap items-center gap-1">
          {RANGES.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => setRange(r.id)}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                range === r.id
                  ? "bg-[#E50914] text-white"
                  : "bg-[#171A20] text-zinc-400 hover:text-white border border-[#282D36]"
              }`}
            >
              {r.id}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          {hasOhlc && (
            <button
              type="button"
              onClick={() => setChartMode((m) => (m === "line" ? "candlestick" : "line"))}
              className="rounded-lg border border-[#282D36] bg-[#171A20] px-2.5 py-1 font-semibold text-zinc-200 hover:border-zinc-500 transition"
            >
              {chartMode === "line" ? "Candlestick View" : "Line View"}
            </button>
          )}
          {(["sma20", "ema20", "sma50", "ema50", "sma200"] as const).map((k) => (
            <label key={k} className="inline-flex items-center gap-1 text-zinc-400 hover:text-white cursor-pointer">
              <input
                type="checkbox"
                checked={overlays[k]}
                onChange={() => setOverlays((o) => ({ ...o, [k]: !o[k] }))}
                className="accent-[#E50914]"
              />
              <span className="uppercase">{k}</span>
            </label>
          ))}
        </div>
      </div>

      <Suspense fallback={fallback}>
        <Block title="Price and moving averages">
          <PlotlyChart
            height={320}
            layout={
              projection
                ? {
                    shapes: [
                      {
                        type: "line",
                        xref: "paper",
                        x0: 0,
                        x1: 1,
                        y0: projection.currentHoldingPrice,
                        y1: projection.currentHoldingPrice,
                        line: { color: "#f59e0b", dash: "dash", width: 1.3 },
                      },
                    ],
                  }
                : undefined
            }
            data={[
              chartMode === "candlestick" && hasOhlc
                ? { x, open: sl(chart.open), high: sl(chart.high), low: sl(chart.low), close: sl(chart.close), type: "candlestick", name: "OHLC" }
                : { x, y: sl(chart.close), type: "scatter", mode: "lines", name: "Close", line: { color: closeColor, width: 1.75 } },
              ...(projection
                ? [
                    {
                      x: [projection.lastDate],
                      y: [projection.currentHoldingPrice],
                      type: "scatter" as const,
                      mode: "markers" as const,
                      name: `Current Holding (${projection.currentHoldingPrice.toFixed(2)})`,
                      marker: { color: "#f59e0b", size: 8, symbol: "diamond" as const },
                    },
                  ]
                : []),
              ...(overlays.sma20 && chart.sma20 ? [{ x, y: sl(chart.sma20), type: "scatter" as const, mode: "lines" as const, name: "SMA 20", line: { color: "#06b6d4", width: 1.2 } }] : []),
              ...(overlays.ema20 && chart.ema20 ? [{ x, y: sl(chart.ema20), type: "scatter" as const, mode: "lines" as const, name: "EMA 20", line: { color: "#10b981", width: 1.3 } }] : []),
              ...(overlays.sma50 ? [{ x, y: sl(chart.sma50), type: "scatter" as const, mode: "lines" as const, name: "SMA 50", line: { color: "#3b82f6", width: 1.2 } }] : []),
              ...(overlays.ema50 && chart.ema50 ? [{ x, y: sl(chart.ema50), type: "scatter" as const, mode: "lines" as const, name: "EMA 50", line: { color: "#f97316", width: 1.2 } }] : []),
              ...(overlays.sma200 ? [{ x, y: sl(chart.sma200), type: "scatter" as const, mode: "lines" as const, name: "SMA 200", line: { color: "#ef4444", width: 1.2 } }] : []),
            ]}
          />
        </Block>
        {projection && projBounds && (() => {
          const endIdx = projection.horizonDays;
          const endDate = projection.futureDates[endIdx];
          const hold = projection.currentHoldingPrice;
          const bull1 = projection.upper1Sigma[endIdx];
          const bear1 = projection.lower1Sigma[endIdx];
          const bullPct = (((bull1 - hold) / hold) * 100).toFixed(2);
          const bearPct = (((bear1 - hold) / hold) * 100).toFixed(2);
          const projUp = projection.projectedChangePct >= 0;

          // De-overlap right-edge annotation Y positions (Bull >= ML >= Bear)
          const minGap = (projBounds.yMax - projBounds.yMin) * 0.10;
          const yMid = projection.projectedEndPrice;
          const yHigh = Math.max(bull1, yMid + minGap);
          const yLow = Math.min(bear1, yMid - minGap);

          return (
            <div
              className={`rounded-xl border overflow-hidden shadow-sm ${
                isDark ? "border-[#282D36] bg-[#131722]" : "border-slate-200 bg-white"
              }`}
            >
              {/* Top Terminal Header: Hero Holding + Projection + Regime + Horizon Toggle */}
              <div
                className={`flex flex-wrap items-center justify-between gap-4 px-5 py-4 border-b ${
                  isDark ? "border-[#282D36]" : "border-slate-100"
                }`}
              >
                <div className="flex flex-wrap items-center gap-6">
                  <div>
                    <div className={`text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-zinc-400" : "text-slate-500"}`}>
                      Current Holding
                    </div>
                    <div className={`mt-0.5 font-mono text-2xl font-bold tracking-tight ${isDark ? "text-white" : "text-slate-900"}`}>
                      {currency(hold, market)}
                    </div>
                  </div>

                  <div className={`h-8 w-px ${isDark ? "bg-[#282D36]" : "bg-slate-200"}`} />

                  <div>
                    <div className={`text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-zinc-400" : "text-slate-500"}`}>
                      ML Projected (+{projection.horizonDays}D)
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 font-mono">
                      <span className="text-xl font-bold text-[#2962FF]">
                        {currency(projection.projectedEndPrice, market)}
                      </span>
                      <span
                        className={`rounded-md px-1.5 py-0.5 text-xs font-semibold ${
                          projUp
                            ? isDark ? "bg-[#089981]/20 text-[#26a69a]" : "bg-emerald-50 text-[#089981]"
                            : isDark ? "bg-[#F23645]/20 text-[#F23645]" : "bg-rose-50 text-[#F23645]"
                        }`}
                      >
                        {projUp ? "+" : ""}
                        {projection.projectedChangePct.toFixed(2)}%
                      </span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ${
                        projection.regimeLabel === "Stressed Regime"
                          ? isDark
                            ? "bg-[#F23645]/15 text-[#F23645] border border-[#F23645]/30"
                            : "bg-rose-50 text-[#F23645] border border-rose-200"
                          : isDark
                            ? "bg-[#089981]/15 text-[#26a69a] border border-[#089981]/30"
                            : "bg-emerald-50 text-[#089981] border border-emerald-200"
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          projection.regimeLabel === "Stressed Regime" ? "bg-[#F23645]" : "bg-[#089981]"
                        }`}
                      />
                      {projection.regimeLabel}
                    </span>
                    <span
                      className={`rounded-full px-2.5 py-1 text-[11px] font-medium ${
                        isDark
                          ? "bg-[#1e222d] text-zinc-400 border border-[#2a2e39]"
                          : "bg-slate-100 text-slate-600 border border-slate-200"
                      }`}
                    >
                      {projection.modelName}
                    </span>
                  </div>
                </div>

                {/* Segmented Horizon Switcher */}
                <div
                  className={`inline-flex rounded-lg p-0.5 border ${
                    isDark ? "bg-[#1e222d] border-[#2a2e39]" : "bg-slate-100 border-slate-200"
                  }`}
                >
                  {([10, 20, 30] as const).map((h) => (
                    <button
                      key={h}
                      type="button"
                      onClick={() => setHorizonDays(h)}
                      className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                        horizonDays === h
                          ? isDark
                            ? "bg-[#2962FF] text-white shadow-sm"
                            : "bg-white text-slate-900 shadow-sm"
                          : isDark
                            ? "text-zinc-400 hover:text-white"
                            : "text-slate-600 hover:text-slate-900"
                      }`}
                    >
                      {h}D
                    </button>
                  ))}
                </div>
              </div>

              {/* TipRanks + TradingView Style Forecast Cone */}
              <div className="px-3 pt-3">
                <PlotlyChart
                  height={330}
                  layout={{
                    hovermode: "x",
                    hoverlabel: {
                      bgcolor: isDark ? "#1e222d" : "#ffffff",
                      bordercolor: isDark ? "#363a45" : "#cbd5e1",
                      font: {
                        color: isDark ? "#f4f4f5" : "#0f172a",
                        family: "IBM Plex Mono, monospace",
                        size: 11,
                      },
                    },
                    margin: { l: 48, r: 92, t: 28, b: 32 },
                    yaxis: {
                      side: "left",
                      range: [projBounds.yMin, projBounds.yMax],
                      gridcolor: isDark ? "rgba(255,255,255,0.05)" : "rgba(15,23,42,0.06)",
                      tickfont: { size: 11 },
                    },
                    xaxis: {
                      showspikes: true,
                      spikemode: "across",
                      spikethickness: 1,
                      spikedash: "dot",
                      spikecolor: isDark ? "#475569" : "#94a3b8",
                      gridcolor: isDark ? "rgba(255,255,255,0.04)" : "rgba(15,23,42,0.05)",
                      tickfont: { size: 11 },
                    },
                    legend: {
                      orientation: "h",
                      y: 1.09,
                      x: 0,
                      font: { size: 11 },
                    },
                    shapes: [
                      {
                        type: "rect",
                        xref: "x",
                        yref: "paper",
                        x0: projection.lastDate,
                        x1: endDate,
                        y0: 0,
                        y1: 1,
                        fillcolor: isDark ? "rgba(41, 98, 255, 0.05)" : "rgba(41, 98, 255, 0.035)",
                        line: { width: 0 },
                        layer: "below",
                      },
                      {
                        type: "line",
                        xref: "x",
                        yref: "paper",
                        x0: projection.lastDate,
                        x1: projection.lastDate,
                        y0: 0,
                        y1: 1,
                        line: {
                          color: isDark ? "rgba(161, 161, 170, 0.45)" : "rgba(100, 116, 139, 0.45)",
                          dash: "dot",
                          width: 1.2,
                        },
                      },
                    ],
                    annotations: [
                      {
                        x: projection.lastDate,
                        y: 1,
                        xref: "x",
                        yref: "paper",
                        text: "Spot",
                        showarrow: false,
                        yanchor: "bottom",
                        font: { size: 10, color: isDark ? "#94a3b8" : "#64748b" },
                      },
                      {
                        x: histTailDates[0],
                        y: hold,
                        xref: "x",
                        yref: "y",
                        xanchor: "left",
                        yanchor: "bottom",
                        xshift: 4,
                        yshift: 4,
                        text: `Holding ${cSym}${hold.toFixed(2)}`,
                        showarrow: false,
                        bgcolor: isDark ? "rgba(245, 158, 11, 0.18)" : "#fffbeb",
                        bordercolor: "#f59e0b",
                        borderwidth: 1,
                        borderpad: 2,
                        font: { size: 10, color: isDark ? "#fcd34d" : "#92400e" },
                      },
                      {
                        x: endDate,
                        y: yHigh,
                        xref: "x",
                        yref: "y",
                        xanchor: "left",
                        xshift: 8,
                        text: `High ${cSym}${bull1.toFixed(1)}`,
                        showarrow: false,
                        bgcolor: isDark ? "rgba(8, 153, 129, 0.22)" : "#ecfdf5",
                        bordercolor: "#089981",
                        borderwidth: 1,
                        borderpad: 3,
                        font: { size: 10, color: isDark ? "#6ee7b7" : "#065f46" },
                      },
                      {
                        x: endDate,
                        y: yMid,
                        xref: "x",
                        yref: "y",
                        xanchor: "left",
                        xshift: 8,
                        text: `ML ${cSym}${projection.projectedEndPrice.toFixed(1)}`,
                        showarrow: false,
                        bgcolor: "#2962FF",
                        bordercolor: "#1d4ed8",
                        borderwidth: 1,
                        borderpad: 3,
                        font: { size: 10, color: "#ffffff" },
                      },
                      {
                        x: endDate,
                        y: yLow,
                        xref: "x",
                        yref: "y",
                        xanchor: "left",
                        xshift: 8,
                        text: `Low ${cSym}${bear1.toFixed(1)}`,
                        showarrow: false,
                        bgcolor: isDark ? "rgba(242, 54, 69, 0.22)" : "#fff1f2",
                        bordercolor: "#F23645",
                        borderwidth: 1,
                        borderpad: 3,
                        font: { size: 10, color: isDark ? "#fda4af" : "#9f1239" },
                      },
                    ],
                  }}
                  data={[
                    {
                      x: histTailDates,
                      y: histTailCloses,
                      type: "scatter",
                      mode: "lines",
                      name: "Historical (60D)",
                      fill: "tozeroy",
                      fillcolor: isDark ? "rgba(244, 244, 245, 0.04)" : "rgba(15, 23, 42, 0.04)",
                      line: { color: closeColor, width: 2 },
                      hovertemplate: `${cSym}%{y:.2f}<extra>Historical</extra>`,
                    },
                    {
                      x: [...histTailDates.slice(0, -1), ...projection.futureDates],
                      y: [
                        ...histTailDates.slice(0, -1).map(() => hold),
                        ...projection.holdingLine,
                      ],
                      type: "scatter",
                      mode: "lines",
                      name: "Current Holding",
                      line: { color: "#f59e0b", dash: "dash", width: 1.3 },
                      hoverinfo: "skip",
                    },
                    {
                      x: projection.futureDates,
                      y: projection.upper2Sigma,
                      type: "scatter",
                      mode: "lines",
                      name: "+2σ",
                      showlegend: false,
                      line: { color: "rgba(41, 98, 255, 0.14)", width: 1, dash: "dot" },
                      hoverinfo: "skip",
                    },
                    {
                      x: projection.futureDates,
                      y: projection.lower2Sigma,
                      type: "scatter",
                      mode: "lines",
                      name: "95% Tail (±2σ)",
                      fill: "tonexty",
                      fillcolor: isDark ? "rgba(41, 98, 255, 0.08)" : "rgba(41, 98, 255, 0.06)",
                      line: { color: "rgba(41, 98, 255, 0.14)", width: 1, dash: "dot" },
                      hoverinfo: "skip",
                    },
                    {
                      x: projection.futureDates,
                      y: projection.upper1Sigma,
                      type: "scatter",
                      mode: "lines",
                      name: "High (+1σ)",
                      line: { color: "#089981", width: 1.4, dash: "dash" },
                      hovertemplate: `${cSym}%{y:.2f}<extra>High (+1σ)</extra>`,
                    },
                    {
                      x: projection.futureDates,
                      y: projection.lower1Sigma,
                      type: "scatter",
                      mode: "lines",
                      name: "Low (−1σ)",
                      fill: "tonexty",
                      fillcolor: isDark ? "rgba(41, 98, 255, 0.15)" : "rgba(41, 98, 255, 0.12)",
                      line: { color: "#F23645", width: 1.4, dash: "dash" },
                      hovertemplate: `${cSym}%{y:.2f}<extra>Low (−1σ)</extra>`,
                    },
                    {
                      x: projection.futureDates,
                      y: projection.medianPath,
                      type: "scatter",
                      mode: "lines",
                      name: `ML Projected (+${projection.horizonDays}D)`,
                      line: { color: "#2962FF", width: 2.5 },
                      hovertemplate: `${cSym}%{y:.2f}<extra>ML Projected</extra>`,
                    },
                    {
                      x: [projection.lastDate],
                      y: [hold],
                      type: "scatter",
                      mode: "markers",
                      showlegend: false,
                      marker: { color: "#f59e0b", size: 8, line: { color: "#ffffff", width: 1.5 } },
                      hoverinfo: "skip",
                    },
                  ]}
                />
              </div>

              {/* Bottom TipRanks-Style 3-Scenario Summary Strip */}
              <div
                className={`grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x border-t text-xs ${
                  isDark
                    ? "border-[#282D36] divide-[#282D36] bg-[#1e222d]/50"
                    : "border-slate-100 divide-slate-100 bg-slate-50/70"
                }`}
              >
                <div className="px-4 py-3">
                  <div className={`text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-zinc-400" : "text-slate-500"}`}>
                    Bear Scenario (−1σ)
                  </div>
                  <div className="mt-0.5 flex items-baseline gap-2 font-mono">
                    <span className="font-bold text-[#F23645]">{currency(bear1, market)}</span>
                    <span className={`text-[11px] ${isDark ? "text-zinc-400" : "text-slate-500"}`}>({bearPct}%)</span>
                  </div>
                </div>
                <div className="px-4 py-3">
                  <div className={`text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-zinc-400" : "text-slate-500"}`}>
                    Base ML Drift (+{projection.horizonDays}D)
                  </div>
                  <div className="mt-0.5 flex items-baseline gap-2 font-mono">
                    <span className="font-bold text-[#2962FF]">{currency(projection.projectedEndPrice, market)}</span>
                    <span className={`text-[11px] ${isDark ? "text-zinc-400" : "text-slate-500"}`}>
                      ({projUp ? "+" : ""}{projection.projectedChangePct.toFixed(2)}%)
                    </span>
                  </div>
                </div>
                <div className="px-4 py-3">
                  <div className={`text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-zinc-400" : "text-slate-500"}`}>
                    Bull Scenario (+1σ)
                  </div>
                  <div className="mt-0.5 flex items-baseline gap-2 font-mono">
                    <span className="font-bold text-[#089981]">{currency(bull1, market)}</span>
                    <span className={`text-[11px] ${isDark ? "text-zinc-400" : "text-slate-500"}`}>(+{bullPct}%)</span>
                  </div>
                </div>
                <div className="px-4 py-3">
                  <div className={`text-[10px] font-semibold uppercase tracking-wider ${isDark ? "text-zinc-400" : "text-slate-500"}`}>
                    95% Tail (±2σ) · Ann. Vol
                  </div>
                  <div className={`mt-0.5 font-mono text-[11px] font-semibold ${isDark ? "text-zinc-300" : "text-slate-700"}`}>
                    {cSym}{projection.lower2Sigma[endIdx].toFixed(0)}–{cSym}{projection.upper2Sigma[endIdx].toFixed(0)} · {projection.annualizedVolPct.toFixed(1)}%
                  </div>
                </div>
              </div>

              <div className={`px-5 py-2.5 border-t text-[11px] ${isDark ? "border-[#282D36] text-zinc-500" : "border-slate-100 text-slate-500"}`}>
                Fitted via {projection.modelName} on trailing causal returns &amp; volatility, anchored at the current holding price; for scenario visualization only, not a price guarantee or investment recommendation.
              </div>
            </div>
          );
        })()}
        {chart.volume && chart.volume.length > 0 && (
          <Block title="Volume">
            <PlotlyChart height={150} data={[{ x, y: sl(chart.volume), type: "bar", name: "Volume", marker: { color: isDark ? "#52525b" : "#94a3b8" } }]} />
          </Block>
        )}
        <Block title="RSI (14)">
          <PlotlyChart height={200} layout={{ yaxis: { range: [0, 100], gridcolor: isDark ? "#1f232b" : "#e2e8f0" }, shapes: [
            { type: "line", xref: "paper", x0: 0, x1: 1, y0: 70, y1: 70, line: { color: "#ef4444", dash: "dot", width: 1 } },
            { type: "line", xref: "paper", x0: 0, x1: 1, y0: 30, y1: 30, line: { color: "#10b981", dash: "dot", width: 1 } },
          ] }} data={[{ x, y: sl(chart.rsi14), type: "scatter", mode: "lines", name: "RSI", line: { color: "#a855f7", width: 1.5 } }]} />
        </Block>
        <Block title="MACD (12, 26, 9)">
          <PlotlyChart height={220} data={[
            { x, y: sl(chart.macd), type: "scatter", mode: "lines", name: "MACD", line: { color: "#3b82f6", width: 1.3 } },
            { x, y: sl(chart.macd_signal), type: "scatter", mode: "lines", name: "Signal", line: { color: "#f59e0b", width: 1.3 } },
            ...(chart.macd_histogram ? [{ x, y: sl(chart.macd_histogram), type: "bar" as const, name: "Histogram", marker: { color: isDark ? "#52525b" : "#94a3b8" } }] : []),
          ]} />
        </Block>
        {chart.rolling_vol20 && chart.rolling_vol20.some((v) => v != null) && (
          <Block title="Rolling 20-Session Annualised Volatility (%)">
            <PlotlyChart height={180} layout={{ yaxis: { tickformat: ".1%" } }} data={[{ x, y: sl(chart.rolling_vol20), type: "scatter", mode: "lines", name: "Vol (20d)", line: { color: closeColor, width: 1.3 } }]} />
          </Block>
        )}
      </Suspense>
      <p className="text-xs text-zinc-400">Technical indicators describe historical market conditions and are not predictions.</p>
    </div>
  );
}

export function TrendChart({ trend }: { trend: Record<string, number[]> }) {
  const labels = (trend.revenue ?? []).map((_, i) => `Y${i + 1}`);
  return (
    <Suspense fallback={fallback}>
      <PlotlyChart height={240} data={[
        { x: labels, y: trend.revenue ?? [], type: "bar", name: "Revenue", marker: { color: "#2563eb" } },
        { x: labels, y: trend.net_income ?? [], type: "bar", name: "Net income", marker: { color: "#059669" } },
      ]} layout={{ barmode: "group" }} />
    </Suspense>
  );
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl border border-[#282D36] bg-[#111318] p-4 shadow-sm">
      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-400">{title}</h4>
      {children}
    </div>
  );
}
