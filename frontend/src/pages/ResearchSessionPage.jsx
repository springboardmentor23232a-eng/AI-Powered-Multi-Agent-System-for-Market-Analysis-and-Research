import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  ArrowUpRight,
  CheckCircle2,
  Clock3,
  FileSpreadsheet,
  GitBranch,
  Layers,
  LoaderCircle,
  Newspaper,
  Play,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import api from '../services/api';

const AGENT_CONFIG = [
  {
    key: 'fundamental',
    label: 'Fundamental Analysis Agent',
    Icon: FileSpreadsheet,
    statusField: 'fundamental_status',
    availField: 'fundamental_report_available',
    errField: 'fundamental_error',
  },
  {
    key: 'technical',
    label: 'Technical & Forecast Agent',
    Icon: Activity,
    statusField: 'technical_status',
    availField: 'technical_report_available',
    errField: 'technical_error',
  },
  {
    key: 'news',
    label: 'News & Sentiment Agent',
    Icon: Newspaper,
    statusField: 'news_status',
    availField: 'news_report_available',
    errField: 'news_error',
  },
  {
    key: 'risk',
    label: 'Risk Analysis Agent',
    Icon: ShieldAlert,
    statusField: 'risk_status',
    availField: 'risk_report_available',
    errField: 'risk_error',
  },
];

const OVERALL_LABELS = {
  not_started: 'Not Started',
  in_progress: 'In Progress',
  completed: 'Completed',
  partially_completed: 'Partially Completed',
  failed: 'Failed',
};

