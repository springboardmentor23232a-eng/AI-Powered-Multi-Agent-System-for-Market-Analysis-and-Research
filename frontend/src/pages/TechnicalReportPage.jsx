import { useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { Activity, AlertCircle, ArrowLeft, Clock3, Layers, LoaderCircle } from 'lucide-react';
import api from '../services/api';
import { TechnicalReportContent } from '../components/TechnicalReportModal';
import WatchlistComparisonPanel from '../components/WatchlistComparisonPanel';

const PERIOD_OPTIONS = ['1 Month', '3 Months', '6 Months', '1 Year', '5 Years'];
const HORIZON_OPTIONS = [
  { value: '', label: 'Adaptive (5 or 21 trading days)' },
  { value: '7', label: '7 trading days' },
  { value: '30', label: '30 trading days' },
  { value: '90', label: '90 trading days' },
];

export default function TechnicalReportPage() {
  const { taskId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  const [taskMeta, setTaskMeta] = useState(null);
  const [report, setReport] = useState(null);
  const [period, setPeriod] = useState('1 Year');
  const [forecastHorizon, setForecastHorizon] = useState('');
  const [loading, setLoading] = useState(true);
  const [updatingConfig, setUpdatingConfig] = useState(false);
  const [error, setError] = useState('');
  const [showWatchlistMode, setShowWatchlistMode] = useState(false);

  useEffect(() => {
    let active = true;
    let pollTimer = null;

    const loadState = async () => {
      try {
        const { data: task } = await api.get(`/research/${taskId}`);
        if (!active) return;
        setTaskMeta(task);
        setPeriod(task.analysis_period || '1 Year');
        setForecastHorizon(task.forecast_horizon != null ? String(task.forecast_horizon) : '');

        const st = task.technical_status || 'not_requested';
        if (st === 'completed' && task.technical_report_available) {
          const { data: rep } = await api.get(`/research/${taskId}/report/technical`);
          if (!active) return;
          setReport(rep);
          setError('');
          setLoading(false);
          return;
        }
        if (st === 'failed') {
          setError(task.technical_error || 'Technical analysis could not be completed.');
          setLoading(false);
          return;
        }
        if (st === 'not_requested') {
          setError('Technical analysis was not requested for this research session.');
          setLoading(false);
          return;
        }
        setLoading(false);
        pollTimer = setTimeout(loadState, 1200);
      } catch (err) {
        if (!active) return;
        setError(err.response?.data?.detail || 'Unable to load Technical analysis session.');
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

  const applyTechnicalConfig = async (nextPeriod, nextHorizonStr) => {
    if (updatingConfig) return;
    setPeriod(nextPeriod);
    setForecastHorizon(nextHorizonStr);
    setUpdatingConfig(true);
    setError('');
    try {
      const { data: updatedTask } = await api.patch(`/research/${taskId}/config/technical`, {
        analysis_period: nextPeriod,
        forecast_horizon: nextHorizonStr ? Number(nextHorizonStr) : null,
        async_execution: false,
      });
      setTaskMeta(updatedTask);
      if (updatedTask.technical_status === 'completed' && updatedTask.technical_report_available) {
        const { data: rep } = await api.get(`/research/${taskId}/report/technical`);
        setReport(rep);
      } else if (updatedTask.technical_error) {
        setError(updatedTask.technical_error);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to recalculate Technical analysis with updated parameters.');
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
  const agentStatus = taskMeta?.technical_status || '';
  const isWaiting = agentStatus === 'pending' && taskMeta?.status === 'not_started';
  const isRunning = agentStatus === 'running' || (agentStatus === 'pending' && taskMeta?.status !== 'not_started');

  return (
    <div className="page report-page-wrap">
      <div className="report-page-topbar">
        <button type="button" className="subtle-btn compact" onClick={handleBack}>
          <ArrowLeft size={15} /> Back
        </button>

        <div className="report-page-navlinks">
          {taskMeta && !showWatchlistMode && (
            <div className="report-config-controls">
              <label htmlFor="tech-period-select">Technical History Range:</label>
              <select
                id="tech-period-select"
                value={period}
                disabled={updatingConfig || isRunning}
                onChange={(e) => applyTechnicalConfig(e.target.value, forecastHorizon)}
              >
                {PERIOD_OPTIONS.map((p) => (
                  <option key={p} value={p}>{p}</option>
                ))}
              </select>

              <label htmlFor="tech-horizon-select">Prediction Horizon:</label>
              <select
                id="tech-horizon-select"
                value={forecastHorizon}
                disabled={updatingConfig || isRunning}
                onChange={(e) => applyTechnicalConfig(period, e.target.value)}
              >
                {HORIZON_OPTIONS.map((h) => (
                  <option key={h.value} value={h.value}>{h.label}</option>
                ))}
              </select>
              {updatingConfig && <LoaderCircle className="spin" size={14} />}
            </div>
          )}

          {report && (
            <button
              type="button"
              className={showWatchlistMode ? 'primary-btn compact' : 'subtle-btn compact'}
              onClick={() => setShowWatchlistMode((v) => !v)}
            >
              <Layers size={15} /> {showWatchlistMode ? 'Single-Company View' : 'View Watchlist'}
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Checking Technical Analysis session…</span>
        </section>
      ) : isWaiting ? (
        <section className="card report-loading-card">
          <Clock3 size={26} />
          <span>Waiting to start Technical &amp; Forecast Analysis for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : isRunning || updatingConfig ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Computing Technical Analysis &amp; Price Forecast for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : error ? (
        <section className="card">
          <div className="alert error">
            <AlertCircle size={18} />
            <div>
              <strong>Technical Analysis Failed:</strong> {error}
            </div>
          </div>
          <div style={{ marginTop: 14 }}>
            <button type="button" className="primary-btn compact" onClick={handleBack}>
              Return to Research History
            </button>
          </div>
        </section>
      ) : (
        <div className="dedicated-report-surface technical-report-page">
          <div className="report-agent-ribbon">
            <Activity size={16} />
            <span>
              TECHNICAL &amp; TREND ANALYSIS REPORT · {meta.company_name || meta.ticker} ({meta.ticker})
            </span>
          </div>

          {showWatchlistMode ? (
            <WatchlistComparisonPanel
              currentStock={{
                ticker: meta.ticker || taskMeta?.ticker,
                market: meta.market || taskMeta?.market,
                company_name: meta.company_name || taskMeta?.company_name,
              }}
              defaultPeriod={meta.period || taskMeta?.analysis_period || '6 Months'}
              onClose={() => setShowWatchlistMode(false)}
            />
          ) : (
            <TechnicalReportContent report={report} />
          )}
        </div>
      )}
    </div>
  );
}
