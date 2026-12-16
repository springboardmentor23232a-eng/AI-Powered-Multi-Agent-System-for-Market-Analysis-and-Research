import { useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { AlertCircle, ArrowLeft, Clock3, LoaderCircle, ShieldAlert } from 'lucide-react';
import api from '../services/api';
import { RiskReportContent } from '../components/RiskReportContent';

const PERIOD_OPTIONS = ['1 Month', '3 Months', '6 Months', '1 Year', '5 Years', 'Max'];

export default function RiskReportPage() {
  const { taskId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  const [taskMeta, setTaskMeta] = useState(null);
  const [report, setReport] = useState(null);
  const [period, setPeriod] = useState('1 Year');
  const [loading, setLoading] = useState(true);
  const [updatingConfig, setUpdatingConfig] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    let pollTimer = null;

    const loadState = async () => {
      try {
        const { data: task } = await api.get(`/research/${taskId}`);
        if (!active) return;
        setTaskMeta(task);
        setPeriod(task.analysis_period || '1 Year');

        const st = task.risk_status || 'not_requested';
        if (st === 'completed' && task.risk_report_available) {
          const { data: rep } = await api.get(`/research/${taskId}/report/risk`);
          if (!active) return;
          setReport(rep);
          setError('');
          setLoading(false);
          return;
        }
        if (st === 'failed') {
          setError(task.risk_error || 'Risk analysis could not be completed.');
          setLoading(false);
          return;
        }
        if (st === 'not_requested') {
          setError('Risk analysis was not requested for this research session.');
          setLoading(false);
          return;
        }
        setLoading(false);
        pollTimer = setTimeout(loadState, 1200);
      } catch (err) {
        if (!active) return;
        setError(err.response?.data?.detail || 'Unable to load Risk analysis session.');
        setLoading(false);
      }
    };

    setLoading(true);
    setError('');
    setReport(null);
    loadState();

    return () => {
      active = false;
      if (pollTimer) clearTimeout(pollTimer);
    };
  }, [taskId]);

  const handlePeriodChange = async (newPeriod) => {
    if (updatingConfig || newPeriod === period) return;
    setPeriod(newPeriod);
    setUpdatingConfig(true);
    setError('');
    try {
      const { data: updatedTask } = await api.patch(`/research/${taskId}/config/risk`, {
        analysis_period: newPeriod,
        async_execution: false,
      });
      setTaskMeta(updatedTask);
      if (updatedTask.risk_status === 'completed' && updatedTask.risk_report_available) {
        const { data: rep } = await api.get(`/research/${taskId}/report/risk`);
        setReport(rep);
      } else if (updatedTask.risk_error) {
        setError(updatedTask.risk_error);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to recalculate Risk report for this period.');
    } finally {
      setUpdatingConfig(false);
    }
  };

  const handleBack = () => {
    if (location.state?.from) {
      navigate(location.state.from);
    } else if (window.history.length > 1) {
      navigate(-1);
    } else {
      navigate('/history');
    }
  };

  const meta = report?.meta || {};
  const agentStatus = taskMeta?.risk_status || '';
  const isWaiting = agentStatus === 'pending' && taskMeta?.status === 'not_started';
  const isRunning = agentStatus === 'running' || (agentStatus === 'pending' && taskMeta?.status !== 'not_started');

  return (
    <div className="page report-page-wrap">
      <div className="report-page-topbar">
        <button type="button" className="subtle-btn compact" onClick={handleBack}>
          <ArrowLeft size={15} /> Back
        </button>

        {taskMeta && (
          <div className="report-config-controls">
            <label htmlFor="risk-period-select">Risk Historical Lookback:</label>
            <select
              id="risk-period-select"
              value={period}
              disabled={updatingConfig || isRunning}
              onChange={(e) => handlePeriodChange(e.target.value)}
            >
              {PERIOD_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>{opt}</option>
              ))}
            </select>
            {updatingConfig && <LoaderCircle className="spin" size={14} />}
          </div>
        )}
      </div>

      {loading ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Checking Risk Analysis session…</span>
        </section>
      ) : isWaiting ? (
        <section className="card report-loading-card">
          <Clock3 size={26} />
          <span>Waiting to start Risk Analysis for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : isRunning || updatingConfig ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Evaluating market volatility, drawdown, and cross-agent risks ({period}) for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : error ? (
        <section className="card">
          <div className="alert error">
            <AlertCircle size={18} />
            <div>
              <strong>Risk Analysis Failed:</strong> {error}
            </div>
          </div>
          <div style={{ marginTop: 14 }}>
            <button type="button" className="primary-btn compact" onClick={handleBack}>
              Return to Research History
            </button>
          </div>
        </section>
      ) : (
        <div className="dedicated-report-surface risk-report-page">
          <div className="report-agent-ribbon">
            <ShieldAlert size={16} />
            <span>
              RISK ANALYSIS REPORT · {meta.company_name || taskMeta?.company_name} ({meta.ticker || taskMeta?.ticker})
            </span>
          </div>
          <RiskReportContent report={report} />
        </div>
      )}
    </div>
  );
}
