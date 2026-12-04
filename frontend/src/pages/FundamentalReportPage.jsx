import { useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { AlertCircle, ArrowLeft, Clock3, FileBarChart2, LoaderCircle } from 'lucide-react';
import api from '../services/api';
import { FundamentalReportContent } from '../components/FundamentalReportModal';

export default function FundamentalReportPage() {
  const { taskId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  const [taskMeta, setTaskMeta] = useState(null);
  const [report, setReport] = useState(null);
  const [reportingBasis, setReportingBasis] = useState('annual');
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
        setReportingBasis(task.reporting_basis || 'annual');

        const st = task.fundamental_status || 'not_requested';
        if (st === 'completed' && task.fundamental_report_available) {
          const { data: rep } = await api.get(`/research/${taskId}/report/fundamental`);
          if (!active) return;
          setReport(rep);
          setError('');
          setLoading(false);
          return;
        }
        if (st === 'failed') {
          setError(task.fundamental_error || 'Fundamental analysis could not be completed.');
          setLoading(false);
          return;
        }
        if (st === 'not_requested') {
          setError('Fundamental analysis was not requested for this research session.');
          setLoading(false);
          return;
        }
        setLoading(false);
        pollTimer = setTimeout(loadState, 1200);
      } catch (err) {
        if (!active) return;
        setError(err.response?.data?.detail || 'Unable to load Fundamental analysis session.');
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

  const handleBasisChange = async (newBasis) => {
    if (updatingConfig || newBasis === reportingBasis) return;
    setReportingBasis(newBasis);
    setUpdatingConfig(true);
    setError('');
    try {
      const { data: updatedTask } = await api.patch(`/research/${taskId}/config/fundamental`, {
        reporting_basis: newBasis,
        async_execution: false,
      });
      setTaskMeta(updatedTask);
      if (updatedTask.fundamental_status === 'completed' && updatedTask.fundamental_report_available) {
        const { data: rep } = await api.get(`/research/${taskId}/report/fundamental`);
        setReport(rep);
      } else if (updatedTask.fundamental_error) {
        setError(updatedTask.fundamental_error);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to recalculate Fundamental report for this basis.');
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

  const agentStatus = taskMeta?.fundamental_status || '';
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
            <label htmlFor="fund-basis-select">Fundamental Reporting Basis:</label>
            <select
              id="fund-basis-select"
              value={reportingBasis}
              disabled={updatingConfig || isRunning}
              onChange={(e) => handleBasisChange(e.target.value)}
            >
              <option value="annual">Annual Financial Statements</option>
              <option value="quarterly">Quarterly Financial Statements</option>
            </select>
            {updatingConfig && <LoaderCircle className="spin" size={14} />}
          </div>
        )}
      </div>

      {loading ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Checking Fundamental Analysis session…</span>
        </section>
      ) : isWaiting ? (
        <section className="card report-loading-card">
          <Clock3 size={26} />
          <span>Waiting to start Fundamental Analysis for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : isRunning || updatingConfig ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Running Fundamental Analysis ({reportingBasis}) for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : error ? (
        <section className="card">
          <div className="alert error">
            <AlertCircle size={18} />
            <div>
              <strong>Fundamental Analysis Failed:</strong> {error}
            </div>
          </div>
          <div style={{ marginTop: 14 }}>
            <button type="button" className="primary-btn compact" onClick={handleBack}>
              Return to Research History
            </button>
          </div>
        </section>
      ) : (
        <div className="dedicated-report-surface fundamental-report-page">
          <div className="report-agent-ribbon">
            <FileBarChart2 size={16} />
            <span>
              FUNDAMENTAL ANALYSIS REPORT · {(report?.meta?.reporting_basis || reportingBasis).toUpperCase()} BASIS · SESSION {taskId?.slice(0, 8).toUpperCase()}
            </span>
          </div>
          {report?.meta?.basis_note && (
            <div className="alert info" style={{ marginBottom: 14 }}>
              {report.meta.basis_note}
            </div>
          )}
          <FundamentalReportContent report={report} />
        </div>
      )}
    </div>
  );
}
