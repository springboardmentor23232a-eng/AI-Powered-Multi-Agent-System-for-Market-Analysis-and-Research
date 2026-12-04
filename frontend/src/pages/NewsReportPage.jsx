import { useEffect, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { AlertCircle, ArrowLeft, Clock3, LoaderCircle, Newspaper } from 'lucide-react';
import api from '../services/api';
import { NewsReportContent } from '../components/NewsReportContent';

const LOOKBACK_OPTIONS = [
  { value: 7, label: '7 days' },
  { value: 30, label: '30 days' },
  { value: 90, label: '90 days' },
];

export default function NewsReportPage() {
  const { taskId } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  const [taskMeta, setTaskMeta] = useState(null);
  const [report, setReport] = useState(null);
  const [lookbackDays, setLookbackDays] = useState(30);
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
        setLookbackDays(task.news_lookback_days || 30);

        const st = task.news_status || 'not_requested';
        if (st === 'completed' && task.news_report_available) {
          const { data: rep } = await api.get(`/research/${taskId}/report/news`);
          if (!active) return;
          setReport(rep);
          setError('');
          setLoading(false);
          return;
        }
        if (st === 'failed') {
          setError(task.news_error || 'News and sentiment analysis could not be completed.');
          setLoading(false);
          return;
        }
        if (st === 'not_requested') {
          setError('News and sentiment analysis was not requested for this research session.');
          setLoading(false);
          return;
        }
        setLoading(false);
        pollTimer = setTimeout(loadState, 1200);
      } catch (err) {
        if (!active) return;
        setError(err.response?.data?.detail || 'Unable to load News and sentiment session.');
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

  const handleLookbackChange = async (newDays) => {
    if (updatingConfig || newDays === lookbackDays) return;
    setLookbackDays(newDays);
    setUpdatingConfig(true);
    setError('');
    try {
      const { data: updatedTask } = await api.patch(`/research/${taskId}/config/news`, {
        news_lookback_days: Number(newDays),
        async_execution: false,
      });
      setTaskMeta(updatedTask);
      if (updatedTask.news_status === 'completed' && updatedTask.news_report_available) {
        const { data: rep } = await api.get(`/research/${taskId}/report/news`);
        setReport(rep);
      } else if (updatedTask.news_error) {
        setError(updatedTask.news_error);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to recalculate News report for this lookback window.');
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
  const agentStatus = taskMeta?.news_status || '';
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
            <label htmlFor="news-lookback-select">News &amp; Disclosure Lookback Window:</label>
            <select
              id="news-lookback-select"
              value={lookbackDays}
              disabled={updatingConfig || isRunning}
              onChange={(e) => handleLookbackChange(Number(e.target.value))}
            >
              {LOOKBACK_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
            {updatingConfig && <LoaderCircle className="spin" size={14} />}
          </div>
        )}
      </div>

      {loading ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Checking News &amp; Sentiment Analysis session…</span>
        </section>
      ) : isWaiting ? (
        <section className="card report-loading-card">
          <Clock3 size={26} />
          <span>Waiting to start News &amp; Sentiment Analysis for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : isRunning || updatingConfig ? (
        <section className="card report-loading-card">
          <LoaderCircle className="spin" size={28} />
          <span>Fetching live news &amp; official disclosures ({lookbackDays}d) for {taskMeta?.company_name} ({taskMeta?.ticker})…</span>
        </section>
      ) : error ? (
        <section className="card">
          <div className="alert error">
            <AlertCircle size={18} />
            <div>
              <strong>News &amp; Sentiment Analysis Failed:</strong> {error}
            </div>
          </div>
          <div style={{ marginTop: 14 }}>
            <button type="button" className="primary-btn compact" onClick={handleBack}>
              Return to Research History
            </button>
          </div>
        </section>
      ) : (
        <div className="dedicated-report-surface news-report-page">
          <div className="report-agent-ribbon">
            <Newspaper size={16} />
            <span>
              NEWS &amp; SENTIMENT ANALYSIS REPORT · {meta.company_name || taskMeta?.company_name} ({meta.ticker || taskMeta?.ticker})
            </span>
          </div>
          <NewsReportContent report={report} />
        </div>
      )}
    </div>
  );
}
