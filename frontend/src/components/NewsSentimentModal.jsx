import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Newspaper,
  Search,
  RefreshCw,
  AlertTriangle,
  Info,
  ArrowLeft,
  ExternalLink,
  Calendar,
  Building2,
  CheckCircle2,
  XCircle,
  MinusCircle,
  ShieldAlert,
  Sparkles,
  FileCheck2,
  BarChart3,
  Gauge,
} from 'lucide-react';
import { stockService } from '../services/api';

const QUICK_SUGGESTIONS = [
  { ticker: 'INFY.NS', name: 'Infosys Limited', exchange: 'NSE (India)' },
  { ticker: 'TCS.NS', name: 'Tata Consultancy Services', exchange: 'NSE (India)' },
  { ticker: 'RELIANCE.NS', name: 'Reliance Industries', exchange: 'NSE (India)' },
  { ticker: 'HDFCBANK.NS', name: 'HDFC Bank Limited', exchange: 'NSE (India)' },
  { ticker: 'WIPRO.NS', name: 'Wipro Limited', exchange: 'NSE (India)' },
  { ticker: 'AAPL', name: 'Apple Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'MSFT', name: 'Microsoft Corporation', exchange: 'NASDAQ (US)' },
  { ticker: 'GOOGL', name: 'Alphabet Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'AMZN', name: 'Amazon.com Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'NVDA', name: 'NVIDIA Corporation', exchange: 'NASDAQ (US)' },
  { ticker: 'TSLA', name: 'Tesla, Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'META', name: 'Meta Platforms Inc.', exchange: 'NASDAQ (US)' },
];

const QUICK_TICKERS = QUICK_SUGGESTIONS.filter((s) =>
  ['INFY.NS', 'TCS.NS', 'RELIANCE.NS', 'AAPL', 'MSFT', 'NVDA'].includes(s.ticker)
);

export const NewsSentimentModal = ({
  isOpen,
  onClose,
  initialTicker = 'INFY.NS',
}) => {
  const [ticker, setTicker] = useState(initialTicker);
  const [searchInput, setSearchInput] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Filters
  const [sentimentFilter, setSentimentFilter] = useState('all');
  const [eventFilter, setEventFilter] = useState('all');
  const [sourceFilter, setSourceFilter] = useState('all');

  // Dual-search autocomplete
  const [suggestions, setSuggestions] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const searchBoxRef = useRef(null);
  const debounceRef = useRef(null);

  useEffect(() => {
    if (isOpen && initialTicker) {
      setTicker(initialTicker);
      setSearchInput(initialTicker);
      setShowDropdown(false);
      setSentimentFilter('all');
      setEventFilter('all');
      setSourceFilter('all');
      fetchNewsSentiment(initialTicker);
    }
  }, [isOpen, initialTicker]);

  useEffect(() => {
    const handler = (e) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target)) {
        setShowDropdown(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const fetchNewsSentiment = async (targetTicker) => {
    setLoading(true);
    setError(null);
    try {
      const res = await stockService.getNewsSentiment(targetTicker);
      setData(res);
      setTicker(res.ticker || targetTicker);
      setSentimentFilter('all');
      setEventFilter('all');
      setSourceFilter('all');
    } catch (err) {
      console.error('News sentiment error:', err);
      setError(
        err?.response?.data?.detail ||
          'Failed to retrieve financial news and sentiment analysis.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleDualSearchInput = useCallback((query) => {
    setSearchInput(query);
    setShowDropdown(true);

    if (!query.trim()) {
      setSuggestions([]);
      setSearchLoading(false);
      return;
    }

    const q = query.toLowerCase();
    const quickMatches = QUICK_SUGGESTIONS.filter(
      (s) => s.ticker.toLowerCase().includes(q) || s.name.toLowerCase().includes(q)
    );
    setSuggestions(quickMatches.slice(0, 6));

    if (debounceRef.current) clearTimeout(debounceRef.current);
    setSearchLoading(true);
    debounceRef.current = setTimeout(async () => {
      try {
        const apiResp = await stockService.search(query);
        const rawList = Array.isArray(apiResp)
          ? apiResp
          : Array.isArray(apiResp?.results)
          ? apiResp.results
          : [];
        const combined = [...quickMatches];
        const seen = new Set(quickMatches.map((s) => s.ticker.toUpperCase()));
        rawList.forEach((r) => {
          if (r.ticker && !seen.has(r.ticker.toUpperCase())) {
            combined.push({
              ticker: r.ticker,
              name: r.name || r.company_name || r.ticker,
              exchange: r.exchange || r.market || '',
            });
            seen.add(r.ticker.toUpperCase());
          }
        });
        setSuggestions(combined.slice(0, 8));
      } catch {
        /* keep quick matches */
      } finally {
        setSearchLoading(false);
      }
    }, 350);
  }, []);

  const handleSelectSuggestion = (item) => {
    setSearchInput(item.ticker);
    setShowDropdown(false);
    fetchNewsSentiment(item.ticker);
  };

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setShowDropdown(false);
    const cleaned = searchInput.trim().toUpperCase();
    if (cleaned) {
      fetchNewsSentiment(cleaned);
    }
  };

  if (!isOpen) return null;

  const sb = data?.sentiment_breakdown || { positive: 0, neutral: 0, negative: 0 };
  const total = data?.total_articles || 0;
  const posPct = total ? Math.round((sb.positive / total) * 100) : 0;
  const neuPct = total ? Math.round((sb.neutral / total) * 100) : 0;
  const negPct = total ? Math.max(0, 100 - posPct - neuPct) : 0;

  const overall = data?.overall_sentiment || 'Neutral';
  const score = data?.sentiment_score ?? 50;
  const verdictBadge =
    overall === 'Positive'
      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
      : overall === 'Negative'
      ? 'bg-red-500/15 text-red-300 border-red-500/40'
      : 'bg-amber-500/15 text-amber-300 border-amber-500/40';

  const gaugeColor = score >= 60 ? '#10b981' : score <= 40 ? '#ef4444' : '#f59e0b';
  const conflictAudit = data?.conflict_audit || {};
  const articles = data?.articles || [];
  const eventEntries = Object.entries(data?.event_breakdown || {}).sort((a, b) => b[1] - a[1]);
  const eventCategories = ['all', ...eventEntries.map(([k]) => k)];
  const maxEventCount = Math.max(1, ...eventEntries.map(([, v]) => v));

  const filteredArticles = articles.filter((a) => {
    const matchSent = sentimentFilter === 'all' || a.sentiment === sentimentFilter;
    const matchEvent = eventFilter === 'all' || a.event_type === eventFilter;
    const matchSource = sourceFilter === 'all' || a.source_category === sourceFilter;
    return matchSent && matchEvent && matchSource;
  });

  // Semi-circle gauge arc calculation
  const radius = 52;
  const circumference = Math.PI * radius;
  const dashOffset = circumference - (Math.min(100, Math.max(0, score)) / 100) * circumference;

  return (
    <div className="fixed inset-0 z-50 bg-[#070a0e] flex flex-col overflow-hidden">
      {/* Top Navigation Bar (Single Exit Button) */}
      <header className="px-4 sm:px-6 py-3.5 border-b border-[#1c2533] bg-[#0b0f15] flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="flex items-center gap-3">
          <button
            onClick={onClose}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-[#121924] hover:bg-[#1a2332] text-slate-200 border border-[#232f42] transition-all"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Dashboard</span>
          </button>
          <div className="flex items-center gap-2">
            <Newspaper className="w-5 h-5 text-emerald-400" />
            <h1 className="text-base sm:text-lg font-bold text-white tracking-tight">
              News & Sentiment Analysis Agent
            </h1>
          </div>
        </div>

        {/* Dual-Search Bar */}
        <div ref={searchBoxRef} className="relative">
          <form onSubmit={handleSearchSubmit} className="flex items-center gap-1.5">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchInput}
                onFocus={() => {
                  if (searchInput.trim()) setShowDropdown(true);
                }}
                onChange={(e) => handleDualSearchInput(e.target.value)}
                placeholder="Search company or ticker (e.g. Apple, INFY.NS)"
                className="pl-8 pr-3 py-1.5 text-xs rounded-xl bg-[#070a0e] border border-[#232f42] text-white placeholder-slate-500 focus:outline-none focus:border-emerald-500/60 w-56 sm:w-64"
              />
            </div>
            <button
              type="submit"
              className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-emerald-500/20 hover:bg-emerald-500/30 text-emerald-300 border border-emerald-500/40 transition-all"
            >
              Analyze News
            </button>
          </form>

          {showDropdown && (suggestions.length > 0 || searchLoading) && (
            <div className="absolute left-0 right-0 mt-1.5 bg-[#0b0f15] border border-[#232f42] rounded-xl shadow-2xl overflow-hidden z-50 max-h-64 overflow-y-auto">
              {searchLoading && (
                <div className="px-3 py-2 text-[11px] text-emerald-400 flex items-center gap-2 border-b border-[#1c2533]">
                  <RefreshCw className="w-3 h-3 animate-spin" />
                  <span>Searching live markets...</span>
                </div>
              )}
              {suggestions.map((item) => (
                <button
                  key={item.ticker}
                  type="button"
                  onClick={() => handleSelectSuggestion(item)}
                  className="w-full text-left px-3 py-2 hover:bg-[#141c28] flex items-center justify-between gap-2 border-b border-[#1c2533]/60 last:border-0 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-white font-mono">{item.ticker}</div>
                    <div className="text-[11px] text-slate-400 truncate">{item.name}</div>
                  </div>
                  {item.exchange && (
                    <span className="text-[10px] text-emerald-300/80 bg-emerald-500/10 border border-emerald-500/20 px-1.5 py-0.5 rounded shrink-0">
                      {item.exchange}
                    </span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-6 max-w-7xl w-full mx-auto space-y-6">
        {/* Quick Switch Pills */}
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-slate-400">Quick Switch:</span>
          {QUICK_TICKERS.map((q) => (
            <button
              key={q.ticker}
              onClick={() => {
                setSearchInput(q.ticker);
                setShowDropdown(false);
                fetchNewsSentiment(q.ticker);
              }}
              className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-all ${
                ticker === q.ticker
                  ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                  : 'bg-[#0b0f15] text-slate-300 border-[#1c2533] hover:border-slate-600'
              }`}
            >
              {q.ticker}
            </button>
          ))}
        </div>

        {loading && (
          <div className="py-20 flex flex-col items-center justify-center gap-3 text-slate-400">
            <RefreshCw className="w-7 h-7 animate-spin text-emerald-400" />
            <p className="text-sm">Retrieving permitted financial news, corporate events & sentiment analysis...</p>
          </div>
        )}

        {error && !loading && (
          <div className="bg-red-500/10 border border-red-500/30 rounded-2xl p-5 flex items-center gap-3 text-red-300">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <div className="text-sm">{error}</div>
          </div>
        )}

        {!loading && !error && data && (
          <>
            {/* 1. Executive Header Card */}
            <section className="bg-gradient-to-br from-[#0b111a] via-[#0b0f15] to-[#0a1314] border border-[#1c2838] rounded-2xl p-5 sm:p-6 space-y-5 shadow-lg">
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h2 className="text-xl sm:text-2xl font-bold text-white">{data.company_name}</h2>
                    <span className="px-2.5 py-0.5 rounded-lg text-xs font-mono bg-[#141b25] text-emerald-300 border border-[#232f42]">
                      {data.ticker}
                    </span>
                    <span className="text-xs text-slate-400">{data.exchange} • Updated {data.retrieved_at}</span>
                  </div>
                  <p className="text-sm text-slate-300 leading-relaxed max-w-4xl">
                    {data.event_summary}
                  </p>
                </div>

                <div className="flex flex-col items-start lg:items-end gap-1.5 shrink-0">
                  <div className={`px-4 py-1.5 rounded-full border text-xs font-bold ${verdictBadge}`}>
                    Overall Sentiment: {overall}
                  </div>
                  <span className="text-xs text-slate-400 font-mono">
                    Sentiment Score: <strong className="text-white">{score}/100</strong>
                  </span>
                </div>
              </div>

              {/* 4 KPI Summary Cards */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-2">
                <div className="bg-[#080c12]/90 border border-[#1c2533] rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">Permitted News & Releases</div>
                  <div className="text-xl font-bold text-white font-mono mt-0.5">{total}</div>
                </div>
                <div className="bg-[#080c12]/90 border border-[#1c2533] rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">Official Announcements</div>
                  <div className="text-xl font-bold text-purple-300 font-mono mt-0.5">{data.official_announcements_count}</div>
                </div>
                <div className="bg-[#080c12]/90 border border-[#1c2533] rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">Corporate Event Categories</div>
                  <div className="text-xl font-bold text-cyan-300 font-mono mt-0.5">{eventEntries.length}</div>
                </div>
                <div className="bg-[#080c12]/90 border border-[#1c2533] rounded-xl p-3.5">
                  <div className="text-[11px] text-slate-400">Report Conflict Level</div>
                  <div className={`text-xl font-bold font-mono mt-0.5 ${
                    conflictAudit.conflict_level === 'High'
                      ? 'text-red-400'
                      : conflictAudit.conflict_level === 'Moderate'
                      ? 'text-amber-300'
                      : 'text-emerald-400'
                  }`}>
                    {conflictAudit.conflict_level || 'Low'}
                  </div>
                </div>
              </div>
            </section>

            {/* 2. Visual Analytics Row: Sentiment Gauge + Corporate Events Breakdown */}
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Sentiment Gauge & Mix */}
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 flex flex-col space-y-5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <Gauge className="w-4 h-4 text-emerald-400" />
                    <h3 className="text-sm font-bold text-white">Market Sentiment Gauge</h3>
                  </div>
                  <span className="text-[11px] text-slate-400">Click any bar to filter feed</span>
                </div>

                <div className="flex-1 flex items-center gap-6 flex-wrap sm:flex-nowrap">
                  {/* Semi-Circular SVG Gauge */}
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-2xl p-4 flex flex-col items-center justify-center shrink-0 mx-auto sm:mx-0 w-44">
                    <div className="relative w-36 h-24 flex items-center justify-center">
                      <svg viewBox="0 0 130 82" className="w-36 h-24">
                        <path
                          d="M 13 66 A 52 52 0 0 1 117 66"
                          fill="none"
                          stroke="#1e293b"
                          strokeWidth="11"
                          strokeLinecap="round"
                        />
                        <path
                          d="M 13 66 A 52 52 0 0 1 117 66"
                          fill="none"
                          stroke={gaugeColor}
                          strokeWidth="11"
                          strokeLinecap="round"
                          strokeDasharray={circumference}
                          strokeDashoffset={dashOffset}
                        />
                        <text x="13" y="80" textAnchor="middle" fill="#64748b" fontSize="9" fontFamily="monospace">0</text>
                        <text x="117" y="80" textAnchor="middle" fill="#64748b" fontSize="9" fontFamily="monospace">100</text>
                      </svg>
                      <div className="absolute bottom-3 text-center">
                        <div className="text-xl font-bold text-white font-mono leading-none">{score}</div>
                        <div className="text-[10px] text-slate-400 mt-0.5">/ 100</div>
                      </div>
                    </div>
                    <div className={`mt-1 px-2.5 py-0.5 rounded-full border text-[10px] font-bold ${verdictBadge}`}>
                      {overall}
                    </div>
                  </div>

                  {/* Clickable Positive / Neutral / Negative Progress Bars */}
                  <div className="flex-1 w-full space-y-2 text-xs">
                    {[
                      { key: 'positive', label: 'Positive', count: sb.positive, pct: posPct, color: 'bg-emerald-500', text: 'text-emerald-400', activeBg: 'bg-emerald-500/10 border-emerald-500/40' },
                      { key: 'neutral', label: 'Neutral', count: sb.neutral, pct: neuPct, color: 'bg-amber-400', text: 'text-amber-400', activeBg: 'bg-amber-500/10 border-amber-500/40' },
                      { key: 'negative', label: 'Negative', count: sb.negative, pct: negPct, color: 'bg-red-500', text: 'text-red-400', activeBg: 'bg-red-500/10 border-red-500/40' },
                    ].map((row) => {
                      const isSelected = sentimentFilter === row.key;
                      return (
                        <button
                          key={row.key}
                          type="button"
                          onClick={() => setSentimentFilter(isSelected ? 'all' : row.key)}
                          className={`w-full text-left p-2 rounded-xl border transition-all ${
                            isSelected ? row.activeBg : 'bg-[#080c12] border-[#1c2533] hover:border-slate-600'
                          }`}
                          title="Click to filter news by sentiment"
                        >
                          <div className="flex justify-between mb-1">
                            <span className="text-slate-200 font-semibold">{row.label}</span>
                            <span className={`font-mono font-bold ${row.text}`}>{row.count} ({row.pct}%)</span>
                          </div>
                          <div className="w-full h-2 bg-[#141c28] rounded-full overflow-hidden">
                            <div className={`${row.color} h-full rounded-full`} style={{ width: `${row.pct}%` }} />
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Corporate Events Breakdown Chart */}
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <BarChart3 className="w-4 h-4 text-cyan-400" />
                    <h3 className="text-sm font-bold text-white">Corporate Events Detected</h3>
                  </div>
                  <span className="text-[11px] text-slate-400">Click any bar to filter feed</span>
                </div>

                <div className="space-y-2.5">
                  {eventEntries.map(([cat, count]) => {
                    const widthPct = Math.round((count / maxEventCount) * 100);
                    const isSelected = eventFilter === cat;
                    return (
                      <button
                        key={cat}
                        type="button"
                        onClick={() => setEventFilter(isSelected ? 'all' : cat)}
                        className={`w-full text-left p-2 rounded-xl border transition-all ${
                          isSelected
                            ? 'bg-cyan-500/10 border-cyan-500/40'
                            : 'bg-[#080c12] border-[#1c2533] hover:border-slate-600'
                        }`}
                      >
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-semibold text-slate-200">{cat}</span>
                          <span className="font-mono text-cyan-300 font-bold">{count}</span>
                        </div>
                        <div className="w-full h-2 bg-[#141c28] rounded-full overflow-hidden">
                          <div className="bg-gradient-to-r from-cyan-500 to-emerald-400 h-full rounded-full" style={{ width: `${widthPct}%` }} />
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </section>

            {/* 3. Conflicting Reports & Uncertainty Audit Banner */}
            <section
              className={`rounded-2xl p-4 border flex items-start gap-3 ${
                conflictAudit.has_conflicts
                  ? 'bg-amber-500/10 border-amber-500/35 text-amber-200'
                  : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
              }`}
            >
              <ShieldAlert className="w-5 h-5 shrink-0 mt-0.5" />
              <div className="space-y-1 text-xs leading-relaxed">
                <div className="font-bold">
                  Conflicting Reports & Uncertainty Audit ({conflictAudit.conflict_level} Conflict Level)
                </div>
                <p>{conflictAudit.notice}</p>
              </div>
            </section>

            {/* 4. Streamlined Feed Header (Source Type + Active Chart Filters) */}
            <section className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 bg-[#0b0f15] border border-[#1c2533] rounded-2xl px-4 py-3">
                <div className="flex items-center gap-2.5 flex-wrap text-xs">
                  <span className="text-slate-400">
                    Showing <strong className="text-white">{filteredArticles.length}</strong> of {total} articles
                  </span>
                  {(sentimentFilter !== 'all' || eventFilter !== 'all' || sourceFilter !== 'all') && (
                    <button
                      type="button"
                      onClick={() => {
                        setSentimentFilter('all');
                        setEventFilter('all');
                        setSourceFilter('all');
                      }}
                      className="px-2.5 py-1 rounded-lg bg-amber-500/15 text-amber-300 border border-amber-500/35 font-semibold hover:bg-amber-500/25 transition-all"
                    >
                      Clear Filters ×
                    </button>
                  )}
                </div>

                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-xs text-slate-400 mr-1">Source:</span>
                  {['all', 'Official Announcement', 'Financial Media'].map((src) => (
                    <button
                      key={src}
                      onClick={() => setSourceFilter(src)}
                      className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-all ${
                        sourceFilter === src
                          ? 'bg-purple-500/20 text-purple-300 border-purple-500/40'
                          : 'bg-[#080c12] text-slate-400 border-[#1c2533] hover:text-white'
                      }`}
                    >
                      {src === 'all' ? 'All Sources' : src}
                    </button>
                  ))}
                </div>
              </div>

              {filteredArticles.length === 0 ? (
                <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-8 text-center text-sm text-slate-400">
                  No news articles match the selected filters.
                </div>
              ) : (
                filteredArticles.map((art, idx) => {
                  const isPos = art.sentiment === 'positive';
                  const isNeg = art.sentiment === 'negative';
                  const accentBorder = isPos
                    ? 'border-l-emerald-500'
                    : isNeg
                    ? 'border-l-red-500'
                    : 'border-l-amber-400';
                  return (
                    <article
                      key={idx}
                      className={`bg-[#0b0f15] border border-[#1c2533] border-l-4 ${accentBorder} hover:border-slate-600/70 rounded-2xl p-5 space-y-3 transition-all shadow-sm`}
                    >
                      {/* Top Meta Row */}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold border capitalize ${
                              isPos
                                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                                : isNeg
                                ? 'bg-red-500/15 text-red-300 border-red-500/40'
                                : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                            }`}
                          >
                            {isPos ? (
                              <CheckCircle2 className="w-3 h-3" />
                            ) : isNeg ? (
                              <XCircle className="w-3 h-3" />
                            ) : (
                              <MinusCircle className="w-3 h-3" />
                            )}
                            {art.sentiment} ({art.confidence_pct}%)
                          </span>

                          <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-cyan-500/10 text-cyan-300 border border-cyan-500/30">
                            {art.event_type}
                          </span>

                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                              art.source_category === 'Official Announcement'
                                ? 'bg-purple-500/15 text-purple-300 border-purple-500/35'
                                : 'bg-[#121924] text-slate-300 border-[#232f42]'
                            }`}
                          >
                            <FileCheck2 className="w-3 h-3" />
                            {art.source_category}
                          </span>

                          {art.is_uncertain && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-500/15 text-amber-300 border border-amber-500/30">
                              Uncertain / Developing
                            </span>
                          )}
                        </div>

                        <div className="flex items-center gap-3 text-[11px] text-slate-400">
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#121924] text-slate-300 border border-[#1c2533]">
                            <Building2 className="w-3 h-3 text-cyan-400" />
                            {art.publisher}
                          </span>
                          <span className="inline-flex items-center gap-1 font-mono">
                            <Calendar className="w-3 h-3" />
                            {art.published_at}
                          </span>
                        </div>
                      </div>

                      {/* Headline & Summary */}
                      <div className="space-y-1.5">
                        <h4 className="text-base font-bold text-white leading-snug">{art.title}</h4>
                        {art.summary && art.summary !== art.title && (
                          <p className="text-xs text-slate-300 leading-relaxed">{art.summary}</p>
                        )}
                      </div>

                      {/* Investor Relevance & Source Link */}
                      <div className="pt-2.5 border-t border-[#1c2533]/80 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
                        <div className="flex items-start gap-2 text-xs text-slate-300 bg-[#080c12] border border-[#1c2533] rounded-xl px-3 py-2 flex-1">
                          <Sparkles className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                          <span>
                            <strong className="text-emerald-300">Why It Matters:</strong> {art.investor_relevance}
                          </span>
                        </div>

                        <a
                          href={art.link}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-cyan-500/15 hover:bg-cyan-500/25 text-cyan-300 border border-cyan-500/35 shrink-0 transition-all"
                        >
                          <span>Read Source</span>
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      </div>
                    </article>
                  );
                })
              )}
            </section>

            {/* Disclaimer Footer */}
            <div className="bg-[#0b0f15] border border-[#1c2533] rounded-xl p-3.5 flex items-center gap-2.5 text-xs text-slate-400">
              <Info className="w-4 h-4 text-slate-400 shrink-0" />
              <span>{data.disclaimer}</span>
            </div>
          </>
        )}
      </main>
    </div>
  );
};

export default NewsSentimentModal;
