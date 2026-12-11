import React from 'react';
import { Cpu, RefreshCw, ShieldAlert, Info, BarChart3 } from 'lucide-react';
import Spinner from '../../../components/ui/Spinner';
import AlertBanner from '../../../components/ui/AlertBanner';
import PDFExportButton from '../../../components/ui/PDFExportButton';
import MLPredictionCard from './MLPredictionCard';
import ActualVsPredictedPriceChart from './ActualVsPredictedPriceChart';

const ML_PERIOD_OPTIONS = [
  { value: '1y', label: '1Y' },
  { value: '2y', label: '2Y (Recommended)' },
  { value: '5y', label: '5Y (Deep)' },
  { value: 'max', label: 'MAX' },
];

export default function MLAnalysisPanel({
  data,
  priceForecastData = null,
  currency = 'USD',
  loading = false,
  error = null,
  ticker = '',
  mlPeriod = '2y',
  onMlPeriodChange,
  onRefresh,
}) {
  const tasks = data?.tasks || {};
  const conditions = data?.conditions;

  return (
    <div className="space-y-6">
      {/* ML Control Header */}
      <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <Cpu className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-white tracking-tight flex items-center gap-2">
                <span>Module 4 Machine Learning Layer</span>
                {ticker && (
                  <span className="text-xs font-mono px-2 py-0.5 rounded bg-white/[0.05] text-cyan-300 border border-white/[0.08]">
                    {ticker} • {mlPeriod.toUpperCase()}
                  </span>
                )}
              </h2>
              <p className="text-[11px] font-mono text-zinc-400 mt-0.5">
                Independent chronological models for Tasks 1–6 & Task 8 with purged 70/15/15 splits and persistence baselines.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <PDFExportButton
            disabled={!data && !priceForecastData}
            buildReport={() => {
              const taskRows = Object.entries(tasks).map(([k, v]) => [
                k.toUpperCase(),
                v?.prediction || v?.signal || 'Unavailable',
                v?.confidence !== undefined ? `${(Number(v.confidence) * 100).toFixed(1)}%` : 'Unavailable',
                v?.accuracy !== undefined ? `${(Number(v.accuracy) * 100).toFixed(1)}%` : 'Unavailable',
                v?.baseline_accuracy !== undefined ? `${(Number(v.baseline_accuracy) * 100).toFixed(1)}%` : 'N/A',
              ]);
              const forecastRows = Array.isArray(priceForecastData?.forecast_points)
                ? priceForecastData.forecast_points.map((pt) => [
                    pt.date || pt.horizon || 'Forecast',
                    pt.predicted_price !== undefined ? Number(pt.predicted_price).toFixed(2) : 'Unavailable',
                    pt.lower_bound !== undefined ? Number(pt.lower_bound).toFixed(2) : 'N/A',
                    pt.upper_bound !== undefined ? Number(pt.upper_bound).toFixed(2) : 'N/A',
                  ])
                : [];
              return {
                title: 'ML Forecast & Predictive Insights Report',
                sectionName: 'Module 4 — Machine Learning Layer',
                ticker: ticker || 'STOCK',
                period: mlPeriod,
                executiveSummary: conditions?.summary || conditions?.overall_assessment || '',
                kpis: [
                  { label: 'Currency', value: currency },
                  { label: 'ML Horizon', value: mlPeriod.toUpperCase() },
                  { label: 'Models Evaluated', value: taskRows.length },
                  { label: 'Overall Outlook', value: conditions?.overall_signal || 'Unavailable' },
                ],
                chartSelectors: [{ selector: 'main svg', title: `${ticker} ML Forecast Chart`, all: true }],
                sections: [
                  { heading: 'ML Task Predictions & Evaluation', columns: ['Task', 'Prediction', 'Confidence', 'CV Accuracy', 'Baseline'], rows: taskRows, emptyNote: 'ML task predictions unavailable.' },
                  ...(forecastRows.length > 0 ? [{ heading: 'Actual vs. Predicted Price Forecast', columns: ['Date / Horizon', 'Predicted Price', 'Lower Bound', 'Upper Bound'], rows: forecastRows }] : []),
                ],
                limitations: 'ML forecasts are probabilistic estimates trained on historical OHLCV data using chronological 70/15/15 splits.',
              };
            }}
          />
          <div className="flex items-center gap-1 bg-black/40 p-1 rounded-xl border border-white/[0.08]">
            <span className="text-[10px] font-mono text-zinc-500 px-1.5">ML HORIZON:</span>
            {ML_PERIOD_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => onMlPeriodChange && onMlPeriodChange(opt.value)}
                className={`px-2 py-1 rounded-lg text-[10px] font-mono transition-colors ${
                  mlPeriod === opt.value
                    ? 'bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/40'
                    : 'text-zinc-400 hover:text-white'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-white/[0.1] text-zinc-300 hover:text-white hover:bg-white/[0.05] text-xs font-mono disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
              <span>Re-Train & Evaluate</span>
            </button>
          )}
        </div>
      </div>

      {error && <AlertBanner type="error" message={error} />}

      {loading && !data && (
        <div className="glass-card p-14 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col items-center justify-center gap-3 text-zinc-400">
          <Spinner size="lg" />
          <span className="text-xs font-mono">
            Building causal features, fitting chronological train/val/test models for {ticker}...
          </span>
        </div>
      )}

      {data && (
        <>
          {/* Actual vs Predicted Stock Price Chart (Highest Priority) */}
          <ActualVsPredictedPriceChart forecastData={priceForecastData} currency={currency} />

          {/* Task 7 Visualization Context Banner */}
          <div className="p-3.5 rounded-xl bg-cyan-500/[0.04] border border-cyan-500/20 text-xs font-mono text-cyan-200/90 flex items-start gap-2.5">
            <BarChart3 className="h-4 w-4 text-cyan-400 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold text-cyan-300">Task 7 Visualization Integration: </span>
              {data.visualization_note} Expand any task card below to inspect out-of-sample test-set Actual vs. Predicted charts, confusion matrices, and feature importances.
            </div>
          </div>

          {/* Tasks 1–6 Individual ML Cards */}
          <div className="space-y-4">
            <h3 className="text-xs font-mono font-bold text-zinc-300 uppercase tracking-wider px-1">
              Tasks 1–6: Individual Indicator & Volatility ML Models
            </h3>
            {['trend', 'sma', 'ema', 'rsi', 'macd', 'volatility'].map((key) =>
              tasks[key] ? <MLPredictionCard key={key} result={tasks[key]} /> : null
            )}
          </div>

          {/* Task 8: Forward Condition ML Outlook */}
          {conditions && (
            <div className="space-y-4 pt-2">
              <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-white tracking-tight">
                      Task 8: {conditions.task_name}
                    </h3>
                    <p className="text-[11px] font-mono text-zinc-400 mt-0.5">
                      {conditions.algorithm_name} vs. {conditions.baseline_algorithm} (+{conditions.forecast_horizon} sessions)
                    </p>
                  </div>
                  <div className="flex items-center gap-2 text-[11px] font-mono">
                    <span className="px-2.5 py-1 rounded-lg bg-white/[0.04] border border-white/[0.08] text-zinc-300">
                      Trained: {conditions.trained_conditions_count}/{conditions.total_supported_conditions}
                    </span>
                    <span className="px-2.5 py-1 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300">
                      Beats Persistence: {conditions.edge_over_persistence_count}/{conditions.total_supported_conditions}
                    </span>
                  </div>
                </div>

                <div className="p-2.5 rounded-xl bg-amber-500/[0.03] border border-amber-500/20 text-[11px] font-mono text-amber-200/80 flex items-start gap-2">
                  <Info className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                  <span>{conditions.disclaimer}</span>
                </div>
              </div>

              <div className="space-y-4">
                {(conditions.conditions || []).map((condRes) => (
                  <MLPredictionCard key={condRes.condition_id || condRes.task_id} result={condRes} />
                ))}
              </div>
            </div>
          )}

          {/* Global Governance Disclaimer */}
          <div className="p-3.5 rounded-xl bg-amber-500/[0.03] border border-amber-500/20 text-[11px] font-mono text-amber-200/80 flex items-start gap-2.5">
            <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
            <span>
              All Module 4 ML outputs are experimental out-of-sample evaluations on historical equity data. Deterministic Tasks 1–8 calculations remain independently available in their dedicated tabs.
            </span>
          </div>
        </>
      )}
    </div>
  );
}
