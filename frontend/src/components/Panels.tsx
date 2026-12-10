import type { Claim, FundamentalData, NewsData, RiskData, TechnicalData } from "../api/types";
import { fiscalYearRange, formatPeerMetric, num, pct, shortDate } from "../lib/format";
import { ClaimTag, SignalPill } from "./Badges";
import { TrendChart } from "./Charts";

function CompletedBadge() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-bold text-emerald-700 ring-1 ring-emerald-500/20">
      <span className="text-[10px]">✓</span>
      <span>Completed</span>
    </span>
  );
}

const Limits = ({ items }: { items: string[] }) =>
  items.length ? (
    <div className="mt-4 rounded-xl bg-slate-50 p-3 border border-slate-100">
      <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">Limitations & Assumptions</span>
      <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-slate-500">
        {items.map((l, i) => (
          <li key={i}>{l}</li>
        ))}
      </ul>
    </div>
  ) : null;

function AdvisoryMlCard({
  title,
  items,
  note,
}: {
  title: string;
  items: { label: string; value: string }[];
  note?: string;
}) {
  if (!items.length) return null;
  return (
    <div className="mt-4 rounded-xl border border-blue-200/70 bg-blue-50/40 p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-blue-700">{title}</span>
        <span className="rounded-full bg-blue-100 px-2 py-0.5 text-[10px] font-semibold text-blue-700">
          Advisory ML · Non-Overriding
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 text-xs">
        {items.map((it) => (
          <div key={it.label} className="rounded-lg bg-white/80 px-2.5 py-1.5 border border-slate-200/70">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{it.label}</div>
            <div className="mt-0.5 font-mono font-bold text-slate-800">{it.value}</div>
          </div>
        ))}
      </div>
      {note && <p className="mt-2 text-[11px] text-slate-500">{note}</p>}
      <p className="mt-1.5 text-[10px] text-slate-500/90 border-t border-blue-200/50 pt-1.5">
        Advisory ML signal only — informational context, non-overriding over FACT/CALC metrics, and not investment advice.
      </p>
    </div>
  );
}

