import { useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  CheckCircle2,
  FileSpreadsheet,
  LoaderCircle,
  Newspaper,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';
import api from '../services/api';

export default function StartResearchModal({ stock, defaultPeriod = '1 Year', onClose, onStarted }) {
  const [selectedAgents, setSelectedAgents] = useState({
    fundamental: true,
    technical: true,
    news: true,
    risk: true,
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!stock) return null;

  const toggleAgent = (key) => {
    setSelectedAgents((prev) => ({ ...prev, [key]: !prev[key] }));
    setError('');
  };

  const activeList = Object.entries(selectedAgents)
    .filter(([, enabled]) => enabled)
    .map(([key]) => key);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    if (activeList.length === 0) {
      setError('Select at least one research agent to run.');
      return;
    }

    setSubmitting(true);
    setError('');
    try {
      const { data } = await api.post('/research/start', {
        company_name: stock.company_name || stock.ticker,
        ticker: stock.ticker,
        market: stock.market,
        analysis_period: defaultPeriod || '1 Year',
        agents: activeList,
        async_execution: true,
      });
      onStarted?.(data, activeList);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to start research task right now.');
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="report-modal start-research-modal" onClick={(e) => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose} aria-label="Close">
          <X size={20} />
        </button>

        <div className="eyebrow">MULTI-AGENT RESEARCH</div>
        <h2 style={{ margin: '6px 0 4px' }}>Start Research</h2>
        <p className="muted-caption" style={{ marginBottom: 16 }}>
          Stock: <strong>{stock.company_name || stock.ticker}</strong> ({stock.ticker} · {stock.market})
        </p>

        {error && <div className="alert error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="sr-agents-section">
            <label className="sr-section-label">Choose Research Agents:</label>

            <div className="sr-agent-cards sr-agent-cards-4">
              <button
                type="button"
                className={`sr-agent-card ${selectedAgents.fundamental ? 'selected' : ''}`}
                onClick={() => toggleAgent('fundamental')}
              >
                <div className="sr-agent-top">
                  <div className="stat-icon violet"><FileSpreadsheet size={18} /></div>
                  <div className="sr-check-indicator">
                    {selectedAgents.fundamental && <CheckCircle2 size={18} className="text-purple" />}
                  </div>
                </div>
                <strong>Fundamental Analysis Agent</strong>
                <p>
                  Evaluates financial statements, profitability, balance-sheet stability, ratios, and sector peers.
                </p>
              </button>

              <button
                type="button"
                className={`sr-agent-card ${selectedAgents.technical ? 'selected' : ''}`}
                onClick={() => toggleAgent('technical')}
              >
                <div className="sr-agent-top">
                  <div className="stat-icon green"><Activity size={18} /></div>
                  <div className="sr-check-indicator">
                    {selectedAgents.technical && <CheckCircle2 size={18} className="text-green" />}
                  </div>
                </div>
                <strong>Technical Analysis Agent</strong>
                <p>
                  Analyzes historical price trends, technical indicators, volatility, and trading-day forecasts.
                </p>
              </button>

              <button
                type="button"
                className={`sr-agent-card ${selectedAgents.news ? 'selected' : ''}`}
                onClick={() => toggleAgent('news')}
              >
                <div className="sr-agent-top">
                  <div className="stat-icon cyan"><Newspaper size={18} /></div>
                  <div className="sr-check-indicator">
                    {selectedAgents.news && <CheckCircle2 size={18} className="text-cyan" />}
                  </div>
                </div>
                <strong>News &amp; Sentiment Agent</strong>
                <p>
                  Analyzes company news, official disclosures, corporate event stages, sentiment, and conflicts.
                </p>
              </button>

              <button
                type="button"
                className={`sr-agent-card ${selectedAgents.risk ? 'selected' : ''}`}
                onClick={() => toggleAgent('risk')}
              >
                <div className="sr-agent-top">
                  <div className="stat-icon amber"><ShieldAlert size={18} /></div>
                  <div className="sr-check-indicator">
                    {selectedAgents.risk && <CheckCircle2 size={18} className="text-amber" />}
                  </div>
                </div>
                <strong>Risk Analysis Agent</strong>
                <p>
                  Evaluates volatility, maximum drawdown, financial &amp; sector risks, cross-agent conflicts, and scenarios.
                </p>
              </button>
            </div>
          </div>

          <div className="sr-modal-footer">
            <button type="button" className="subtle-btn" onClick={onClose} disabled={submitting}>
              Cancel
            </button>
            <button
              type="submit"
              className="primary-btn"
              disabled={submitting || activeList.length === 0}
            >
              {submitting ? (
                <>
                  <LoaderCircle className="spin" size={16} /> Starting…
                </>
              ) : (
                <>
                  <Sparkles size={16} /> Start Research <ArrowUpRight size={15} />
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
