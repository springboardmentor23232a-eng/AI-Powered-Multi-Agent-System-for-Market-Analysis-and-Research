import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CandlestickChart,
  LineChart,
  GitCompare,
  BarChart3,
  FileSpreadsheet,
  CheckCircle2,
  ArrowUpRight,
} from 'lucide-react';

const VIZ_MODES = [
  {
    id: 'ohlc',
    label: 'OHLC & Volume',
    icon: CandlestickChart,
    title: 'Candlestick Price Action & Volume Bars',
    caption: 'Illustrative Demonstration Dataset — mirrors Terminal Overview & Market Data OHLCV visualizations.',
    series: [
      { d: 'D-01', o: 102, h: 107, l: 100, c: 105, v: 42 },
      { d: 'D-02', o: 105, h: 108, l: 103, c: 104, v: 36 },
      { d: 'D-03', o: 104, h: 111, l: 103, c: 109, v: 58 },
      { d: 'D-04', o: 109, h: 114, l: 107, c: 112, v: 64 },
      { d: 'D-05', o: 112, h: 115, l: 108, c: 109, v: 41 },
      { d: 'D-06', o: 109, h: 118, l: 108, c: 116, v: 75 },
      { d: 'D-07', o: 116, h: 121, l: 114, c: 119, v: 69 },
      { d: 'D-08', o: 119, h: 123, l: 116, c: 122, v: 83 },
    ],
  },
  {
    id: 'technical',
    label: 'Technicals & ML',
    icon: LineChart,
    title: 'SMA/EMA Envelope & ML Trajectory Preview',
    caption: 'Illustrative Demonstration Dataset — depicts actual vs. predicted trajectory curves from Module 4.',
    pointsActual: [110, 114, 112, 119, 123, 121, 128, 132],
    pointsForecast: [109, 113, 114, 118, 124, 123, 129, 135],
  },
  {
    id: 'compare',
    label: 'Multi-Stock %',
    icon: GitCompare,
    title: 'Normalized 0% Baseline Cross-Stock Return',
    caption: 'Illustrative Demonstration Dataset — depicts relative % performance across compared symbols.',
    assetA: [0, 2.4, 1.8, 4.9, 6.2, 5.4, 8.7, 10.2],
    assetB: [0, 1.1, 2.9, 3.2, 2.1, 4.5, 5.8, 6.4],
  },
  {
    id: 'fundamental',
    label: 'Fundamentals & Sentiment',
    icon: BarChart3,
    title: 'Multi-Year Margin Stability & Sentiment Signal',
    caption: 'Illustrative Demonstration Dataset — combines Module 3 ratio bars & Module 5 polarity confidence.',
    bars: [
      { period: 'FY-21', rev: 62, margin: 44 },
      { period: 'FY-22', rev: 71, margin: 51 },
      { period: 'FY-23', rev: 80, margin: 58 },
      { period: 'FY-24', rev: 88, margin: 64 },
      { period: 'FY-25', rev: 95, margin: 70 },
    ],
  },
];

const REPORT_TEMPLATES = [
  {
    id: 'terminal',
    name: 'Terminal Overview Report',
    file: 'SAI_ANALYSIS_<TICKER>_Terminal_Overview_Report.pdf',
    highlights: ['Company KPI summary table', 'High-res SVG price & volume chart', 'Recent OHLCV trading records'],
  },
  {
    id: 'fundamental',
    name: 'Fundamental Analysis & Statements',
    file: 'SAI_ANALYSIS_<TICKER>_Fundamental_Analysis_Report.pdf',
    highlights: ['Valuation & profitability ratios', '5-Year historical & peer bar charts', 'Income, Balance Sheet & Cash Flow tables'],
  },
  {
    id: 'technical',
    name: 'Technical & ML Forecast Report',
    file: 'SAI_ANALYSIS_<TICKER>_Technical_ML_Report.pdf',
    highlights: ['OLS trend, SMA/EMA, RSI & MACD metrics', 'ML Actual vs Predicted & evaluation metrics', 'High-res embedded indicator SVGs'],
  },
  {
    id: 'compare',
    name: 'Multi-Stock Comparison Report',
    file: 'SAI_ANALYSIS_<A>_<B>_Comparison_Report.pdf',
    highlights: ['Side-by-side return, volatility & RSI matrix', 'Normalized baseline chart', 'Signal & trend summary'],
  },
  {
    id: 'news',
    name: 'News, Sentiment & Conflicts Report',
    file: 'SAI_ANALYSIS_<TICKER>_News_Sentiment_Report.pdf',
    highlights: ['Articles, official announcements & corporate events', 'Financial developments & sentiment scores', 'Conflicts & uncertainty findings with source URLs'],
  },
];

