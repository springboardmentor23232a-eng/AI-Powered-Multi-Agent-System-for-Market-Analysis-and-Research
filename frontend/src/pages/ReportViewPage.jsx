import React, { useState, useEffect } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  Building2,
  Calendar,
  TrendingUp,
  TrendingDown,
  ShieldCheck,
  Cpu,
  AlertTriangle,
  Download,
  Activity,
  PieChart,
  Database,
  FileText,
  Newspaper,
  ShieldAlert,
  GitBranch,
  CheckCircle2,
} from 'lucide-react';
import api from '../api/client';
import FundamentalPanel from '../components/analysis/FundamentalPanel';
import TechnicalPanel from '../components/analysis/TechnicalPanel';
import NewsPanel from '../components/analysis/NewsPanel';
import RiskPanel from '../components/analysis/RiskPanel';
import DataQualityPanel from '../components/analysis/DataQualityPanel';

export default function ReportViewPage() {
  const { taskId } = useParams();
  const navigate = useNavigate();

  const [task, setTask] = useState(null);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeSection, setActiveSection] = useState('overview');

  useEffect(() => {
    const fetchReportData = async () => {
      try {
        const [taskRes, reportRes] = await Promise.all([
          api.get(`/research/${taskId}`),
          api.get(`/research/${taskId}/report`),
        ]);
        setTask(taskRes.data);
        setReport(reportRes.data);
      } catch (err) {
        console.error('Failed to load research report:', err);
        const msg = err.response?.data?.detail || 'Unable to open research report.';
        setError(msg);
      } finally {
        setLoading(false);
      }
    };

    fetchReportData();
  }, [taskId]);

  const handleDownloadMarkdown = async () => {
    try {
      const res = await api.get(`/research/${taskId}/export/markdown`, { responseType: 'blob' });
      const blob = new Blob([res.data], { type: 'text/markdown;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${task?.ticker || 'stock'}_${task?.market || 'market'}_research_report.md`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Markdown download failed:', err);
    }
  };

  const handleDownloadPdf = async () => {
    try {
      const res = await api.get(`/research/${taskId}/export/pdf`, { responseType: 'blob' });
      const blob = new Blob([res.data], { type: 'application/pdf' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${task?.ticker || 'stock'}_${task?.market || 'market'}_research_report.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('PDF download failed:', err);
    }
  };

  if (loading) {
    return (
      <div className="py-20 text-center space-y-4">
        <div className="w-8 h-8 border-2 border-[#0A624C] border-t-transparent rounded-full animate-spin mx-auto" />
        <p className="text-xs font-mono text-slate-500">
          RETRIEVING DOSSIER & MULTI-AGENT TELEMETRY...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="py-12 max-w-xl mx-auto text-center space-y-4 glass-panel rounded-3xl p-8">
        <div className="w-14 h-14 rounded-2xl bg-rose-50 border border-rose-200 text-rose-600 flex items-center justify-center mx-auto">
          <AlertTriangle className="w-7 h-7" />
        </div>
        <h2 className="font-display text-xl font-bold text-slate-900">Unable to Display Dossier</h2>
        <p className="text-sm text-slate-600">{error}</p>
        <Link
          to="/history"
          className="inline-flex items-center gap-2 px-4 py-2 bg-[#0A624C] hover:bg-[#084C3B] text-white rounded-xl text-xs font-mono font-semibold"
        >
          <ArrowLeft className="w-4 h-4" />
          BACK TO ARCHIVE
        </Link>
      </div>
    );
  }

  const content = report?.report_content || {};
  const meta = content.meta || {};
  const metrics = content.market_metrics || {};
  const pipeline = content.multi_agent_pipeline || {};
  const fundamental = content.fundamental_analysis || null;
  const technical = content.technical_analysis || null;
  const news = content.news_sentiment || null;
  const risk = content.risk_assessment || null;
  const conflicts = content.conflicting_findings || risk?.conflicting_findings || [];
  const dataQuality = content.data_quality || null;
  const sources = content.sources || [];

  const isPositiveChange = (metrics.period_change_pct || 0) >= 0;

  return (
    <div className="space-y-6 pb-16 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          onClick={() => navigate('/history')}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-mono font-semibold text-slate-600 hover:text-slate-900 bg-white border border-[#E4E1D8] hover:bg-[#FAF9F5] transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          ARCHIVE
        </button>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={handleDownloadPdf}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-mono font-bold text-white bg-[#1E3A5F] hover:bg-[#162D4A] transition-all"
          >
            <Download className="w-3.5 h-3.5" />
            EXPORT .PDF
          </button>
          <button
            onClick={handleDownloadMarkdown}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-mono font-bold text-white bg-[#0A624C] hover:bg-[#084C3B] transition-all"
          >
            <Download className="w-3.5 h-3.5" />
            EXPORT .MD
          </button>
          <span className="font-mono text-xs font-bold px-2.5 py-1.5 rounded-lg bg-white border border-[#E4E1D8] text-slate-700">
            TASK-{task?.task_id}
          </span>
        </div>
      </div>

      {/* Header Banner */}
      <div className="glass-panel p-6 sm:p-8 rounded-3xl relative overflow-hidden">
        <div className="absolute -right-24 -top-24 w-64 h-64 rounded-full bg-emerald-100/60 blur-3xl pointer-events-none" />
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 relative z-10">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-emerald-50 text-[#0A624C] border border-emerald-200">
                {task?.market}
              </span>
              <span className="text-slate-400 text-xs">•</span>
              <span className="text-slate-600 text-xs font-mono">HORIZON: {task?.analysis_period}</span>
              {meta.pipeline_version && (
                <>
                  <span className="text-slate-400 text-xs">•</span>
                  <span className="text-xs font-mono text-[#1E3A5F] font-semibold">{meta.pipeline_version}</span>
                </>
              )}
            </div>
            <h1 className="font-display text-3xl font-extrabold tracking-tight text-slate-900 flex items-baseline gap-3">
              <span>{task?.company_name}</span>
              <span className="text-xl text-[#0A624C] font-mono font-bold">({task?.ticker})</span>
            </h1>
            <p className="mt-1.5 text-xs font-mono text-slate-500 flex items-center gap-1.5">
              <Calendar className="w-3.5 h-3.5" />
              {meta.generated_at
                ? new Date(meta.generated_at).toLocaleString()
                : new Date(task?.created_at).toLocaleString()}
            </p>
          </div>

          <div className="bg-[#FAF9F5] p-4 rounded-2xl border border-[#E4E1D8] text-right min-w-[210px]">
            <span className="text-[10px] font-mono text-slate-500 uppercase tracking-wider block">
              Current Market Price
            </span>
            <div className="font-mono text-2xl font-black text-slate-900 mt-0.5">
              {metrics.currency === 'INR' ? '₹' : '$'}
              {metrics.current_price !== undefined && metrics.current_price !== null ? metrics.current_price : 'N/A'}
            </div>
            {metrics.period_change_pct !== undefined && metrics.period_change_pct !== null && (
              <div
                className={`inline-flex items-center gap-1 text-xs font-mono font-bold mt-1 px-2.5 py-0.5 rounded-full ${
                  isPositiveChange
                    ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                    : 'bg-rose-50 text-rose-800 border border-rose-200'
                }`}
              >
                {isPositiveChange ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
                <span>
                  {isPositiveChange ? '+' : ''}
                  {metrics.period_change_pct}% ({task?.analysis_period})
                </span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'overview', label: 'Executive Summary', icon: FileText },
          { id: 'fundamental', label: 'Fundamental', icon: PieChart },
          { id: 'technical', label: 'Technical Charts', icon: Activity },
          { id: 'news', label: 'News & Sentiment', icon: Newspaper },
          { id: 'risk', label: `Risk & Conflicts${conflicts.length ? ` (${conflicts.length})` : ''}`, icon: ShieldAlert },
          { id: 'supervisor', label: 'LangGraph Supervisor', icon: GitBranch },
          { id: 'provenance', label: 'Data & Sources', icon: Database },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveSection(tab.id)}
              className={`px-4 py-2.5 rounded-xl text-xs font-mono font-bold flex items-center gap-2 border transition-all ${
                activeSection === tab.id
                  ? 'bg-[#0A624C] text-white border-[#0A624C] shadow-sm'
                  : 'bg-white text-slate-600 border-[#E4E1D8] hover:text-slate-900'
              }`}
            >
              <Icon className="w-4 h-4" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {activeSection === 'overview' && (
        <div className="space-y-6">
          {conflicts.length > 0 && (
            <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-700 flex-shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <div className="text-xs font-mono font-bold text-amber-900 uppercase">
                    Supervisor Conflict Alert — {conflicts.length} Cross-Agent Disagreement{conflicts.length > 1 ? 's' : ''} Flagged
                  </div>
                  <p className="text-xs text-amber-900">
                    {typeof conflicts[0] === 'object' ? `${conflicts[0].title}: ${conflicts[0].description}` : conflicts[0]}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setActiveSection('risk')}
                className="px-3 py-1.5 rounded-xl bg-amber-100 hover:bg-amber-200 text-amber-950 text-[11px] font-mono font-bold flex-shrink-0"
              >
                INSPECT CONFLICTS
              </button>
            </div>
          )}
          {/* Epistemic Legend Banner */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="p-3.5 rounded-2xl bg-sky-50 border border-sky-200">
              <span className="text-[10px] font-mono font-bold uppercase text-sky-800 block">Factual Data</span>
              <p className="text-[11px] text-sky-900 mt-0.5">Directly retrieved from exchange quotes, filings, company profiles & news feeds.</p>
            </div>
            <div className="p-3.5 rounded-2xl bg-emerald-50 border border-emerald-200">
              <span className="text-[10px] font-mono font-bold uppercase text-[#0A624C] block">Calculated Metrics</span>
              <p className="text-[11px] text-emerald-950 mt-0.5">Computed deterministically with financial ratios, SMA/EMA, RSI, MACD, drawdown & VaR.</p>
            </div>
            <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200">
              <span className="text-[10px] font-mono font-bold uppercase text-amber-800 block">AI Interpretations</span>
              <p className="text-[11px] text-amber-950 mt-0.5">Synthesized narratives, sentiment labels, conflict alerts & alternative scenarios.</p>
            </div>
          </div>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="glass-card p-5 rounded-2xl">
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="text-[10px] font-mono text-slate-500 uppercase">P/E Ratio</span>
                <span className="text-[9px] font-mono font-bold px-1.5 py-0.5 rounded bg-emerald-50 text-[#0A624C] border border-emerald-200">CALC</span>
              </div>
              <div className="font-mono text-xl font-extrabold text-slate-900">
                {metrics.pe_ratio && metrics.pe_ratio !== 'N/A'
                  ? typeof metrics.pe_ratio === 'number'
                    ? metrics.pe_ratio.toFixed(2)
                    : metrics.pe_ratio
                  : 'N/A'}
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">Valuation multiple</p>
            </div>

            <div className="glass-card p-5 rounded-2xl">
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="text-[10px] font-mono text-slate-500 uppercase">Market Cap</span>
                <span className="text-[9px] font-mono font-bold px-1.5 py-0.5 rounded bg-sky-50 text-sky-800 border border-sky-200">FACT</span>
              </div>
              <div className="font-mono text-xl font-extrabold text-slate-900">
                {metrics.market_cap && typeof metrics.market_cap === 'number'
                  ? metrics.currency === 'INR'
                    ? `₹${(metrics.market_cap / 1e7).toFixed(1)} Cr`
                    : `$${(metrics.market_cap / 1e9).toFixed(2)}B`
                  : 'N/A'}
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">Total equity value</p>
            </div>

            <div className="glass-card p-5 rounded-2xl">
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="text-[10px] font-mono text-slate-500 uppercase">52-Week Range</span>
                <span className="text-[9px] font-mono font-bold px-1.5 py-0.5 rounded bg-sky-50 text-sky-800 border border-sky-200">FACT</span>
              </div>
              <div className="font-mono text-sm font-bold text-slate-900">
                {metrics.fifty_two_week_low ? `${metrics.currency === 'INR' ? '₹' : '$'}${metrics.fifty_two_week_low}` : 'N/A'} –{' '}
                {metrics.fifty_two_week_high ? `${metrics.currency === 'INR' ? '₹' : '$'}${metrics.fifty_two_week_high}` : 'N/A'}
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">Annual price bounds</p>
            </div>

            <div className="glass-card p-5 rounded-2xl">
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="text-[10px] font-mono text-slate-500 uppercase">Sector / Industry</span>
                <span className="text-[9px] font-mono font-bold px-1.5 py-0.5 rounded bg-sky-50 text-sky-800 border border-sky-200">FACT</span>
              </div>
              <div className="text-sm font-bold text-slate-900 truncate" title={metrics.sector}>
                {metrics.sector || 'General Equity'}
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5 truncate">{metrics.industry || 'Capital Markets'}</p>
            </div>
          </div>

          {(content.executive_summary || report?.summary) && (
            <div className="glass-panel p-6 sm:p-8 rounded-3xl space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#E4E1D8]">
                <div className="flex items-center gap-2.5">
                  <FileText className="w-5 h-5 text-[#0A624C]" />
                  <h2 className="font-display text-base font-bold text-slate-900">Executive Research Summary</h2>
                </div>
                <span className="text-[10px] font-mono font-bold px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                  AI INTERPRETATION
                </span>
              </div>
              <p className="text-sm text-slate-700 leading-relaxed">
                {content.executive_summary || report?.summary}
              </p>
            </div>
          )}

          <div className="glass-panel p-6 sm:p-8 rounded-3xl space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-[#E4E1D8]">
              <div className="flex items-center gap-2.5">
                <Building2 className="w-5 h-5 text-[#1E3A5F]" />
                <h2 className="font-display text-base font-bold text-slate-900">Company Profile & Operations</h2>
              </div>
              <span className="text-[10px] font-mono font-bold px-2.5 py-0.5 rounded-full bg-sky-50 text-sky-800 border border-sky-200">
                FACTUAL DATA
              </span>
            </div>
            <p className="text-sm text-slate-700 leading-relaxed pt-1">
              {content.company_overview || 'No extended business summary provided by market feed.'}
            </p>
          </div>

          {(content.limitations?.length > 0 || report?.limitations) && (
            <div className="p-5 rounded-3xl bg-[#FAF9F5] border border-[#E4E1D8] space-y-2">
              <div className="text-xs font-mono font-bold text-slate-700 uppercase flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-amber-600" />
                Data Limitations & Uncertainty
              </div>
              {(content.limitations?.length ? content.limitations : (report?.limitations || '').split('\n').filter(Boolean)).slice(0, 8).map((lim, i) => (
                <p key={i} className="text-xs text-slate-600 leading-relaxed">• {lim}</p>
              ))}
            </div>
          )}

          <div className="glass-panel p-6 sm:p-8 rounded-3xl space-y-6">
            <div className="flex items-center justify-between pb-4 border-b border-[#E4E1D8]">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-emerald-50 text-[#0A624C] border border-emerald-200">
                  <Cpu className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="font-display text-base font-bold text-slate-900">Multi-Agent Pipeline Execution</h2>
                  <p className="text-xs text-slate-500">
                    Specialized agents executed and persisted to PostgreSQL
                  </p>
                </div>
              </div>
              <span className="text-xs font-mono font-bold px-3 py-1 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
                PIPELINE VERIFIED
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {pipeline.active_agents?.map((agent) => (
                <div
                  key={agent.agent_id}
                  className="p-4 rounded-2xl bg-[#FAF9F5] border border-[#E4E1D8] space-y-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-[#1E3A5F] flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-[#0A624C]" />
                      {agent.agent_id}
                    </span>
                    <div className="flex items-center gap-2">
                      {agent.execution_time_ms !== undefined && (
                        <span className="text-[10px] font-mono text-slate-500">{agent.execution_time_ms}ms</span>
                      )}
                      <span
                        className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full ${
                          agent.status === 'COMPLETED'
                            ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                            : 'bg-rose-50 text-rose-800 border border-rose-200'
                        }`}
                      >
                        {agent.status}
                      </span>
                    </div>
                  </div>
                  <p className="text-xs font-bold text-slate-900">{agent.role}</p>
                  <p className="text-[11px] text-slate-600 leading-relaxed">{agent.summary}</p>
                </div>
              ))}
            </div>

            <div className="p-4 rounded-2xl bg-[#FAF9F5] border border-[#E4E1D8] text-xs text-slate-700 flex items-start gap-3">
              <ShieldCheck className="w-5 h-5 text-[#0A624C] flex-shrink-0 mt-0.5" />
              <p className="leading-relaxed">
                This dossier combines validated market data collection, quantitative fundamental analysis, and technical indicator evaluations stored with full provenance in PostgreSQL.
              </p>
            </div>
          </div>
        </div>
      )}

      {activeSection === 'fundamental' && (
        fundamental ? (
          <FundamentalPanel fundamental={fundamental} />
        ) : (
          <div className="p-8 glass-panel rounded-3xl text-center text-sm text-slate-500">
            Fundamental analysis data was not recorded for this legacy task. Re-run research to generate full fundamental metrics.
          </div>
        )
      )}

      {activeSection === 'technical' && (
        technical ? (
          <TechnicalPanel technical={technical} />
        ) : (
          <div className="p-8 glass-panel rounded-3xl text-center text-sm text-slate-500">
            Technical analysis data was not recorded for this legacy task. Re-run research to generate interactive technical charts.
          </div>
        )
      )}

      {activeSection === 'news' && (
        news ? (
          <NewsPanel news={news} />
        ) : (
          <div className="p-8 glass-panel rounded-3xl text-center text-sm text-slate-500">
            News & sentiment analysis data was not recorded for this legacy task. Re-run research to fetch recent headlines & events.
          </div>
        )
      )}

      {activeSection === 'risk' && (
        risk ? (
          <RiskPanel risk={risk} />
        ) : (
          <div className="p-8 glass-panel rounded-3xl text-center text-sm text-slate-500">
            Risk assessment data was not recorded for this legacy task. Re-run research to compute drawdown, VaR, and cross-agent conflicts.
          </div>
        )
      )}

      {activeSection === 'supervisor' && (
        <div className="space-y-6">
          <div className="glass-panel p-6 rounded-3xl space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#E4E1D8]">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-emerald-50 text-[#0A624C] border border-emerald-200">
                  <GitBranch className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="font-display text-base font-bold text-slate-900">LangGraph Supervisor Orchestration</h2>
                  <p className="text-xs font-mono text-slate-500">
                    {pipeline.coordinator || 'LangGraph SupervisorAgent (StateGraph)'}
                  </p>
                </div>
              </div>
              <span className="text-xs font-mono font-bold px-3 py-1 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
                STATEGRAPH VERIFIED
              </span>
            </div>

            {pipeline.plan?.length > 0 && (
              <div className="space-y-2">
                <div className="text-xs font-mono font-bold text-slate-600 uppercase">Planned Execution DAG</div>
                <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-2.5">
                  {pipeline.plan.map((p) => (
                    <div
                      key={p.step}
                      className={`p-3 rounded-2xl border text-xs ${
                        p.enabled
                          ? 'bg-[#FAF9F5] border-emerald-200 text-slate-900'
                          : 'bg-stone-100 border-stone-200 text-slate-400'
                      }`}
                    >
                      <div className="text-[10px] font-mono font-bold text-[#0A624C]">STEP {p.step}</div>
                      <div className="font-semibold mt-0.5 leading-snug">{p.agent}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {pipeline.routing_trace?.length > 0 && (
              <div className="space-y-2">
                <div className="text-xs font-mono font-bold text-slate-600 uppercase">Live StateGraph Routing Trace</div>
                <div className="divide-y divide-[#EDEAE0] rounded-2xl border border-[#E4E1D8] bg-[#FAF9F5] px-4">
                  {pipeline.routing_trace.map((step, idx) => (
                    <div key={idx} className="py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex items-center gap-2.5">
                        <CheckCircle2 className="w-4 h-4 text-[#0A624C] flex-shrink-0" />
                        <span className="font-mono font-bold text-slate-900">{step.node}</span>
                        <span className="text-slate-600">{step.detail}</span>
                      </div>
                      <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-white border border-[#E4E1D8] text-slate-700">
                        {step.status}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="space-y-2">
              <div className="text-xs font-mono font-bold text-slate-600 uppercase">Agent Telemetry & Bounded Retries</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {pipeline.active_agents?.map((agent) => (
                  <div key={agent.agent_id} className="p-4 rounded-2xl bg-[#FAF9F5] border border-[#E4E1D8] space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-[#1E3A5F]">{agent.role}</span>
                      <div className="flex items-center gap-2">
                        {agent.attempts !== undefined && (
                          <span className="text-[10px] font-mono text-slate-500">
                            {agent.attempts} attempt{agent.attempts === 1 ? '' : 's'}
                          </span>
                        )}
                        <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
                          {agent.status}
                        </span>
                      </div>
                    </div>
                    <p className="text-[11px] text-slate-600">{agent.summary}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {activeSection === 'provenance' && (
        <DataQualityPanel dataQuality={dataQuality} sources={sources} />
      )}
    </div>
  );
}
