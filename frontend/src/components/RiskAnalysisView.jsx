/**
 * Displays Risk Analysis Agent results:
 * - Overall Risk Classification, Score & Data Reliability / Confidence Indicators
 * - Historical Risk Metrics, Significant Price Decline Periods & Methodology
 * - Financial Risk Observations & Sector / Market Risks
 * - Multi-Agent Disagreement Alerts & Missing/Outdated Data Warnings
 * - Alternative Scenario Analysis (Bullish, Bearish, Neutral) with Disclaimers
 */
import { useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  Calculator,
  Code2,
  GitCompare,
  Globe,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from "lucide-react";

export default function RiskAnalysisView({ data, loading, onRun }) {
  const [showTrace, setShowTrace] = useState(false);
  const [showMethodology, setShowMethodology] = useState(false);

  if (loading) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center text-sm text-slate-400">
        Running Risk Analysis Agent (historical drawdowns, financial health, sector risks, conflicts &amp; scenarios)...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center">
        <p className="text-sm text-slate-400 mb-3">
          Run the Risk Analysis Agent to evaluate historical volatility, drawdowns,
          financial/sector risks, agent disagreements, and hypothetical scenarios.
        </p>
        <button
          type="button"
          onClick={onRun}
          className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
        >
          Run Risk Agent
        </button>
      </div>
    );
  }

  const out = data.output || {};
  const metrics = out.metrics || {};
  const reliability = out.data_reliability || {};
  const declinePeriods = out.significant_decline_periods || [];
  const financialObs = out.financial_risk_observations || [];
  const sectorRisks = out.sector_risks || [];
  const marketRisks = out.market_risks || [];
  const scenarios = out.scenarios || [];
  const missingData = out.missing_or_outdated_data || [];
  const methodology = out.calculation_methodology || {};

  const badgeClass =
    out.risk_level === "Low"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : out.risk_level === "High"
      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
      : "bg-amber-500/15 text-amber-400 border-amber-500/30";

  const confBadgeClass =
    reliability.confidence_level === "High"
      ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
      : reliability.confidence_level === "Low"
      ? "bg-rose-500/15 text-rose-400 border-rose-500/30"
      : "bg-amber-500/15 text-amber-400 border-amber-500/30";

  return (
    <div className="space-y-5">
      {/* Non-Financial Advice / Hypothetical Disclaimer */}
      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3.5 flex items-start gap-2.5 text-xs text-amber-200">
        <AlertCircle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
        <span>
          {out.disclaimer ||
            "Disclaimer: Historical risk metrics and alternative scenarios are analytical illustrations, not guaranteed predictions or personalized financial advice."}
        </span>
      </div>

      {/* Header, Risk Score & Data Confidence */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <ShieldAlert className="h-5 w-5 text-amber-400" />
              <h3 className="text-base font-semibold text-white">
                Risk Analysis Agent — {out.ticker}
              </h3>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${badgeClass}`}
              >
                {out.risk_level} Risk ({out.risk_score}/100)
              </span>
              {reliability.confidence_level && (
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${confBadgeClass}`}
                >
                  Data Confidence: {reliability.confidence_level} ({reliability.reliability_score}/100)
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Period: {out.period?.toUpperCase()} • Bars: {metrics.trading_bars_analyzed ?? "N/A"} •
              Freshness: {reliability.freshness_status || "Current"} • Updated{" "}
              {new Date(data.timestamp).toLocaleString()}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowMethodology((s) => !s)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              <Calculator className="h-3.5 w-3.5" />
              {showMethodology ? "Hide" : "Show"} Methodology
            </button>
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

        {/* Historical & Cross-Agent Metric Cards */}
        <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 text-xs">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-slate-400">Annual Volatility</div>
            <div className="mt-1 font-bold text-white">
              {metrics.annualized_volatility_pct != null
                ? `${metrics.annualized_volatility_pct}%`
                : "N/A"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-slate-400">Downside Dev.</div>
            <div className="mt-1 font-bold text-white">
              {metrics.downside_deviation_pct != null
                ? `${metrics.downside_deviation_pct}%`
                : "N/A"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-slate-400">Daily 95% VaR</div>
            <div className="mt-1 font-bold text-amber-300">
              {metrics.var_95_daily_pct != null
                ? `-${metrics.var_95_daily_pct}%`
                : "N/A"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-slate-400">Max Drawdown</div>
            <div className="mt-1 font-bold text-rose-400">
              {metrics.max_drawdown_pct != null
                ? `-${metrics.max_drawdown_pct}%`
                : "N/A"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-slate-400">Fundamental</div>
            <div className="mt-1 font-bold text-white">
              {metrics.fundamental_health || "N/A"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-slate-400">Technical Trend</div>
            <div className="mt-1 font-bold text-white">
              {metrics.technical_trend || "N/A"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-slate-400">News Sentiment</div>
            <div className="mt-1 font-bold text-white">
              {metrics.news_sentiment || "N/A"}
            </div>
          </div>
        </div>

        {/* Calculation Methodology Panel */}
        {showMethodology && Object.keys(methodology).length > 0 && (
          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs space-y-1.5">
            <div className="font-semibold text-sky-400">Risk Calculation Methodology</div>
            {Object.entries(methodology).map(([k, desc]) => (
              <div key={k} className="text-slate-300">
                <strong className="text-slate-200">{k.replace(/_/g, " ")}:</strong> {desc}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Significant Historical Price Decline Periods */}
      {declinePeriods.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-white mb-3">
            <TrendingDown className="h-4 w-4 text-rose-400" />
            Significant Historical Price Decline Periods (&ge; 8% Drawdowns)
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-4 font-medium">Peak Date</th>
                  <th className="py-2 pr-4 font-medium">Trough Date</th>
                  <th className="py-2 pr-4 font-medium">Recovery Date</th>
                  <th className="py-2 font-medium">Peak-to-Trough Decline</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-300">
                {declinePeriods.map((ep, idx) => (
                  <tr key={idx}>
                    <td className="py-2 pr-4">{ep.start_date}</td>
                    <td className="py-2 pr-4">{ep.trough_date}</td>
                    <td className="py-2 pr-4">{ep.recovery_date}</td>
                    <td className="py-2 font-semibold text-rose-400">-{ep.decline_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Financial Risk Indicators */}
      {financialObs.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <h4 className="text-sm font-semibold text-white mb-3">
            Financial &amp; Balance Sheet Risk Indicators
          </h4>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
            {financialObs.map((obs, idx) => {
              const statusColor =
                obs.status === "Healthy"
                  ? "bg-emerald-500/15 text-emerald-400"
                  : obs.status === "High Risk"
                  ? "bg-rose-500/15 text-rose-400"
                  : "bg-amber-500/15 text-amber-400";
              return (
                <div
                  key={idx}
                  className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 flex items-start justify-between gap-2"
                >
                  <div>
                    <div className="font-semibold text-white">{obs.area}</div>
                    <div className="mt-0.5 text-slate-400">{obs.detail}</div>
                  </div>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${statusColor}`}>
                    {obs.status}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Sector & Market Risks */}
      {(sectorRisks.length > 0 || marketRisks.length > 0) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 text-xs space-y-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Globe className="h-4 w-4 text-sky-400" />
              Sector Risks ({out.sector || "General"})
            </div>
            <ul className="list-disc pl-4 space-y-1.5 text-slate-300">
              {sectorRisks.map((sr, i) => (
                <li key={i}>{sr}</li>
              ))}
            </ul>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 text-xs space-y-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-white">
              <Globe className="h-4 w-4 text-amber-400" />
              Market, Macro &amp; Regulatory Risks
            </div>
            <ul className="list-disc pl-4 space-y-1.5 text-slate-300">
              {marketRisks.map((mr, i) => (
                <li key={i}>{mr}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* Agent Disagreements & Missing/Outdated Data */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <GitCompare className="h-4 w-4 text-sky-400" />
          Multi-Agent Disagreements &amp; Data Freshness ({out.conflicting_evidence?.length || 0})
        </div>

        {!out.conflicting_evidence?.length ? (
          <p className="text-xs text-emerald-400">
            No major contradictions detected across Fundamental, Technical, and News signals.
          </p>
        ) : (
          <div className="space-y-2.5">
            {out.conflicting_evidence.map((c, idx) => (
              <div
                key={idx}
                className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs"
              >
                <div className="font-semibold text-amber-300">
                  {c.agents}: {c.conflict}
                </div>
                <div className="mt-1 text-slate-300">{c.detail}</div>
              </div>
            ))}
          </div>
        )}

        {missingData.length > 0 && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs space-y-1">
            <div className="font-semibold text-slate-200">Missing or Outdated Data Notes</div>
            <ul className="list-disc pl-4 text-slate-400 space-y-0.5">
              {missingData.map((m, idx) => (
                <li key={idx}>{m}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Alternative Scenario Analysis */}
      {scenarios.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 space-y-3">
          <div>
            <h4 className="text-sm font-semibold text-white">
              Alternative Scenario Analysis (Hypothetical Illustrations)
            </h4>
            <p className="text-[11px] text-slate-400">
              Scenarios illustrate potential paths under explicit assumptions and uncertainties—not guaranteed forecasts.
            </p>
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 text-xs">
            {scenarios.map((sc) => {
              const scBorder =
                sc.scenario === "Bullish"
                  ? "border-emerald-500/30 bg-emerald-500/5"
                  : sc.scenario === "Bearish"
                  ? "border-rose-500/30 bg-rose-500/5"
                  : "border-slate-700 bg-slate-950/60";
              const scTitle =
                sc.scenario === "Bullish"
                  ? "text-emerald-400"
                  : sc.scenario === "Bearish"
                  ? "text-rose-400"
                  : "text-amber-300";

              return (
                <div key={sc.scenario} className={`rounded-xl border p-4 space-y-2 ${scBorder}`}>
                  <div className="flex items-center justify-between">
                    <span className={`font-bold text-sm ${scTitle}`}>{sc.scenario} Case</span>
                    {sc.scenario === "Bullish" && <TrendingUp className="h-4 w-4 text-emerald-400" />}
                    {sc.scenario === "Bearish" && <TrendingDown className="h-4 w-4 text-rose-400" />}
                  </div>
                  <div className="text-[11px] text-slate-400">{sc.outlook}</div>
                  <p className="text-slate-200 leading-relaxed">{sc.summary}</p>
                  <div>
                    <div className="font-semibold text-slate-300 mb-1">Key Drivers</div>
                    <ul className="list-disc pl-4 text-slate-400 space-y-0.5">
                      {(sc.key_drivers || []).map((d, i) => (
                        <li key={i}>{d}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="font-semibold text-slate-300 mb-1">Assumptions &amp; Uncertainties</div>
                    <ul className="list-disc pl-4 text-slate-400 space-y-0.5">
                      {[...(sc.assumptions || []), ...(sc.uncertainties || [])].map((u, i) => (
                        <li key={i}>{u}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Identified Risk Factors */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-white mb-3">
          <AlertTriangle className="h-4 w-4 text-rose-400" />
          Identified Risk Factors ({out.identified_risks?.length || 0})
        </div>

        {!out.identified_risks?.length ? (
          <p className="text-xs text-slate-400">
            No elevated risk thresholds triggered for {out.ticker}.
          </p>
        ) : (
          <div className="space-y-2.5">
            {out.identified_risks.map((r, idx) => {
              const sevStyle =
                r.severity === "High"
                  ? "bg-rose-500/15 text-rose-400"
                  : r.severity === "Medium"
                  ? "bg-amber-500/15 text-amber-400"
                  : "bg-slate-800 text-slate-300";
              return (
                <div
                  key={idx}
                  className="flex items-start justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs"
                >
                  <div>
                    <div className="font-semibold text-white">
                      {r.title}{" "}
                      <span className="text-[11px] font-normal text-slate-400">
                        ({r.category})
                      </span>
                    </div>
                    <div className="mt-0.5 text-slate-400">{r.detail}</div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${sevStyle}`}
                  >
                    {r.severity}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Input -> Processing -> Output Trace */}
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
