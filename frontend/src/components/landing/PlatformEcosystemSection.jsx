import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  LayoutDashboard,
  BarChart2,
  TrendingUp,
  CandlestickChart,
  Newspaper,
  ArrowUpRight,
  CheckCircle2,
  Database,
} from 'lucide-react';

const LANDING_MODULES = [
  {
    id: 'overview',
    code: 'MODULE 01',
    shortLabel: 'Research Terminal',
    title: 'Research Terminal & Watchlist',
    workspace: 'overview',
    icon: LayoutDashboard,
    accent: 'from-blue-500 to-cyan-400',
    badgeClass: 'text-cyan-300 border-cyan-400/30 bg-cyan-500/10',
    description:
      'Unified financial terminal featuring company overview metrics, real-time price telemetry, global stock search with autocomplete, persistent watchlists, and saved research archives.',
    capabilities: [
      'Company overview KPI cards & market snapshots',
      'Global exchange stock search & keyboard autocomplete',
      'Direct sidebar agent navigation across Modules 1–5',
      'Interactive OHLCV price & volume chart with 1M–5Y windows',
    ],
    techDetail: 'React 19 workspace · JWT Session · PostgreSQL / SQLAlchemy Watchlists & Preferences',
    preview: {
      subtitle: 'Terminal Workspace Preview (Illustrative)',
      metrics: [
        { k: 'Supported Exchanges', v: 'NSE · BSE · NASDAQ · NYSE' },
        { k: 'Persistence', v: 'Watchlist & Task Archive' },
        { k: 'Export Engine', v: 'jsPDF + AutoTable' },
      ],
      bars: [42, 65, 58, 79, 73, 92, 86],
    },
  },
  {
    id: 'market-data',
    code: 'MODULE 02',
    shortLabel: 'Market Data & Validation',
    title: 'Market Data Intelligence & Validation',
    workspace: 'market-data-collector',
    icon: BarChart2,
    accent: 'from-cyan-400 to-teal-400',
    badgeClass: 'text-teal-300 border-teal-400/30 bg-teal-500/10',
    description:
      'Collects normalized historical and intraday OHLCV candle records with automatic chronological validation, outlier filtering, missing-date gap inspection, and CSV/PDF dataset exports.',
    capabilities: [
      'Historical & intraday OHLCV telemetry retrieval',
      'Multi-exchange normalization & provider fallback',
      'Deterministic null, infinite & chronological gap checks',
      'Tiered dataset quality classification (High to Low)',
    ],
    techDetail: 'yfinance Market Feeds · TTL Caching · Dataset Validation Agent (/api/dataset)',
    preview: {
      subtitle: 'Data Quality Pipeline Preview (Illustrative)',
      metrics: [
        { k: 'Quality Dimensions', v: 'Completeness · Gaps · Outliers' },
        { k: 'Validation Output', v: 'Audit Score + Cleaned CSV' },
        { k: 'Integrity Guard', v: 'Chronological Order Check' },
      ],
      bars: [94, 98, 91, 96, 99, 95, 97],
    },
  },
  {
    id: 'fundamental',
    code: 'MODULE 03',
    shortLabel: 'Fundamental Intelligence',
    title: 'Fundamental Analysis & 3-Statement Suite',
    workspace: 'fundamental-analysis-agent',
    icon: TrendingUp,
    accent: 'from-indigo-400 to-blue-500',
    badgeClass: 'text-blue-300 border-blue-400/30 bg-blue-500/10',
    description:
      'Structured evaluation of Income Statements, Balance Sheets, and Cash Flow Statements across annual and quarterly horizons with accounting equation checks and peer valuation benchmarks.',
    capabilities: [
      'Annual & Quarterly Financial Statements explorer',
      'Profitability, liquidity & valuation ratios (P/E, P/B, ROE)',
      '5-year historical revenue & margin CAGR analysis',
      'Deterministic peer comparison & accounting verification',
    ],
    techDetail: 'Fundamental Engine · Deterministic Balance Sheet Equation Verification · Peer Medians',
    preview: {
      subtitle: '3-Statement Valuation Matrix (Illustrative)',
      metrics: [
        { k: 'Statement Scope', v: 'Income · Balance · Cash Flow' },
        { k: 'Accounting Check', v: 'Assets = Liab. + Equity' },
        { k: 'Benchmarking', v: 'Sector Peer Ratios' },
      ],
      bars: [55, 62, 68, 74, 81, 88, 95],
    },
  },
  {
    id: 'technical',
    code: 'MODULE 04',
    shortLabel: 'Technical & ML',
    title: 'Technical & Predictive Intelligence',
    workspace: 'technical-analysis-agent',
    icon: CandlestickChart,
    accent: 'from-blue-500 to-violet-500',
    badgeClass: 'text-violet-300 border-violet-400/30 bg-violet-500/10',
    description:
      'Algorithmic technical indicator suite paired with scikit-learn and XGBoost forecasting models, multi-stock normalized performance comparisons, and directional signal summaries.',
    capabilities: [
      'Candlestick visualization & OLS linear trend analysis',
      'Configurable SMA, EMA, RSI (14), MACD & Historical Volatility',
      'Actual-vs-Predicted ML forecasts & evaluation metrics',
      'Multi-Stock normalized % return comparison (up to 4 stocks)',
    ],
    techDetail: 'pandas · numpy · scikit-learn · XGBoost · Multi-Stock SVG Comparison',
    preview: {
      subtitle: 'Indicator & Forecast Model Layer (Illustrative)',
      metrics: [
        { k: 'Oscillators', v: 'RSI 14 · MACD (12, 26, 9)' },
        { k: 'ML Pipelines', v: 'Price · Direction · Volatility' },
        { k: 'Cross-Comparison', v: 'Normalized 0% Baseline' },
      ],
      bars: [60, 52, 69, 77, 66, 84, 91],
    },
  },
  {
    id: 'news',
    code: 'MODULE 05',
    shortLabel: 'News & Sentiment',
    title: 'News, Announcements & Conflict Intelligence',
    workspace: 'news-sentiment-agent',
    icon: Newspaper,
    accent: 'from-cyan-400 to-emerald-400',
    badgeClass: 'text-emerald-300 border-emerald-400/30 bg-emerald-500/10',
    description:
      'Six dedicated intelligence views synthesizing permitted financial news, regulatory filings, corporate events, material developments, calibrated sentiment polarity, and conflicting source figures.',
    capabilities: [
      '1. Financial News · 2. Official Announcements (SEC / NSE / BSE)',
      '3. Corporate Events · 4. Financial Developments',
      '5. Sentiment Classification with confidence scores',
      '6. Conflicts & Uncertainty detection with normalized figures',
    ],
    techDetail: 'yfinance News + Finnhub (optional) · SEC EDGAR · Pairwise Figure & Date Conflict Detector',
    preview: {
      subtitle: 'Six-Tab Intelligence Matrix',
      metrics: [
        { k: 'Polarity Output', v: 'Positive · Neutral · Negative' },
        { k: 'Event Extraction', v: 'Earnings · M&A · Dividends' },
        { k: 'Conflict Guard', v: 'Figure Scale Normalization' },
      ],
      bars: [72, 81, 64, 88, 76, 85, 90],
    },
  },
];