export default function ResearchSessionPage() {
  const { taskId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  const [task, setTask] = useState(null);
  const [supervisorInfo, setSupervisorInfo] = useState(null);
  const [finalReport, setFinalReport] = useState(null);
  const [showTrace, setShowTrace] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyAgent, setBusyAgent] = useState('');

  const refreshAll = async (isActiveCheck = () => true) => {
    const [{ data }, supRes] = await Promise.all([
      api.get(`/research/${taskId}`),
      api.get(`/research/${taskId}/supervisor`).catch(() => ({ data: null })),
    ]);
    if (!isActiveCheck()) return null;
    setTask(data);
    if (supRes?.data) setSupervisorInfo(supRes.data);
    if (data.final_report_available) {
      try {
        const fr = await api.get(`/research/${taskId}/final-report`);
        if (isActiveCheck() && fr?.data) setFinalReport(fr.data);
      } catch {
        // final report unavailable
      }
    } else {
      setFinalReport(null);
    }
    return data;
  };

  useEffect(() => {
    let active = true;
    const init = async () => {
      setLoading(true);
      try {
        await refreshAll(() => active);
      } catch (err) {
        if (active) setError(err.response?.data?.detail || 'Unable to load research session.');
      } finally {
        if (active) setLoading(false);
      }
    };
    init();
    return () => {
      active = false;
    };
  }, [taskId]);

  useEffect(() => {
    if (!task) return undefined;
    const isActive =
      task.status === 'in_progress' ||
      [task.fundamental_status, task.technical_status, task.news_status, task.risk_status].some(
        (s) => s === 'running' || (task.status === 'in_progress' && s === 'pending')
      );
    if (!isActive || task.status === 'not_started') return undefined;

    let active = true;
    const timer = setTimeout(async () => {
      try {
        await refreshAll(() => active);
      } catch {
        // ignore transient poll error
      }
    }, 1200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [taskId, task]);

  const handleBack = () => {
    if (location.state?.from) {
      navigate(location.state.from);
    } else {
      navigate('/history');
    }
  };

  const handleStartSession = async () => {
    setBusyAgent('__run__');
    try {
      const { data } = await api.post(`/research/${taskId}/run?async_execution=true`);
      setTask(data);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to start research.');
    } finally {
      setBusyAgent('');
    }
  };

  const handleRetryAgent = async (agentKey) => {
    setBusyAgent(agentKey);
    try {
      const { data } = await api.post(`/research/${taskId}/retry/${agentKey}?async_execution=true`);
      setTask(data);
    } catch (err) {
      setError(err.response?.data?.detail || `Unable to retry ${agentKey}.`);
    } finally {
      setBusyAgent('');
    }
  };

  const handleStartAdditionalAgent = async (agentKey) => {
    setBusyAgent(agentKey);
    try {
      const { data } = await api.post(`/research/${taskId}/agents/${agentKey}?async_execution=true`);
      setTask(data);
    } catch (err) {
      setError(err.response?.data?.detail || `Unable to start ${agentKey}.`);
    } finally {
      setBusyAgent('');
    }
  };

  const execMap = {};
  (task?.executions || []).forEach((ex) => {
    execMap[ex.agent_type] = ex;
  });

  const overallStatus = task?.status || 'not_started';

  return (
    <div className="page report-page-wrap">
      <div className="report-page-topbar">
        <button type="button" className="subtle-btn compact" onClick={handleBack}>
          <ArrowLeft size={15} /> Back to Research History
        </button>
        {task && (
          <span className={`status-pill ${overallStatus === 'completed' ? 'completed' : overallStatus === 'partially_completed' ? 'partial' : overallStatus === 'failed' ? 'failed' : overallStatus === 'not_started' ? 'muted' : 'processing'}`}>
            {overallStatus === 'in_progress' && <LoaderCircle className="spin" size={12} style={{ marginRight: 5 }} />}
            {OVERALL_LABELS[overallStatus] || overallStatus}
          </span>
        )}
      </div>

      {loading ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Loading multi-agent research session…</span>
        </section>
      ) : error ? (
        <section className="card">
          <div className="alert error">
            <AlertCircle size={18} /> <span>{error}</span>
          </div>
        </section>
      ) : task && (
        <div className="dedicated-report-surface">
          <div className="news-overview-top" style={{ marginBottom: 18 }}>
            <div>
              <div className="eyebrow">MULTI-AGENT LIVE RESEARCH SESSION</div>
              <h2 style={{ margin: '4px 0' }}>{task.company_name} ({task.ticker} · {task.market})</h2>
              <p className="muted-caption">
                Fundamental Basis: <strong>{(task.reporting_basis || 'annual').toUpperCase()}</strong> ·{' '}
                Technical Range: <strong>{task.analysis_period}</strong> ·{' '}
                Horizon: <strong>{task.forecast_horizon ? `${task.forecast_horizon}d` : 'Adaptive (5/21d)'}</strong> ·{' '}
                News Window: <strong>{task.news_lookback_days || 30}d</strong>
              </p>
            </div>
            {overallStatus === 'not_started' && (
              <button
                type="button"
                className="table-action"
                disabled={busyAgent === '__run__'}
                onClick={handleStartSession}
              >
                {busyAgent === '__run__' ? <LoaderCircle className="spin" size={14} /> : <Play size={14} />} Start
              </button>
            )}
          </div>

          <div className="session-agent-grid">
            {AGENT_CONFIG.map(({ key, label, Icon, statusField, availField, errField }) => {
              const st = task[statusField] || 'not_requested';
              const avail = !!task[availField];
              const errMsg = task[errField];
              const exec = execMap[key];

              return (
                <article key={key} className="session-agent-card">
                  <div className="sac-top">
                    <div className="sac-title">
                      <Icon size={18} />
                      <strong>{label}</strong>
                    </div>
                    <span className={`status-pill mini ${st === 'completed' ? 'completed' : st === 'failed' ? 'failed' : (st === 'not_requested' || st === 'unavailable') ? 'muted' : 'processing'}`}>
                      {st === 'running' && <LoaderCircle className="spin" size={11} style={{ marginRight: 4 }} />}
                      {st === 'not_requested'
                        ? 'Not Requested'
                        : st === 'unavailable'
                        ? 'Unavailable'
                        : st === 'pending' && overallStatus === 'not_started'
                        ? 'Waiting to Start'
                        : st === 'pending'
                        ? 'Queued'
                        : st === 'running'
                        ? 'Running'
                        : st === 'completed'
                        ? 'Completed'
                        : 'Failed'}
                    </span>
                  </div>
                  {(exec?.retry_count > 0 || (task?.retry_counts?.[key] || 0) > 0) && (
                    <div className="sac-retry-note">
                      Automatic retries used: {exec?.retry_count ?? task?.retry_counts?.[key]}
                    </div>
                  )}

                  {st === 'completed' && avail && (
                    <>
                      <p className="sac-summary">{exec?.summary || 'Analysis completed and saved.'}</p>
                      <Link
                        to={`/research/${task.id}/${key}`}
                        state={{ from: `/research/${task.id}` }}
                        className="table-action"
                      >
                        <CheckCircle2 size={14} /> View Report <ArrowUpRight size={14} />
                      </Link>
                    </>
                  )}

                  {(st === 'running' || st === 'pending') && (
                    <p className="muted-caption" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <Clock3 size={14} />
                      {overallStatus === 'not_started'
                        ? 'Waiting for execution to start.'
                        : st === 'running'
                        ? 'Executing live data retrieval and analysis…'
                        : 'Queued for execution…'}
                    </p>
                  )}

                  {(st === 'failed' || st === 'unavailable') && (
                    <>
                      <div className={`alert ${st === 'unavailable' ? 'warning' : 'error'}`} style={{ marginBottom: 10 }}>
                        {errMsg || `${label} ${st === 'unavailable' ? 'unavailable due to missing prerequisite reports.' : 'failed.'}`}
                      </div>
                      <button
                        type="button"
                        className="table-action"
                        disabled={busyAgent === key}
                        onClick={() => handleRetryAgent(key)}
                      >
                        <RefreshCw size={13} className={busyAgent === key ? 'spin' : ''} /> Retry
                      </button>
                    </>
                  )}

                  {st === 'not_requested' && (
                    <div className="sac-unreq">
                      <p className="muted-caption">Not requested in initial launch.</p>
                      <button
                        type="button"
                        className="table-action"
                        disabled={busyAgent === key}
                        onClick={() => handleStartAdditionalAgent(key)}
                      >
                        <Play size={13} /> Start
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>

          {(supervisorInfo || (task.execution_plan && task.execution_plan.length > 0)) && (
            <section className="supervisor-panel">
              <div className="supervisor-panel-head">
                <div className="sac-title">
                  <GitBranch size={17} />
                  <strong>LangGraph Supervisor Orchestration</strong>
                  <span className={`status-pill mini ${
                    (supervisorInfo?.supervisor_status || task.supervisor_status) === 'completed'
                      ? 'completed'
                      : (supervisorInfo?.supervisor_status || task.supervisor_status) === 'failed'
                      ? 'failed'
                      : (supervisorInfo?.supervisor_status || task.supervisor_status) === 'partially_completed'
                      ? 'partial'
                      : 'processing'
                  }`}>
                    {OVERALL_LABELS[supervisorInfo?.supervisor_status || task.supervisor_status] ||
                      supervisorInfo?.supervisor_status ||
                      task.supervisor_status ||
                      'Planned'}
                  </span>
                </div>
                {(supervisorInfo?.execution_trace?.length > 0) && (
                  <button
                    type="button"
                    className="subtle-btn compact"
                    onClick={() => setShowTrace((v) => !v)}
                  >
                    {showTrace ? 'Hide Node Trace' : `View Node Trace (${supervisorInfo.execution_trace.length})`}
                  </button>
                )}
              </div>

              {(supervisorInfo?.execution_plan || task.execution_plan || []).length > 0 && (
                <div className="supervisor-plan-pills">
                  <span className="muted-caption">Execution Plan:</span>
                  {(supervisorInfo?.execution_plan || task.execution_plan || []).map((stepName) => (
                    <span key={stepName} className="sup-plan-chip">
                      {stepName.replace(/_/g, ' ')}
                    </span>
                  ))}
                </div>
              )}

              {supervisorInfo?.final_report_error && (
                <div className="alert error" style={{ marginTop: 10 }}>
                  Final report generation failed: {supervisorInfo.final_report_error}
                </div>
              )}

              {showTrace && supervisorInfo?.execution_trace?.length > 0 && (
                <div className="sup-trace-list">
                  {supervisorInfo.execution_trace.map((entry, idx) => (
                    <div key={`${entry.node}-${idx}`} className="sup-trace-row">
                      <span className="sup-trace-node">{entry.node}</span>
                      <span className="sup-trace-detail">{entry.detail}</span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {finalReport && (
            <section className="supervisor-final-report">
              <div className="supervisor-panel-head" style={{ marginBottom: 14 }}>
                <div className="sac-title">
                  <Layers size={18} />
                  <h3 style={{ margin: 0 }}>Consolidated Final Research Report</h3>
                </div>
                <span className={`status-pill mini ${
                  finalReport.final_status === 'completed'
                    ? 'completed'
                    : finalReport.final_status === 'partially_completed'
                    ? 'partial'
                    : 'failed'
                }`}>
                  {OVERALL_LABELS[finalReport.final_status] || finalReport.final_status}
                </span>
              </div>

              <div className="final-report-grid">
                <div className="fr-card">
                  <h4>1. Stock Information</h4>
                  <p className="muted-caption" style={{ margin: 0 }}>
                    {finalReport.stock_information?.company_name} ({finalReport.stock_information?.ticker} · {finalReport.stock_information?.market})
                  </p>
                  {finalReport.technical_analysis?.latest_actual_price != null && (
                    <p className="fr-meta">
                      Latest Price: <strong>{finalReport.technical_analysis.latest_actual_price} {finalReport.technical_analysis.currency || ''}</strong>
                      {finalReport.technical_analysis.latest_trading_date ? ` (${finalReport.technical_analysis.latest_trading_date})` : ''}
                    </p>
                  )}
                </div>

                <div className="fr-card">
                  <h4>2. Overall Research Summary</h4>
                  <p className="fr-body">
                    {typeof finalReport.overall_research_summary === 'string'
                      ? finalReport.overall_research_summary
                      : finalReport.overall_research_summary?.text || ''}
                  </p>
                </div>

                <div className="fr-card">
                  <h4>3. Fundamental Analysis</h4>
                  <p className="fr-body">
                    {finalReport.fundamental_analysis?.status === 'completed'
                      ? `${finalReport.fundamental_analysis.verdict || finalReport.fundamental_analysis.financial_health_status || 'Completed'} — ${finalReport.fundamental_analysis.synopsis || ''}`
                      : finalReport.fundamental_analysis?.reason || finalReport.fundamental_analysis?.note || `Status: ${finalReport.fundamental_analysis?.status || 'not_requested'}`}
                  </p>
                </div>

                <div className="fr-card">
                  <h4>4. Technical Analysis</h4>
                  <p className="fr-body">
                    {finalReport.technical_analysis?.status === 'completed'
                      ? `${finalReport.technical_analysis.overall_trend || 'Trend ready'}${finalReport.technical_analysis.forecast_outlook ? ` · Forecast: ${finalReport.technical_analysis.forecast_outlook} (${finalReport.technical_analysis.forecast_horizon || ''}d)` : ''} — ${finalReport.technical_analysis.summary || ''}`
                      : finalReport.technical_analysis?.reason || finalReport.technical_analysis?.note || `Status: ${finalReport.technical_analysis?.status || 'not_requested'}`}
                  </p>
                </div>

                <div className="fr-card">
                  <h4>5. News & Sentiment Analysis</h4>
                  <p className="fr-body">
                    {finalReport.news_and_sentiment_analysis?.status === 'completed'
                      ? `${finalReport.news_and_sentiment_analysis.overall_sentiment} (Net Score: ${finalReport.news_and_sentiment_analysis.net_sentiment_score ?? 'N/A'}, Articles: ${finalReport.news_and_sentiment_analysis.total_items_analyzed ?? 0}) — ${finalReport.news_and_sentiment_analysis.executive_summary || ''}`
                      : finalReport.news_and_sentiment_analysis?.reason || finalReport.news_and_sentiment_analysis?.note || `Status: ${finalReport.news_and_sentiment_analysis?.status || 'not_requested'}`}
                  </p>
                </div>

                <div className="fr-card">
                  <h4>6. Risk Analysis</h4>
                  <p className="fr-body">
                    {finalReport.risk_analysis?.status === 'completed'
                      ? `${finalReport.risk_analysis.category || 'Assessed'}${finalReport.risk_analysis.normalized_risk_score != null ? ` (${Number(finalReport.risk_analysis.normalized_risk_score).toFixed(1)}/100)` : ''} · Annualized Vol: ${finalReport.risk_analysis.annualized_volatility_percent ?? 'N/A'}% · Max Drawdown: ${finalReport.risk_analysis.maximum_drawdown_percent ?? 'N/A'}%`
                      : finalReport.risk_analysis?.reason || finalReport.risk_analysis?.note || `Status: ${finalReport.risk_analysis?.status || 'not_requested'}`}
                  </p>
                </div>

                <div className="fr-card">
                  <h4>7. Conflicting Findings ({finalReport.conflicting_findings?.conflict_count || 0})</h4>
                  <p className="fr-body">{finalReport.conflicting_findings?.summary || 'No cross-agent conflicts evaluated.'}</p>
                  {finalReport.conflicting_findings?.conflicts?.length > 0 && (
                    <ul className="fr-list">
                      {finalReport.conflicting_findings.conflicts.map((c, i) => (
                        <li key={i}>
                          <strong>{(c.agents_involved || []).join(' vs ')}:</strong> {c.explanation || c.finding_summary}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="fr-card">
                  <h4>8. Missing or Unavailable Information</h4>
                  {finalReport.missing_or_unavailable_information?.missing_agents?.length > 0 ? (
                    <ul className="fr-list">
                      {finalReport.missing_or_unavailable_information.missing_agents.map((m, i) => (
                        <li key={i}>
                          <strong>{m.agent} ({m.status}):</strong> {m.reason}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="fr-body">
                      All requested agents produced validated outputs.
                      {finalReport.missing_or_unavailable_information?.not_requested_agents?.length > 0
                        ? ` Not requested: ${finalReport.missing_or_unavailable_information.not_requested_agents.join(', ')}.`
                        : ''}
                    </p>
                  )}
                </div>

                <div className="fr-card fr-card-wide">
                  <h4>9. Research Limitations</h4>
                  <ul className="fr-list">
                    {(finalReport.research_limitations || []).map((lim, i) => (
                      <li key={i}>{lim}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
