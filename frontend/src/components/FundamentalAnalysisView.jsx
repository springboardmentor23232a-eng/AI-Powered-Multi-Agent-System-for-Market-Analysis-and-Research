/**
 * Displays Fundamental Analysis Agent results:
 * - Revenue, Profitability, Debt & Stability, Valuation Ratios (P/E, P/B, ROE)
 * - Recharts Multi-Year Revenue vs Net Income Comparison
 * - Sector Peer Comparison Table
 * - Missing Data Flags & Input -> Processing -> Output Trace
 */
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, CheckCircle2, Code2, ExternalLink } from "lucide-react";

function fmtCompact(val) {
  if (val === null || val === undefined) return "N/A";
  const abs = Math.abs(val);
  if (abs >= 1e12) return `${(val / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${(val / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(val / 1e6).toFixed(2)}M`;
  return val.toLocaleString();
}

export default function FundamentalAnalysisView({ data, loading, onRun }) {
  const [showTrace, setShowTrace] = useState(false);

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
        Running Fundamental Analysis Agent (ratios, historicals, and sector peers)...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
        <p className="text-sm text-slate-400 mb-3">
          Run the Fundamental Analysis Agent to evaluate P/E, P/B, ROE, debt stability,
          historical growth, and peer comparisons.
        </p>
        <button
          type="button"
          onClick={onRun}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
        >
          Run Fundamental Agent
        </button>
      </div>
    );
  }

  const out = data.output;
  const rating = out.assessment?.health_rating || "Moderate";
  const ratingStyle =
    rating === "Strong"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : rating === "Weak"
      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
      : "bg-amber-500/15 text-amber-400 border-amber-500/30";

  return (
    <div className="space-y-5">
      {/* Header & Assessment */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              <h3 className="text-base font-semibold text-white">
                Fundamental Analysis Agent — {out.company_name}
              </h3>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${ratingStyle}`}
              >
                {rating} Fundamentals
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              {out.sector || "Sector N/A"} • {out.industry || "Industry N/A"} • Period:{" "}
              {out.reporting_period || "Latest"} • Source: Yahoo Finance • Updated{" "}
              {new Date(data.timestamp).toLocaleString()}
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

        {/* Highlights & Concerns */}
        <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="font-semibold text-emerald-400 mb-1.5">Strengths</div>
            {out.assessment?.highlights?.length ? (
              <ul className="space-y-1 text-slate-300">
                {out.assessment.highlights.map((h, i) => (
                  <li key={i} className="flex items-start gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
                    <span>{h}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-slate-500">No strong thresholds triggered.</p>
            )}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="font-semibold text-amber-400 mb-1.5">Watch Areas</div>
            {out.assessment?.concerns?.length ? (
              <ul className="space-y-1 text-slate-300">
                {out.assessment.concerns.map((c, i) => (
                  <li key={i} className="flex items-start gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
                    <span>{c}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-slate-500">No major fundamental concerns flagged.</p>
            )}
          </div>
        </div>
      </div>

      {/* Key Metrics Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
        {[
          { label: "Trailing P/E", value: out.valuation_ratios?.pe_ratio ?? "N/A" },
          { label: "EPS (Trailing)", value: out.revenue_earnings?.eps_trailing ?? "N/A" },
          {
            label: "ROE",
            value:
              out.valuation_ratios?.roe_pct !== null &&
              out.valuation_ratios?.roe_pct !== undefined
                ? `${out.valuation_ratios.roe_pct}%`
                : "N/A",
          },
          {
            label: "ROA",
            value:
              out.valuation_ratios?.roa_pct !== null &&
              out.valuation_ratios?.roa_pct !== undefined
                ? `${out.valuation_ratios.roa_pct}%`
                : "N/A",
          },
          {
            label: "Market Cap",
            value: fmtCompact(out.valuation_ratios?.market_cap),
          },
          {
            label: "Revenue Growth",
            value:
              out.revenue_earnings?.revenue_growth_pct !== null &&
              out.revenue_earnings?.revenue_growth_pct !== undefined
                ? `${out.revenue_earnings.revenue_growth_pct}%`
                : "N/A",
          },
          {
            label: "Gross Margin",
            value:
              out.profitability?.gross_margin_pct !== null &&
              out.profitability?.gross_margin_pct !== undefined
                ? `${out.profitability.gross_margin_pct}%`
                : "N/A",
          },
          {
            label: "Profit Margin",
            value:
              out.profitability?.profit_margin_pct !== null &&
              out.profitability?.profit_margin_pct !== undefined
                ? `${out.profitability.profit_margin_pct}%`
                : "N/A",
          },
          {
            label: "Debt / Equity",
            value: out.debt_stability?.debt_to_equity ?? "N/A",
          },
          {
            label: "Current Ratio",
            value: out.debt_stability?.current_ratio ?? "N/A",
          },
        ].map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-slate-800 bg-slate-900/70 p-3.5"
          >
            <div className="text-slate-400">{card.label}</div>
            <div className="mt-1 text-base font-bold text-white">{card.value}</div>
          </div>
        ))}
      </div>

      {/* Historical Revenue vs Net Income BarChart */}
      {out.historical_comparison?.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <h4 className="text-sm font-semibold text-white mb-3">
            Historical Revenue vs. Net Income Comparison
          </h4>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={out.historical_comparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="period" tick={{ fill: "#94a3b8", fontSize: 11 }} />
                <YAxis
                  tick={{ fill: "#94a3b8", fontSize: 11 }}
                  tickFormatter={(v) => fmtCompact(v)}
                  width={65}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f172a",
                    borderColor: "#334155",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                  formatter={(v) => fmtCompact(v)}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar dataKey="total_revenue" name="Total Revenue" fill="#38bdf8" />
                <Bar dataKey="net_income" name="Net Income" fill="#10b981" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Quarterly Revenue & Net Income Trends */}
      {out.quarterly_comparison?.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <h4 className="text-sm font-semibold text-white mb-3">
            Quarterly Revenue &amp; Net Income Performance
          </h4>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-4">Quarter End</th>
                  <th className="py-2 px-3 text-right">Total Revenue</th>
                  <th className="py-2 px-3 text-right">Rev QoQ %</th>
                  <th className="py-2 px-3 text-right">Net Income</th>
                  <th className="py-2 pl-3 text-right">Net Inc QoQ %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-300">
                {out.quarterly_comparison.map((q) => (
                  <tr key={q.period}>
                    <td className="py-2 pr-4 font-mono text-white">{q.period}</td>
                    <td className="py-2 px-3 text-right">{fmtCompact(q.total_revenue)}</td>
                    <td className="py-2 px-3 text-right">
                      {q.revenue_yoy_pct !== null && q.revenue_yoy_pct !== undefined
                        ? `${q.revenue_yoy_pct}%`
                        : "N/A"}
                    </td>
                    <td className="py-2 px-3 text-right">{fmtCompact(q.net_income)}</td>
                    <td className="py-2 pl-3 text-right">
                      {q.net_income_yoy_pct !== null && q.net_income_yoy_pct !== undefined
                        ? `${q.net_income_yoy_pct}%`
                        : "N/A"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Peer Comparison Table */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <h4 className="text-sm font-semibold text-white mb-3">
          Sector Peer Comparison
        </h4>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-4">Ticker</th>
                <th className="py-2 px-3">Company</th>
                <th className="py-2 px-3 text-right">P/E</th>
                <th className="py-2 px-3 text-right">P/B</th>
                <th className="py-2 px-3 text-right">ROE %</th>
                <th className="py-2 px-3 text-right">Profit Margin %</th>
                <th className="py-2 pl-3 text-right">Market Cap</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              <tr className="bg-emerald-500/5 font-semibold">
                <td className="py-2 pr-4 text-emerald-400">{out.ticker} (Target)</td>
                <td className="py-2 px-3 text-white">{out.company_name}</td>
                <td className="py-2 px-3 text-right">{out.valuation_ratios?.pe_ratio ?? "N/A"}</td>
                <td className="py-2 px-3 text-right">{out.valuation_ratios?.pb_ratio ?? "N/A"}</td>
                <td className="py-2 px-3 text-right">{out.valuation_ratios?.roe_pct ?? "N/A"}</td>
                <td className="py-2 px-3 text-right">{out.profitability?.profit_margin_pct ?? "N/A"}</td>
                <td className="py-2 pl-3 text-right">{fmtCompact(out.valuation_ratios?.market_cap)}</td>
              </tr>
              {(out.peer_comparison || []).map((peer) => (
                <tr key={peer.ticker} className="hover:bg-slate-800/30">
                  <td className="py-2 pr-4 font-mono text-sky-400">{peer.ticker}</td>
                  <td className="py-2 px-3 text-slate-200">{peer.company_name}</td>
                  <td className="py-2 px-3 text-right">{peer.pe_ratio ?? "N/A"}</td>
                  <td className="py-2 px-3 text-right">{peer.pb_ratio ?? "N/A"}</td>
                  <td className="py-2 px-3 text-right">{peer.roe_pct ?? "N/A"}</td>
                  <td className="py-2 px-3 text-right">{peer.profit_margin_pct ?? "N/A"}</td>
                  <td className="py-2 pl-3 text-right">{fmtCompact(peer.market_cap)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Missing Data Flag + Sources */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
          <div>
            {out.missing_fields?.length > 0 ? (
              <span className="text-amber-400">
                Missing data flagged: {out.missing_fields.join(", ")}
              </span>
            ) : (
              <span className="text-emerald-400">All fundamental metrics available.</span>
            )}
          </div>
          <div className="flex gap-3">
            {(data.sources || []).map((s) => (
              <a
                key={s.url}
                href={s.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-sky-400 hover:underline"
              >
                {s.label} <ExternalLink className="h-3 w-3" />
              </a>
            ))}
          </div>
        </div>
      </div>

      {/* Viva Input -> Processing -> Output Trace */}
      {showTrace && (
        <div className="rounded-2xl border border-slate-800 bg-slate-950 p-4 text-xs">
          <div className="font-semibold text-emerald-400 mb-2">
            Agent Execution Trace (Input → Processing → Output JSON)
          </div>
          <pre className="overflow-x-auto text-[11px] text-slate-300 max-h-96">
            {JSON.stringify(data, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
