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
  LoaderCircle,
  Newspaper,
  Play,
  RefreshCw,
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyAgent, setBusyAgent] = useState('');

  useEffect(() => {
    let active = true;
    let timer = null;

    const loadTask = async () => {
      try {
        const { data } = await api.get(`/research/${taskId}`);
        if (!active) return;
        setTask(data);
        setLoading(false);

        const isActive =
          data.status === 'in_progress' ||
          [data.fundamental_status, data.technical_status, data.news_status].some(
            (s) => s === 'running' || (data.status === 'in_progress' && s === 'pending')
          );
        if (isActive && data.status !== 'not_started') {
          timer = setTimeout(loadTask, 1200);
        }
      } catch (err) {
        if (!active) return;
        setError(err.response?.data?.detail || 'Unable to load research session.');
        setLoading(false);
      }
    };

    setLoading(true);
    loadTask();

    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [taskId]);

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
                    <span className={`status-pill mini ${st === 'completed' ? 'completed' : st === 'failed' ? 'failed' : st === 'not_requested' ? 'muted' : 'processing'}`}>
                      {st === 'running' && <LoaderCircle className="spin" size={11} style={{ marginRight: 4 }} />}
                      {st === 'not_requested'
                        ? 'Not Requested'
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

                  {st === 'failed' && (
                    <>
                      <div className="alert error" style={{ marginBottom: 10 }}>
                        {errMsg || `${label} failed.`}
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
        </div>
      )}
    </div>
  );
}
