import React, { useState } from 'react';
import {
  Cpu,
  CheckCircle2,
  AlertTriangle,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Layers,
  Clock,
  ShieldAlert,
} from 'lucide-react';
import MLConfusionMatrix from './MLConfusionMatrix';
import MLFeatureImportance from './MLFeatureImportance';
import MLPredictionChart from './MLPredictionChart';

const STATUS_BADGE = {
  trained_and_evaluated: {
    label: 'Trained & Evaluated',
    style: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    Icon: CheckCircle2,
  },
  no_predictive_edge_over_baseline: {
    label: 'No Predictive Edge Over Baseline',
    style: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    Icon: AlertTriangle,
  },
  insufficient_data: {
    label: 'Insufficient Data',
    style: 'bg-zinc-800/80 text-zinc-300 border-white/[0.12]',
    Icon: AlertCircle,
  },
  training_failed: {
    label: 'Training Failed',
    style: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    Icon: AlertCircle,
  },
  model_unavailable: {
    label: 'Model Unavailable',
    style: 'bg-zinc-800/80 text-zinc-400 border-white/[0.1]',
    Icon: AlertCircle,
  },
};

function fmtMetric(val, isPct = false) {
  if (val === null || val === undefined || Number.isNaN(val)) return 'N/A';
  if (isPct) return `${(val * 100).toFixed(1)}%`;
  return Number(val).toFixed(4);
}