// ============================================================================
// PANEL 4: FUNDAMENTAL ANALYSIS
// ============================================================================
export function FundamentalsPanel({ data, limitations }: { data: FundamentalData; limitations: string[] }) {
  const criteria = data.criteria || [];
  const applicable = criteria.filter((c) => c.status !== "n/a");
  const passedCount = criteria.filter((c) => c.status === "met").length;

  const pe = data.metrics.pe_ratio ?? data.metrics.pe ?? null;
  const pb = data.metrics.pb_ratio ?? data.metrics.pb ?? null;

  return (
    <div className="space-y-6">
      {/* Panel Header */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-primary shadow-xs">
              <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4" />
              </svg>
            </div>
            <div>
              <h2 className="text-lg font-bold text-navy-900">Fundamental Analysis</h2>
              <p className="text-xs text-slate-500">Financial performance and health analysis {data.fiscal_year ? `· FY${data.fiscal_year}` : ""}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <CompletedBadge />
            <SignalPill signal={data.signal} />
          </div>
        </div>

        {/* Key Metrics Grid (4 cards across matching Panel 4) */}
        <div className="mt-5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">Key Metrics</h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4 transition hover:bg-slate-50">
              <span className="text-xs font-semibold text-slate-500">P/E Ratio</span>
              <div className="mt-1 text-2xl font-black text-navy-900 tracking-tight">{num(pe)}</div>
              {data.peer_comparisons?.pe != null && (
                <div className="mt-1 text-[11px] text-slate-400">vs peer: {formatPeerMetric("pe", data.peer_comparisons.pe)}</div>
              )}
            </div>

            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4 transition hover:bg-slate-50">
              <span className="text-xs font-semibold text-slate-500">P/B Ratio</span>
              <div className="mt-1 text-2xl font-black text-navy-900 tracking-tight">{num(pb)}</div>
              {data.peer_comparisons?.pb != null && (
                <div className="mt-1 text-[11px] text-slate-400">vs peer: {formatPeerMetric("pb", data.peer_comparisons.pb)}</div>
              )}
            </div>

            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4 transition hover:bg-slate-50">
              <span className="text-xs font-semibold text-slate-500">ROE</span>
              <div className="mt-1 text-2xl font-black text-navy-900 tracking-tight">{pct(data.metrics.roe)}</div>
              {data.peer_comparisons?.roe != null && (
                <div className="mt-1 text-[11px] text-slate-400">
                  vs peer: {formatPeerMetric("roe", data.peer_comparisons.roe)}
                  {data.peer_ranks?.roe ? ` · Rank ${data.peer_ranks.roe.rank} of ${data.peer_ranks.roe.total}` : ""}
                </div>
              )}
            </div>

            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-4 transition hover:bg-slate-50">
              <span className="text-xs font-semibold text-slate-500">Debt-to-Equity</span>
              <div className="mt-1 text-2xl font-black text-navy-900 tracking-tight">{num(data.metrics.debt_to_equity)}</div>
              {data.peer_comparisons?.debt_to_equity != null && (
                <div className="mt-1 text-[11px] text-slate-400">
                  vs peer: {formatPeerMetric("debt_to_equity", data.peer_comparisons.debt_to_equity)}
                  {data.peer_ranks?.debt_to_equity ? ` · Rank ${data.peer_ranks.debt_to_equity.rank} of ${data.peer_ranks.debt_to_equity.total}` : ""}
                </div>
              )}
            </div>
          </div>

          {/* Extended M3 Ratios & Valuation Basis */}
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3">
              <span className="text-[11px] font-semibold text-slate-500">P/S Ratio</span>
              <div className="mt-0.5 text-lg font-bold text-navy-900">{num(data.metrics.ps ?? null)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3">
              <span className="text-[11px] font-semibold text-slate-500">ROA</span>
              <div className="mt-0.5 text-lg font-bold text-navy-900">{pct(data.metrics.roa ?? null)}</div>
              {data.peer_ranks?.roa && (
                <div className="text-[11px] text-slate-400">Rank {data.peer_ranks.roa.rank} of {data.peer_ranks.roa.total}</div>
              )}
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3">
              <span className="text-[11px] font-semibold text-slate-500">Current Ratio</span>
              <div className="mt-0.5 text-lg font-bold text-navy-900">{num(data.metrics.current_ratio ?? null)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3">
              <span className="text-[11px] font-semibold text-slate-500">Cash Conversion</span>
              <div className="mt-0.5 text-lg font-bold text-navy-900">
                {data.metrics.cash_conversion != null ? `${num(data.metrics.cash_conversion)}x` : "n/a"}
              </div>
            </div>
          </div>
          {data.valuation_basis && (
            <p className="mt-2 text-[11px] text-slate-500">
              Valuation basis: {data.valuation_basis}
            </p>
          )}
        </div>

        {/* Two Columns: Financial Highlights & Rule-Based Health Checklist */}
        <div className="mt-6 grid gap-6 lg:grid-cols-12 pt-4 border-t border-slate-100">
          {/* Highlights (7 cols) */}
          <div className="lg:col-span-7 space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Financial Highlights</h3>
            <ul className="space-y-2 text-sm text-slate-700">
              <li className="flex items-center gap-2">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 font-bold text-xs">✓</span>
                <span>Revenue Growth: <strong className="text-navy-900">{pct(data.metrics.revenue_growth)} YoY</strong></span>
              </li>
              <li className="flex items-center gap-2">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 font-bold text-xs">✓</span>
                <span>Net Margin: <strong className="text-navy-900">{pct(data.metrics.net_margin)}</strong></span>
              </li>
              <li className="flex items-center gap-2">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 font-bold text-xs">✓</span>
                <span>Operating Margin: <strong className="text-navy-900">{pct(data.metrics.operating_margin)}</strong></span>
              </li>
              <li className="flex items-center gap-2">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 font-bold text-xs">✓</span>
                <span>Balance Sheet: <strong className="text-navy-900">{data.metrics.debt_to_equity != null && data.metrics.debt_to_equity < 0.3 ? "Pristine capital structure with negligible debt" : "Manageable leverage"}</strong></span>
              </li>
            </ul>

            {data.sections_summary && Object.keys(data.sections_summary).length > 0 ? (
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {Object.entries(data.sections_summary).map(([part, text]) => (
                  <div key={part} className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-[#E50914]">{part}</div>
                    <p className="mt-1 text-xs leading-relaxed text-zinc-300">{text}</p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-3 text-xs leading-relaxed text-zinc-300 bg-[#171A20] p-3 rounded-xl border border-[#282D36]">
                {data.summary}
              </p>
            )}
          </div>

          {/* Rule-Based Financial Health Checklist (5 cols) */}
          <div className="lg:col-span-5 flex flex-col justify-between rounded-xl bg-slate-50/70 p-4 border border-slate-100">
            <div>
              <div className="flex items-center justify-between border-b border-slate-200/70 pb-2">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-500">Health Assessment</span>
                <span className="rounded-md bg-blue-50 px-2 py-0.5 text-xs font-bold text-primary">
                  {passedCount} of {applicable.length} criteria met
                </span>
              </div>
              <ul className="mt-3 space-y-2 text-xs">
                {criteria.map((c, i) => (
                  <li key={c.key || i} className="flex items-center justify-between py-1 border-b border-slate-100/80 last:border-0">
                    <span className="text-slate-700">{c.label}</span>
                    <span
                      className={`inline-flex items-center gap-1 font-semibold ${
                        c.status === "met"
                          ? "text-emerald-700"
                          : c.status === "n/a"
                          ? "text-slate-400 bg-slate-100 px-1.5 py-0.5 rounded text-[10px]"
                          : "text-slate-400"
                      }`}
                    >
                      {c.status === "met" ? "✓ Met" : c.status === "n/a" ? "N/A" : "Not met"}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <p className="mt-3 text-[11px] text-slate-400">
              Rule-based criteria evaluated against financial metrics. No fabricated scores or weights.
            </p>
          </div>
        </div>

        {/* Multi-Year CAGR */}
        {data.multi_year_cagr && (
          <div className="mt-6 pt-4 border-t border-slate-100">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">Multi-Year CAGR</h3>
            <div className="grid grid-cols-2 gap-3">
              {(["revenue", "net_income"] as const).map((m) => {
                const cagr = data.multi_year_cagr?.[m];
                return (
                  <div key={m} className="rounded-xl border border-slate-100 bg-slate-50/50 p-3">
                    <span className="text-xs text-slate-500 capitalize">{m === "net_income" ? "Net Income CAGR" : "Revenue CAGR"}</span>
                    <div className="text-lg font-bold text-navy-900">{pct(cagr?.value ?? null)}</div>
                    <div className="text-[11px] text-slate-400">{fiscalYearRange(cagr?.start_year, cagr?.end_year)}</div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Historical Financial Trend Chart */}
        {(data.trend.revenue?.length ?? 0) > 0 && (
          <div className="mt-6 pt-4 border-t border-slate-100">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Revenue & Net Income Trend</h3>
            <TrendChart trend={data.trend} />
          </div>
        )}

        {/* Multi-Year Historical Comparison Table (M3-5) */}
        {data.historical_rows && data.historical_rows.length > 0 && (
          <div className="mt-6 pt-4 border-t border-[#282D36] space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wider text-zinc-400">Multi-Year Historical Comparison</h3>
              <div className="flex items-center gap-2 text-[11px]">
                {data.best_net_margin_year && (
                  <span className="rounded bg-emerald-950/50 border border-emerald-800/50 px-2 py-0.5 font-semibold text-emerald-400">
                    Best margin: FY{data.best_net_margin_year}
                  </span>
                )}
                {data.worst_net_margin_year && (
                  <span className="rounded bg-amber-950/50 border border-amber-800/50 px-2 py-0.5 font-semibold text-amber-400">
                    Lowest margin: FY{data.worst_net_margin_year}
                  </span>
                )}
              </div>
            </div>
            <div className="overflow-x-auto rounded-xl border border-[#282D36]">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#171A20] text-zinc-400">
                  <tr>
                    <th className="py-2 px-3 font-semibold">Metric</th>
                    {data.historical_rows.map((r) => (
                      <th key={r.year} className="py-2 px-3 font-semibold text-right">FY{r.year}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1F232B] text-zinc-200 font-mono">
                  <tr>
                    <td className="py-2 px-3 font-sans font-medium text-zinc-300">Revenue YoY</td>
                    {data.historical_rows.map((r) => (
                      <td key={r.year} className="py-2 px-3 text-right">{pct(r.revenue_yoy)}</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2 px-3 font-sans font-medium text-zinc-300">Net Income YoY</td>
                    {data.historical_rows.map((r) => (
                      <td key={r.year} className="py-2 px-3 text-right">{pct(r.net_income_yoy)}</td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2 px-3 font-sans font-medium text-zinc-300">Net Margin</td>
                    {data.historical_rows.map((r) => (
                      <td key={r.year} className="py-2 px-3 text-right">{pct(r.net_margin)}</td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Data Quality Observations (M3-7) */}
        {data.data_quality_issues && data.data_quality_issues.length > 0 && (
          <div className="mt-4 rounded-xl border border-amber-800/50 bg-amber-950/20 p-3">
            <span className="text-xs font-bold uppercase tracking-wider text-amber-400">Statement Data-Quality Observations</span>
            <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-amber-300">
              {data.data_quality_issues.map((iss, i) => (
                <li key={i}>{iss}</li>
              ))}
            </ul>
          </div>
        )}

        {data.model_insights && (
          <AdvisoryMlCard
            title="M3 Fundamental ML & Scoring Insights"
            items={[
              ...(data.model_insights.weighted_health_score?.score != null
                ? [{ label: "Health Score", value: `${Number(data.model_insights.weighted_health_score.score).toFixed(1)}/100` }]
                : []),
              ...(data.model_insights.anomaly_detection?.status === "computed"
                ? [
                    { label: "Peer Cohort Size", value: String(data.model_insights.anomaly_detection.cohort_size) },
                    {
                      label: "Isolation Forest",
                      value: data.model_insights.anomaly_detection.is_statistical_outlier
                        ? `Outlier (${data.model_insights.anomaly_detection.rarity_score})`
                        : `Normal (${data.model_insights.anomaly_detection.rarity_score})`,
                    },
                  ]
                : []),
            ]}
            note={data.model_insights.distress_ml?.reason}
          />
        )}

        <Limits items={limitations} />
      </div>
    </div>
  );
}

// ============================================================================
// PANEL 5: TECHNICAL ANALYSIS
// ============================================================================
export function TechnicalPanel({ data, limitations }: { data: TechnicalData; limitations: string[] }) {
  const sma20 = data.indicators.sma20 ?? null;
  const sma50 = data.indicators.sma50 ?? null;
  const sma200 = data.indicators.sma200 ?? null;
  const ema20 = data.indicators.ema20 ?? null;
  const ema50 = data.indicators.ema50 ?? null;
  const rsi = data.indicators.rsi14 ?? null;
  const macd = data.indicators.macd ?? null;
  const volatility = data.indicators.volatility ?? null;
  const condResults = data.condition_results ?? [];
  const applicableConds = condResults.filter((c) => c.status !== "unavailable");
  const upwardConds = applicableConds.filter((c) => c.direction === "upward" && c.status === "true");

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-primary shadow-xs">
              <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6" />
              </svg>
            </div>
            <div>
              <h2 className="text-lg font-bold text-navy-900">Technical Analysis</h2>
              <p className="text-xs text-slate-500">Moving averages, momentum oscillators, and trend conditions</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <CompletedBadge />
            {data.trend_label && (
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-bold text-slate-700">
                Trend: {data.trend_label}
              </span>
            )}
            <SignalPill signal={data.signal} />
          </div>
        </div>

        {/* Indicators Grid */}
        <div className="mt-5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">Key Indicators</h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">SMA (20)</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{num(sma20)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">EMA (20)</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{num(ema20)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">SMA (50)</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{num(sma50)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">EMA (50)</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{num(ema50)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">SMA (200)</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{num(sma200)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">RSI (14)</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{num(rsi)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">MACD</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{num(macd)}</div>
            </div>
            <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
              <span className="text-xs text-slate-500">Volatility</span>
              <div className="mt-1 text-lg font-bold text-navy-900">{pct(volatility)}</div>
            </div>
          </div>
        </div>

        {/* Historical Returns */}
        {(data.indicators.return_1m != null || data.indicators.return_3m != null) && (
          <div className="mt-5 pt-4 border-t border-slate-100">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">Historical Returns</h3>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ["1M Return", data.indicators.return_1m],
                ["3M Return", data.indicators.return_3m],
                ["6M Return", data.indicators.return_6m],
                ["1Y Return", data.indicators.return_1y],
              ].map(([lbl, val]) => (
                <div key={lbl as string} className="rounded-xl border border-slate-100 bg-slate-50/50 p-3">
                  <span className="text-xs text-slate-500">{lbl}</span>
                  <div className={`text-base font-bold ${val == null ? "text-slate-500" : (val as number) >= 0 ? "text-emerald-700" : "text-red-700"}`}>
                    {pct(val as number)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Technical Insight Callout Box */}
        <div className="mt-6 rounded-xl border border-[#282D36] bg-[#171A20] p-4 space-y-3">
          <div className="flex items-start gap-2.5">
            <span className="text-[#E50914] font-bold text-sm">◆</span>
            <div className="flex-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-xs font-bold uppercase tracking-wider text-white">Technical Insight</h4>
                {applicableConds.length > 0 && (
                  <span className="rounded-full bg-[#111318] px-2.5 py-0.5 text-[11px] font-semibold text-zinc-200 border border-[#282D36]">
                    {upwardConds.length} of {applicableConds.length} conditions point upward
                  </span>
                )}
              </div>
              {data.sections_summary && Object.keys(data.sections_summary).length > 0 ? (
                <div className="mt-2 grid gap-2 sm:grid-cols-2">
                  {Object.entries(data.sections_summary).map(([part, text]) => (
                    <div key={part} className="rounded-lg border border-[#282D36] bg-[#111318] p-3">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-[#E50914]">{part}</div>
                      <p className="mt-1 text-xs text-zinc-300">{text}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-1 text-sm font-medium text-zinc-200">{data.summary}</p>
              )}
              {condResults.length > 0 ? (
                <ul className="mt-3 grid gap-1.5 sm:grid-cols-2">
                  {condResults.map((c) => (
                    <li key={c.id} className="flex items-center justify-between rounded-lg bg-[#111318] px-3 py-2 text-xs text-zinc-200 border border-[#282D36]">
                      <span className="truncate pr-2">{c.label}</span>
                      <span className={`shrink-0 rounded px-2 py-0.5 text-[11px] font-bold ${
                        c.status === "true"
                          ? "bg-emerald-950/50 text-emerald-400 border border-emerald-800/50"
                          : c.status === "false"
                          ? "bg-zinc-900 text-zinc-400 border border-zinc-700/60"
                          : "bg-amber-950/50 text-amber-400 border border-amber-800/50"
                      }`}>
                        {c.status === "true" ? "True" : c.status === "false" ? "False" : "N/A"}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : data.conditions.length > 0 && (
                <ul className="mt-2 space-y-1">
                  {data.conditions.map((c, i) => (
                    <li key={i} className="flex items-center gap-2 text-xs text-zinc-300">
                      <span className="h-1.5 w-1.5 rounded-full bg-[#E50914]" />
                      <span>{c}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
          <p className="text-[11px] text-zinc-400">
            {data.disclaimer || "Technical indicators describe historical market conditions and are not predictions."}
          </p>
        </div>

        {data.model_insights?.status === "computed" && (
          <AdvisoryMlCard
            title="M4 Technical ML Insights"
            items={[
              {
                label: "Completed-Window Regime",
                value: String(data.model_insights.regime_classification?.regime ?? "—"),
              },
              {
                label: "Ridge 20D Projection",
                value: `${data.model_insights.ridge_projection_20d?.projected_price ?? "—"} (${
                  Number(data.model_insights.ridge_projection_20d?.projected_change_pct ?? 0) >= 0 ? "+" : ""
                }${data.model_insights.ridge_projection_20d?.projected_change_pct ?? 0}%)`,
              },
              {
                label: "Annualized Volatility",
                value: `${data.model_insights.ridge_projection_20d?.annualized_vol_pct ?? "—"}%`,
              },
            ]}
            note={data.model_insights.regime_classification?.benchmark_ref}
          />
        )}

        <Limits items={limitations} />
      </div>
    </div>
  );
}

// ============================================================================
// PANEL 6: NEWS & SENTIMENT
// ============================================================================
export function NewsPanel({ data, limitations }: { data: NewsData; limitations: string[] }) {
  const positiveCount = data.items.filter((i) => i.sentiment === "positive").length;
  const neutralCount = data.items.filter((i) => i.sentiment === "neutral").length;
  const negativeCount = data.items.filter((i) => i.sentiment === "negative").length;
  const total = Math.max(1, data.items.length);
  const positivePct = Math.round((positiveCount / total) * 100);

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-primary shadow-xs">
              <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z" />
              </svg>
            </div>
            <div>
              <h2 className="text-lg font-bold text-navy-900">News & Sentiment</h2>
              <p className="text-xs text-slate-500">Publisher headline monitoring and event-driven sentiment analysis</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <CompletedBadge />
            <SignalPill signal={data.signal} />
          </div>
        </div>

        {/* Sentiment Meter (Matching Panel 6) */}
        <div className="mt-5 grid gap-6 lg:grid-cols-12 items-center rounded-xl bg-slate-50/70 p-5 border border-slate-100">
          <div className="lg:col-span-4 flex items-center justify-center gap-4">
            <div className="relative flex h-24 w-24 items-center justify-center">
              <svg className="h-full w-full -rotate-90" viewBox="0 0 100 100">
                <circle cx="50" cy="50" r="38" className="stroke-slate-200" strokeWidth="9" fill="transparent" />
                <circle
                  cx="50"
                  cy="50"
                  r="38"
                  className="stroke-emerald-500 transition-all duration-1000"
                  strokeWidth="9"
                  strokeDasharray={`${(positivePct / 100) * 238.7} 238.7`}
                  strokeLinecap="round"
                  fill="transparent"
                />
              </svg>
              <div className="absolute flex flex-col items-center justify-center text-center">
                <span className="text-xl font-black text-navy-900">{positivePct}%</span>
                <span className="text-[9px] font-bold text-slate-400 uppercase">Positive</span>
              </div>
            </div>
            <div>
              <div className="text-sm font-bold text-navy-900">Sentiment Score</div>
              <div className="text-xs text-slate-500">{positiveCount} Positive · {neutralCount} Neutral · {negativeCount} Negative</div>
            </div>
          </div>

          <div className="lg:col-span-8">
            <p className="text-xs leading-relaxed text-slate-700">{data.summary}</p>
            {/* Distribution Bar */}
            <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-slate-200 flex">
              <div style={{ width: `${(positiveCount / total) * 100}%` }} className="bg-emerald-500" title="Positive" />
              <div style={{ width: `${(neutralCount / total) * 100}%` }} className="bg-slate-400" title="Neutral" />
              <div style={{ width: `${(negativeCount / total) * 100}%` }} className="bg-red-500" title="Negative" />
            </div>
          </div>
        </div>

        {/* Latest News Items List (Matching Panel 6) */}
        <div className="mt-6 space-y-3">
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Latest Articles</h3>
          {data.items.length === 0 ? (
            <p className="text-xs text-slate-400 py-4">No recent articles found.</p>
          ) : (
            <div className="space-y-2.5">
              {data.items.map((n, i) => {
                const isPos = n.sentiment === "positive";
                const isNeg = n.sentiment === "negative";
                return (
                  <div
                    key={i}
                    className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-xl border border-slate-100 bg-white p-3.5 shadow-2xs hover:border-slate-200 transition"
                  >
                    <div className="flex items-start gap-3">
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-primary text-xs font-bold uppercase">
                        {n.event_type ? n.event_type.slice(0, 3) : "NEWS"}
                      </div>
                      <div>
                        <a
                          href={n.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-sm font-bold text-navy-900 hover:text-primary transition line-clamp-2"
                        >
                          {n.title}
                        </a>
                        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                          <span>{shortDate(n.published_at)}</span>
                          {n.publisher && (
                            <>
                              <span>·</span>
                              <span>{n.publisher}</span>
                            </>
                          )}
                          {n.source_tier && (
                            <>
                              <span>·</span>
                              <span className={n.source_tier === "official" ? "font-semibold text-emerald-700" : ""}>
                                {n.source_tier === "official" ? "Official" : "Secondary"}
                              </span>
                            </>
                          )}
                          {n.event_type && (
                            <>
                              <span>·</span>
                              <span className="capitalize">{n.event_type.replace(/_/g, " ")}</span>
                            </>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="shrink-0">
                      <span
                        className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-bold capitalize ${
                          isPos
                            ? "bg-emerald-50 text-emerald-700"
                            : isNeg
                            ? "bg-red-50 text-red-700"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {n.sentiment}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {data.model_insights?.status === "computed" && (
          <AdvisoryMlCard
            title="M5 News Sentiment ML (Multinomial NB)"
            items={[
              { label: "ML Signal", value: String(data.model_insights.ml_signal ?? "—").toUpperCase() },
              {
                label: "ML Counts (+ / 0 / -)",
                value: `${data.model_insights.counts?.positive ?? 0} / ${data.model_insights.counts?.neutral ?? 0} / ${data.model_insights.counts?.negative ?? 0}`,
              },
              {
                label: "Baseline Agreement",
                value: data.model_insights.agreement_with_baseline_pct != null
                  ? `${data.model_insights.agreement_with_baseline_pct}%`
                  : "—",
              },
            ]}
            note={data.model_insights.benchmark_ref}
          />
        )}

        <Limits items={limitations} />
      </div>
    </div>
  );
}

// ============================================================================
// PANEL 7: RISK ANALYSIS
// ============================================================================
export function RiskPanel({ data, limitations }: { data: RiskData; limitations: string[] }) {
  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-primary shadow-xs">
              <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            </div>
            <div>
              <h2 className="text-lg font-bold text-navy-900">Risk Analysis</h2>
              <p className="text-xs text-slate-500">Historical volatility, drawdown, and scenario analysis</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <CompletedBadge />
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
              {data.risks.length} Risk Flag{data.risks.length === 1 ? "" : "s"}
            </span>
          </div>
        </div>

        {/* Two Columns: Risk Metrics & Risk Factors */}
        <div className="mt-5 grid gap-6 lg:grid-cols-2">
          {/* Left: Risk Metrics */}
          <div className="space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Risk Metrics</h3>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
                <span className="text-xs text-slate-500">Annualized Volatility</span>
                <div className="mt-1 text-xl font-bold text-navy-900">{pct(data.volatility_annualized)}</div>
                <span className="text-[10px] text-slate-400">2-year lookback</span>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
                <span className="text-xs text-slate-500">Max Historical Drawdown</span>
                <div className="mt-1 text-xl font-bold text-red-700">{pct(data.max_drawdown)}</div>
                <span className="text-[10px] text-slate-400">Peak-to-trough decline</span>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
                <span className="text-xs text-slate-500">Risk Flags</span>
                <div className="mt-1 text-xl font-bold text-navy-900">{data.risks.length}</div>
                <span className="text-[10px] text-slate-400">Sector & leverage checks</span>
              </div>
              <div className="rounded-xl border border-slate-100 bg-slate-50/50 p-3.5">
                <span className="text-xs text-slate-500">Scenarios Evaluated</span>
                <div className="mt-1 text-xl font-bold text-navy-900">{data.scenarios.length}</div>
                <span className="text-[10px] text-slate-400">Stress scenarios</span>
              </div>
            </div>
          </div>

          {/* Right: Risk Factors */}
          <div className="space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Identified Risk Factors</h3>
            {data.risks.length > 0 ? (
              <div className="space-y-2">
                {data.risks.map((r, i) => (
                  <div key={i} className="flex items-start gap-2.5 rounded-xl border border-amber-100 bg-amber-50/40 p-3 text-xs text-slate-800">
                    <span className="text-amber-500 shrink-0">⚠️</span>
                    <span className="font-medium leading-relaxed">{r}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-400 py-4">No critical risk flags triggered.</p>
            )}
          </div>
        </div>

        {/* Stress Scenarios if present */}
        {data.scenarios.length > 0 && (
          <div className="mt-5 space-y-2 pt-4 border-t border-slate-100">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">Stress Scenarios</h3>
            <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">
              {data.scenarios.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Risk Assessment Box */}
        <div className="mt-6 rounded-xl border border-slate-200 bg-slate-50/80 p-4">
          <div className="flex items-start gap-2.5">
            <span className="text-slate-600 font-bold text-base shrink-0">ℹ️</span>
            <div>
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">Risk Assessment</h4>
              <p className="mt-1 text-sm text-slate-700">
                {data.summary || "Historical volatility and drawdown calculated on settled daily sessions. Not a forward guarantee."}
              </p>
            </div>
          </div>
        </div>

        {/* Alternative Scenarios */}
        {data.scenarios.length > 0 && (
          <div className="mt-6 pt-4 border-t border-slate-100">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">Scenario Analysis</h3>
            <ul className="space-y-1.5 text-xs text-slate-700">
              {data.scenarios.map((s, i) => (
                <li key={i} className="flex items-start gap-2">
                  <span className="text-primary font-bold">•</span>
                  <span>{s}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {data.model_insights?.status === "computed" && (
          <AdvisoryMlCard
            title="M6 Tail-Risk Anomaly Insights"
            items={[
              {
                label: "20D Window Anomaly",
                value: data.model_insights.tail_anomaly?.is_tail_outlier
                  ? `Outlier (${data.model_insights.tail_anomaly?.tail_anomaly_score})`
                  : `Normal (${data.model_insights.tail_anomaly?.tail_anomaly_score})`,
              },
              {
                label: "95% Daily Tail Loss",
                value: `${data.model_insights.tail_anomaly?.historical_tail_loss_95_daily_pct ?? "—"}%`,
              },
              {
                label: "Windows Evaluated",
                value: String(data.model_insights.tail_anomaly?.window_count ?? "—"),
              },
            ]}
            note={data.model_insights.credit_default_ml?.benchmark_ref}
          />
        )}

        <Limits items={limitations} />
      </div>
    </div>
  );
}

// ============================================================================
// CLAIMS LEDGER / EVIDENCE TABLE
// ============================================================================
export function ClaimsTable({ claims }: { claims: Claim[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
      <table className="w-full text-sm">
        <thead className="bg-slate-50 text-left text-xs font-bold uppercase tracking-wider text-slate-500 border-b border-slate-100">
          <tr>
            <th className="px-4 py-3">ID</th>
            <th>Type</th>
            <th>Claim</th>
            <th>Verified Status</th>
            <th className="pr-4">Evidence</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {claims.map((c) => (
            <tr key={c.claim_id} className="hover:bg-slate-50/60 transition align-top">
              <td className="px-4 py-3 font-mono text-xs font-semibold text-slate-500">{c.claim_id.slice(0, 8)}</td>
              <td className="py-3"><ClaimTag type={c.type} /></td>
              <td className="py-3 pr-4 font-medium text-slate-800">{c.text}</td>
              <td className="py-3">
                {c.verified ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-700">
                    <span>✓</span>
                    <span>verified</span>
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-xs font-bold text-red-700" title={c.note ?? ""}>
                    <span>✗</span>
                    <span>blocked</span>
                  </span>
                )}
              </td>
              <td className="py-3 pr-4">
                <details className="group">
                  <summary className="cursor-pointer text-xs font-semibold text-primary hover:underline">
                    View payload
                  </summary>
                  <pre className="mt-1.5 max-w-sm overflow-x-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-2.5 text-[11px] border border-slate-100 text-slate-600">
                    {JSON.stringify(c.evidence, null, 2).slice(0, 1000)}
                  </pre>
                </details>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