export default function PlatformEcosystemSection() {
  const [selectedId, setSelectedId] = useState('overview');
  const activeMod = LANDING_MODULES.find((m) => m.id === selectedId) || LANDING_MODULES[0];
  const ActiveIcon = activeMod.icon;

  return (
    <section id="platform" className="relative z-10 py-20 sm:py-28 border-t border-white/[0.06]">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-16">
        {/* Section Heading */}
        <div id="capabilities" className="scroll-reveal max-w-3xl space-y-4">
          <div className="inline-flex items-center gap-2 text-xs font-mono font-semibold uppercase tracking-[0.2em] text-cyan-400">
            <Database className="h-3.5 w-3.5" />
            <span>Unified Platform Ecosystem</span>
          </div>
          <h2 className="text-3xl sm:text-4xl lg:text-5xl font-extrabold tracking-tight text-white">
            Five Specialized Agents.{' '}
            <span className="text-slate-400 font-semibold">One Cohesive Research Workspace.</span>
          </h2>
          <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
            Every analytical module is designed to inspect equity data transparently—combining cleaned OHLCV datasets, 3-statement fundamentals, quantitative indicators, ML forecasts, and verified news intelligence.
          </p>
        </div>

        {/* Interactive Module Explorer (Phase 7) */}
        <div
          id="modules"
          className="scroll-reveal grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch"
        >
          {/* Left Selector List */}
          <div className="lg:col-span-5 flex flex-col gap-3">
            {LANDING_MODULES.map((mod) => {
              const Icon = mod.icon;
              const isSelected = mod.id === activeMod.id;
              return (
                <button
                  key={mod.id}
                  type="button"
                  onClick={() => setSelectedId(mod.id)}
                  data-cursor-label="EXPLORE"
                  className={`group text-left rounded-xl border p-4 transition-all duration-200 ${
                    isSelected
                      ? 'border-cyan-400/50 bg-[#0D1629]/95 shadow-[0_0_32px_rgba(6,182,212,0.16)]'
                      : 'border-white/[0.08] bg-[#090E1A]/75 hover:border-white/20 hover:bg-[#0C1322]/90'
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <div
                        className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border ${
                          isSelected
                            ? 'border-cyan-400/50 bg-gradient-to-br from-blue-600/30 to-cyan-500/20 text-cyan-300'
                            : 'border-white/10 bg-white/[0.03] text-slate-400 group-hover:text-slate-200'
                        }`}
                      >
                        <Icon className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-[10px] font-mono tracking-[0.16em] text-cyan-400 uppercase">
                          {mod.code}
                        </div>
                        <div className="text-sm sm:text-base font-bold text-white truncate">
                          {mod.shortLabel}
                        </div>
                      </div>
                    </div>
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded border shrink-0 ${
                        isSelected
                          ? 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200'
                          : 'border-white/10 bg-white/[0.03] text-slate-400'
                      }`}
                    >
                      Active
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Right Focused Stage */}
          <div className="lg:col-span-7">
            <div
              key={activeMod.id}
              className="h-full rounded-2xl border border-white/[0.12] bg-gradient-to-br from-[#0C1324] via-[#090E1B] to-[#060911] p-6 sm:p-8 flex flex-col justify-between gap-6 shadow-[0_24px_70px_rgba(0,0,0,0.55)] animate-fade-in"
            >
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.08] pb-4">
                  <div className="flex items-center gap-3">
                    <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-cyan-400/35 bg-cyan-500/10 text-cyan-300">
                      <ActiveIcon className="h-5 w-5" />
                    </div>
                    <div>
                      <span className="text-[11px] font-mono tracking-[0.16em] text-cyan-400 uppercase block">
                        {activeMod.code}
                      </span>
                      <h3 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">
                        {activeMod.title}
                      </h3>
                    </div>
                  </div>

                  <Link
                    to={`/dashboard?workspace=${activeMod.workspace}`}
                    data-magnetic
                    className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/40 bg-blue-600/90 hover:bg-blue-500 px-4 py-2 text-xs font-bold text-white transition-all"
                  >
                    <span>Explore Module</span>
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </Link>
                </div>

                <p className="text-sm text-slate-300 leading-relaxed">{activeMod.description}</p>

                {/* Capabilities Checklist */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {activeMod.capabilities.map((cap) => (
                    <div
                      key={cap}
                      className="flex items-start gap-2 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2.5 text-xs text-slate-200"
                    >
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-cyan-400 mt-0.5" />
                      <span>{cap}</span>
                    </div>
                  ))}
                </div>

                {/* Live Mini-Visualizer Card for Selected Module */}
                <div className="rounded-xl border border-white/[0.08] bg-[#060912]/90 p-4 space-y-3">
                  <div className="flex items-center justify-between text-[11px] font-mono">
                    <span className="text-cyan-300 uppercase tracking-wider">{activeMod.preview.subtitle}</span>
                    <span className="text-slate-400">Modules 1–5</span>
                  </div>

                  {/* Animated Signal Bars */}
                  <div className="flex items-end gap-2 h-16 pt-2">
                    {activeMod.preview.bars.map((val, idx) => (
                      <div key={idx} className="flex-1 flex flex-col justify-end h-full">
                        <div
                          className={`w-full rounded-t bg-gradient-to-t ${activeMod.accent} transition-all duration-500`}
                          style={{ height: `${val}%`, opacity: 0.45 + idx * 0.08 }}
                        />
                      </div>
                    ))}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-2 border-t border-white/[0.07]">
                    {activeMod.preview.metrics.map((m) => (
                      <div key={m.k} className="rounded-lg bg-white/[0.03] px-3 py-2">
                        <div className="text-[10px] font-mono text-slate-400 uppercase">{m.k}</div>
                        <div className="text-xs font-semibold text-white mt-0.5">{m.v}</div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/[0.07] text-[11px] font-mono text-slate-400">
                <span>{activeMod.techDetail}</span>
                {activeMod.id === 'market-data' && (
                  <Link
                    to="/dashboard?workspace=dataset-validation-agent"
                    className="text-cyan-300 hover:underline inline-flex items-center gap-1"
                  >
                    <span>Open Dataset Validation</span>
                    <ArrowUpRight className="h-3 w-3" />
                  </Link>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
