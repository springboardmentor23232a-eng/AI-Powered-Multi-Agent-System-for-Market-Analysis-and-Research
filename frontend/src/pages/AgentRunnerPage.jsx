import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Database,
  PieChart,
  Activity,
  Newspaper,
  ShieldAlert,
  GitBranch,
  Search,
  Play,
  Loader2,
  BarChart3,
} from 'lucide-react';
import api from '../api/client';
import { useAuth } from '../context/AuthContext';
import DataQualityPanel from '../components/analysis/DataQualityPanel';
import FundamentalPanel from '../components/analysis/FundamentalPanel';
import TechnicalPanel from '../components/analysis/TechnicalPanel';
import NewsPanel from '../components/analysis/NewsPanel';
import RiskPanel from '../components/analysis/RiskPanel';

const AGENT_CONFIG = {
  'market-data': {
    title: 'Market Data & OHLCV Agent',
    moduleBadge: 'MODULE 2',
    subtitle: 'Collects OHLCV bars, company profiles, financial statements, validates duplicates/missing/inconsistent rows, and records SHA-256 provenance.',
    icon: Database,
    color: 'text-emerald-700 bg-emerald-50 border-emerald-200',
    needsPeriod: true,
  },
  fundamental: {
    title: 'Fundamental Analysis Agent',
    moduleBadge: 'MODULE 3',
    subtitle: 'Analyzes revenue & earnings growth, profitability margins, debt & liquidity stability, P/E, P/B, ROE, multi-year history, and sector peers.',
    icon: PieChart,
    color: 'text-[#1E3A5F] bg-sky-50 border-sky-200',
    needsPeriod: true,
  },
  technical: {
    title: 'Technical Analysis Agent',
    moduleBadge: 'MODULE 4',
    subtitle: 'Computes SMA (20/50/200), EMA (12/26/50), Wilder RSI (14), MACD (12,26,9), historical volatility, Plotly charts & predefined technical conditions.',
    icon: Activity,
    color: 'text-amber-700 bg-amber-50 border-amber-200',
    needsPeriod: true,
  },
  news: {
    title: 'News & Sentiment Agent',
    moduleBadge: 'MODULE 5',
    subtitle: 'Retrieves latest financial headlines and company announcements, classifies Positive/Negative/Neutral sentiment, and attaches source links.',
    icon: Newspaper,
    color: 'text-amber-800 bg-amber-50 border-amber-200',
    needsPeriod: false,
  },
  risk: {
    title: 'Risk Analysis Agent',
    moduleBadge: 'MODULE 6',
    subtitle: 'Evaluates volatility, max drawdown, 95% daily VaR, financial/sector risks, cross-agent conflicting findings, and Bull/Base/Bear scenarios.',
    icon: ShieldAlert,
    color: 'text-rose-700 bg-rose-50 border-rose-200',
    needsPeriod: true,
  },
  supervisor: {
    title: 'LangGraph Supervisor Agent',
    moduleBadge: 'MODULE 7',
    subtitle: 'Plans the multi-agent research DAG, dispatches Market Data, Fundamental, Technical, News & Risk agents with bounded retries, and synthesizes the final dossier.',
    icon: GitBranch,
    color: 'text-[#0A624C] bg-emerald-50 border-emerald-200',
    needsPeriod: true,
  },
};

