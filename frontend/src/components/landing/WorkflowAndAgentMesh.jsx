import React from 'react';
import {
  Search,
  Database,
  Building2,
  LineChart,
  BrainCircuit,
  Newspaper,
  GitCompare,
  FileText,
  Cpu,
} from 'lucide-react';

const WORKFLOW_STEPS = [
  { step: '01', title: 'Search Company or Stock', detail: 'Locate equities across NSE, BSE, NASDAQ & NYSE via debounced autocomplete.', icon: Search },
  { step: '02', title: 'Collect & Validate Data', detail: 'Retrieve OHLCV history and screen gaps, nulls, and outliers.', icon: Database },
  { step: '03', title: 'Analyze Fundamentals', detail: 'Inspect Income, Balance Sheet, Cash Flow, ratios, and peer medians.', icon: Building2 },
  { step: '04', title: 'Examine Technicals', detail: 'Evaluate trend regression, SMA, EMA, RSI (14), MACD, and volatility.', icon: LineChart },
  { step: '05', title: 'Explore ML Forecasting', detail: 'Review scikit-learn & XGBoost predictive models and evaluation scores.', icon: BrainCircuit },
  { step: '06', title: 'News & Sentiment', detail: 'Analyze filings, events, sentiment polarity, and conflicting figures.', icon: Newspaper },
  { step: '07', title: 'Compare Research Insights', detail: 'Benchmark up to 4 stocks side-by-side on a normalized % baseline.', icon: GitCompare },
  { step: '08', title: 'Export Research Reports', detail: 'Generate multi-page branded PDF reports with charts & tables.', icon: FileText },
];

const AGENT_NODES = [
  {
    name: 'Market Data & Validation',
    role: 'OHLCV Ingestion · Gap & Outlier Cleaning',
    x: 'left',
    color: 'border-cyan-400/40 bg-cyan-500/10 text-cyan-300',
  },
  {
    name: 'Fundamental Analysis',
    role: '3 Statements · Accounting Audit · Peer Medians',
    x: 'left',
    color: 'border-blue-400/40 bg-blue-500/10 text-blue-300',
  },
  {
    name: 'Technical & ML Forecast',
    role: 'Indicators · Multi-Stock · scikit-learn / XGBoost',
    x: 'right',
    color: 'border-violet-400/40 bg-violet-500/10 text-violet-300',
  },
  {
    name: 'News & Sentiment',
    role: '6 Views · Filings · Conflict Detection',
    x: 'right',
    color: 'border-emerald-400/40 bg-emerald-500/10 text-emerald-300',
  },
];

export default function WorkflowAndAgentMesh() {
  return (
    <section className="relative z-10 py-20 sm:py-28 border-t border-white/[0.06] bg-[#060911]/70">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-24">
        {/* Phase 8 — Research Workflow Storytelling */}
        <div className="space-y-10">
          <div className="scroll-reveal flex flex-col md:flex-row md:items-end justify-between gap-4">
            <div className="space-y-3 max-w-2xl">
              <span className="text-xs font-mono font-semibold uppercase tracking-[0.2em] text-cyan-400">
                End-to-End Research Workflow
              </span>
              <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                From Ticker Lookup to Exportable Research Output
              </h2>
            </div>
            <p className="text-xs font-mono text-slate-400 max-w-sm border-l border-cyan-500/40 pl-3">
              Built strictly for analytical financial research and structured reporting—never automated order execution or investment guarantees.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {WORKFLOW_STEPS.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.step}
                  className="scroll-reveal group relative rounded-xl border border-white/[0.08] bg-[#0A101E]/85 p-5 hover:border-cyan-400/40 transition-all duration-300"
                >
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-mono font-bold text-cyan-400">{item.step}</span>
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/10 bg-white/[0.03] text-slate-300 group-hover:text-cyan-300 group-hover:border-cyan-400/40 transition-colors">
                      <Icon className="h-4 w-4" />
                    </div>
                  </div>
                  <h3 className="text-sm font-bold text-white mb-1.5">{item.title}</h3>
                  <p className="text-xs text-slate-400 leading-relaxed">{item.detail}</p>
                </div>
              );
            })}
          </div>
        </div>

        {/* Phase 10 — AI Research Intelligence Architecture Mesh */}
        <div className="scroll-reveal rounded-2xl border border-white/[0.1] bg-gradient-to-br from-[#0B1222] via-[#080D19] to-[#05070C] p-6 sm:p-10 space-y-8">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-white/[0.08] pb-6">
            <div className="space-y-2 max-w-2xl">
              <div className="inline-flex items-center gap-2 text-xs font-mono uppercase tracking-[0.18em] text-blue-400">
                <Cpu className="h-4 w-4" />
                <span>Multi-Agent Information Flow</span>
              </div>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
                Coordinated Domain Intelligence
              </h2>
              <p className="text-sm text-slate-300">
                Each ticker selection dispatches structured queries across four analytical domains orchestrated through the unified Research Terminal, keeping API contracts isolated, testable, and transparent.
              </p>
            </div>
            <div className="shrink-0 rounded-xl border border-emerald-400/30 bg-emerald-500/10 px-4 py-2.5 text-xs font-mono text-emerald-200">
              Scope Active: Modules 1–5
            </div>
          </div>

          {/* Connected Node Mesh */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
            <div className="space-y-4">
              {AGENT_NODES.slice(0, 2).map((node) => (
                <div
                  key={node.name}
                  className="rounded-xl border border-white/[0.09] bg-white/[0.03] p-4 flex items-center justify-between gap-3"
                >
                  <div>
                    <div className="text-sm font-bold text-white">{node.name}</div>
                    <div className="text-xs text-slate-400 mt-0.5">{node.role}</div>
                  </div>
                  <span className={`px-2 py-0.5 rounded border text-[10px] font-mono ${node.color}`}>
                    Active
                  </span>
                </div>
              ))}
            </div>

            {/* Central Research Hub Node */}
            <div className="relative flex flex-col items-center justify-center py-6 px-4 rounded-2xl border border-cyan-400/40 bg-gradient-to-b from-blue-600/20 to-cyan-500/10 text-center shadow-[0_0_50px_rgba(37,99,235,0.2)]">
              <div className="h-3 w-3 rounded-full bg-cyan-400 shadow-[0_0_16px_#22d3ee] mb-3" />
              <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-cyan-300">
                Core Workspace Hub
              </div>
              <div className="text-lg font-extrabold text-white mt-1">SAI Research Terminal</div>
              <p className="text-xs text-slate-300 mt-2 max-w-xs">
                Synthesizes validated candles, financial statements, technical forecasts, and news conflicts into interactive dashboards & PDFs.
              </p>
            </div>

            <div className="space-y-4">
              {AGENT_NODES.slice(2, 4).map((node) => (
                <div
                  key={node.name}
                  className="rounded-xl border border-white/[0.09] bg-white/[0.03] p-4 flex items-center justify-between gap-3"
                >
                  <div>
                    <div className="text-sm font-bold text-white">{node.name}</div>
                    <div className="text-xs text-slate-400 mt-0.5">{node.role}</div>
                  </div>
                  <span className={`px-2 py-0.5 rounded border text-[10px] font-mono ${node.color}`}>
                    Active
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
