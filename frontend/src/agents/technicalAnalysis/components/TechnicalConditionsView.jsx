import React, { useState, useMemo } from 'react';
import {
  CheckCircle2,
  XCircle,
  AlertCircle,
  Filter,
  ShieldAlert,
  RefreshCw,
  Info,
  TrendingUp,
  Activity,
  Layers,
  Sparkles,
  BarChart3,
  SlidersHorizontal,
  ChevronDown,
  ChevronUp,
  Maximize2,
  Minimize2,
  Calendar,
  Hash,
} from 'lucide-react';
import Spinner from '../../../components/ui/Spinner';
import AlertBanner from '../../../components/ui/AlertBanner';

const CATEGORY_CONFIG = {
  all: { label: 'All Categories', icon: SlidersHorizontal },
  trend: { label: 'Price Trend', icon: TrendingUp },
  moving_average: { label: 'Moving Averages', icon: Activity },
  rsi: { label: 'RSI Oscillator', icon: BarChart3 },
  macd: { label: 'MACD Momentum', icon: Layers },
  volatility: { label: 'Historical Volatility', icon: Sparkles },
};

// Mathematical rule definitions for rich expandable display
const CONDITION_FORMULAS = {
  upward_trend: 'Regression Slope (m) > 0 AND Price Change % > 0 (OLS Fit)',
  downward_trend: 'Regression Slope (m) < 0 AND Price Change % < 0 (OLS Fit)',
  sideways_trend: '|Price Change %| ≤ 2.0% OR (Slope × Price Change % ≤ 0)',
  price_above_sma: 'Closing Price (P_t) > Simple Moving Average (SMA_n)',
  price_below_sma: 'Closing Price (P_t) < Simple Moving Average (SMA_n)',
  price_at_sma: '|P_t - SMA_n| / SMA_n ≤ 0.25% (Proximity Threshold)',
  sma_bullish_crossover: 'P_(t-1) ≤ SMA_(t-1) AND P_t > SMA_t (Upward Cross)',
  sma_bearish_crossover: 'P_(t-1) ≥ SMA_(t-1) AND P_t < SMA_t (Downward Cross)',
  price_above_ema: 'Closing Price (P_t) > Exponential Moving Average (EMA_n)',
  price_below_ema: 'Closing Price (P_t) < Exponential Moving Average (EMA_n)',
  price_at_ema: '|P_t - EMA_n| / EMA_n ≤ 0.25% (Proximity Threshold)',
  ema_bullish_crossover: 'P_(t-1) ≤ EMA_(t-1) AND P_t > EMA_t (Upward Cross)',
  ema_bearish_crossover: 'P_(t-1) ≥ EMA_(t-1) AND P_t < EMA_t (Downward Cross)',
  rsi_oversold: 'RSI_14 ≤ 30.0 (Oversold Compression Boundary)',
  rsi_overbought: 'RSI_14 ≥ 70.0 (Overbought Extension Boundary)',
  rsi_neutral: '30.0 < RSI_14 < 70.0 (Balanced Momentum Corridor)',
  macd_bullish_crossover: 'MACD_(t-1) ≤ Signal_(t-1) AND MACD_t > Signal_t',
  macd_bearish_crossover: 'MACD_(t-1) ≥ Signal_(t-1) AND MACD_t < Signal_t',
  macd_above_zero: 'MACD Line > 0.0 (Fast EMA_12 > Slow EMA_26)',
  macd_below_zero: 'MACD Line < 0.0 (Fast EMA_12 < Slow EMA_26)',
  macd_histogram_positive: 'Histogram_t = MACD_t - Signal_t > 0.0',
  macd_histogram_negative: 'Histogram_t = MACD_t - Signal_t < 0.0',
  volatility_low: 'Annualized Volatility (σ_ann) < 15.0%',
  volatility_moderate: '15.0% ≤ Annualized Volatility (σ_ann) ≤ 30.0%',
  volatility_high: 'Annualized Volatility (σ_ann) > 30.0%',
};

