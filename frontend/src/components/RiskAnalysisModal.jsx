import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  ShieldAlert,
  Search,
  RefreshCw,
  AlertTriangle,
  Info,
  ArrowLeft,
  TrendingUp,
  TrendingDown,
  Scale,
  Clock,
  Star,
  CheckCircle2,
  XCircle,
  Activity,
  Gauge,
} from 'lucide-react';
import { stockService, dashboardService } from '../services/api';

const QUICK_SUGGESTIONS = [
  { ticker: 'INFY.NS', name: 'Infosys Limited', exchange: 'NSE (India)' },
  { ticker: 'TCS.NS', name: 'Tata Consultancy Services', exchange: 'NSE (India)' },
  { ticker: 'RELIANCE.NS', name: 'Reliance Industries', exchange: 'NSE (India)' },
  { ticker: 'HDFCBANK.NS', name: 'HDFC Bank Limited', exchange: 'NSE (India)' },
  { ticker: 'AAPL', name: 'Apple Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'MSFT', name: 'Microsoft Corporation', exchange: 'NASDAQ (US)' },
  { ticker: 'NVDA', name: 'NVIDIA Corporation', exchange: 'NASDAQ (US)' },
  { ticker: 'TSLA', name: 'Tesla, Inc.', exchange: 'NASDAQ (US)' },
];

const QUICK_TICKERS = QUICK_SUGGESTIONS.slice(0, 6);

export const RiskAnalysisModal = ({
  isOpen,
  onClose,
  initialTicker = 'INFY.NS',
  initialWatchlistId = null,
}) => {
  const [ticker, setTicker] = useState(initialTicker);
  const [searchInput, setSearchInput] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Watchlist switcher for Alternative Scenarios (mirrors Technical Agent)
  const [watchlists, setWatchlists] = useState([]);
  const [activeWlId, setActiveWlId] = useState(initialWatchlistId);
  const [wlStocks, setWlStocks] = useState([]);
  const [wlScenarios, setWlScenarios] = useState([]);
  const [wlScenariosLoading, setWlScenariosLoading] = useState(false);
  const [scenarioViewMode, setScenarioViewMode] = useState('all');

  // Interactive chart hover states
  const [ddHoverIdx, setDdHoverIdx] = useState(null);
  const [scenHover, setScenHover] = useState(null);
  const [wlHover, setWlHover] = useState(null);

  // Dual-search autocomplete
  const [suggestions, setSuggestions] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const searchBoxRef = useRef(null);
  const debounceRef = useRef(null);

  const fetchWatchlistScenarios = useCallback(async (stocks) => {
    if (!stocks || stocks.length === 0) {
      setWlScenarios([]);
      return;
    }
    setWlScenariosLoading(true);
    try {
      const results = await Promise.allSettled(
        stocks.slice(0, 6).map((s) => stockService.getRiskAnalysis(s.ticker))
      );
      const valid = results
        .filter((r) => r.status === 'fulfilled' && r.value?.alternative_scenarios?.past_series?.length)
        .map((r) => r.value);
      setWlScenarios(valid);
    } catch {
      setWlScenarios([]);
    } finally {
      setWlScenariosLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isOpen && initialTicker) {
      setTicker(initialTicker);
      setSearchInput(initialTicker);
      setShowDropdown(false);
      fetchRisk(initialTicker);
      dashboardService.getWatchlists()
        .then((lists) => {
          setWatchlists(lists || []);
          const targetId = initialWatchlistId || lists?.[0]?.watchlist_id || null;
          setActiveWlId(targetId);
          return targetId ? dashboardService.getWatchlist(targetId) : [];
        })
        .then((stocks) => {
          const list = stocks || [];
          setWlStocks(list);
          if (list.length > 0) {
            setScenarioViewMode('all');
            fetchWatchlistScenarios(list);
          } else {
            setScenarioViewMode('single');
          }
        })
        .catch(() => {});
    }
  }, [isOpen, initialTicker, initialWatchlistId, fetchWatchlistScenarios]);

  useEffect(() => {
    const handler = (e) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target)) {
        setShowDropdown(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const fetchRisk = async (targetTicker) => {
    setLoading(true);
    setError(null);
    try {
      const res = await stockService.getRiskAnalysis(targetTicker);
      setData(res);
      setTicker(res.ticker || targetTicker);
    } catch (err) {
      console.error('Risk analysis error:', err);
      setError(err?.response?.data?.detail || 'Failed to compute risk analysis.');
    } finally {
      setLoading(false);
    }
  };

  const handleSelectWatchlistTab = async (wlId) => {
    setActiveWlId(wlId);
    try {
      const stocks = await dashboardService.getWatchlist(wlId);
      const list = stocks || [];
      setWlStocks(list);
      if (list.length > 0) {
        setScenarioViewMode('all');
        fetchWatchlistScenarios(list);
      } else {
        setWlScenarios([]);
        setScenarioViewMode('single');
      }
    } catch {
      setWlStocks([]);
      setWlScenarios([]);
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
        const rawList = Array.isArray(apiResp) ? apiResp : Array.isArray(apiResp?.results) ? apiResp.results : [];
        const combined = [...quickMatches];
        const seen = new Set(quickMatches.map((s) => s.ticker.toUpperCase()));
        rawList.forEach((r) => {
          if (r.ticker && !seen.has(r.ticker.toUpperCase())) {
            combined.push({ ticker: r.ticker, name: r.name || r.company_name || r.ticker, exchange: r.exchange || r.market || '' });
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

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setShowDropdown(false);
    const cleaned = searchInput.trim().toUpperCase();
    if (cleaned) fetchRisk(cleaned);
  };

  if (!isOpen) return null;

  const currSym = data?.currency_symbol || '₹';
  const vol = data?.volatility_analysis || {};
  const dd = data?.drawdown_and_profit || {};
  const ddSeries = data?.drawdown_chart_series || [];
  const conflictsObj = data?.cross_agent_conflicts || {};
  const freshObj = data?.data_freshness_audit || {};
  const scen = data?.alternative_scenarios || {};

  // Chart 1: Clear Maximum Drawdown & Cumulative Profit/Loss Curve with Interactive Hover
  const renderDrawdownAndProfitChart = () => {
    if (ddSeries.length < 2) return null;
    const W = 1280;
    const H = 290;
    const padL = 62;
    const padR = 20;
    const padT = 26;
    const padB = 30;
    const usableW = W - padL - padR;
    const usableH = H - padT - padB;

    let minV = -5;
    let maxV = 5;
    ddSeries.forEach((p) => {
      [p.drawdown_pct, p.cumulative_return_pct].forEach((v) => {
        if (v != null) {
          if (v < minV) minV = v;
          if (v > maxV) maxV = v;
        }
      });
    });
    const pad = (maxV - minV) * 0.12 || 2;
    minV -= pad;
    maxV += pad;
    const yFor = (v) => padT + usableH - ((v - minV) / (maxV - minV || 1)) * usableH;
    const xFor = (idx) => padL + (idx / Math.max(1, ddSeries.length - 1)) * usableW;
    const zeroY = yFor(0);

    const cumPts = ddSeries.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.cumulative_return_pct).toFixed(1)}`).join(' ');
    const cumArea = `${padL},${zeroY.toFixed(1)} ${cumPts} ${(W - padR).toFixed(1)},${zeroY.toFixed(1)}`;
    const ddPts = ddSeries.map((p, i) => `${xFor(i).toFixed(1)},${yFor(p.drawdown_pct).toFixed(1)}`).join(' ');
    const ddArea = `${padL},${zeroY.toFixed(1)} ${ddPts} ${(W - padR).toFixed(1)},${zeroY.toFixed(1)}`;
    const yTicks = [maxV, (maxV + 0) / 2, 0, minV / 2, minV];
    const midIdx = Math.floor(ddSeries.length / 2);

    const handleMouseMove = (e) => {
      const rect = e.currentTarget.getBoundingClientRect();
      const svgX = ((e.clientX - rect.left) / rect.width) * W;
      const clamped = Math.max(padL, Math.min(W - padR, svgX));
      const idx = Math.round(((clamped - padL) / usableW) * (ddSeries.length - 1));
      const next = Math.max(0, Math.min(ddSeries.length - 1, idx));
      setDdHoverIdx((prev) => (prev === next ? prev : next));
    };

    const hp = ddHoverIdx != null ? ddSeries[ddHoverIdx] : null;
    const hx = ddHoverIdx != null ? xFor(ddHoverIdx) : 0;
    const tipOnRight = hx < W * 0.65;
    const tipX = tipOnRight ? hx + 12 : hx - 188;

    return (
      <svg
        viewBox={`0 0 ${W} ${H}`}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setDdHoverIdx(null)}
        className="w-full h-auto bg-[#080c12] rounded-xl border border-[#1c2533] cursor-crosshair select-none"
      >
        <defs>
          <linearGradient id="riskCumGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#10b981" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#10b981" stopOpacity="0.02" />
          </linearGradient>
        </defs>

        {/* Y-Axis Grid & Percentage Labels */}
        {yTicks.map((v, i) => (
          <g key={i}>
            <line
              x1={padL}
              y1={yFor(v)}
              x2={W - padR}
              y2={yFor(v)}
              stroke={Math.abs(v) < 0.01 ? '#475569' : '#1e293b'}
              strokeDasharray={Math.abs(v) < 0.01 ? '' : '3 3'}
              strokeWidth="1"
            />
            <text x={padL - 8} y={yFor(v) + 3} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
              {v >= 0 ? '+' : ''}{v.toFixed(1)}%
            </text>
          </g>
        ))}

        {/* Axis Titles */}
        <text x={14} y={H / 2} textAnchor="middle" fill="#64748b" fontSize="9.5" transform={`rotate(-90 14 ${H / 2})`}>
          Return / Drawdown (%)
        </text>

        {/* Cumulative Profit & Drawdown Shaded Areas + Lines */}
        <polygon points={cumArea} fill="url(#riskCumGrad)" />
        <polygon points={ddArea} fill="#ef4444" opacity="0.20" />
        <polyline fill="none" stroke="#ef4444" strokeWidth="1.9" points={ddPts} />
        <polyline fill="none" stroke="#10b981" strokeWidth="2.2" points={cumPts} />

        {/* Hover Crosshair & Tooltip */}
        {hp && (
          <g className="pointer-events-none">
            <line x1={hx} y1={padT} x2={hx} y2={H - padB} stroke="#94a3b8" strokeDasharray="3 3" strokeWidth="1" />
            <circle cx={hx} cy={yFor(hp.cumulative_return_pct)} r="4.5" fill="#10b981" stroke="#080c12" strokeWidth="1.5" />
            <circle cx={hx} cy={yFor(hp.drawdown_pct)} r="4.5" fill="#ef4444" stroke="#080c12" strokeWidth="1.5" />
            <g transform={`translate(${tipX}, ${padT + 4})`}>
              <rect width="176" height="66" rx="8" fill="#0b0f15" fillOpacity="0.95" stroke="#334155" strokeWidth="1" />
              <text x="10" y="16" fill="#e2e8f0" fontSize="10" fontFamily="monospace" fontWeight="bold">
                {hp.date} • {currSym}{hp.close}
              </text>
              <text x="10" y="34" fill="#34d399" fontSize="10" fontFamily="monospace">
                Profit: {hp.cumulative_return_pct >= 0 ? '+' : ''}{hp.cumulative_return_pct}%
              </text>
              <text x="10" y="51" fill="#f87171" fontSize="10" fontFamily="monospace">
                Drawdown: {hp.drawdown_pct}%
              </text>
            </g>
          </g>
        )}

        {/* X-Axis Dates */}
        <text x={padL} y={H - 8} textAnchor="start" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
          {ddSeries[0].date}
        </text>
        <text x={xFor(midIdx)} y={H - 8} textAnchor="middle" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
          {ddSeries[midIdx].date}
        </text>
        <text x={W - padR} y={H - 8} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
          {ddSeries[ddSeries.length - 1].date}
        </text>
      </svg>
    );
  };

  // Chart 2: Alternative Scenarios (Past | TODAY | High / Mixed / Low) with Interactive Hover & Cone
  const renderAlternativeScenariosChart = () => {
    if (!scen.past_series?.length || !scen.high_series?.length) return null;
    const past = scen.past_series;
    const highS = scen.high_series;
    const mixS = scen.mixed_series;
    const lowS = scen.low_series;

    const W = 1280;
    const H = 300;
    const padL = 66;
    const padR = 24;
    const padT = 38;
    const padB = 30;
    const usableW = W - padL - padR;
    const usableH = H - padT - padB;
    const midX = padL + usableW * 0.5;

    let minV = Infinity;
    let maxV = -Infinity;
    past.forEach((p) => { if (p.close < minV) minV = p.close; if (p.close > maxV) maxV = p.close; });
    [...highS, ...mixS, ...lowS].forEach((p) => { if (p.close < minV) minV = p.close; if (p.close > maxV) maxV = p.close; });
    const pad = (maxV - minV) * 0.12 || 1;
    minV -= pad;
    maxV += pad;
    const yFor = (v) => padT + usableH - ((v - minV) / (maxV - minV || 1)) * usableH;

    const pastX = (i) => padL + (i / Math.max(1, past.length - 1)) * (usableW * 0.5);
    const futX = (i) => midX + ((i + 1) / highS.length) * (usableW * 0.5);

    const pastCoords = past.map((p, i) => `${pastX(i).toFixed(1)},${yFor(p.close).toFixed(1)}`);
    const anchor = `${midX.toFixed(1)},${yFor(scen.current_price).toFixed(1)}`;
    const toFutureCoords = (arr) => [anchor].concat(arr.map((f, i) => `${futX(i).toFixed(1)},${yFor(f.close).toFixed(1)}`)).join(' ');

    // Uncertainty cone polygon from TODAY through High forward and Low backward
    const conePts = [
      anchor,
      ...highS.map((f, i) => `${futX(i).toFixed(1)},${yFor(f.close).toFixed(1)}`),
      ...[...lowS].reverse().map((f, ri) => `${futX(lowS.length - 1 - ri).toFixed(1)},${yFor(f.close).toFixed(1)}`),
    ].join(' ');

    const yTicks = [maxV, (maxV + minV) / 2, minV];

    const handleScenMove = (e) => {
      const rect = e.currentTarget.getBoundingClientRect();
      const svgX = ((e.clientX - rect.left) / rect.width) * W;
      if (svgX <= midX) {
        const clamped = Math.max(padL, svgX);
        const idx = Math.max(0, Math.min(past.length - 1, Math.round(((clamped - padL) / (usableW * 0.5)) * (past.length - 1))));
        setScenHover((prev) => (prev?.zone === 'past' && prev?.idx === idx ? prev : { zone: 'past', idx }));
      } else {
        const clamped = Math.min(W - padR, svgX);
        const idx = Math.max(0, Math.min(highS.length - 1, Math.round(((clamped - midX) / (usableW * 0.5)) * (highS.length - 1))));
        setScenHover((prev) => (prev?.zone === 'future' && prev?.idx === idx ? prev : { zone: 'future', idx }));
      }
    };

    return (
      <svg
        viewBox={`0 0 ${W} ${H}`}
        onMouseMove={handleScenMove}
        onMouseLeave={() => setScenHover(null)}
        className="w-full h-auto bg-[#080c12] rounded-xl border border-[#1c2533] cursor-crosshair select-none"
      >
        <rect x={midX} y={padT} width={usableW * 0.5} height={usableH} fill="#a855f7" opacity="0.05" />

        {/* Non-overlapping Headers */}
        <text x={padL + usableW * 0.25} y={18} textAnchor="middle" fill="#38bdf8" fontSize="10.5" fontWeight="bold">
          ← HISTORICAL PAST ({past.length} DAYS)
        </text>
        <rect x={midX - 28} y={6} width="56" height="17" rx="6" fill="#facc15" opacity="0.18" stroke="#facc15" strokeWidth="0.8" />
        <text x={midX} y={18} textAnchor="middle" fill="#facc15" fontSize="10" fontWeight="bold">TODAY</text>
        <text x={midX + usableW * 0.25} y={18} textAnchor="middle" fill="#c084fc" fontSize="10.5" fontWeight="bold">
          ALTERNATIVE SCENARIOS ({scen.horizon_label?.toUpperCase()}) →
        </text>

        {/* Y-Axis Price Grid */}
        {yTicks.map((v, i) => (
          <g key={i}>
            <line x1={padL} y1={yFor(v)} x2={W - padR} y2={yFor(v)} stroke="#1e293b" strokeDasharray="3 3" strokeWidth="1" />
            <text x={padL - 8} y={yFor(v) + 3} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
              {currSym}{v >= 1000 ? Math.round(v).toLocaleString() : v.toFixed(1)}
            </text>
          </g>
        ))}

        {/* Y-Axis Title */}
        <text x={14} y={H / 2} textAnchor="middle" fill="#64748b" fontSize="9.5" transform={`rotate(-90 14 ${H / 2})`}>
          Share Price ({currSym})
        </text>

        {/* Shaded High-Low Uncertainty Cone */}
        <polygon points={conePts} fill="#a855f7" opacity="0.09" />

        {/* Divider */}
        <line x1={midX} y1={padT - 4} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="5 4" strokeWidth="1.6" />

        {/* Past & 3 Scenario Paths */}
        <polyline fill="none" stroke="#38bdf8" strokeWidth="2.3" points={pastCoords.join(' ')} />
        <polyline fill="none" stroke="#10b981" strokeWidth="2.2" strokeDasharray="5 3" points={toFutureCoords(highS)} />
        <polyline fill="none" stroke="#f59e0b" strokeWidth="2.2" strokeDasharray="5 3" points={toFutureCoords(mixS)} />
        <polyline fill="none" stroke="#ef4444" strokeWidth="2.2" strokeDasharray="5 3" points={toFutureCoords(lowS)} />

        <circle cx={midX} cy={yFor(scen.current_price)} r="4.5" fill="#facc15" stroke="#070a0e" strokeWidth="1.5" />
        <circle cx={W - padR} cy={yFor(highS[highS.length - 1].close)} r="4" fill="#10b981" />
        <circle cx={W - padR} cy={yFor(mixS[mixS.length - 1].close)} r="4" fill="#f59e0b" />
        <circle cx={W - padR} cy={yFor(lowS[lowS.length - 1].close)} r="4" fill="#ef4444" />

        {/* Interactive Hover Crosshair & Tooltip */}
        {scenHover && scenHover.zone === 'past' && (() => {
          const p = past[scenHover.idx];
          const hx = pastX(scenHover.idx);
          const hy = yFor(p.close);
          const tipX = hx < midX - 165 ? hx + 12 : hx - 165;
          return (
            <g>
              <line x1={hx} y1={padT} x2={hx} y2={H - padB} stroke="#38bdf8" strokeDasharray="3 3" strokeWidth="1" />
              <circle cx={hx} cy={hy} r="4.5" fill="#38bdf8" stroke="#080c12" strokeWidth="1.5" />
              <g transform={`translate(${tipX}, ${padT + 6})`}>
                <rect width="152" height="44" rx="8" fill="#0b0f15" fillOpacity="0.95" stroke="#334155" strokeWidth="1" />
                <text x="10" y="17" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">{p.date}</text>
                <text x="10" y="34" fill="#38bdf8" fontSize="10.5" fontFamily="monospace" fontWeight="bold">
                  Close: {currSym}{p.close}
                </text>
              </g>
            </g>
          );
        })()}

        {scenHover && scenHover.zone === 'future' && (() => {
          const idx = scenHover.idx;
          const hPt = highS[idx];
          const mPt = mixS[idx];
          const lPt = lowS[idx];
          const hx = futX(idx);
          const tipX = hx < W - 190 ? hx + 12 : hx - 178;
          return (
            <g>
              <line x1={hx} y1={padT} x2={hx} y2={H - padB} stroke="#c084fc" strokeDasharray="3 3" strokeWidth="1" />
              <circle cx={hx} cy={yFor(hPt.close)} r="4.5" fill="#10b981" stroke="#080c12" strokeWidth="1.5" />
              <circle cx={hx} cy={yFor(mPt.close)} r="4.5" fill="#f59e0b" stroke="#080c12" strokeWidth="1.5" />
              <circle cx={hx} cy={yFor(lPt.close)} r="4.5" fill="#ef4444" stroke="#080c12" strokeWidth="1.5" />
              <g transform={`translate(${tipX}, ${padT + 6})`}>
                <rect width="166" height="78" rx="8" fill="#0b0f15" fillOpacity="0.95" stroke="#475569" strokeWidth="1" />
                <text x="10" y="16" fill="#e2e8f0" fontSize="9.5" fontFamily="monospace" fontWeight="bold">{hPt.date}</text>
                <text x="10" y="33" fill="#34d399" fontSize="10" fontFamily="monospace">High:  {currSym}{hPt.close}</text>
                <text x="10" y="49" fill="#fbbf24" fontSize="10" fontFamily="monospace">Mixed: {currSym}{mPt.close}</text>
                <text x="10" y="65" fill="#f87171" fontSize="10" fontFamily="monospace">Low:   {currSym}{lPt.close}</text>
              </g>
            </g>
          );
        })()}

        {/* X-Axis Dates */}
        <text x={padL} y={H - 8} textAnchor="start" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">{past[0].date}</text>
        <text x={midX} y={H - 8} textAnchor="middle" fill="#facc15" fontSize="9.5" fontFamily="monospace">{scen.divider_date}</text>
        <text x={W - padR} y={H - 8} textAnchor="end" fill="#c084fc" fontSize="9.5" fontFamily="monospace">{highS[highS.length - 1].date}</text>
      </svg>
    );
  };

  // Chart 2b: Multi-Watchlist Alternative Scenarios (% Change from TODAY 0%)
  const renderMultiWatchlistScenariosChart = () => {
    if (!wlScenarios || wlScenarios.length === 0) return null;
    const palette = ['#38bdf8', '#10b981', '#a855f7', '#f59e0b', '#f43f5e', '#14b8a6'];
    const W = 1280;
    const H = 300;
    const padL = 62;
    const padR = 72;
    const padT = 38;
    const padB = 30;
    const usableW = W - padL - padR;
    const usableH = H - padT - padB;
    const midX = padL + usableW * 0.5;
    const maxFutureDays = Math.max(...wlScenarios.map((s) => s.alternative_scenarios?.horizon_days || 5), 5);

    const seriesList = wlScenarios.map((st, idx) => {
      const sc = st.alternative_scenarios;
      const base = sc.current_price || 1;
      const pastPct = sc.past_series.map((p) => (((p.close - base) / base) * 100));
      const highPct = sc.high_series.map((f) => (((f.close - base) / base) * 100));
      const mixPct = sc.mixed_series.map((f) => (((f.close - base) / base) * 100));
      const lowPct = sc.low_series.map((f) => (((f.close - base) / base) * 100));
      const highEndPct = sc.summary?.high?.change_pct ?? 0;
      const lowEndPct = sc.summary?.low?.change_pct ?? 0;
      return {
        ticker: st.ticker,
        color: palette[idx % palette.length],
        pastPct,
        highPct,
        mixPct,
        lowPct,
        highEndPct,
        lowEndPct,
        horizonDays: sc.horizon_days || 5,
        horizonLabel: sc.horizon_label || '1 Week',
      };
    });

    let minV = 0;
    let maxV = 0;
    seriesList.forEach((s) => {
      [...s.pastPct, ...s.highPct, ...s.mixPct, ...s.lowPct, s.highEndPct, s.lowEndPct].forEach((v) => {
        if (v < minV) minV = v;
        if (v > maxV) maxV = v;
      });
    });
    const pad = Math.max(1.5, (maxV - minV) * 0.14);
    minV -= pad;
    maxV += pad;
    const yFor = (v) => padT + usableH - ((v - minV) / (maxV - minV || 1)) * usableH;
    const yZero = yFor(0);
    const yTicks = [maxV, 0, minV];

    const handleWlMove = (e) => {
      const rect = e.currentTarget.getBoundingClientRect();
      const svgX = ((e.clientX - rect.left) / rect.width) * W;
      if (svgX <= midX) {
        const clamped = Math.max(padL, svgX);
        const ratio = (clamped - padL) / (usableW * 0.5);
        setWlHover({ zone: 'past', ratio, svgX: clamped });
      } else {
        const clamped = Math.min(W - padR, svgX);
        const ratio = (clamped - midX) / (usableW * 0.5);
        setWlHover({ zone: 'future', ratio, svgX: clamped });
      }
    };

    return (
      <div className="space-y-3">
        {/* Legend */}
        <div className="flex flex-wrap items-center gap-3 text-xs">
          {seriesList.map((s) => (
            <button
              key={s.ticker}
              type="button"
              onClick={() => { setSearchInput(s.ticker); fetchRisk(s.ticker); setScenarioViewMode('single'); }}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#080c12] border border-[#1c2533] hover:border-slate-500 transition-all"
            >
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: s.color }} />
              <span className="font-mono font-bold text-white">{s.ticker}</span>
              <span className="text-slate-400">
                (Low {s.lowEndPct >= 0 ? '+' : ''}{s.lowEndPct}% | High {s.highEndPct >= 0 ? '+' : ''}{s.highEndPct}%)
              </span>
            </button>
          ))}
        </div>

        <svg
          viewBox={`0 0 ${W} ${H}`}
          onMouseMove={handleWlMove}
          onMouseLeave={() => setWlHover(null)}
          className="w-full h-auto bg-[#080c12] rounded-xl border border-[#1c2533] cursor-crosshair select-none"
        >
          <rect x={midX} y={padT} width={usableW * 0.5} height={usableH} fill="#a855f7" opacity="0.05" />

          <text x={padL + usableW * 0.25} y={18} textAnchor="middle" fill="#38bdf8" fontSize="10.5" fontWeight="bold">
            ← HISTORICAL PAST (% CHANGE)
          </text>
          <rect x={midX - 40} y={6} width="80" height="17" rx="6" fill="#facc15" opacity="0.18" stroke="#facc15" strokeWidth="0.8" />
          <text x={midX} y={18} textAnchor="middle" fill="#facc15" fontSize="10" fontWeight="bold">TODAY (0%)</text>
          <text x={midX + usableW * 0.25} y={18} textAnchor="middle" fill="#c084fc" fontSize="10.5" fontWeight="bold">
            HIGH / MIXED / LOW SCENARIOS (3 PATHS EACH) →
          </text>

          {/* Y-Axis Grid */}
          {yTicks.map((v, i) => (
            <g key={i}>
              <line
                x1={padL}
                y1={yFor(v)}
                x2={W - padR}
                y2={yFor(v)}
                stroke={v === 0 ? '#475569' : '#1e293b'}
                strokeDasharray={v === 0 ? undefined : '3 3'}
                strokeWidth={v === 0 ? '1.2' : '1'}
              />
              <text x={padL - 8} y={yFor(v) + 3} textAnchor="end" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">
                {v >= 0 ? '+' : ''}{v.toFixed(1)}%
              </text>
            </g>
          ))}

          {/* Y-Axis Title */}
          <text x={14} y={H / 2} textAnchor="middle" fill="#64748b" fontSize="9.5" transform={`rotate(-90 14 ${H / 2})`}>
            Return (% vs Today)
          </text>

          {/* Divider */}
          <line x1={midX} y1={padT - 4} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="5 4" strokeWidth="1.6" />

          {/* Each Watchlist Company (Past + 3 Dotted Scenario Paths: High, Mixed, Low) */}
          {seriesList.map((s) => {
            const pLen = Math.max(1, s.pastPct.length - 1);
            const pastPts = s.pastPct.map((v, i) => `${(padL + (i / pLen) * (usableW * 0.5)).toFixed(1)},${yFor(v).toFixed(1)}`).join(' ');
            const anchorPt = `${midX.toFixed(1)},${yZero.toFixed(1)}`;
            const toFutLine = (arr) =>
              [anchorPt]
                .concat(arr.map((v, i) => `${(midX + ((i + 1) / maxFutureDays) * (usableW * 0.5)).toFixed(1)},${yFor(v).toFixed(1)}`))
                .join(' ');
            const highPts = toFutLine(s.highPct);
            const mixPts = toFutLine(s.mixPct);
            const lowPts = toFutLine(s.lowPct);
            const conePoly = [
              anchorPt,
              ...s.highPct.map((v, i) => `${(midX + ((i + 1) / maxFutureDays) * (usableW * 0.5)).toFixed(1)},${yFor(v).toFixed(1)}`),
              ...[...s.lowPct].reverse().map((v, ri) => {
                const origIdx = s.lowPct.length - 1 - ri;
                return `${(midX + ((origIdx + 1) / maxFutureDays) * (usableW * 0.5)).toFixed(1)},${yFor(v).toFixed(1)}`;
              }),
            ].join(' ');

            const endX = midX + (s.horizonDays / maxFutureDays) * (usableW * 0.5);
            const endHighY = yFor(s.highPct[s.highPct.length - 1] ?? s.highEndPct);
            const endMixY = yFor(s.mixPct[s.mixPct.length - 1] ?? 0);
            const endLowY = yFor(s.lowPct[s.lowPct.length - 1] ?? s.lowEndPct);

            return (
              <g key={s.ticker}>
                <polygon points={conePoly} fill={s.color} opacity="0.06" />
                <polyline fill="none" stroke={s.color} strokeWidth="2.1" points={pastPts} />
                {/* 3 Dotted Scenario Lines per Company: High, Mixed, Low */}
                <polyline fill="none" stroke={s.color} strokeWidth="1.6" strokeDasharray="2 3" opacity="0.85" points={highPts} />
                <polyline fill="none" stroke={s.color} strokeWidth="2.1" strokeDasharray="6 3" points={mixPts} />
                <polyline fill="none" stroke={s.color} strokeWidth="1.6" strokeDasharray="2 3" opacity="0.85" points={lowPts} />
                <circle cx={endX} cy={endHighY} r="3" fill="#10b981" />
                <circle cx={endX} cy={endMixY} r="3.5" fill={s.color} />
                <circle cx={endX} cy={endLowY} r="3" fill="#ef4444" />
                <text x={endX + 6} y={endMixY + 3} fill={s.color} fontSize="9.5" fontFamily="monospace" fontWeight="bold">
                  {s.ticker.replace('.NS', '')}
                </text>
              </g>
            );
          })}

          <circle cx={midX} cy={yZero} r="4" fill="#facc15" stroke="#070a0e" strokeWidth="1.5" />

          {/* Multi-Watchlist Hover Crosshair & Tooltip */}
          {wlHover && (() => {
            const hx = wlHover.svgX;
            const isPast = wlHover.zone === 'past';
            const tipW = isPast ? 165 : 245;
            const tipH = 24 + seriesList.length * 16;
            const tipX = hx < W * 0.62 ? hx + 12 : hx - tipW - 12;
            const stepDay = isPast
              ? `Past (${Math.round((wlHover.ratio - 1) * 21)}d)`
              : `Scenario (+${Math.max(1, Math.round(wlHover.ratio * maxFutureDays))}d)`;
            return (
              <g className="pointer-events-none">
                <line x1={hx} y1={padT} x2={hx} y2={H - padB} stroke="#94a3b8" strokeDasharray="3 3" strokeWidth="1" />
                {seriesList.map((s) => {
                  if (isPast) {
                    const idx = Math.max(0, Math.min(s.pastPct.length - 1, Math.round(wlHover.ratio * (s.pastPct.length - 1))));
                    const val = s.pastPct[idx] ?? 0;
                    const ptX = padL + (idx / Math.max(1, s.pastPct.length - 1)) * (usableW * 0.5);
                    return <circle key={s.ticker} cx={ptX} cy={yFor(val)} r="4" fill={s.color} stroke="#080c12" strokeWidth="1.5" />;
                  }
                  const targetDay = Math.max(1, Math.min(s.horizonDays, Math.round(wlHover.ratio * maxFutureDays)));
                  const ptX = midX + (targetDay / maxFutureDays) * (usableW * 0.5);
                  return (
                    <g key={s.ticker}>
                      <circle cx={ptX} cy={yFor(s.highPct[targetDay - 1] ?? 0)} r="3.2" fill="#10b981" stroke="#080c12" strokeWidth="1" />
                      <circle cx={ptX} cy={yFor(s.mixPct[targetDay - 1] ?? 0)} r="3.8" fill={s.color} stroke="#080c12" strokeWidth="1.2" />
                      <circle cx={ptX} cy={yFor(s.lowPct[targetDay - 1] ?? 0)} r="3.2" fill="#ef4444" stroke="#080c12" strokeWidth="1" />
                    </g>
                  );
                })}
                <g transform={`translate(${tipX}, ${padT + 6})`}>
                  <rect width={tipW} height={tipH} rx="8" fill="#0b0f15" fillOpacity="0.95" stroke="#334155" strokeWidth="1" />
                  <text x="10" y="16" fill="#e2e8f0" fontSize="9.5" fontFamily="monospace" fontWeight="bold">{stepDay}</text>
                  {seriesList.map((s, idx) => {
                    if (isPast) {
                      const pIdx = Math.max(0, Math.min(s.pastPct.length - 1, Math.round(wlHover.ratio * (s.pastPct.length - 1))));
                      const val = s.pastPct[pIdx] ?? 0;
                      return (
                        <text key={s.ticker} x="10" y={32 + idx * 16} fill={s.color} fontSize="10" fontFamily="monospace">
                          {s.ticker.replace('.NS', '')}: {val >= 0 ? '+' : ''}{val.toFixed(2)}%
                        </text>
                      );
                    }
                    const targetDay = Math.max(1, Math.min(s.horizonDays, Math.round(wlHover.ratio * maxFutureDays)));
                    const hV = s.highPct[targetDay - 1] ?? 0;
                    const mV = s.mixPct[targetDay - 1] ?? 0;
                    const lV = s.lowPct[targetDay - 1] ?? 0;
                    return (
                      <text key={s.ticker} x="10" y={32 + idx * 16} fill={s.color} fontSize="9.5" fontFamily="monospace">
                        {s.ticker.replace('.NS', '')}: H {hV >= 0 ? '+' : ''}{hV.toFixed(1)}% | M {mV >= 0 ? '+' : ''}{mV.toFixed(1)}% | L {lV >= 0 ? '+' : ''}{lV.toFixed(1)}%
                      </text>
                    );
                  })}
                </g>
              </g>
            );
          })()}

          {/* X-Axis Labels */}
          <text x={padL} y={H - 8} textAnchor="start" fill="#94a3b8" fontSize="9.5" fontFamily="monospace">-21 Trading Days</text>
          <text x={midX} y={H - 8} textAnchor="middle" fill="#facc15" fontSize="9.5" fontFamily="monospace">TODAY</text>
          <text x={W - padR} y={H - 8} textAnchor="end" fill="#c084fc" fontSize="9.5" fontFamily="monospace">
            +{maxFutureDays} Trading Days ({maxFutureDays <= 5 ? '1W' : '1M'})
          </text>
        </svg>
      </div>
    );
  };

  return (
    <div className="fixed inset-0 z-50 bg-[#070a0e] flex flex-col overflow-hidden">
      {/* Top Bar (Single Exit Button) */}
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
            <ShieldAlert className="w-5 h-5 text-red-400" />
            <h1 className="text-base sm:text-lg font-bold text-white tracking-tight">Risk Analysis Agent</h1>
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
                onFocus={() => { if (searchInput.trim()) setShowDropdown(true); }}
                onChange={(e) => handleDualSearchInput(e.target.value)}
                placeholder="Search company or ticker (e.g. Apple, INFY.NS)"
                className="pl-8 pr-3 py-1.5 text-xs rounded-xl bg-[#070a0e] border border-[#232f42] text-white placeholder-slate-500 focus:outline-none focus:border-red-500/60 w-56 sm:w-64"
              />
            </div>
            <button type="submit" className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-red-500/20 hover:bg-red-500/30 text-red-300 border border-red-500/40 transition-all">
              Assess Risk
            </button>
          </form>

          {showDropdown && (suggestions.length > 0 || searchLoading) && (
            <div className="absolute left-0 right-0 mt-1.5 bg-[#0b0f15] border border-[#232f42] rounded-xl shadow-2xl overflow-hidden z-50 max-h-64 overflow-y-auto">
              {suggestions.map((item) => (
                <button
                  key={item.ticker}
                  type="button"
                  onClick={() => { setSearchInput(item.ticker); setShowDropdown(false); fetchRisk(item.ticker); }}
                  className="w-full text-left px-3 py-2 hover:bg-[#141c28] flex items-center justify-between gap-2 border-b border-[#1c2533]/60 last:border-0"
                >
                  <div>
                    <div className="text-xs font-bold text-white font-mono">{item.ticker}</div>
                    <div className="text-[11px] text-slate-400 truncate">{item.name}</div>
                  </div>
                  {item.exchange && <span className="text-[10px] text-red-300 bg-red-500/10 px-1.5 py-0.5 rounded">{item.exchange}</span>}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>

      <main className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-10 py-6 w-full space-y-6">
        {/* Quick Switch */}
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-slate-400">Quick Switch:</span>
          {QUICK_TICKERS.map((q) => (
            <button
              key={q.ticker}
              onClick={() => { setSearchInput(q.ticker); fetchRisk(q.ticker); }}
              className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-all ${
                ticker === q.ticker ? 'bg-red-500/15 text-red-300 border-red-500/40' : 'bg-[#0b0f15] text-slate-300 border-[#1c2533]'
              }`}
            >
              {q.ticker}
            </button>
          ))}
        </div>

        {/* Short Uncertainty & Limitations Disclaimer */}
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-3.5 flex items-start gap-3">
          <Info className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <p className="text-xs text-amber-200/90 leading-relaxed">
            <strong>Uncertainty & Limitations:</strong> {data?.disclaimer || 'Subject to market change: volatility, drawdown, and scenario projections are based on historical data and do not guarantee future performance.'}
          </p>
        </div>

        {loading && (
          <div className="py-20 flex flex-col items-center justify-center gap-3 text-slate-400">
            <RefreshCw className="w-7 h-7 animate-spin text-red-400" />
            <p className="text-sm">Evaluating volatility, maximum drawdown, cross-agent conflicts & alternative scenarios...</p>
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
            {/* 1. Risk Overview Header */}
            <section className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 sm:p-6 space-y-4">
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h2 className="text-xl sm:text-2xl font-bold text-white">{data.company_name}</h2>
                    <span className="px-2.5 py-0.5 rounded-lg text-xs font-mono bg-[#141b25] text-red-300 border border-[#232f42]">{data.ticker}</span>
                    <span className="text-xs text-slate-400">{data.sector} • {data.industry}</span>
                  </div>
                  <p className="text-xs text-slate-400 mt-1">As of {data.as_of_date} • Beta: {vol.beta ?? 'N/A'}</p>
                </div>
                <span className={`px-4 py-1.5 rounded-full border text-xs font-bold self-start ${
                  data.overall_risk_level === 'Elevated Risk' ? 'bg-red-500/15 text-red-300 border-red-500/40'
                  : data.overall_risk_level === 'Moderate Risk' ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                  : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                }`}>
                  {data.overall_risk_level}
                </span>
              </div>

              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-2 border-t border-[#1c2533]">
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">20D / 1Y Volatility</div>
                  <div className="text-lg font-bold font-mono text-amber-300">{vol.volatility_20d_pct}% / {vol.volatility_1y_pct}%</div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">Maximum Drawdown (1Y Loss)</div>
                  <div className="text-lg font-bold font-mono text-red-400">{dd.max_drawdown_pct}%</div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">Maximum Profit Run-Up (1Y)</div>
                  <div className="text-lg font-bold font-mono text-emerald-400">+{dd.max_profit_pct}%</div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">Cross-Agent Conflicts</div>
                  <div className="text-lg font-bold font-mono text-purple-300">{conflictsObj.severity || 'Low'}</div>
                </div>
              </div>
            </section>

            {/* 2. Maximum Drawdown & Maximum Profit/Loss Chart */}
            <section className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 sm:p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Gauge className="w-5 h-5 text-red-400" />
                  <h3 className="text-base font-bold text-white">1-Year Cumulative Profit vs. Maximum Drawdown</h3>
                </div>
                <div className="flex items-center gap-3 text-xs font-mono">
                  <span className="text-emerald-400">● Cumulative Profit (%)</span>
                  <span className="text-red-400">● Drawdown from Peak (%)</span>
                </div>
              </div>

              {renderDrawdownAndProfitChart()}

              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-slate-400">Max Drawdown Window</div>
                  <div className="font-mono font-bold text-red-300 mt-0.5">{dd.drawdown_peak_date} → {dd.drawdown_trough_date}</div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-slate-400">Max Profit Window</div>
                  <div className="font-mono font-bold text-emerald-300 mt-0.5">{dd.profit_low_date} → {dd.profit_high_date}</div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-slate-400">Max Single-Day Gain</div>
                  <div className="font-mono font-bold text-emerald-400 mt-0.5">+{dd.max_daily_gain_pct}%</div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-slate-400">Max Single-Day Loss</div>
                  <div className="font-mono font-bold text-red-400 mt-0.5">{dd.max_daily_loss_pct}%</div>
                </div>
              </div>
            </section>

            {/* 3. Alternative Scenarios (Watchlist + High / Mixed / Low — Technical Agent Style) */}
            <section className="bg-[#0b0f15] border border-purple-500/30 rounded-2xl p-5 sm:p-6 space-y-4">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                <div>
                  <h3 className="text-base font-bold text-white">Alternative Scenarios: High, Mixed & Low ({scen.horizon_label} Horizon)</h3>
                  <p className="text-xs text-slate-400">Divided at Today: Historical Past (Left) vs High / Mixed / Low Scenarios (Right)</p>
                </div>

                <div className="flex items-center gap-2 flex-wrap">
                  {wlScenarios.length > 0 && (
                    <div className="flex items-center bg-[#070a0e] border border-[#232f42] rounded-xl p-0.5 text-xs">
                      <button
                        type="button"
                        onClick={() => setScenarioViewMode('all')}
                        className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                          scenarioViewMode === 'all'
                            ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40'
                            : 'text-slate-400 hover:text-white'
                        }`}
                      >
                        All Watchlist ({wlScenarios.length})
                      </button>
                      <button
                        type="button"
                        onClick={() => setScenarioViewMode('single')}
                        className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                          scenarioViewMode === 'single'
                            ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                            : 'text-slate-400 hover:text-white'
                        }`}
                      >
                        {ticker} Scenarios
                      </button>
                    </div>
                  )}
                  <span
                    className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border ${
                      scen.horizon_label === '1 Week'
                        ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                        : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                    }`}
                  >
                    <Clock className="w-3.5 h-3.5" />
                    {scen.horizon_label} ({scen.horizon_days} Days) • {scen.volatility_category}
                  </span>
                </div>
              </div>

              {watchlists.length > 0 && (
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 space-y-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[11px] text-slate-400 flex items-center gap-1">
                      <Star className="w-3.5 h-3.5 text-amber-400 fill-amber-400" /> Watchlist Tabs:
                    </span>
                    {watchlists.map((wl) => (
                      <button
                        key={wl.watchlist_id}
                        type="button"
                        onClick={() => handleSelectWatchlistTab(wl.watchlist_id)}
                        className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-all ${
                          activeWlId === wl.watchlist_id ? 'bg-amber-500/15 text-amber-300 border-amber-500/40' : 'bg-[#0b0f15] text-slate-400 border-[#1c2533] hover:text-white'
                        }`}
                      >
                        {wl.name}
                      </button>
                    ))}
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[11px] text-slate-400">Saved Stocks:</span>
                    {wlStocks.length === 0 ? (
                      <span className="text-[11px] text-slate-500 italic">No stocks in this watchlist tab yet.</span>
                    ) : (
                      wlStocks.map((s) => (
                        <button
                          key={s.saved_stock_id}
                          type="button"
                          onClick={() => { setSearchInput(s.ticker); fetchRisk(s.ticker); setScenarioViewMode('single'); }}
                          className={`px-2.5 py-1 rounded-lg text-xs font-mono border transition-all ${
                            ticker === s.ticker ? 'bg-purple-500/20 text-purple-200 border-purple-500/50' : 'bg-[#0b0f15] text-slate-300 border-[#1c2533] hover:border-slate-600'
                          }`}
                        >
                          {s.ticker}
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}

              {wlScenariosLoading && scenarioViewMode === 'all' ? (
                <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-400">
                  <RefreshCw className="w-4 h-4 animate-spin text-purple-400" />
                  <span>Computing High / Mixed / Low scenarios for all watchlist companies...</span>
                </div>
              ) : scenarioViewMode === 'all' && wlScenarios.length > 0 ? (
                <>
                  {renderMultiWatchlistScenariosChart()}
                  <div className="overflow-x-auto bg-[#080c12] border border-[#1c2533] rounded-xl">
                    <table className="w-full text-left text-xs">
                      <thead className="text-[11px] text-slate-400 border-b border-[#1c2533]">
                        <tr>
                          <th className="py-2.5 px-3">Company</th>
                          <th className="py-2.5 px-3">Volatility (20D)</th>
                          <th className="py-2.5 px-3">Scenario Horizon</th>
                          <th className="py-2.5 px-3 text-emerald-400">High Scenario</th>
                          <th className="py-2.5 px-3 text-amber-400">Mixed Scenario</th>
                          <th className="py-2.5 px-3 text-red-400">Low Scenario</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1c2533]/60">
                        {wlScenarios.map((st) => {
                          const sc = st.alternative_scenarios;
                          const sym = st.currency_symbol || '₹';
                          return (
                            <tr
                              key={st.ticker}
                              onClick={() => { setSearchInput(st.ticker); fetchRisk(st.ticker); setScenarioViewMode('single'); }}
                              className="hover:bg-[#0e141d] cursor-pointer"
                            >
                              <td className="py-2.5 px-3 font-mono font-bold text-white">{st.ticker}</td>
                              <td className="py-2.5 px-3 font-mono text-amber-300">{sc.volatility_20d_pct}% ({sc.volatility_category})</td>
                              <td className="py-2.5 px-3">
                                <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                                  sc.horizon_label === '1 Week'
                                    ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                                    : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                                }`}>
                                  {sc.horizon_label} ({sc.horizon_days}d)
                                </span>
                              </td>
                              <td className="py-2.5 px-3 font-mono text-emerald-400">
                                {sym}{sc.summary?.high?.end_price} ({sc.summary?.high?.change_pct >= 0 ? '+' : ''}{sc.summary?.high?.change_pct}%)
                              </td>
                              <td className="py-2.5 px-3 font-mono text-amber-300">
                                {sym}{sc.summary?.mixed?.end_price} ({sc.summary?.mixed?.change_pct >= 0 ? '+' : ''}{sc.summary?.mixed?.change_pct}%)
                              </td>
                              <td className="py-2.5 px-3 font-mono text-red-400">
                                {sym}{sc.summary?.low?.end_price} ({sc.summary?.low?.change_pct >= 0 ? '+' : ''}{sc.summary?.low?.change_pct}%)
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <>
                  <div className="flex flex-wrap items-center gap-4 text-xs font-mono">
                    <span className="text-emerald-400">● High: {currSym}{scen.summary?.high?.end_price} ({scen.summary?.high?.change_pct >= 0 ? '+' : ''}{scen.summary?.high?.change_pct}%)</span>
                    <span className="text-amber-400">● Mixed: {currSym}{scen.summary?.mixed?.end_price} ({scen.summary?.mixed?.change_pct >= 0 ? '+' : ''}{scen.summary?.mixed?.change_pct}%)</span>
                    <span className="text-red-400">● Low: {currSym}{scen.summary?.low?.end_price} ({scen.summary?.low?.change_pct >= 0 ? '+' : ''}{scen.summary?.low?.change_pct}%)</span>
                  </div>
                  {renderAlternativeScenariosChart()}
                </>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3.5 text-xs">
                  <div className="font-bold text-cyan-300 mb-1">Why {scen.horizon_label} Scenario Duration?</div>
                  <p className="text-slate-300 leading-relaxed">{scen.duration_reason}</p>
                </div>
                <div className="bg-amber-500/5 border border-amber-500/25 rounded-xl p-3.5 text-xs">
                  <div className="font-bold text-amber-300 mb-1">Scenario Projection Disclaimer</div>
                  <p className="text-amber-200/80 leading-relaxed">
                    High, Mixed, and Low paths model volatility-scaled historical drift with daily fluctuations. They are subject to market change and do not guarantee future prices.
                  </p>
                </div>
              </div>
            </section>

            {/* 4. Cross-Agent Conflicts & Missing/Outdated (>1 Month) Audit */}
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Scale className="w-4 h-4 text-purple-400" />
                    <h3 className="text-sm font-bold text-white">Conflicting Findings Across Agents</h3>
                  </div>
                  <span className="text-xs font-mono px-2 py-0.5 rounded bg-purple-500/15 text-purple-300 border border-purple-500/30">
                    {conflictsObj.severity} Severity
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-[11px] text-center">
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-lg p-2">
                    <div className="text-slate-400">Fundamental</div>
                    <div className="font-bold text-white truncate">{conflictsObj.agent_verdicts?.fundamental}</div>
                  </div>
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-lg p-2">
                    <div className="text-slate-400">Technical</div>
                    <div className="font-bold text-white truncate">{conflictsObj.agent_verdicts?.technical}</div>
                  </div>
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-lg p-2">
                    <div className="text-slate-400">News Sentiment</div>
                    <div className="font-bold text-white truncate">{conflictsObj.agent_verdicts?.news_sentiment}</div>
                  </div>
                </div>
                <div className="space-y-2">
                  {(conflictsObj.conflicts || []).length === 0 ? (
                    <div className="text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-3">
                      All active agents are aligned with no cross-agent disagreements detected.
                    </div>
                  ) : (
                    conflictsObj.conflicts.map((c, i) => (
                      <div key={i} className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 text-xs space-y-1">
                        <div className="font-semibold text-amber-300">{c.pair} ({c.severity})</div>
                        <p className="text-slate-300">{c.detail}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Clock className="w-4 h-4 text-amber-400" />
                    <h3 className="text-sm font-bold text-white">Missing or Outdated Data Audit (&gt; 1 Month)</h3>
                  </div>
                  <span className="text-xs font-mono px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30">
                    {freshObj.outdated_count || 0} Outdated • {freshObj.missing_count || 0} Missing
                  </span>
                </div>
                <div className="space-y-2 text-xs">
                  {(freshObj.outdated_items || []).map((msg, i) => (
                    <div key={`o-${i}`} className="bg-red-500/10 border border-red-500/30 text-red-200 rounded-xl p-3 flex items-start gap-2">
                      <XCircle className="w-4 h-4 shrink-0 mt-0.5 text-red-400" />
                      <span><strong>Outdated (&gt;1 Month):</strong> {msg}</span>
                    </div>
                  ))}
                  {(freshObj.missing_items || []).map((msg, i) => (
                    <div key={`m-${i}`} className="bg-amber-500/10 border border-amber-500/30 text-amber-200 rounded-xl p-3 flex items-start gap-2">
                      <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
                      <span><strong>Missing Disclosure:</strong> {msg}</span>
                    </div>
                  ))}
                  {(freshObj.fresh_items || []).map((msg, i) => (
                    <div key={`f-${i}`} className="bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 rounded-xl p-3 flex items-start gap-2">
                      <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5 text-emerald-400" />
                      <span>{msg}</span>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* 5. Financial & Sector Risks */}
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <h3 className="text-sm font-bold text-white">Financial Risks</h3>
                <div className="space-y-2">
                  {(data.financial_risks || []).map((r, i) => (
                    <div key={i} className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 flex items-start justify-between gap-2 text-xs">
                      <div>
                        <div className="font-semibold text-white">{r.title}</div>
                        <p className="text-slate-400 mt-0.5">{r.detail}</p>
                      </div>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold shrink-0 ${
                        r.severity === 'High' ? 'bg-red-500/15 text-red-300' : r.severity === 'Moderate' ? 'bg-amber-500/15 text-amber-300' : 'bg-emerald-500/15 text-emerald-300'
                      }`}>{r.severity}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <h3 className="text-sm font-bold text-white">Sector-Related Risks ({data.sector})</h3>
                <div className="space-y-2">
                  {(data.sector_risks || []).map((s, i) => (
                    <div key={i} className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 text-xs text-slate-300">
                      • {s.risk}
                    </div>
                  ))}
                </div>
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
};

export default RiskAnalysisModal;