export default function VisualizationAndReportsSection() {
  const [vizId, setVizId] = useState('ohlc');
  const [hoverIdx, setHoverIdx] = useState(5);
  const [reportId, setReportId] = useState('fundamental');

  const activeViz = VIZ_MODES.find((v) => v.id === vizId) || VIZ_MODES[0];
  const activeReport = REPORT_TEMPLATES.find((r) => r.id === reportId) || REPORT_TEMPLATES[0];

  return (
    <section className="relative z-10 py-20 sm:py-28 border-t border-white/[0.06]">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-24">
        {/* Phase 9 — Financial Data Visualization Showcase */}
        <div className="scroll-reveal space-y-8">
          <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
            <div className="space-y-3 max-w-2xl">
              <span className="text-xs font-mono font-semibold uppercase tracking-[0.2em] text-cyan-400">
                Visual Intelligence Layer
              </span>
              <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                Interactive Charts Engineered for Clarity
              </h2>
            </div>

            <div className="flex flex-wrap gap-2">
              {VIZ_MODES.map((m) => {
                const Icon = m.icon;
                const active = m.id === vizId;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setVizId(m.id)}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold transition-all ${
                      active
                        ? 'border-cyan-400/60 bg-cyan-500/15 text-cyan-200 shadow-[0_0_20px_rgba(34,211,238,0.18)]'
                        : 'border-white/10 bg-white/[0.03] text-slate-300 hover:border-white/25 hover:text-white'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    <span>{m.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div
            data-cursor-label="EXPLORE"
            className="rounded-2xl border border-white/[0.11] bg-[#080D19]/90 p-5 sm:p-8 shadow-[0_24px_70px_rgba(0,0,0,0.55)]"
          >
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.08] pb-4 mb-6">
              <div>
                <h3 className="text-lg font-bold text-white">{activeViz.title}</h3>
                <p className="text-xs font-mono text-slate-400 mt-1">{activeViz.caption}</p>
              </div>
              <span className="rounded-md border border-amber-400/30 bg-amber-500/10 px-2.5 py-1 text-[10px] font-mono font-semibold text-amber-200 uppercase">
                Sample Dataset
              </span>
            </div>

            {vizId === 'ohlc' && (
              <div className="space-y-3">
                <svg viewBox="0 0 640 220" className="w-full h-56 sm:h-64 overflow-visible">
                  {[40, 85, 130, 175].map((y) => (
                    <line key={y} x1="20" y1={y} x2="620" y2={y} stroke="rgba(148,163,184,0.12)" strokeDasharray="4 4" />
                  ))}
                  {activeViz.series.map((c, idx) => {
                    const x = 55 + idx * 74;
                    const toY = (val) => 175 - (val - 95) * 4.6;
                    const top = Math.min(toY(c.o), toY(c.c));
                    const height = Math.max(Math.abs(toY(c.c) - toY(c.o)), 4);
                    const bull = c.c >= c.o;
                    const color = bull ? '#22D3EE' : '#F43F5E';
                    const vh = (c.v / 90) * 34;
                    return (
                      <g key={c.d} className="cursor-pointer" onMouseEnter={() => setHoverIdx(idx)}>
                        {hoverIdx === idx && (
                          <line x1={x} y1="18" x2={x} y2="188" stroke="rgba(56,189,248,0.5)" strokeDasharray="3 3" />
                        )}
                        <rect x={x - 10} y={208 - vh} width="20" height={vh} rx="2" fill={bull ? 'rgba(34,211,238,0.25)' : 'rgba(244,63,94,0.22)'} />
                        <line x1={x} y1={toY(c.h)} x2={x} y2={toY(c.l)} stroke={color} strokeWidth="2" />
                        <rect x={x - 12} y={top} width="24" height={height} rx="2" fill={color} />
                        <text x={x} y="218" textAnchor="middle" fill="#94A3B8" fontSize="10" fontFamily="monospace">{c.d}</text>
                        <rect x={x - 30} y="10" width="60" height="200" fill="transparent" />
                      </g>
                    );
                  })}
                </svg>
                {activeViz.series[hoverIdx] && (
                  <div className="flex flex-wrap gap-5 rounded-lg border border-white/[0.07] bg-white/[0.03] px-4 py-2 text-xs font-mono text-slate-300">
                    <span className="text-cyan-300 font-bold">{activeViz.series[hoverIdx].d}</span>
                    <span>Open: <strong className="text-white">{activeViz.series[hoverIdx].o}</strong></span>
                    <span>High: <strong className="text-cyan-300">{activeViz.series[hoverIdx].h}</strong></span>
                    <span>Low: <strong className="text-rose-400">{activeViz.series[hoverIdx].l}</strong></span>
                    <span>Close: <strong className="text-emerald-300">{activeViz.series[hoverIdx].c}</strong></span>
                    <span>Vol: <strong className="text-white">{activeViz.series[hoverIdx].v}M (Sample)</strong></span>
                  </div>
                )}
              </div>
            )}

            {vizId === 'technical' && (
              <svg viewBox="0 0 640 220" className="w-full h-56 sm:h-64 overflow-visible">
                {[40, 90, 140, 185].map((y) => (
                  <line key={y} x1="20" y1={y} x2="620" y2={y} stroke="rgba(148,163,184,0.12)" strokeDasharray="4 4" />
                ))}
                <polyline
                  points={activeViz.pointsActual.map((v, i) => `${55 + i * 74},${185 - (v - 104) * 4.5}`).join(' ')}
                  fill="none"
                  stroke="#38BDF8"
                  strokeWidth="3"
                  strokeLinecap="round"
                />
                <polyline
                  points={activeViz.pointsForecast.map((v, i) => `${55 + i * 74},${185 - (v - 104) * 4.5}`).join(' ')}
                  fill="none"
                  stroke="#A78BFA"
                  strokeWidth="2.5"
                  strokeDasharray="6 5"
                  strokeLinecap="round"
                />
                <text x="55" y="28" fill="#38BDF8" fontSize="11" fontFamily="monospace">— Observed Close Curve</text>
                <text x="235" y="28" fill="#A78BFA" fontSize="11" fontFamily="monospace">- - ML Forecast Horizon Curve</text>
              </svg>
            )}

            {vizId === 'compare' && (
              <svg viewBox="0 0 640 220" className="w-full h-56 sm:h-64 overflow-visible">
                <line x1="30" y1="175" x2="615" y2="175" stroke="rgba(148,163,184,0.3)" strokeDasharray="4 4" />
                <text x="30" y="192" fill="#94A3B8" fontSize="10" fontFamily="monospace">0.0% Baseline</text>
                <polyline
                  points={activeViz.assetA.map((v, i) => `${55 + i * 74},${175 - v * 12}`).join(' ')}
                  fill="none"
                  stroke="#22D3EE"
                  strokeWidth="3"
                  strokeLinecap="round"
                />
                <polyline
                  points={activeViz.assetB.map((v, i) => `${55 + i * 74},${175 - v * 12}`).join(' ')}
                  fill="none"
                  stroke="#F59E0B"
                  strokeWidth="3"
                  strokeLinecap="round"
                />
                <text x="55" y="28" fill="#22D3EE" fontSize="11" fontFamily="monospace">Sample Equity A (+10.2%)</text>
                <text x="245" y="28" fill="#F59E0B" fontSize="11" fontFamily="monospace">Sample Equity B (+6.4%)</text>
              </svg>
            )}

            {vizId === 'fundamental' && (
              <div className="grid grid-cols-5 gap-4 h-56 items-end pt-6 px-2">
                {activeViz.bars.map((b) => (
                  <div key={b.period} className="flex flex-col items-center justify-end h-full gap-2">
                    <div className="flex items-end gap-1.5 w-full justify-center h-40">
                      <div className="w-5 sm:w-7 rounded-t bg-blue-500/80" style={{ height: `${b.rev}%` }} title={`Revenue Index ${b.rev}`} />
                      <div className="w-5 sm:w-7 rounded-t bg-cyan-400/85" style={{ height: `${b.margin}%` }} title={`Margin Index ${b.margin}`} />
                    </div>
                    <span className="text-xs font-mono text-slate-300">{b.period}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Phase 11 — Reports & Research Outputs */}
        <div className="scroll-reveal grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-5 space-y-5">
            <div className="inline-flex items-center gap-2 text-xs font-mono font-semibold uppercase tracking-[0.2em] text-cyan-400">
              <FileSpreadsheet className="h-4 w-4" />
              <span>Publication-Grade Exports</span>
            </div>
            <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              Structured PDF Research Reports Across Every Module
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed">
              Convert loaded market data, fundamental statements, technical forecasts, comparisons, and news sentiment intelligence into multi-page PDF documents with repeating table headers, aspect-preserved charts, and clear limitations.
            </p>
            <p className="text-xs font-mono text-slate-400 border-l border-blue-500/40 pl-3">
              Note: Report generation depends on loaded stock data and authenticated user watchlist or archive records.
            </p>

            <div className="flex flex-wrap gap-2 pt-1">
              {REPORT_TEMPLATES.map((tpl) => (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => setReportId(tpl.id)}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-all ${
                    reportId === tpl.id
                      ? 'border-blue-400/60 bg-blue-500/20 text-white'
                      : 'border-white/10 bg-white/[0.03] text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {tpl.name}
                </button>
              ))}
            </div>
          </div>

          <div className="lg:col-span-7">
            <div className="rounded-2xl border border-white/[0.12] bg-gradient-to-br from-[#0F172A] via-[#0B1220] to-[#070B14] p-6 sm:p-8 shadow-[0_24px_80px_rgba(0,0,0,0.6)] space-y-5">
              <div className="flex items-start justify-between gap-4 border-b border-white/[0.08] pb-4">
                <div>
                  <span className="text-[10px] font-mono uppercase tracking-[0.18em] text-cyan-300">
                    SAI ANALYSIS · PDF Engine
                  </span>
                  <h3 className="text-lg font-extrabold text-white mt-1">{activeReport.name}</h3>
                  <code className="text-[11px] text-slate-400 mt-1 block break-all">{activeReport.file}</code>
                </div>
                <Link
                  to="/dashboard"
                  className="shrink-0 inline-flex items-center gap-1 rounded-lg border border-cyan-400/35 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/20"
                >
                  <span>Open Terminal</span>
                  <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              <div className="space-y-2.5">
                {activeReport.highlights.map((h) => (
                  <div
                    key={h}
                    className="flex items-center gap-2.5 rounded-lg border border-white/[0.07] bg-white/[0.03] px-3.5 py-2.5 text-xs text-slate-200"
                  >
                    <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
                    <span>{h}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