export default function AgentRunnerPage({ agentType }) {
  const { preferences, addToast } = useAuth();
  const navigate = useNavigate();
  const cfg = AGENT_CONFIG[agentType] || AGENT_CONFIG.technical;
  const AgentIcon = cfg.icon;

  const [ticker, setTicker] = useState('AAPL');
  const [market, setMarket] = useState(preferences?.preferred_market || 'NASDAQ');
  const [period, setPeriod] = useState(preferences?.analysis_period || '1 Year');

  const [query, setQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [searching, setSearching] = useState(false);

  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);
  const searchRef = useRef(null);

  // Reset displayed result when switching between agent routes
  useEffect(() => {
    setResult(null);
  }, [agentType]);

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (searchRef.current && !searchRef.current.contains(e.target)) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (!query.trim()) {
      setSearchResults([]);
      setDropdownOpen(false);
      return;
    }
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await api.get(`/stocks/search?q=${encodeURIComponent(query.trim())}`);
        setSearchResults(res.data || []);
        setDropdownOpen(true);
      } catch (err) {
        console.error('Search error:', err);
      } finally {
        setSearching(false);
      }
    }, 260);
    return () => clearTimeout(timer);
  }, [query]);

  const executeAgent = async (targetTicker = ticker, targetMarket = market, targetPeriod = period) => {
    const cleanTicker = targetTicker.trim().toUpperCase();
    if (!cleanTicker) {
      addToast('Please enter a valid stock ticker symbol.', 'error');
      return;
    }
    setRunning(true);
    try {
      if (agentType === 'supervisor') {
        const createRes = await api.post('/research', {
          ticker: cleanTicker,
          market: targetMarket,
          analysis_period: targetPeriod,
        });
        const taskId = createRes.data.task_id;
        addToast(`LangGraph Supervisor started for ${cleanTicker} (Task #${taskId})...`, 'success');
        for (let i = 0; i < 45; i += 1) {
          await new Promise((r) => setTimeout(r, 1500));
          const statusRes = await api.get(`/research/${taskId}`);
          if (statusRes.data.status === 'Completed') {
            addToast(`Supervisor dossier ready for ${cleanTicker}!`, 'success');
            navigate(`/history/${taskId}/report`);
            return;
          }
          if (statusRes.data.status === 'Failed') {
            throw new Error(statusRes.data.error_message || 'Supervisor pipeline failed.');
          }
        }
        navigate('/history');
        return;
      }

      const m = encodeURIComponent(targetMarket);
      const p = encodeURIComponent(targetPeriod);
      let url = '';
      if (agentType === 'market-data') url = `/stocks/${cleanTicker}/market-data?market=${m}&period=${p}`;
      else if (agentType === 'fundamental') url = `/stocks/${cleanTicker}/fundamental?market=${m}&period=${p}`;
      else if (agentType === 'technical') url = `/stocks/${cleanTicker}/technical?market=${m}&period=${p}`;
      else if (agentType === 'news') url = `/stocks/${cleanTicker}/news?market=${m}`;
      else if (agentType === 'risk') url = `/stocks/${cleanTicker}/risk?market=${m}&period=${p}`;

      const res = await api.get(url);
      setResult(res.data);
      addToast(`${cfg.title} completed for ${cleanTicker} (${targetMarket}).`, 'success');
    } catch (err) {
      const msg = err.response?.data?.detail || `Failed to run ${cfg.title}.`;
      addToast(msg, 'error');
    } finally {
      setRunning(false);
    }
  };

  const handleSelectStock = (s) => {
    setTicker(s.ticker);
    setMarket(s.market);
    setQuery(`${s.ticker} — ${s.company_name}`);
    setDropdownOpen(false);
    executeAgent(s.ticker, s.market, period);
  };

  const curSym = (result?.profile?.currency || (market === 'NSE' || market === 'BSE' ? 'INR' : 'USD')) === 'INR' ? '₹' : '$';

  return (
    <div className="space-y-6 pb-12">
      {/* Agent Header */}
      <div className="glass-panel p-6 rounded-3xl flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-start gap-4">
          <div className={`p-3 rounded-2xl border ${cfg.color}`}>
            <AgentIcon className="w-6 h-6" />
          </div>
          <div>
            <span className="text-[10px] font-mono font-bold uppercase tracking-widest text-[#0A624C]">
              {cfg.moduleBadge} • STANDALONE AGENT
            </span>
            <h1 className="font-display text-2xl font-bold text-slate-900 mt-0.5">{cfg.title}</h1>
            <p className="text-xs sm:text-sm text-slate-600 mt-1 max-w-2xl">{cfg.subtitle}</p>
          </div>
        </div>
      </div>

      {/* Standalone Execution Bar */}
      <div className="glass-panel p-5 sm:p-6 rounded-3xl space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          {/* Search / Select Company */}
          <div ref={searchRef} className="md:col-span-4 relative">
            <label className="block text-[10px] font-mono font-semibold text-slate-500 uppercase mb-1">
              Search Company or Ticker
            </label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onFocus={() => searchResults.length > 0 && setDropdownOpen(true)}
                placeholder="Search AAPL, INFY, Reliance..."
                className="w-full pl-9 pr-8 py-2.5 bg-[#FAF9F5] border border-[#DCD8CD] rounded-xl text-xs font-medium text-slate-900 focus:bg-white focus:outline-none focus:border-[#0A624C]"
              />
              {searching && <Loader2 className="w-3.5 h-3.5 text-[#0A624C] animate-spin absolute right-3 top-3" />}
            </div>
            {dropdownOpen && searchResults.length > 0 && (
              <div className="absolute left-0 right-0 top-full mt-1.5 bg-white rounded-2xl shadow-xl border border-[#E4E1D8] z-40 max-h-72 overflow-y-auto divide-y divide-[#EDEAE0]">
                {searchResults.map((s) => (
                  <button
                    key={`${s.market}-${s.ticker}`}
                    type="button"
                    onClick={() => handleSelectStock(s)}
                    className="w-full px-3.5 py-2.5 text-left hover:bg-[#FAF9F5] flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono font-bold text-xs text-slate-900">{s.ticker}</span>
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-50 text-[#0A624C] border border-emerald-200">
                          {s.market}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500 truncate">{s.company_name}</p>
                    </div>
                    <span className="text-[10px] font-mono font-bold text-[#0A624C]">SELECT</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="md:col-span-2">
            <label className="block text-[10px] font-mono font-semibold text-slate-500 uppercase mb-1">
              Ticker
            </label>
            <input
              type="text"
              value={ticker}
              onChange={(e) => setTicker(e.target.value.toUpperCase())}
              className="w-full px-3 py-2.5 bg-[#FAF9F5] border border-[#DCD8CD] rounded-xl text-xs font-mono font-bold text-slate-900 uppercase focus:bg-white focus:outline-none focus:border-[#0A624C]"
            />
          </div>

          <div className="md:col-span-2">
            <label className="block text-[10px] font-mono font-semibold text-slate-500 uppercase mb-1">
              Market
            </label>
            <select
              value={market}
              onChange={(e) => setMarket(e.target.value)}
              className="w-full px-3 py-2.5 bg-[#FAF9F5] border border-[#DCD8CD] rounded-xl text-xs font-mono font-semibold text-slate-800 focus:bg-white focus:outline-none focus:border-[#0A624C]"
            >
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
            </select>
          </div>

          {cfg.needsPeriod && (
            <div className="md:col-span-2">
              <label className="block text-[10px] font-mono font-semibold text-slate-500 uppercase mb-1">
                Period
              </label>
              <select
                value={period}
                onChange={(e) => setPeriod(e.target.value)}
                className="w-full px-3 py-2.5 bg-[#FAF9F5] border border-[#DCD8CD] rounded-xl text-xs font-mono font-semibold text-slate-800 focus:bg-white focus:outline-none focus:border-[#0A624C]"
              >
                <option value="1 Month">1 Month</option>
                <option value="3 Months">3 Months</option>
                <option value="6 Months">6 Months</option>
                <option value="1 Year">1 Year</option>
                <option value="5 Years">5 Years</option>
              </select>
            </div>
          )}

          <div className={cfg.needsPeriod ? 'md:col-span-2' : 'md:col-span-4'}>
            <button
              type="button"
              onClick={() => executeAgent(ticker, market, period)}
              disabled={running}
              className="w-full py-2.5 px-4 bg-[#0A624C] hover:bg-[#084C3B] text-white rounded-xl text-xs font-mono font-bold flex items-center justify-center gap-1.5 shadow-sm disabled:opacity-60 transition-all"
            >
              {running ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  RUNNING...
                </>
              ) : (
                <>
                  <Play className="w-3.5 h-3.5 fill-white" />
                  RUN AGENT
                </>
              )}
            </button>
          </div>
        </div>

        {/* Quick Picks */}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span className="text-[10px] font-mono font-semibold text-slate-400 uppercase">QUICK RUN:</span>
          {[
            { ticker: 'AAPL', market: 'NASDAQ' },
            { ticker: 'NVDA', market: 'NASDAQ' },
            { ticker: 'INFY', market: 'NSE' },
            { ticker: 'RELIANCE', market: 'NSE' },
            { ticker: 'JPM', market: 'NYSE' },
          ].map((q) => (
            <button
              key={`${q.market}-${q.ticker}`}
              type="button"
              onClick={() => {
                setTicker(q.ticker);
                setMarket(q.market);
                executeAgent(q.ticker, q.market, period);
              }}
              className="px-2.5 py-1 rounded-lg bg-[#FAF9F5] hover:bg-emerald-50 text-slate-700 hover:text-[#0A624C] border border-[#E4E1D8] text-[11px] font-mono font-semibold transition-colors"
            >
              {q.ticker} ({q.market})
            </button>
          ))}
        </div>
      </div>

      {/* Loading */}
      {running && (
        <div className="py-14 glass-panel rounded-3xl text-center space-y-3">
          <Loader2 className="w-8 h-8 text-[#0A624C] animate-spin mx-auto" />
          <p className="text-sm font-bold text-slate-900">
            Executing {cfg.title} for {ticker} ({market})...
          </p>
        </div>
      )}

      {/* Agent Output */}
      {!running && result && agentType === 'market-data' && (
        <div className="space-y-6">
          <DataQualityPanel dataQuality={result.data_quality} sources={result.sources} />
          {result.ohlcv?.length > 0 && (
            <div className="glass-panel p-6 rounded-3xl space-y-3">
              <h3 className="font-display text-base font-bold text-slate-900 flex items-center gap-2">
                <BarChart3 className="w-5 h-5 text-[#1E3A5F]" />
                Validated Historical OHLCV Data (Latest 20 of {result.ohlcv.length})
              </h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#E4E1D8] text-slate-500 font-mono uppercase bg-[#FAF9F5]">
                      <th className="py-2 px-3">Date</th>
                      <th className="py-2 px-3">Open</th>
                      <th className="py-2 px-3">High</th>
                      <th className="py-2 px-3">Low</th>
                      <th className="py-2 px-3">Close</th>
                      <th className="py-2 px-3">Volume</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EDEAE0] font-mono">
                    {result.ohlcv.slice(-20).reverse().map((bar) => (
                      <tr key={bar.date} className="hover:bg-[#FAF9F5]">
                        <td className="py-2 px-3 text-slate-500">{bar.date}</td>
                        <td className="py-2 px-3 text-slate-800">{curSym}{bar.open}</td>
                        <td className="py-2 px-3 text-emerald-700">{curSym}{bar.high}</td>
                        <td className="py-2 px-3 text-rose-700">{curSym}{bar.low}</td>
                        <td className="py-2 px-3 font-bold text-slate-900">{curSym}{bar.close}</td>
                        <td className="py-2 px-3 text-slate-500">{bar.volume.toLocaleString()}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {!running && result && agentType === 'fundamental' && (
        <FundamentalPanel fundamental={result.fundamental_analysis} />
      )}

      {!running && result && agentType === 'technical' && (
        <TechnicalPanel technical={result.technical_analysis} />
      )}

      {!running && result && agentType === 'news' && (
        <NewsPanel news={result.news_analysis} />
      )}

      {!running && result && agentType === 'risk' && (
        <RiskPanel risk={result.risk_analysis} />
      )}
    </div>
  );
}

