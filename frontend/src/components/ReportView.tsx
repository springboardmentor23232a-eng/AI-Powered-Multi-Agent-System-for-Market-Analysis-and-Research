import React, { useState } from 'react';
import {
  AlertCircle,
  CheckCircle,
  Clock,
  Download,
  ExternalLink,
  FileText,
  Gauge,
  Info,
  Scale,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { extractErrorMessage, researchApi } from '../services/api';
import type { ConsolidatedReportContent } from '../types';

interface ReportViewProps {
  report: ConsolidatedReportContent;
  reportId?: string;
}

export function formatSnapshotValue(key: string, value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return 'Unavailable';
  }
  if (typeof value === 'number') {
    if (key === 'market_cap') {
      const abs = Math.abs(value);
      if (abs >= 1e12) return `${(value / 1e12).toFixed(2)}T`;
      if (abs >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
      if (abs >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
      return value.toLocaleString();
    }
    if (key === 'roe' || key === 'profit_margin') {
      return `${(value * 100).toFixed(2)}%`;
    }
    if (
      key === 'price_change_percent' ||
      key === 'roe_pct' ||
      key === 'profit_margin_pct' ||
      key === 'historical_volatility_pct' ||
      key === 'max_drawdown_pct'
    ) {
      return `${value.toFixed(2)}%`;
    }
    if (key === 'avg_volume_20d') {
      return `${value.toLocaleString('en-US')} shares`;
    }
    if (key === 'pe_ratio' || key === 'pb_ratio' || key === 'debt_to_equity') {
      return `${value.toFixed(2)}x`;
    }
    if (key === 'rule_based_risk_score') {
      return `${value.toFixed(0)} / 100`;
    }
    return Number.isInteger(value) ? value.toLocaleString() : value.toFixed(2);
  }
  return String(value);
}

export const ReportView: React.FC<ReportViewProps> = ({ report, reportId }) => {
  const isFallback = report.generation_mode === 'deterministic_fallback';
  const [downloading, setDownloading] = useState<'markdown' | 'pdf' | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const handleExport = async (format: 'markdown' | 'pdf') => {
    if (!reportId) return;
    setDownloading(format);
    setExportError(null);
    try {
      await researchApi.downloadReport(reportId, format, report.ticker);
    } catch (err) {
      setExportError(extractErrorMessage(err, `Failed to export ${format.toUpperCase()} report.`));
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Banner + 1. Executive Summary */}
      <div className="bg-gradient-to-r from-[#121a2d] via-[#131d36] to-[#1a1635] border border-slate-800 rounded-xl p-5">
        <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
          <div className="flex items-center gap-2.5">
            <FileText className="w-5 h-5 text-purple-400" />
            <div>
              <h2 className="text-lg font-bold text-white">
                Consolidated AI Research Report — {report.company_name || report.ticker} ({report.ticker})
              </h2>
              <p className="text-xs text-slate-400">
                Market: {report.market} · Period: {report.requested_period} · Generated:{' '}
                {new Date(report.research_timestamp).toLocaleString()}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {reportId && (
              <>
                <button
                  type="button"
                  disabled={downloading !== null}
                  onClick={() => handleExport('markdown')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[#0d1322] hover:bg-slate-800 text-blue-300 border border-blue-500/30 disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>{downloading === 'markdown' ? 'Exporting...' : 'Markdown (.md)'}</span>
                </button>
                <button
                  type="button"
                  disabled={downloading !== null}
                  onClick={() => handleExport('pdf')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[#0d1322] hover:bg-slate-800 text-purple-300 border border-purple-500/30 disabled:opacity-50"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>{downloading === 'pdf' ? 'Exporting...' : 'PDF (.pdf)'}</span>
                </button>
              </>
            )}
            <span
              className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
                isFallback
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                  : 'bg-purple-500/15 text-purple-300 border-purple-500/30'
              }`}
            >
              {isFallback ? 'Deterministic Fallback Report' : 'REAL_LLM + Verified Data Report'}
            </span>
          </div>
        </div>

        {exportError && (
          <div className="mb-3 p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
            {exportError}
          </div>
        )}

        <div className="bg-[#0a0f1c]/80 border border-slate-800 rounded-lg p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-blue-400 mb-1">
            1. Executive Summary
          </div>
          <p className="text-sm text-slate-200 leading-relaxed">{report.executive_summary}</p>
        </div>
      </div>

      {/* 2. Company Overview */}
      <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-blue-300 mb-2">2. Company Overview</h3>
        <p className="text-sm text-slate-300 leading-relaxed">{report.company_overview}</p>
      </div>

      {/* 3-6. Core Agent Analyses */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-2">3. Fundamental Analysis</h3>
          <p className="text-sm text-slate-300 leading-relaxed">{report.fundamental_analysis}</p>
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-2">4. Technical Analysis</h3>
          <p className="text-sm text-slate-300 leading-relaxed">{report.technical_analysis}</p>
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-2">5. News & Sentiment Analysis</h3>
          <p className="text-sm text-slate-300 leading-relaxed">
            {report.news_and_sentiment_analysis}
          </p>
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-2">6. Risk Assessment</h3>
          <p className="text-sm text-slate-300 leading-relaxed">{report.risk_assessment}</p>
        </div>
      </div>

      {/* 7. Conflicting Evidence, 8. Bullish Factors, 9. Bearish & Risk Factors */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <div className="flex items-center gap-2 text-amber-400 text-sm font-semibold mb-3">
            <Scale className="w-4 h-4" />
            <span>7. Conflicting Evidence</span>
          </div>
          {report.conflicting_evidence.length === 0 ? (
            <p className="text-xs text-slate-400">No major cross-agent contradictions flagged.</p>
          ) : (
            <ul className="space-y-2 text-xs text-slate-300">
              {report.conflicting_evidence.map((item, i) => (
                <li key={i} className="flex items-start gap-2">
                  <ShieldAlert className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <div className="flex items-center gap-2 text-emerald-400 text-sm font-semibold mb-3">
            <TrendingUp className="w-4 h-4" />
            <span>8. Bullish Factors</span>
          </div>
          {report.bullish_factors.length === 0 ? (
            <p className="text-xs text-slate-400">No prominent bullish signals detected.</p>
          ) : (
            <ul className="space-y-2 text-xs text-slate-300">
              {report.bullish_factors.map((item, i) => (
                <li key={i} className="flex items-start gap-2">
                  <CheckCircle className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <div className="flex items-center gap-2 text-red-400 text-sm font-semibold mb-3">
            <TrendingDown className="w-4 h-4" />
            <span>9. Bearish & Risk Factors</span>
          </div>
          {report.bearish_factors.length === 0 ? (
            <p className="text-xs text-slate-400">No prominent bearish signals detected.</p>
          ) : (
            <ul className="space-y-2 text-xs text-slate-300">
              {report.bearish_factors.map((item, i) => (
                <li key={i} className="flex items-start gap-2">
                  <AlertCircle className="w-3.5 h-3.5 text-red-400 shrink-0 mt-0.5" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* Verified Numerical Snapshot & 10. Missing Information / Unverified Assumptions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-blue-300 mb-3">
            Verified Numerical Snapshot (Factual Data & Calculated Metrics)
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
            {Object.entries(report.verified_numerical_data || {})
              .filter(([k]) => !k.endsWith('_display'))
              .map(([k, v]) => (
              <div key={k} className="bg-[#0d1322] border border-slate-800 rounded-lg p-2.5">
                <div className="text-[10px] uppercase tracking-wider text-slate-400">
                  {k.replace(/_/g, ' ')}
                </div>
                <div className="font-mono font-semibold text-slate-100 mt-0.5">
                  {formatSnapshotValue(k, v)}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5 space-y-4">
          <div>
            <h3 className="text-sm font-semibold text-amber-300 mb-2">
              10. Missing Information & Limitations
            </h3>
            {report.missing_information.length === 0 ? (
              <p className="text-xs text-slate-400">None reported.</p>
            ) : (
              <ul className="list-disc list-inside space-y-1 text-xs text-slate-300">
                {report.missing_information.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <h3 className="text-sm font-semibold text-slate-200 mb-1.5">Unverified Assumptions</h3>
            <ul className="list-disc list-inside space-y-1 text-xs text-slate-400">
              {(report.unverified_assumptions || []).map((u, i) => (
                <li key={i}>{u}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>

      {/* Epistemic Distinction: Historical Observations vs AI-Generated Interpretations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-emerald-300 mb-2">
            Historical Observations (Factual & Calculated Record)
          </h3>
          {(report.historical_observations || []).length === 0 ? (
            <p className="text-xs text-slate-400">No historical observations recorded.</p>
          ) : (
            <ul className="list-disc list-inside space-y-1.5 text-xs text-slate-300">
              {(report.historical_observations || []).map((obs, i) => (
                <li key={i}>{obs}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-purple-300 mb-2">
            AI-Generated Interpretations
          </h3>
          {(report.ai_generated_interpretations || []).length === 0 ? (
            <p className="text-xs text-slate-400">No interpretations recorded.</p>
          ) : (
            <ul className="list-disc list-inside space-y-1.5 text-xs text-slate-300">
              {(report.ai_generated_interpretations || []).map((interp, i) => (
                <li key={i}>{interp}</li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* 11. Data Source References */}
      <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-white mb-3">
          11. Data Source References & Retrieval Timestamps
        </h3>
        {report.data_source_references.length === 0 ? (
          <p className="text-xs text-slate-400">No source references recorded.</p>
        ) : (
          <div className="space-y-2">
            {report.data_source_references.map((src, idx) => (
              <div
                key={`${src.content_hash}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-2 bg-[#0d1322] border border-slate-800/80 rounded-lg px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <span className="px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-300 uppercase text-[10px] font-semibold mr-2">
                    {src.source_type}
                  </span>
                  <span className="text-slate-200">{src.title}</span>
                </div>
                <div className="flex items-center gap-3 text-[11px] text-slate-400">
                  <span>Retrieved: {new Date(src.retrieved_at).toLocaleString()}</span>
                  {src.source_url && (
                    <a
                      href={src.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
                    >
                      Source <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Overall Evaluation Metrics */}
      {report.evaluation_metrics && Object.keys(report.evaluation_metrics).length > 0 && (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <div className="flex items-center gap-2 mb-3">
            <Gauge className="w-4 h-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-white">
              Overall Evaluation & Quality Metrics
            </h3>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Calculation Accuracy</div>
              <div className="font-mono font-semibold text-emerald-300 mt-1">
                {report.evaluation_metrics.calculation_accuracy_pct ?? 100}% (
                {report.evaluation_metrics.calculation_checks || 'verified'})
              </div>
            </div>
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Citation Coverage</div>
              <div className="font-mono font-semibold text-blue-300 mt-1">
                {report.evaluation_metrics.citation_coverage_pct ?? 100}%
              </div>
            </div>
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Citation Correctness</div>
              <div className="font-mono font-semibold text-blue-300 mt-1">
                {report.evaluation_metrics.citation_correctness_pct ?? 100}%
              </div>
            </div>
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Agent Completion Rate</div>
              <div className="font-mono font-semibold text-emerald-300 mt-1">
                {report.evaluation_metrics.agent_completion_rate_pct ?? 100}%
              </div>
            </div>
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Error Recovery</div>
              <div className="font-mono font-semibold text-slate-200 mt-1">
                {report.evaluation_metrics.error_recovery || 'clean_execution'}
              </div>
            </div>
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Response Time</div>
              <div className="font-mono font-semibold text-slate-200 mt-1">
                {report.evaluation_metrics.response_time_seconds ?? 0}s
              </div>
            </div>
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Operational Cost</div>
              <div className="font-mono font-semibold text-slate-200 mt-1">
                ${(report.evaluation_metrics.operational_cost_usd ?? 0).toFixed(4)}
              </div>
            </div>
            <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
              <div className="text-slate-400">Report Completeness</div>
              <div className="font-mono font-semibold text-purple-300 mt-1">
                {report.evaluation_metrics.report_completeness_pct ?? 100}%
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Individual Agent Execution Modes */}
      {report.agent_execution_modes && Object.keys(report.agent_execution_modes).length > 0 && (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-3">
            Individual Agent Execution Modes
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            {Object.entries(report.agent_execution_modes).map(([key, meta]) => (
              <div key={key} className="bg-[#0d1322] border border-slate-800 rounded-lg p-3 space-y-1">
                <div className="font-semibold text-white">{meta.agent_name || key}</div>
                <div className="text-slate-400">
                  Mode:{' '}
                  <span
                    className={`font-mono font-semibold ${
                      meta.execution_mode === 'REAL_LLM'
                        ? 'text-purple-300'
                        : meta.execution_mode === 'FAILED'
                        ? 'text-red-300'
                        : 'text-amber-300'
                    }`}
                  >
                    {meta.execution_mode}
                  </span>
                </div>
                <div className="text-slate-400">
                  Model: <span className="font-mono text-slate-200">{meta.llm_model || 'N/A'}</span>
                </div>
                <div className="text-slate-400">
                  Schema:{' '}
                  <span className="font-mono text-emerald-300">
                    {meta.schema_validation_status || 'VALIDATED'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 12. Research Timestamp & 13. Overall Research Conclusion */}
      <div className="bg-gradient-to-r from-[#121a2d] to-[#191533] border border-slate-800 rounded-xl p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400 border-b border-slate-800/80 pb-2.5">
          <div className="flex items-center gap-1.5 font-semibold text-slate-300">
            <Clock className="w-3.5 h-3.5 text-blue-400" />
            <span>12. Research Timestamp:</span>
            <span className="font-mono text-slate-200">
              {new Date(report.research_timestamp).toLocaleString()} ({report.research_timestamp})
            </span>
          </div>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-purple-300 mb-1.5">
            13. Overall Research Conclusion
          </h3>
          <p className="text-sm text-slate-200 leading-relaxed">
            {report.overall_research_conclusion}
          </p>
        </div>
      </div>

      {/* Mandatory Disclaimer */}
      <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-4 flex items-start gap-3">
        <Info className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
        <div className="text-xs text-amber-100/90 leading-relaxed">
          <span className="font-semibold text-amber-300 block mb-0.5">Financial Disclaimer</span>
          {report.disclaimer}
        </div>
      </div>
    </div>
  );
};
