/**
 * Displays Technical Analysis Agent results:
 * - Trend Classification & Volatility Metrics
 * - Mandatory Historical Indicator Disclaimer
 * - Predefined Technical Condition Rules
 * - Recharts Price + SMA20/SMA50, RSI (14), and MACD Charts
 * - Input -> Processing -> Output JSON Trace
 */
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertCircle, Code2, ExternalLink } from "lucide-react";

export default function TechnicalAnalysisView({ data, loading, onRun }) {
  const [showTrace, setShowTrace] = useState(false);

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
        Running Technical Analysis Agent (SMA, EMA, RSI, MACD, volatility)...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
        <p className="text-sm text-slate-400 mb-3">
          Run the Technical Analysis Agent to calculate SMA, EMA, RSI, MACD,
          volatility, and predefined trend rules.
        </p>
        <button
          type="button"
          onClick={onRun}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
        >
          Run Technical Agent
        </button>
      </div>
    );
  }

  const out = data.output;
  const ind = out.indicators || {};
  const vol = out.volatility || {};
  const series = out.chart_series || [];

  const trendBadge =
    out.trend === "Bullish"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : out.trend === "Bearish"
      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
      : "bg-amber-500/15 text-amber-400 border-amber-500/30";

  return (
    <div className="space-y-5">
      {/* Mandatory Disclaimer Banner */}
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 flex items-start gap-2.5 text-xs text-amber-200">
        <AlertCircle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
        <span>{out.disclaimer}</span>
      </div>

      {/* Header & Summary */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              <h3 className="text-base font-semibold text-white">
                Technical Analysis Agent — {out.ticker}
              </h3>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${trendBadge}`}
              >
                Trend: {out.trend}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Latest Bar: {out.latest_date} • Price: {out.currency || ""} {out.latest_price} •
              Period: {out.period?.toUpperCase()}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setShowTrace((s) => !s)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              <Code2 className="h-3.5 w-3.5" />
              {showTrace ? "Hide" : "Show"} Input/Output JSON
            </button>
            <button
              type="button"
              onClick={onRun}
              className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Refresh
            </button>
          </div>
        </div>

        {/* Indicator KPI Cards */}
        <div className="mt-4 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
          {[
            { label: "SMA 20 / SMA 50", value: `${ind.sma_20 ?? "N/A"} / ${ind.sma_50 ?? "N/A"}` },
            { label: "EMA 12 / EMA 26", value: `${ind.ema_12 ?? "N/A"} / ${ind.ema_26 ?? "N/A"}` },
            {
              label: "Bollinger (20, 2)",
              value: `${ind.bb_lower ?? "N/A"} – ${ind.bb_upper ?? "N/A"}`,
            },
            { label: "RSI (14)", value: ind.rsi_14 ?? "N/A" },
            {
              label: "Annualized Volatility",
              value:
                vol.annualized_volatility_pct !== null &&
                vol.annualized_volatility_pct !== undefined
                  ? `${vol.annualized_volatility_pct}%`
                  : "N/A",
            },
          ].map((c) => (
            <div
              key={c.label}
              className="rounded-xl border border-slate-800 bg-slate-950/60 p-3"
            >
              <div className="text-slate-400">{c.label}</div>
              <div className="mt-1 text-sm font-bold text-white">{c.value}</div>
            </div>
          ))}
        </div>

        {/* Predefined Conditions */}
        <div className="mt-4">
          <div className="text-xs font-semibold text-slate-300 mb-2">
            Predefined Technical Conditions
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {(out.predefined_conditions || []).map((cond, idx) => (
              <div
                key={idx}
                className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs"
              >
                <div>
                  <div className="font-medium text-white">{cond.rule}</div>
                  <div className="text-[11px] text-slate-400">{cond.detail}</div>
                </div>
                <span
                  className={`ml-2 shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                    cond.signal === "Bullish" || cond.signal === "Oversold"
                      ? "bg-emerald-500/15 text-emerald-400"
                      : cond.signal === "Bearish" || cond.signal === "Overbought"
                      ? "bg-rose-500/15 text-rose-400"
                      : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {cond.signal}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Chart 1: Price + SMA 20 + SMA 50 + Bollinger Bands */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <h4 className="text-sm font-semibold text-white mb-3">
          Price with SMA 20, SMA 50 &amp; Bollinger Bands (20, 2)
        </h4>
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={25} />
              <YAxis domain={["auto", "auto"]} tick={{ fill: "#94a3b8", fontSize: 11 }} width={60} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "8px",
                  fontSize: "12px",
                }}
              />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <Line type="monotone" dataKey="close" name="Close" stroke="#10b981" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="sma_20" name="SMA 20" stroke="#38bdf8" dot={false} strokeWidth={1.5} />
              <Line type="monotone" dataKey="sma_50" name="SMA 50" stroke="#f59e0b" dot={false} strokeWidth={1.5} />
              <Line type="monotone" dataKey="bb_upper" name="BB Upper" stroke="#94a3b8" strokeDasharray="4 4" dot={false} strokeWidth={1.2} />
              <Line type="monotone" dataKey="bb_lower" name="BB Lower" stroke="#94a3b8" strokeDasharray="4 4" dot={false} strokeWidth={1.2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Chart 1B: Trading Volume */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <h4 className="text-sm font-semibold text-white mb-3">
          Trading Volume
        </h4>
        <div className="h-36 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 10 }} minTickGap={25} />
              <YAxis
                tick={{ fill: "#94a3b8", fontSize: 10 }}
                width={60}
                tickFormatter={(v) =>
                  v >= 1_000_000 ? `${(v / 1_000_000).toFixed(1)}M` : v >= 1_000 ? `${(v / 1_000).toFixed(0)}K` : v
                }
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "8px",
                  fontSize: "12px",
                }}
              />
              <Bar dataKey="volume" name="Volume" fill="#38bdf8" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Chart 2: RSI (14) */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <h4 className="text-sm font-semibold text-white mb-3">
          RSI (14) Momentum Oscillator (30 Oversold / 70 Overbought)
        </h4>
        <div className="h-44 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={25} />
              <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} width={40} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "8px",
                  fontSize: "12px",
                }}
              />
              <ReferenceLine y={70} stroke="#f43f5e" strokeDasharray="4 4" />
              <ReferenceLine y={30} stroke="#10b981" strokeDasharray="4 4" />
              <Line type="monotone" dataKey="rsi_14" name="RSI (14)" stroke="#a78bfa" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Chart 3: MACD */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex items-center justify-between mb-3">
          <h4 className="text-sm font-semibold text-white">
            MACD (12, 26, 9) &amp; Signal Line
          </h4>
          {(data.sources || []).map((s) => (
            <a
              key={s.url}
              href={s.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs text-sky-400 hover:underline"
            >
              {s.label} <ExternalLink className="h-3 w-3" />
            </a>
          ))}
        </div>
        <div className="h-48 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="date" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={25} />
              <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} width={50} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "8px",
                  fontSize: "12px",
                }}
              />
              <Legend wrapperStyle={{ fontSize: "12px" }} />
              <ReferenceLine y={0} stroke="#475569" />
              <Bar dataKey="macd_hist" name="Histogram" fill="#334155" />
              <Line type="monotone" dataKey="macd" name="MACD" stroke="#38bdf8" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="macd_signal" name="Signal" stroke="#f59e0b" dot={false} strokeWidth={1.5} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Viva Input -> Processing -> Output Trace */}
      {showTrace && (
        <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 text-xs">
          <div className="font-semibold text-emerald-400 mb-2">
            Agent Execution Trace (Input → Processing → Output JSON)
          </div>
          <pre className="overflow-x-auto text-[11px] text-slate-300 max-h-96">
            {JSON.stringify(
              {
                ...data,
                output: {
                  ...out,
                  chart_series: `[${series.length} chart points omitted in preview]`,
                },
              },
              null,
              2
            )}
          </pre>
        </div>
      )}
    </div>
  );
}
