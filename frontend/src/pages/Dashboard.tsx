import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  Bookmark,
  Bot,
  Clock,
  Play,
  Save,
  Search,
  Settings,
  TrendingUp,
} from 'lucide-react';
import { extractErrorMessage, preferenceApi, researchApi, watchlistApi } from '../services/api';
import type {
  MarketOption,
  PeriodOption,
  ResearchHistoryItem,
  WatchlistItem,
} from '../types';
import { coerceMarket, coercePeriod } from '../types';

const QUICK_SAMPLES: { ticker: string; market: MarketOption; label: string }[] = [
  { ticker: 'AAPL', market: 'NASDAQ', label: 'Apple Inc. (NASDAQ)' },
  { ticker: 'MSFT', market: 'NASDAQ', label: 'Microsoft (NASDAQ)' },
  { ticker: 'RELIANCE.NS', market: 'NSE', label: 'Reliance Industries (NSE)' },
  { ticker: 'TCS.NS', market: 'NSE', label: 'TCS (NSE)' },
  { ticker: 'INFY.NS', market: 'NSE', label: 'Infosys (NSE)' },
  { ticker: 'HDFCBANK.NS', market: 'NSE', label: 'HDFC Bank (NSE)' },
];

export const Dashboard: React.FC = () => {
  const navigate = useNavigate();
  const [ticker, setTicker] = useState('AAPL');
  const [market, setMarket] = useState<MarketOption>('NASDAQ');
  const [period, setPeriod] = useState<PeriodOption>('1y');
  const [history, setHistory] = useState<ResearchHistoryItem[]>([]);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [prefsSavedMsg, setPrefsSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([researchApi.history(6, 0), watchlistApi.list(false), preferenceApi.get()])
      .then(([histRes, wlRes, prefsRes]) => {
        setHistory(histRes.items);
        setWatchlist(wlRes.items);
        // Sensible defaults for new users; saved preferences win once they exist.
        setTicker(prefsRes.default_ticker?.trim().toUpperCase() || 'AAPL');
        setMarket(coerceMarket(prefsRes.preferred_market, 'NASDAQ'));
        setPeriod(coercePeriod(prefsRes.preferred_analysis_period, '1y'));
      })
      .catch((err) => {
        setError(extractErrorMessage(err, 'Failed to load dashboard overview.'));
      })
      .finally(() => setLoading(false));
  }, []);

  const handleLaunch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ticker.trim()) return;
    navigate(
      `/research?ticker=${encodeURIComponent(ticker.trim().toUpperCase())}&market=${market}&period=${period}&autorun=1`
    );
  };

  const handleSavePreferences = async () => {
    setSavingPrefs(true);
    setPrefsSavedMsg(null);
    setError(null);
    try {
      const updated = await preferenceApi.update({
        preferred_market: market,
        preferred_analysis_period: period,
        default_ticker: ticker.trim().toUpperCase() || null,
      });
      setMarket(coerceMarket(updated.preferred_market, market));
      setPeriod(coercePeriod(updated.preferred_analysis_period, period));
      setPrefsSavedMsg('Default market, period, and ticker saved.');
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to save workspace preferences.'));
    } finally {
      setSavingPrefs(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">
            Equity Research Terminal
          </h1>
          <p className="text-sm text-slate-400">
            Coordinated Fundamental, Technical, News Sentiment, and Risk analysis powered by LangGraph
          </p>
        </div>
      </div>

      {/* Quick Launch Card */}
      <div className="bg-gradient-to-r from-[#121a2d] via-[#131c33] to-[#1a1533] border border-slate-800 rounded-2xl p-5 sm:p-6">
        <div className="flex items-center gap-2 mb-4">
          <Search className="w-5 h-5 text-blue-400" />
          <h2 className="text-base font-semibold text-white">Launch Multi-Agent Stock Research</h2>
        </div>

        <form onSubmit={handleLaunch} className="grid grid-cols-1 md:grid-cols-12 gap-3">
          <div className="md:col-span-5">
            <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
              Ticker or Company Symbol
            </label>
            <input
              type="text"
              value={ticker}
              onChange={(e) => setTicker(e.target.value)}
              placeholder="e.g., AAPL, MSFT, RELIANCE.NS, TCS.NS"
              className="w-full px-3.5 py-2.5 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
            />
          </div>

          <div className="md:col-span-3">
            <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
              Market / Exchange
            </label>
            <select
              value={market}
              onChange={(e) => setMarket(e.target.value as MarketOption)}
              className="w-full px-3 py-2.5 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white focus:outline-none focus:border-blue-500"
            >
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
              <option value="NSE">NSE (India)</option>
              <option value="BSE">BSE (India)</option>
              <option value="US">US (Auto)</option>
            </select>
          </div>

          <div className="md:col-span-2">
            <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
              Analysis Period
            </label>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value as PeriodOption)}
              className="w-full px-3 py-2.5 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white focus:outline-none focus:border-blue-500"
            >
              <option value="1mo">1 Month</option>
              <option value="3mo">3 Months</option>
              <option value="6mo">6 Months</option>
              <option value="1y">1 Year</option>
              <option value="2y">2 Years</option>
              <option value="5y">5 Years</option>
            </select>
          </div>

          <div className="md:col-span-2 flex items-end">
            <button
              type="submit"
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg text-sm font-semibold text-white bg-gradient-to-r from-blue-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 transition-all shadow-lg shadow-blue-600/20"
            >
              <Play className="w-4 h-4" />
              <span>Research</span>
            </button>
          </div>
        </form>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-400">Quick tickers:</span>
            {QUICK_SAMPLES.map((s) => (
              <button
                key={s.ticker}
                type="button"
                onClick={() =>
                  navigate(
                    `/research?ticker=${encodeURIComponent(s.ticker)}&market=${s.market}&period=${period}&autorun=1`
                  )
                }
                className="px-2.5 py-1 rounded-md text-xs bg-[#0d1322] hover:bg-slate-800 text-slate-300 border border-slate-700/70 transition-colors"
              >
                {s.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2.5">
            {prefsSavedMsg && (
              <span className="text-xs text-emerald-300 flex items-center gap-1">
                <Settings className="w-3.5 h-3.5" /> {prefsSavedMsg}
              </span>
            )}
            <button
              type="button"
              disabled={savingPrefs}
              onClick={handleSavePreferences}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[#0d1322] hover:bg-slate-800 text-slate-200 border border-slate-700 disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5 text-blue-400" />
              <span>{savingPrefs ? 'Saving...' : 'Save as Default Preferences'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Overview Stats Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs mb-2">
            <span>Specialized AI Agents</span>
            <Bot className="w-4 h-4 text-purple-400" />
          </div>
          <div className="text-2xl font-bold text-white">5 Agents</div>
          <div className="text-xs text-slate-400 mt-1">
            Fundamental, Technical, News, Risk + Supervisor
          </div>
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs mb-2">
            <span>Completed Reports</span>
            <Activity className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-2xl font-bold text-white">
            {loading ? '...' : history.length}
          </div>
          <div className="text-xs text-slate-400 mt-1">Recent saved research runs</div>
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs mb-2">
            <span>Watchlist Tickers</span>
            <Bookmark className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold text-white">
            {loading ? '...' : watchlist.length}
          </div>
          <div className="text-xs text-slate-400 mt-1">Tracked across US, NSE & BSE</div>
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
          <div className="flex items-center justify-between text-slate-400 text-xs mb-2">
            <span>Supported Markets</span>
            <TrendingUp className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold text-white">4 Exchanges</div>
          <div className="text-xs text-slate-400 mt-1">NYSE, NASDAQ, NSE, BSE</div>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Recent Research & Watchlist Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-blue-400" />
              <h3 className="text-sm font-semibold text-white">Recent Research Tasks</h3>
            </div>
            <button
              type="button"
              onClick={() => navigate('/history')}
              className="text-xs text-blue-400 hover:text-blue-300 flex items-center gap-1"
            >
              View All <ArrowRight className="w-3 h-3" />
            </button>
          </div>

          {loading ? (
            <div className="text-xs text-slate-400 py-6 text-center">Loading history...</div>
          ) : history.length === 0 ? (
            <div className="text-xs text-slate-400 py-6 text-center">
              No research tasks yet. Search a ticker above to run your first multi-agent analysis.
            </div>
          ) : (
            <div className="space-y-2.5">
              {history.map((item) => (
                <button
                  key={item.task_id}
                  type="button"
                  onClick={() => navigate(`/research?taskId=${item.task_id}`)}
                  className="w-full text-left bg-[#0d1322] hover:bg-slate-800/70 border border-slate-800 rounded-lg p-3 transition-colors"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-sm text-white">
                        {item.ticker}
                      </span>
                      <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                        {item.market}
                      </span>
                      <span className="text-[11px] text-slate-400">{item.requested_period}</span>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      {new Date(item.created_at).toLocaleDateString()}
                    </span>
                  </div>
                  {item.summary && (
                    <p className="text-xs text-slate-400 line-clamp-1 mt-1">{item.summary}</p>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Bookmark className="w-4 h-4 text-purple-400" />
              <h3 className="text-sm font-semibold text-white">Saved Watchlist</h3>
            </div>
            <button
              type="button"
              onClick={() => navigate('/watchlist')}
              className="text-xs text-blue-400 hover:text-blue-300 flex items-center gap-1"
            >
              Manage <ArrowRight className="w-3 h-3" />
            </button>
          </div>

          {loading ? (
            <div className="text-xs text-slate-400 py-6 text-center">Loading watchlist...</div>
          ) : watchlist.length === 0 ? (
            <div className="text-xs text-slate-400 py-6 text-center">
              Your watchlist is empty. Save stocks from the Research view or Watchlist page.
            </div>
          ) : (
            <div className="space-y-2.5">
              {watchlist.slice(0, 6).map((item) => (
                <button
                  key={item.saved_stock_id}
                  type="button"
                  onClick={() =>
                    navigate(
                      `/research?ticker=${encodeURIComponent(item.ticker)}&market=${
                        (item.market as MarketOption) || 'US'
                      }&period=${period}&autorun=1`
                    )
                  }
                  className="w-full text-left bg-[#0d1322] hover:bg-slate-800/70 border border-slate-800 rounded-lg p-3 flex items-center justify-between transition-colors"
                >
                  <div>
                    <div className="font-mono font-semibold text-sm text-white">{item.ticker}</div>
                    <div className="text-xs text-slate-400">
                      {item.company_name || 'Saved equity'}
                    </div>
                  </div>
                  <span className="text-xs text-blue-400">Analyze →</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