export default function TechnicalConditionsView({
  data,
  loading = false,
  error = null,
  period = '6mo',
  ticker = '',
  onRefresh,
}) {
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all'); // 'all' | 'detected' | 'not_detected' | 'insufficient_data'
  const [searchQuery, setSearchQuery] = useState('');
  const [expandedIds, setExpandedIds] = useState(new Set());

  // Extract condition items safely
  const conditions = useMemo(() => {
    return Array.isArray(data?.conditions) ? data.conditions : [];
  }, [data]);

  // Counts summary
  const summary = useMemo(() => {
    const total = data?.total_conditions || conditions.length || 0;
    const detected = data?.detected_count ?? conditions.filter((c) => c.status === 'detected').length;
    const notDetected = data?.not_detected_count ?? conditions.filter((c) => c.status === 'not_detected').length;
    const insufficient = data?.insufficient_data_count ?? conditions.filter((c) => c.status === 'insufficient_data').length;
    return { total, detected, notDetected, insufficient };
  }, [data, conditions]);

  // Toggle single condition card expansion
  const toggleExpand = (id) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };

  // Expand or collapse all cards
  const handleToggleExpandAll = () => {
    if (expandedIds.size > 0) {
      setExpandedIds(new Set());
    } else {
      setExpandedIds(new Set(conditions.map((c) => c.condition_id)));
    }
  };

  // Filtered and sorted conditions: Detected conditions first by default
  const filteredConditions = useMemo(() => {
    const list = conditions.filter((cond) => {
      // Category filter
      if (selectedCategory !== 'all' && cond.category !== selectedCategory) {
        return false;
      }
      // Status filter
      if (statusFilter !== 'all' && cond.status !== statusFilter) {
        return false;
      }
      // Text search
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const nameMatch = cond.name?.toLowerCase().includes(q);
        const expMatch = cond.explanation?.toLowerCase().includes(q);
        const idMatch = cond.condition_id?.toLowerCase().includes(q);
        if (!nameMatch && !expMatch && !idMatch) return false;
      }
      return true;
    });

    // Sort order: detected (0) -> not_detected (1) -> insufficient_data (2)
    const statusWeight = {
      detected: 0,
      not_detected: 1,
      insufficient_data: 2,
    };

    return [...list].sort((a, b) => {
      const weightDiff = (statusWeight[a.status] ?? 3) - (statusWeight[b.status] ?? 3);
      if (weightDiff !== 0) return weightDiff;
      return (a.name || '').localeCompare(b.name || '');
    });
  }, [conditions, selectedCategory, statusFilter, searchQuery]);

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-5">
      {/* Header bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-white/[0.06] pb-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <CheckCircle2 className="h-4 w-4" />
            </div>
            <h2 className="text-sm font-bold text-white tracking-tight flex items-center gap-2">
              <span>Predefined Technical Conditions Explorer</span>
              {ticker && (
                <span className="text-xs font-mono px-2 py-0.5 rounded bg-white/[0.05] text-zinc-300 border border-white/[0.08]">
                  {ticker} • {period.toUpperCase()}
                </span>
              )}
            </h2>
          </div>
          <p className="text-[11px] text-zinc-400 font-mono mt-1">
            25 rule-based mathematical evaluations synthesized across price trends, moving averages, momentum oscillators, and historical volatility.
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto">
          {conditions.length > 0 && (
            <button
              type="button"
              onClick={handleToggleExpandAll}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-white/[0.1] text-zinc-400 hover:text-white hover:bg-white/[0.05] text-xs font-mono transition-colors"
              title={expandedIds.size > 0 ? 'Collapse All Cards' : 'Expand All Cards for Deep Inspection'}
            >
              {expandedIds.size > 0 ? (
                <>
                  <Minimize2 className="h-3.5 w-3.5 text-cyan-400" />
                  <span>Collapse All</span>
                </>
              ) : (
                <>
                  <Maximize2 className="h-3.5 w-3.5 text-cyan-400" />
                  <span>Expand All</span>
                </>
              )}
            </button>
          )}

          {onRefresh && (
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-white/[0.1] text-zinc-400 hover:text-white hover:bg-white/[0.05] text-xs font-mono transition-colors disabled:opacity-50"
              title="Re-evaluate Technical Conditions"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin text-emerald-400' : ''}`} />
              <span>Re-evaluate</span>
            </button>
          )}
        </div>
      </div>

      {/* Error state */}
      {error && (
        <AlertBanner
          type="error"
          message={error}
          onDismiss={() => {}}
        />
      )}

      {/* Loading Skeleton */}
      {loading && !data && (
        <div className="flex flex-col items-center justify-center py-16 gap-3 text-zinc-400">
          <Spinner size="lg" />
          <span className="text-xs font-mono">Evaluating 25 predefined technical conditions...</span>
        </div>
      )}

      {/* Main Content */}
      {(!loading || data) && (
        <>
          {/* Summary Metric Cards (Interactive click filters) */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {/* Total Evaluated */}
            <button
              type="button"
              onClick={() => setStatusFilter('all')}
              className={`p-3.5 rounded-xl border text-left transition-all ${
                statusFilter === 'all'
                  ? 'bg-white/[0.08] border-cyan-500/40 shadow-sm'
                  : 'bg-white/[0.02] border-white/[0.06] hover:bg-white/[0.04]'
              }`}
            >
              <span className="text-[10px] font-mono text-zinc-400 uppercase tracking-wider">Total Evaluated</span>
              <div className="flex items-baseline gap-2 mt-1">
                <span className="text-xl font-bold font-mono text-white">{summary.total}</span>
                <span className="text-[10px] font-mono text-zinc-400">Conditions</span>
              </div>
            </button>

            {/* Detected */}
            <button
              type="button"
              onClick={() => setStatusFilter(statusFilter === 'detected' ? 'all' : 'detected')}
              className={`p-3.5 rounded-xl border text-left transition-all ${
                statusFilter === 'detected'
                  ? 'bg-emerald-500/[0.15] border-emerald-500/50 shadow-sm shadow-emerald-950/30'
                  : 'bg-emerald-500/[0.04] border-emerald-500/20 hover:bg-emerald-500/[0.08]'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono text-emerald-400 uppercase tracking-wider">Detected</span>
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              </div>
              <div className="flex items-baseline gap-2 mt-1">
                <span className="text-xl font-bold font-mono text-emerald-400">{summary.detected}</span>
                <span className="text-[10px] font-mono text-emerald-400/80">
                  {summary.total > 0 ? `${Math.round((summary.detected / summary.total) * 100)}%` : '0%'}
                </span>
              </div>
            </button>

            {/* Not Detected */}
            <button
              type="button"
              onClick={() => setStatusFilter(statusFilter === 'not_detected' ? 'all' : 'not_detected')}
              className={`p-3.5 rounded-xl border text-left transition-all ${
                statusFilter === 'not_detected'
                  ? 'bg-zinc-800/80 border-white/[0.2] shadow-sm'
                  : 'bg-zinc-900/60 border-white/[0.06] hover:bg-white/[0.04]'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono text-zinc-400 uppercase tracking-wider">Not Detected</span>
                <XCircle className="h-3.5 w-3.5 text-zinc-500" />
              </div>
              <div className="flex items-baseline gap-2 mt-1">
                <span className="text-xl font-bold font-mono text-zinc-300">{summary.notDetected}</span>
                <span className="text-[10px] font-mono text-zinc-500">Conditions</span>
              </div>
            </button>

            {/* Insufficient Data */}
            <button
              type="button"
              onClick={() => setStatusFilter(statusFilter === 'insufficient_data' ? 'all' : 'insufficient_data')}
              className={`p-3.5 rounded-xl border text-left transition-all ${
                statusFilter === 'insufficient_data'
                  ? 'bg-amber-500/[0.12] border-amber-500/40 shadow-sm'
                  : 'bg-amber-500/[0.04] border-amber-500/20 hover:bg-amber-500/[0.08]'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-mono text-amber-400 uppercase tracking-wider">Insufficient Data</span>
                <AlertCircle className="h-3.5 w-3.5 text-amber-400" />
              </div>
              <div className="flex items-baseline gap-2 mt-1">
                <span className="text-xl font-bold font-mono text-amber-300">{summary.insufficient}</span>
                <span className="text-[10px] font-mono text-amber-400/70">Warm-up / Gaps</span>
              </div>
            </button>
          </div>

          {/* Institutional Summary Explanation */}
          {data?.summary_explanation && (
            <div className="p-3.5 rounded-xl bg-cyan-500/[0.04] border border-cyan-500/20 text-xs font-mono text-cyan-200/90 leading-relaxed flex items-start gap-2.5">
              <Info className="h-4 w-4 text-cyan-400 shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold text-cyan-300">Condition Synthesis: </span>
                {data.summary_explanation}
              </div>
            </div>
          )}

          {/* Filtering Controls */}
          <div className="flex flex-col gap-3 pt-2">
            {/* Category Tabs */}
            <div className="flex items-center gap-1.5 flex-wrap">
              {Object.entries(CATEGORY_CONFIG).map(([catKey, cfg]) => {
                const Icon = cfg.icon;
                const isSelected = selectedCategory === catKey;
                const count = catKey === 'all'
                  ? conditions.length
                  : conditions.filter((c) => c.category === catKey).length;

                return (
                  <button
                    key={catKey}
                    type="button"
                    onClick={() => setSelectedCategory(catKey)}
                    className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-mono transition-colors border ${
                      isSelected
                        ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40 font-bold'
                        : 'bg-white/[0.02] text-zinc-400 border-white/[0.06] hover:text-white hover:bg-white/[0.05]'
                    }`}
                  >
                    <Icon className="h-3 w-3" />
                    <span>{cfg.label}</span>
                    <span className="text-[9px] px-1 py-0.2 rounded bg-black/40 text-zinc-300">
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Secondary Controls Bar: Status Filter Chips & Search Box */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1 border-t border-white/[0.04]">
              {/* Status Filter Chips */}
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-[10px] font-mono text-zinc-500 mr-1 flex items-center gap-1">
                  <Filter className="h-3 w-3" />
                  STATUS:
                </span>
                {[
                  { key: 'all', label: 'All Statuses' },
                  { key: 'detected', label: 'Detected Only' },
                  { key: 'not_detected', label: 'Not Detected' },
                  { key: 'insufficient_data', label: 'Insufficient Data' },
                ].map((chip) => {
                  const isActive = statusFilter === chip.key;
                  return (
                    <button
                      key={chip.key}
                      type="button"
                      onClick={() => setStatusFilter(chip.key)}
                      className={`px-2 py-0.5 rounded text-[10px] font-mono transition-colors border ${
                        isActive
                          ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40 font-bold'
                          : 'bg-white/[0.02] text-zinc-400 border-white/[0.06] hover:text-white hover:bg-white/[0.05]'
                      }`}
                    >
                      {chip.label}
                    </button>
                  );
                })}
              </div>

              {/* Text Search Box */}
              <input
                type="text"
                placeholder="Search by condition or explanation..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full sm:w-56 px-2.5 py-1 text-[11px] font-mono bg-black/40 border border-white/[0.1] rounded-lg text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500/40"
              />
            </div>
          </div>

          {/* Conditions Grid */}
          {filteredConditions.length === 0 ? (
            <div className="py-12 text-center text-zinc-400 text-xs font-mono border border-dashed border-white/[0.08] rounded-xl">
              No technical conditions match the selected category, status, or search filters.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {filteredConditions.map((cond) => {
                const isDetected = cond.status === 'detected';
                const isInsufficient = cond.status === 'insufficient_data';
                const isExpanded = expandedIds.has(cond.condition_id);

                const borderStyle = isDetected
                  ? 'border-emerald-500/30 bg-emerald-950/[0.08]'
                  : isInsufficient
                  ? 'border-amber-500/20 bg-amber-950/[0.04]'
                  : 'border-white/[0.06] bg-white/[0.01]';

                const badgeStyle = isDetected
                  ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/30'
                  : isInsufficient
                  ? 'bg-amber-500/20 text-amber-300 border-amber-500/30'
                  : 'bg-zinc-800/60 text-zinc-400 border-white/[0.08]';

                const StatusIcon = isDetected
                  ? CheckCircle2
                  : isInsufficient
                  ? AlertCircle
                  : XCircle;

                const formula = CONDITION_FORMULAS[cond.condition_id] || null;

                return (
                  <div
                    key={cond.condition_id}
                    className={`p-4 rounded-xl border flex flex-col justify-between gap-3 transition-all ${borderStyle}`}
                  >
                    <div>
                      {/* Top status & category row */}
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-mono uppercase tracking-wider text-zinc-400">
                          {cond.category.replace('_', ' ')}
                        </span>
                        <div className="flex items-center gap-1.5">
                          <div className={`flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-semibold border ${badgeStyle}`}>
                            <StatusIcon className="h-3 w-3" />
                            <span>{cond.status.replace('_', ' ').toUpperCase()}</span>
                          </div>
                          <button
                            type="button"
                            onClick={() => toggleExpand(cond.condition_id)}
                            className="p-1 rounded text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors"
                            title={isExpanded ? 'Collapse details' : 'Expand full mathematical details'}
                          >
                            {isExpanded ? (
                              <ChevronUp className="h-3.5 w-3.5" />
                            ) : (
                              <ChevronDown className="h-3.5 w-3.5" />
                            )}
                          </button>
                        </div>
                      </div>

                      {/* Condition Name */}
                      <h3
                        onClick={() => toggleExpand(cond.condition_id)}
                        className="text-xs font-bold text-white font-mono mt-1.5 flex items-center gap-1.5 cursor-pointer hover:text-cyan-300 transition-colors"
                      >
                        <span>{cond.name}</span>
                      </h3>

                      {/* Non-predictive Explanation */}
                      <p className="text-[11px] text-zinc-300/90 font-mono mt-2 leading-relaxed">
                        {cond.explanation}
                      </p>
                    </div>

                    {/* Expandable Mathematical Specification Drawer */}
                    {isExpanded && (
                      <div className="p-3 rounded-lg bg-black/50 border border-white/[0.08] flex flex-col gap-2 text-[10px] font-mono animate-fadeIn">
                        {formula && (
                          <div>
                            <span className="text-zinc-500 block uppercase text-[9px]">Mathematical Criterion / Rule</span>
                            <span className="text-cyan-300 font-semibold block mt-0.5">{formula}</span>
                          </div>
                        )}

                        <div className="grid grid-cols-2 gap-2 pt-1.5 border-t border-white/[0.06]">
                          <div>
                            <span className="text-zinc-500 block text-[9px] uppercase">Condition Key</span>
                            <span className="text-zinc-400 font-mono flex items-center gap-1 mt-0.5">
                              <Hash className="h-3 w-3 text-zinc-500" />
                              {cond.condition_id}
                            </span>
                          </div>

                          {cond.observation_date && (
                            <div>
                              <span className="text-zinc-500 block text-[9px] uppercase">Observation Date</span>
                              <span className="text-zinc-300 font-mono flex items-center gap-1 mt-0.5">
                                <Calendar className="h-3 w-3 text-zinc-400" />
                                {cond.observation_date}
                              </span>
                            </div>
                          )}
                        </div>
                      </div>
                    )}

                    {/* Metadata & Reference Bar */}
                    <div className="pt-2.5 border-t border-white/[0.06] grid grid-cols-2 gap-2 text-[10px] font-mono">
                      <div>
                        <span className="text-zinc-400 block text-[9px] uppercase">Observed Value</span>
                        <span className="text-zinc-200 font-semibold truncate block">
                          {cond.observed_value !== null && cond.observed_value !== undefined
                            ? String(cond.observed_value)
                            : 'N/A'}
                        </span>
                      </div>

                      <div>
                        <span className="text-zinc-400 block text-[9px] uppercase">Threshold / Target</span>
                        <span className="text-zinc-300 truncate block">
                          {cond.reference_threshold || 'Rule Match'}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Regulatory & Non-Predictive Governance Disclaimer */}
          <div className="p-3.5 rounded-xl bg-amber-500/[0.03] border border-amber-500/20 text-[11px] font-mono text-amber-200/80 leading-relaxed flex items-start gap-2.5">
            <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <span className="font-semibold text-amber-300">Non-Predictive Governance Disclaimer: </span>
              {data?.disclaimer || (
                'Technical conditions describe historical, rule-based mathematical characteristics of price, momentum, ' +
                'and volatility data. They do not predict future price trends, generate trading signals, or constitute ' +
                'financial or investment advice.'
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
