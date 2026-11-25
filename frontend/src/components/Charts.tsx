import { lazy, Suspense, useState } from "react";
import type { ChartSeries } from "../api/types";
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

export function TechnicalCharts({ chart }: { chart: ChartSeries }) {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const closeColor = isDark ? "#f5f5f6" : "#0f172a";
  const [range, setRange] = useState<"1W" | "1M" | "3M" | "6M" | "1Y" | "5Y">("1Y");
  const [chartMode, setChartMode] = useState<"line" | "candlestick">("line");
  const [overlays, setOverlays] = useState({ sma20: false, ema20: true, sma50: true, ema50: false, sma200: true });

  const limit = RANGES.find((r) => r.id === range)?.sessions ?? 260;
  const start = Math.max(0, chart.dates.length - limit);
  const sl = <T,>(arr?: T[]): T[] => (arr ? arr.slice(start) : []);
  const x = sl(chart.dates);
  const hasOhlc = Boolean(chart.open?.length && chart.high?.length && chart.low?.length);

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
          <PlotlyChart height={320} data={[
            chartMode === "candlestick" && hasOhlc
              ? { x, open: sl(chart.open), high: sl(chart.high), low: sl(chart.low), close: sl(chart.close), type: "candlestick", name: "OHLC" }
              : { x, y: sl(chart.close), type: "scatter", mode: "lines", name: "Close", line: { color: closeColor, width: 1.75 } },
            ...(overlays.sma20 && chart.sma20 ? [{ x, y: sl(chart.sma20), type: "scatter" as const, mode: "lines" as const, name: "SMA 20", line: { color: "#06b6d4", width: 1.2 } }] : []),
            ...(overlays.ema20 && chart.ema20 ? [{ x, y: sl(chart.ema20), type: "scatter" as const, mode: "lines" as const, name: "EMA 20", line: { color: "#10b981", width: 1.3 } }] : []),
            ...(overlays.sma50 ? [{ x, y: sl(chart.sma50), type: "scatter" as const, mode: "lines" as const, name: "SMA 50", line: { color: "#3b82f6", width: 1.2 } }] : []),
            ...(overlays.ema50 && chart.ema50 ? [{ x, y: sl(chart.ema50), type: "scatter" as const, mode: "lines" as const, name: "EMA 50", line: { color: "#f97316", width: 1.2 } }] : []),
            ...(overlays.sma200 ? [{ x, y: sl(chart.sma200), type: "scatter" as const, mode: "lines" as const, name: "SMA 200", line: { color: "#ef4444", width: 1.2 } }] : []),
          ]} />
        </Block>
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
          <Block title="Rolling 20-Session Annualised Volatility">
            <PlotlyChart height={180} data={[{ x, y: sl(chart.rolling_vol20), type: "scatter", mode: "lines", name: "Vol (20d)", line: { color: closeColor, width: 1.3 } }]} />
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
