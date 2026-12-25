/**
 * Interactive OHLCV Price & Volume chart rendered with Recharts,
 * plus data validation and source provenance metadata.
 */
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CheckCircle2, ExternalLink } from "lucide-react";

const PERIODS = ["1mo", "3mo", "6mo", "1y", "3y", "5y"];

export default function StockChart({
  historyData,
  period,
  onPeriodChange,
  loading,
}) {
  const points = historyData?.data || [];
  const validation = historyData?.validation;
  const currency = historyData?.currency || "";

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <h3 className="text-base font-semibold text-white">
            Historical Price &amp; Volume ({historyData?.symbol || "—"})
          </h3>
          {historyData && (
            <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-400">
              <span className="inline-flex items-center gap-1 text-emerald-400">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {validation?.clean_rows || 0} clean rows (
                {validation?.duplicate_dates_removed || 0} duplicates,{" "}
                {validation?.missing_ohlcv_rows_removed || 0} missing removed)
              </span>
              <span>Source: {historyData.source}</span>
              <span>
                Fetched:{" "}
                {new Date(historyData.fetched_at).toLocaleString()}
              </span>
              <a
                href={historyData.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-sky-400 hover:underline"
              >
                Yahoo Finance <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          )}
        </div>

        {/* Period Selector */}
        <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 p-1">
          {PERIODS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => onPeriodChange(p)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                period === p
                  ? "bg-emerald-500 text-slate-950"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              {p.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="h-72 flex items-center justify-center text-sm text-slate-400">
          Loading historical OHLCV data...
        </div>
      ) : points.length === 0 ? (
        <div className="h-72 flex items-center justify-center text-sm text-slate-500">
          No historical chart data available for this selection.
        </div>
      ) : (
        <div className="space-y-4">
          {/* Close Price Area Chart */}
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={points}>
                <defs>
                  <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis
                  dataKey="date"
                  tick={{ fill: "#94a3b8", fontSize: 11 }}
                  minTickGap={30}
                />
                <YAxis
                  domain={["auto", "auto"]}
                  tick={{ fill: "#94a3b8", fontSize: 11 }}
                  width={65}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                  formatter={(value) => [`${currency} ${value}`, "Close"]}
                />
                <Area
                  type="monotone"
                  dataKey="close"
                  stroke="#10b981"
                  strokeWidth={2}
                  fill="url(#priceFill)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          {/* Volume Bar Chart */}
          <div className="h-28 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={points}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="date" hide />
                <YAxis
                  tick={{ fill: "#64748b", fontSize: 10 }}
                  width={65}
                  tickFormatter={(v) =>
                    v >= 1_000_000
                      ? `${(v / 1_000_000).toFixed(1)}M`
                      : v >= 1_000
                      ? `${(v / 1_000).toFixed(0)}K`
                      : v
                  }
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                  formatter={(value) => [
                    Number(value).toLocaleString(),
                    "Volume",
                  ]}
                />
                <Bar dataKey="volume" fill="#38bdf8" opacity={0.7} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  );
}