export default function MLPredictionCard({ result }) {
  const [expanded, setExpanded] = useState(false);

  if (!result) return null;

  const isRegression = result.task_id === 'task6_volatility';
  const badgeCfg = STATUS_BADGE[result.model_status] || STATUS_BADGE.model_unavailable;
  const BadgeIcon = badgeCfg.Icon;
  const metrics = result.evaluation_metrics || {};
  const persBase = result.baseline_comparison?.persistence_baseline || {};
  const mlBase = result.baseline_comparison?.ml_baseline_metrics || {};

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/95 rounded-2xl flex flex-col gap-4">
      {/* Header Row */}
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 border-b border-white/[0.06] pb-3.5">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <Cpu className="h-4 w-4" />
            </span>
            <h3 className="text-sm font-bold text-white tracking-tight">
              {result.condition_name || result.task_name}
            </h3>
            <span className={`flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold border ${badgeCfg.style}`}>
              <BadgeIcon className="h-3 w-3" />
              <span>{badgeCfg.label}</span>
            </span>
          </div>
          <p className="text-[11px] font-mono text-zinc-400">
            <span className="text-zinc-500">Algorithm:</span> <span className="text-cyan-300">{result.algorithm_name}</span>
            <span className="mx-2 text-zinc-600">|</span>
            <span className="text-zinc-500">Baseline:</span> <span className="text-zinc-300">{result.baseline_algorithm}</span>
          </p>
        </div>

        <div className="flex items-center gap-2 text-[10px] font-mono text-zinc-400">
          <Clock className="h-3.5 w-3.5 text-cyan-400" />
          <span>Horizon: +{result.forecast_horizon} sessions</span>
        </div>
      </div>

      {/* Target & Input Features */}
      <div className="space-y-2 text-[11px] font-mono">
        <div className="text-zinc-300">
          <span className="text-zinc-500 uppercase text-[10px]">Prediction Target: </span>
          {result.target_description}
        </div>

        {Array.isArray(result.input_features) && result.input_features.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-zinc-500 uppercase text-[10px] mr-1">Features ({result.input_features.length}):</span>
            {result.input_features.map((feat) => (
              <span
                key={feat}
                className="px-1.5 py-0.5 rounded bg-white/[0.03] border border-white/[0.07] text-[10px] text-zinc-300"
              >
                {feat}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Insufficient Data Banner */}
      {!result.is_sufficient_data && (
        <div className="p-3.5 rounded-xl bg-amber-500/[0.05] border border-amber-500/20 text-xs font-mono text-amber-200/90 flex items-start gap-2.5">
          <AlertCircle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold text-amber-300">Insufficient Historical Observations for ML Training</div>
            <p className="mt-0.5 text-[11px]">{result.data_sufficiency_message}</p>
            <p className="mt-1 text-[10px] text-zinc-400">
              Raw Candles: {result.total_observations} | Valid Features: {result.valid_feature_samples} | Valid Targets: {result.valid_target_samples}
            </p>
          </div>
        </div>
      )}

      {/* Trained & Evaluated Output Grid */}
      {result.is_sufficient_data && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {/* Predicted Outcome Box */}
            <div className="p-3.5 rounded-xl bg-cyan-500/[0.05] border border-cyan-500/20 flex flex-col justify-between gap-2">
              <span className="text-[10px] font-mono text-cyan-400 uppercase tracking-wider">
                Out-of-Sample Forecast ({result.prediction_timestamp})
              </span>
              <div className="text-base font-bold font-mono text-white">
                {isRegression ? `${result.prediction}% annualized` : String(result.prediction)}
              </div>
              {result.current_observed_state !== null && result.current_observed_state !== undefined && (
                <span className="text-[10px] font-mono text-zinc-400">
                  Current Observed: {isRegression ? `${result.current_observed_state}%` : String(result.current_observed_state)}
                </span>
              )}

              {/* Class Probabilities */}
              {result.prediction_probabilities && (
                <div className="space-y-1 pt-1.5 border-t border-white/[0.06]">
                  {Object.entries(result.prediction_probabilities).map(([cls, prob]) => (
                    <div key={cls} className="flex items-center justify-between text-[10px] font-mono">
                      <span className="text-zinc-300 truncate pr-2">{cls}</span>
                      <span className="text-cyan-300 font-semibold">{(prob * 100).toFixed(1)}%</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Test-Set Performance Metrics */}
            <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between gap-2">
              <span className="text-[10px] font-mono text-zinc-400 uppercase tracking-wider">
                Held-Out Test Metrics (n={result.test_sample_count})
              </span>

              {isRegression ? (
                <div className="grid grid-cols-2 gap-2 text-xs font-mono">
                  <div>
                    <span className="text-[9px] text-zinc-500 block">RMSE</span>
                    <span className="text-white font-bold">{fmtMetric(metrics.rmse)}%</span>
                  </div>
                  <div>
                    <span className="text-[9px] text-zinc-500 block">MAE</span>
                    <span className="text-white font-bold">{fmtMetric(metrics.mae)}%</span>
                  </div>
                  <div>
                    <span className="text-[9px] text-zinc-500 block">R²</span>
                    <span className="text-zinc-200 font-semibold">{fmtMetric(metrics.r_squared)}</span>
                  </div>
                  <div>
                    <span className="text-[9px] text-zinc-500 block">QLIKE</span>
                    <span className="text-zinc-200 font-semibold">{fmtMetric(metrics.qlike)}</span>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-2 gap-2 text-xs font-mono">
                  <div>
                    <span className="text-[9px] text-zinc-500 block">Accuracy</span>
                    <span className="text-white font-bold">{fmtMetric(metrics.accuracy, true)}</span>
                  </div>
                  <div>
                    <span className="text-[9px] text-zinc-500 block">Balanced Acc</span>
                    <span className="text-white font-bold">{fmtMetric(metrics.balanced_accuracy, true)}</span>
                  </div>
                  <div>
                    <span className="text-[9px] text-zinc-500 block">Macro F1</span>
                    <span className="text-emerald-300 font-bold">{fmtMetric(metrics.macro_f1, true)}</span>
                  </div>
                  <div>
                    <span className="text-[9px] text-zinc-500 block">ROC-AUC / LogLoss</span>
                    <span className="text-zinc-200 font-semibold">
                      {metrics.roc_auc !== null && metrics.roc_auc !== undefined
                        ? fmtMetric(metrics.roc_auc)
                        : fmtMetric(metrics.log_loss)}
                    </span>
                  </div>
                </div>
              )}

              <span className="text-[10px] font-mono text-zinc-500">
                Train: {result.train_sample_count} | Val: {result.val_sample_count} | Embargo: {result.embargo_sessions}d
              </span>
            </div>

            {/* Baseline Comparison */}
            <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col justify-between gap-2">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono text-zinc-400 uppercase tracking-wider">
                  Baseline Comparison
                </span>
                <span
                  className={`text-[9px] font-mono font-bold px-1.5 py-0.5 rounded ${
                    result.beats_baseline
                      ? 'bg-emerald-500/20 text-emerald-300'
                      : 'bg-amber-500/20 text-amber-300'
                  }`}
                >
                  {result.beats_baseline ? 'BEATS PERSISTENCE' : 'NO EDGE OVER PERSISTENCE'}
                </span>
              </div>

              {isRegression ? (
                <div className="space-y-1 text-[11px] font-mono">
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Primary RMSE:</span>
                    <span className="text-white font-semibold">{fmtMetric(metrics.rmse)}%</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Persistence RMSE:</span>
                    <span className="text-amber-300">{fmtMetric(persBase.rmse)}%</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Linear Baseline RMSE:</span>
                    <span className="text-zinc-300">{fmtMetric(mlBase.rmse)}%</span>
                  </div>
                </div>
              ) : (
                <div className="space-y-1 text-[11px] font-mono">
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Primary F1 / Acc:</span>
                    <span className="text-white font-semibold">
                      {fmtMetric(metrics.f1_score ?? metrics.macro_f1, true)} / {fmtMetric(metrics.accuracy, true)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">Persistence F1 / Acc:</span>
                    <span className="text-amber-300">
                      {fmtMetric(persBase.f1_score ?? persBase.macro_f1, true)} / {fmtMetric(persBase.accuracy, true)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-zinc-400">ML Baseline F1:</span>
                    <span className="text-zinc-300">{fmtMetric(mlBase.f1_score ?? mlBase.macro_f1, true)}</span>
                  </div>
                </div>
              )}

              <p className="text-[10px] font-mono text-zinc-400 leading-snug">
                {result.limitation_note}
              </p>
            </div>
          </div>

          {/* Toggle Diagnostics Drawer */}
          <button
            type="button"
            onClick={() => setExpanded((p) => !p)}
            className="flex items-center justify-center gap-1.5 py-1.5 px-3 rounded-xl bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.07] text-[11px] font-mono text-cyan-300 transition-colors"
          >
            <Layers className="h-3.5 w-3.5" />
            <span>{expanded ? 'Hide Model Diagnostics, Matrix & Feature Importance' : 'Inspect Confusion Matrix, Feature Importance & Test Chart'}</span>
            {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>

          {expanded && (
            <div className="space-y-3 pt-1">
              <div className={`grid grid-cols-1 ${result.confusion_matrix ? 'lg:grid-cols-2' : ''} gap-3`}>
                {result.confusion_matrix && <MLConfusionMatrix confusionMatrix={result.confusion_matrix} />}
                <MLFeatureImportance items={result.feature_importance} />
              </div>

              <MLPredictionChart
                testSeries={result.test_series}
                isRegression={isRegression}
                taskName={result.task_name}
              />

              {/* Additional Metrics Strip */}
              {!isRegression && (
                <div className="p-3 rounded-xl bg-black/30 border border-white/[0.06] flex flex-wrap gap-4 text-[10px] font-mono text-zinc-400">
                  {metrics.pr_auc !== null && metrics.pr_auc !== undefined && (
                    <span>PR-AUC: <strong className="text-zinc-200">{fmtMetric(metrics.pr_auc)}</strong></span>
                  )}
                  {metrics.brier_score !== null && metrics.brier_score !== undefined && (
                    <span>Brier Score: <strong className="text-zinc-200">{fmtMetric(metrics.brier_score)}</strong></span>
                  )}
                  {metrics.log_loss !== null && metrics.log_loss !== undefined && (
                    <span>Log Loss: <strong className="text-zinc-200">{fmtMetric(metrics.log_loss)}</strong></span>
                  )}
                  {metrics.per_class_recall && Object.entries(metrics.per_class_recall).map(([cls, val]) => (
                    <span key={cls}>Recall({cls}): <strong className="text-zinc-200">{(val * 100).toFixed(1)}%</strong></span>
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}

      {/* Governance Note */}
      <div className="pt-2 border-t border-white/[0.05] flex items-center gap-2 text-[10px] font-mono text-zinc-500">
        <ShieldAlert className="h-3.5 w-3.5 text-amber-400 shrink-0" />
        <span>
          Chronological purged train/val/test evaluation (no random shuffle, no future leakage). Statistical pattern research only — not investment advice.
        </span>
      </div>
    </div>
  );
}
