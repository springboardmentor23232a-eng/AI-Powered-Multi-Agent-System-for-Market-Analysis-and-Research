import { useEffect, useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  Clock3,
  FileSpreadsheet,
  LoaderCircle,
  Newspaper,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import api from '../services/api';
import StartResearchModal from '../components/StartResearchModal';

const fmt = (date) => {
  if (!date) return '—';
  const d = new Date(date);
  return isNaN(d.getTime())
    ? '—'
    : d.toLocaleString(undefined, {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
};

const STATUS_LABELS = {
  not_started: 'Not Started',
  in_progress: 'In Progress',
  completed: 'Completed',
  partially_completed: 'Partially Completed',
  failed: 'Failed',
};

const normalizeOverallStatusKey = (st) => {
  if (st === 'not_started') return 'not_started';
  if (st === 'completed') return 'completed';
  if (st === 'partially_completed' || st === 'partially_failed' || st === 'partial') return 'partially_completed';
  if (st === 'failed') return 'failed';
  if (st === 'in_progress' || st === 'running' || st === 'processing' || st === 'pending') return 'in_progress';
  return st || 'not_started';
};

const normalizeAgentStatusKey = (st) => {
  if (st === 'in_progress' || st === 'processing') return 'running';
  return st || 'not_requested';
};

const statusPillClass = (normKey) => {
  if (normKey === 'completed') return 'completed';
  if (normKey === 'partially_completed') return 'partial';
  if (normKey === 'in_progress' || normKey === 'running' || normKey === 'pending') return 'processing';
  if (normKey === 'failed') return 'failed';
  return 'muted';
};

const AGENT_META = {
  fundamental: { label: 'Fundamental', Icon: FileSpreadsheet },
  technical: { label: 'Technical', Icon: Activity },
  news: { label: 'News & Sentiment', Icon: Newspaper },
  risk: { label: 'Risk Analysis', Icon: ShieldAlert },
};

const MARKETS = ['NASDAQ', 'NYSE', 'NSE', 'BSE'];

export default function History() {
  const [items, setItems] = useState([]);
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [startingKey, setStartingKey] = useState('');
  const [retryingKey, setRetryingKey] = useState('');

  const [showPickStock, setShowPickStock] = useState(false);
  const [pickQuery, setPickQuery] = useState('');
  const [pickMarket, setPickMarket] = useState('NASDAQ');
  const [pickResults, setPickResults] = useState([]);
  const [searchingStock, setSearchingStock] = useState(false);
  const [researchTarget, setResearchTarget] = useState(null);

  const location = useLocation();
  const navigate = useNavigate();

  const fetchHistory = async () => {
    try {
      const { data } = await api.get('/research/history');
      setItems(data || []);
      return data || [];
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load research history.');
      return [];
    }
  };

  useEffect(() => {
    fetchHistory();
  }, [location.state?.created]);

  useEffect(() => {
    const hasActiveWork = items.some((t) => {
      const overall = normalizeOverallStatusKey(t.status);
      const anyAgentActive = [t.fundamental_status, t.technical_status, t.news_status, t.risk_status].some((st) => {
        const k = normalizeAgentStatusKey(st);
        return k === 'running' || (overall === 'in_progress' && k === 'pending');
      });
      return overall === 'in_progress' || anyAgentActive;
    });
    if (!hasActiveWork) return undefined;
    const timer = setInterval(() => {
      fetchHistory();
    }, 1500);
    return () => clearInterval(timer);
  }, [items]);

  const handleQuickStockSearch = async (e) => {
    e.preventDefault();
    if (!pickQuery.trim()) return;
    setSearchingStock(true);
    setError('');
    try {
      const { data } = await api.get('/stocks/search', {
        params: { q: pickQuery.trim(), market: pickMarket },
      });
      setPickResults(data?.results || []);
    } catch (err) {
      setPickResults([]);
      setError(err.response?.data?.detail || 'Unable to search companies right now.');
    } finally {
      setSearchingStock(false);
    }
  };

  const openReportPage = (item, agentType) => {
    navigate(`/research/${item.id}/${agentType}`, { state: { from: '/history' } });
  };

  const startNotStartedTask = async (item) => {
    const key = `${item.id}-__run__`;
    if (startingKey === key) return;
    setStartingKey(key);
    setError('');
    try {
      const { data } = await api.post(`/research/${item.id}/run?async_execution=true`);
      setItems((prev) => prev.map((t) => (t.id === item.id ? data : t)));
      const req = data.requested_agents || [];
      const dest = req.length === 1 ? `/research/${item.id}/${req[0]}` : `/research/${item.id}`;
      navigate(dest, { state: { from: '/history' } });
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to start queued research.');
    } finally {
      setStartingKey('');
    }
  };

  const startAdditionalAgent = async (item, agentType) => {
    const key = `${item.id}-${agentType}`;
    if (startingKey === key) return;
    setStartingKey(key);
    setError('');
    try {
      const { data } = await api.post(`/research/${item.id}/agents/${agentType}?async_execution=true`);
      setItems((prev) => prev.map((t) => (t.id === item.id ? data : t)));
      // Immediately navigate to the agent's live research progress/report page
      navigate(`/research/${item.id}/${agentType}`, { state: { from: '/history' } });
    } catch (err) {
      setError(err.response?.data?.detail || `Unable to start ${agentType} analysis.`);
    } finally {
      setStartingKey('');
    }
  };

  const retryAgent = async (item, agentType) => {
    const key = `${item.id}-${agentType}`;
    if (retryingKey === key) return;
    setRetryingKey(key);
    setError('');
    try {
      const { data } = await api.post(`/research/${item.id}/retry/${agentType}?async_execution=true`);
      setItems((prev) => prev.map((t) => (t.id === item.id ? data : t)));
      navigate(`/research/${item.id}/${agentType}`, { state: { from: '/history' } });
    } catch (err) {
      setError(err.response?.data?.detail || `Unable to retry ${agentType} analysis.`);
    } finally {
      setRetryingKey('');
    }
  };

  const renderAgentColumn = (item, agentType, overallNorm) => {
    const rawStatus =
      agentType === 'fundamental'
        ? item.fundamental_status
        : agentType === 'technical'
        ? item.technical_status
        : agentType === 'news'
        ? item.news_status
        : item.risk_status;
    const st = normalizeAgentStatusKey(rawStatus);
    const available =
      agentType === 'fundamental'
        ? item.fundamental_report_available
        : agentType === 'technical'
        ? item.technical_report_available
        : agentType === 'news'
        ? item.news_report_available
        : item.risk_report_available;
    const errText =
      agentType === 'fundamental'
        ? item.fundamental_error
        : agentType === 'technical'
        ? item.technical_error
        : agentType === 'news'
        ? item.news_error
        : item.risk_error;
    const key = `${item.id}-${agentType}`;
    const Icon = AGENT_META[agentType]?.Icon || FileSpreadsheet;

    // 1. Completed & available -> plain purple View Report text link only
    if (st === 'completed' && available && overallNorm !== 'not_started') {
      return (
        <button
          type="button"
          className="table-action"
          onClick={() => openReportPage(item, agentType)}
        >
          View Report
          <ArrowUpRight size={13} />
        </button>
      );
    }

    // 2. Waiting (session Not Started yet) -> muted label only
    if (st === 'pending' && overallNorm === 'not_started') {
      return <span className="status-pill mini muted">Not Started</span>;
    }

    // 3. Actively Running or Pending (in_progress / partial) -> Running status + Reopen Research plain link (never View Report!)
    if (st === 'running' || st === 'pending') {
      if (st === 'running') {
        return (
          <div className="agent-status-cell">
            <span className="status-pill mini processing">
              <LoaderCircle className="spin" size={11} style={{ marginRight: 5 }} />
              Running
            </span>
            <button
              type="button"
              className="table-action"
              onClick={() => navigate(`/research/${item.id}/${agentType}`, { state: { from: '/history' } })}
              title="Reopen live research progress"
            >
              Reopen Research <ArrowUpRight size={12} />
            </button>
          </div>
        );
      }
      return (
        <div className="agent-status-cell">
          <span className="status-pill mini muted">Pending</span>
          <button
            type="button"
            className="table-action"
            disabled={startingKey === key}
            onClick={() => startAdditionalAgent(item, agentType)}
            title={`Start ${AGENT_META[agentType]?.label || agentType} analysis`}
          >
            {startingKey === key ? 'Starting…' : 'Start'}
          </button>
        </div>
      );
    }

    // 4. Failed or Unavailable -> Failed/Unavailable pill + plain purple Retry link
    if (st === 'failed' || st === 'unavailable') {
      const isUnavail = st === 'unavailable';
      return (
        <div className="agent-status-cell">
          <span className={`status-pill mini ${isUnavail ? 'muted' : 'failed'}`} title={errText || undefined}>
            {isUnavail ? 'Unavailable' : 'Failed'}
          </span>
          <button
            type="button"
            className="table-action"
            disabled={retryingKey === key}
            onClick={() => retryAgent(item, agentType)}
            title={errText || `Retry ${agentType} analysis`}
          >
            <RefreshCw size={12} className={retryingKey === key ? 'spin' : ''} />
            Retry
          </button>
        </div>
      );
    }

    // 5. Not Requested -> plain purple Start link (matches View Report plain-text link!)
    return (
      <button
        type="button"
        className="table-action"
        disabled={startingKey === key}
        onClick={() => startAdditionalAgent(item, agentType)}
        title={`Start ${AGENT_META[agentType]?.label || agentType} analysis`}
      >
        {startingKey === key ? (
          <>
            <LoaderCircle className="spin" size={12} /> Starting…
          </>
        ) : (
          <>
            <Play size={12} /> Start
          </>
        )}
      </button>
    );
  };

  const filtered = items.filter((item) => {
    const normOverall = normalizeOverallStatusKey(item.status);
    const matchesStatus = filter === 'all' || normOverall === filter;
    const matchesQuery = `${item.company_name} ${item.ticker}`.toLowerCase().includes(query.toLowerCase());
    return matchesStatus && matchesQuery;
  });

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">MULTI-AGENT RESEARCH SESSIONS</div>
          <h1>Research history</h1>
          <p>
            Start multi-agent company research, monitor live progress, and open completed Fundamental, Technical, News, or Risk reports.
          </p>
        </div>
        <button
          type="button"
          className="primary-btn compact"
          onClick={() => setShowPickStock((v) => !v)}
        >
          <Sparkles size={15} /> Start Research
        </button>
      </div>

      {showPickStock && (
        <section className="surface-card" style={{ marginBottom: 16 }}>
          <div className="ta-section-head">
            <div>
              <div className="eyebrow">NEW MULTI-AGENT RESEARCH</div>
              <h3 style={{ margin: '2px 0' }}>Select a Company to Research</h3>
            </div>
            <button type="button" className="icon-button" onClick={() => setShowPickStock(false)} aria-label="Close picker">
              <X size={16} />
            </button>
          </div>
          <form className="wl-add-form" onSubmit={handleQuickStockSearch} style={{ marginTop: 10 }}>
            <div className="search-input-wrap" style={{ flex: 1 }}>
              <Search size={16} />
              <input
                value={pickQuery}
                onChange={(e) => setPickQuery(e.target.value)}
                placeholder="Search ticker or company (e.g. AAPL, INFY, TCS, RELIANCE)…"
              />
            </div>
            <select value={pickMarket} onChange={(e) => setPickMarket(e.target.value)}>
              {MARKETS.map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
            <button className="primary-btn compact" disabled={searchingStock || !pickQuery.trim()}>
              {searchingStock ? <LoaderCircle className="spin" size={14} /> : <Search size={14} />} Search
            </button>
          </form>

          {pickResults.length > 0 && (
            <div className="wl-quick-results" style={{ marginTop: 12 }}>
              {pickResults.map((res) => (
                <div className="wl-quick-chip" key={`${res.ticker}-${res.market}`}>
                  <div>
                    <strong>{res.ticker}</strong> <span className="market-tag">{res.market}</span>
                    <small>{res.company_name}</small>
                  </div>
                  <button
                    type="button"
                    className="primary-btn compact"
                    onClick={() => setResearchTarget(res)}
                  >
                    Select Agents <ArrowUpRight size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {error && <div className="alert error">{error}</div>}

      <section className="surface-card table-card">
        <div className="table-toolbar">
          <div className="search-input-wrap table-search">
            <Search size={17} />
            <input
              placeholder="Search company or ticker"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
          <select value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="all">All statuses</option>
            <option value="not_started">Not Started</option>
            <option value="in_progress">In Progress</option>
            <option value="completed">Completed</option>
            <option value="partially_completed">Partially Completed</option>
            <option value="failed">Failed</option>
          </select>
        </div>

        {filtered.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon"><Clock3 size={22} /></div>
            <b>No matching research</b>
            <p>Click Start Research above or open any stock page to launch Fundamental, Technical, and News agents.</p>
          </div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>COMPANY</th>
                  <th>MARKET</th>
                  <th>RESEARCH DATE</th>
                  <th>OVERALL STATUS</th>
                  <th>FUNDAMENTAL</th>
                  <th>TECHNICAL</th>
                  <th>NEWS &amp; SENTIMENT</th>
                  <th>RISK ANALYSIS</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => {
                  const overallNorm = normalizeOverallStatusKey(item.status);
                  const sessionUrl = `/research/${item.id}`;
                  return (
                    <tr key={item.id} className={location.state?.created === item.id ? 'highlighted-row' : ''}>
                      <td>
                        <div className="company-cell">
                          <div className="ticker-avatar">{item.ticker.slice(0, 2)}</div>
                          <div>
                            <b
                              className="cursor-pointer"
                              onClick={() => navigate(sessionUrl, { state: { from: '/history' } })}
                              title="Open multi-agent session"
                            >
                              {item.company_name}
                            </b>
                            <small>{item.ticker} · {item.analysis_period}</small>
                          </div>
                        </div>
                      </td>
                      <td>{item.market}</td>
                      <td>{fmt(item.created_at)}</td>
                      <td>
                        <div className="agent-status-cell">
                          <span
                            className={`status-pill ${statusPillClass(overallNorm)} ${overallNorm === 'in_progress' ? 'cursor-pointer' : ''}`}
                            onClick={overallNorm === 'in_progress' ? () => navigate(sessionUrl, { state: { from: '/history' } }) : undefined}
                            title={overallNorm === 'in_progress' ? 'View live execution progress' : undefined}
                          >
                            {overallNorm === 'in_progress' && (
                              <LoaderCircle className="spin" size={11} style={{ marginRight: 5 }} />
                            )}
                            {STATUS_LABELS[overallNorm] || item.status}
                          </span>
                          {overallNorm === 'not_started' && (
                            <button
                              type="button"
                              className="table-action"
                              disabled={startingKey === `${item.id}-__run__`}
                              onClick={() => startNotStartedTask(item)}
                            >
                              <Play size={12} /> Start
                            </button>
                          )}
                        </div>
                      </td>
                      <td>{renderAgentColumn(item, 'fundamental', overallNorm)}</td>
                      <td>{renderAgentColumn(item, 'technical', overallNorm)}</td>
                      <td>{renderAgentColumn(item, 'news', overallNorm)}</td>
                      <td>{renderAgentColumn(item, 'risk', overallNorm)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {researchTarget && (
        <StartResearchModal
          stock={researchTarget}
          onClose={() => setResearchTarget(null)}
          onStarted={(task, agents) => {
            setResearchTarget(null);
            setShowPickStock(false);
            const dest = agents.length === 1 ? `/research/${task.id}/${agents[0]}` : `/research/${task.id}`;
            navigate(dest, { state: { from: '/history' } });
          }}
        />
      )}
    </>
  );
}
