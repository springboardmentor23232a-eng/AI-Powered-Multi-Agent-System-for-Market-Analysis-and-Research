import React from 'react';
import { ShieldAlert, AlertTriangle, GitCompare, Compass, Info } from 'lucide-react';

export default function RiskPanel({ risk }) {
  if (!risk) return null;

  const metrics = risk.risk_metrics || {};
  const factors = risk.risk_factors || [];
  const conflicts = risk.conflicting_findings || [];
  const scenarios = risk.alternative_scenarios || [];
  const rating = risk.overall_risk_rating || risk.overall_risk_level || 'Moderate';
  const limitations = risk.missing_or_outdated_info || risk.limitations || risk.uncertainty_and_limitations || [];
  const ratingClass =
    rating === 'Low'
      ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
      : rating === 'High'
      ? 'bg-rose-50 text-rose-800 border-rose-200'
      : 'bg-amber-50 text-amber-800 border-amber-200';

  return (
    <div className="space-y-6">
      <div className="glass-panel p-6 rounded-3xl space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#E4E1D8]">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-display text-base font-bold text-slate-900">Risk Analysis Agent Assessment</h3>
              <p className="text-xs font-mono text-slate-500">
                Volatility, drawdown, Value-at-Risk & cross-agent conflict detection
              </p>
            </div>
          </div>

          <span className={`text-xs font-mono font-bold px-3.5 py-1.5 rounded-full border ${ratingClass}`}>
            RISK: {rating.toUpperCase()}
          </span>
        </div>

        <p className="text-sm text-slate-700 leading-relaxed">{risk.explanation}</p>
      </div>

      {/* Quantitative Risk Metrics */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
        <div className="glass-card p-4 rounded-2xl">
          <span className="text-[10px] font-mono text-slate-500 uppercase block">Annual Volatility</span>
          <span className="font-mono text-lg font-extrabold text-slate-900">
            {metrics.annualized_volatility_pct !== null && metrics.annualized_volatility_pct !== undefined
              ? `${metrics.annualized_volatility_pct}%`
              : 'N/A'}
          </span>
        </div>
        <div className="glass-card p-4 rounded-2xl">
          <span className="text-[10px] font-mono text-slate-500 uppercase block">Max Drawdown</span>
          <span className="font-mono text-lg font-extrabold text-rose-700">
            {metrics.max_drawdown_pct !== null && metrics.max_drawdown_pct !== undefined
              ? `${metrics.max_drawdown_pct}%`
              : 'N/A'}
          </span>
        </div>
        <div className="glass-card p-4 rounded-2xl">
          <span className="text-[10px] font-mono text-slate-500 uppercase block">Daily VaR (95%)</span>
          <span className="font-mono text-lg font-extrabold text-amber-700">
            {metrics.daily_var_95_pct !== null && metrics.daily_var_95_pct !== undefined
              ? `${metrics.daily_var_95_pct}%`
              : 'N/A'}
          </span>
        </div>
        <div className="glass-card p-4 rounded-2xl">
          <span className="text-[10px] font-mono text-slate-500 uppercase block">Return / Vol Ratio</span>
          <span className="font-mono text-lg font-extrabold text-[#0A624C]">
            {metrics.annualized_sharpe_proxy !== null && metrics.annualized_sharpe_proxy !== undefined
              ? metrics.annualized_sharpe_proxy
              : 'N/A'}
          </span>
        </div>
        <div className="glass-card p-4 rounded-2xl">
          <span className="text-[10px] font-mono text-slate-500 uppercase block">Beta</span>
          <span className="font-mono text-lg font-extrabold text-[#1E3A5F]">
            {metrics.beta !== null && metrics.beta !== undefined ? Number(metrics.beta).toFixed(2) : 'N/A'}
          </span>
        </div>
      </div>

      {/* Risk Factors */}
      <div className="glass-panel p-6 rounded-3xl space-y-4">
        <h4 className="font-display text-base font-bold text-slate-900 pb-2 border-b border-[#E4E1D8]">
          Identified Financial, Market & Sector Risks
        </h4>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {factors.map((f, idx) => {
            const sevClass =
              f.severity === 'High'
                ? 'bg-rose-50 text-rose-800 border-rose-200'
                : f.severity === 'Moderate'
                ? 'bg-amber-50 text-amber-800 border-amber-200'
                : 'bg-emerald-50 text-emerald-800 border-emerald-200';
            return (
              <div key={idx} className="p-4 rounded-2xl bg-[#FAF9F5] border border-[#E4E1D8] flex items-start justify-between gap-3">
                <div className="space-y-1">
                  <span className="text-xs font-bold text-slate-900">{f.category}</span>
                  <p className="text-xs text-slate-600 leading-relaxed">{f.detail}</p>
                </div>
                <span className={`text-[10px] font-mono font-bold px-2.5 py-0.5 rounded-full border flex-shrink-0 ${sevClass}`}>
                  {f.severity.toUpperCase()}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Conflicting Findings */}
      <div className="glass-panel p-6 rounded-3xl space-y-3">
        <h4 className="font-display text-base font-bold text-slate-900 flex items-center gap-2 pb-2 border-b border-[#E4E1D8]">
          <GitCompare className="w-5 h-5 text-amber-600" />
          Cross-Agent Conflicting Findings
        </h4>
        {conflicts.length === 0 ? (
          <p className="text-xs text-slate-600">No major cross-agent contradictions detected across Fundamental, Technical, and News signals.</p>
        ) : (
          <div className="space-y-2">
            {conflicts.map((c, idx) => {
              const isObj = c && typeof c === 'object';
              return (
                <div key={idx} className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 text-amber-700 flex-shrink-0 mt-0.5" />
                  <div className="space-y-0.5">
                    {isObj ? (
                      <>
                        <div className="font-bold text-amber-950 flex items-center gap-2">
                          <span>{c.title}</span>
                          {c.severity && (
                            <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-amber-100 border border-amber-300">
                              {c.severity}
                            </span>
                          )}
                        </div>
                        <p>{c.description}</p>
                      </>
                    ) : (
                      <span>{c}</span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Alternative Scenarios */}
      <div className="glass-panel p-6 rounded-3xl space-y-4">
        <h4 className="font-display text-base font-bold text-slate-900 flex items-center gap-2 pb-2 border-b border-[#E4E1D8]">
          <Compass className="w-5 h-5 text-[#0A624C]" />
          Scenario Analysis
        </h4>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {scenarios.map((s) => (
            <div key={s.scenario} className="p-4 rounded-2xl bg-[#FAF9F5] border border-[#E4E1D8] space-y-2">
              <span className="text-xs font-mono font-bold text-[#0A624C] uppercase">{s.scenario}</span>
              <p className="text-xs font-semibold text-slate-900">{s.assumption}</p>
              <p className="text-xs text-slate-600">{s.implication}</p>
            </div>
          ))}
        </div>
      </div>

      {limitations.length > 0 && (
        <div className="p-5 rounded-3xl bg-[#FAF9F5] border border-[#E4E1D8] space-y-2">
          <div className="text-xs font-mono font-bold text-slate-700 uppercase">Uncertainty & Data Limitations</div>
          {limitations.map((l, i) => (
            <p key={i} className="text-xs text-slate-600 flex items-start gap-2">
              <Info className="w-3.5 h-3.5 text-slate-400 flex-shrink-0 mt-0.5" />
              <span>{l}</span>
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

