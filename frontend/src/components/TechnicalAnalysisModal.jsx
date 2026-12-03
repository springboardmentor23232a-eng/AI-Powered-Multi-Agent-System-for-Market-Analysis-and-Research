import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Activity,
  TrendingUp,
  TrendingDown,
  Search,
  RefreshCw,
  AlertTriangle,
  Info,
  CheckCircle2,
  XCircle,
  MinusCircle,
  BarChart3,
  ArrowLeft,
  Gauge,
  Layers,
  ShieldCheck,
  Star,
  Sparkles,
  Clock,
} from 'lucide-react';
import { stockService, dashboardService } from '../services/api';

const QUICK_SUGGESTIONS = [
  { ticker: 'INFY.NS', name: 'Infosys Limited', exchange: 'NSE (India)' },
  { ticker: 'TCS.NS', name: 'Tata Consultancy Services', exchange: 'NSE (India)' },
  { ticker: 'RELIANCE.NS', name: 'Reliance Industries', exchange: 'NSE (India)' },
  { ticker: 'HDFCBANK.NS', name: 'HDFC Bank Limited', exchange: 'NSE (India)' },
  { ticker: 'WIPRO.NS', name: 'Wipro Limited', exchange: 'NSE (India)' },
  { ticker: 'ICICIBANK.NS', name: 'ICICI Bank Limited', exchange: 'NSE (India)' },
  { ticker: 'SBIN.NS', name: 'State Bank of India', exchange: 'NSE (India)' },
  { ticker: 'HINDUNILVR.NS', name: 'Hindustan Unilever', exchange: 'NSE (India)' },
  { ticker: 'BHARTIARTL.NS', name: 'Bharti Airtel Limited', exchange: 'NSE (India)' },
  { ticker: 'ITC.NS', name: 'ITC Limited', exchange: 'NSE (India)' },
  { ticker: 'AAPL', name: 'Apple Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'MSFT', name: 'Microsoft Corporation', exchange: 'NASDAQ (US)' },
  { ticker: 'GOOGL', name: 'Alphabet Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'AMZN', name: 'Amazon.com Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'TSLA', name: 'Tesla, Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'NVDA', name: 'NVIDIA Corporation', exchange: 'NASDAQ (US)' },
  { ticker: 'META', name: 'Meta Platforms Inc.', exchange: 'NASDAQ (US)' },
  { ticker: 'JPM', name: 'JPMorgan Chase & Co.', exchange: 'NYSE (US)' },
  { ticker: 'V', name: 'Visa Inc.', exchange: 'NYSE (US)' },
  { ticker: 'WMT', name: 'Walmart Inc.', exchange: 'NYSE (US)' },
];

const QUICK_TICKERS = QUICK_SUGGESTIONS.filter((s) =>
  ['INFY.NS', 'TCS.NS', 'RELIANCE.NS', 'AAPL', 'MSFT', 'NVDA'].includes(s.ticker)
);

export const TechnicalAnalysisModal = ({
  isOpen,
  onClose,
  initialTicker = 'INFY.NS',
  initialWatchlistId = null,
}) => {
  const [ticker, setTicker] = useState(initialTicker);
  const [searchInput, setSearchInput] = useState('');
  const [period, setPeriod] = useState('1y');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Multi-watchlist tabs inside Technical Agent
  const [watchlists, setWatchlists] = useState([]);
  const [activeWlId, setActiveWlId] = useState(initialWatchlistId);
  const [wlStocks, setWlStocks] = useState([]);
  const [wlForecasts, setWlForecasts] = useState([]);
  const [wlForecastLoading, setWlForecastLoading] = useState(false);
  const [forecastViewMode, setForecastViewMode] = useState('all'); // 'all' | 'single'

  // Overlay toggles for main Price + MA chart
  const [overlays, setOverlays] = useState({
    sma_20: true,
    sma_50: true,
    sma_200: true,
    ema_12: false,
    ema_26: false,
  });

  // Hover index shared across charts for synchronized inspection
  const [hoverIdx, setHoverIdx] = useState(null);
  const svgRef = useRef(null);

  // Dual-search autocomplete state
  const [suggestions, setSuggestions] = useState([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const searchBoxRef = useRef(null);
  const debounceRef = useRef(null);

  const loadWatchlistForecasts = async (stocks) => {
    if (!stocks || stocks.length === 0) {
      setWlForecasts([]);
      return;
    }
    setWlForecastLoading(true);
    try {
      const settled = await Promise.allSettled(
        stocks.slice(0, 8).map((s) => stockService.getTechnicalAnalysis(s.ticker, '1y'))
      );
      const valid = [];
      settled.forEach((res) => {
        if (res.status === 'fulfilled' && res.value?.ml_forecast) {
          valid.push({
            ticker: res.value.ticker,
            company_name: res.value.company_name,
            currency_symbol: res.value.currency_symbol,
            ml_forecast: res.value.ml_forecast,
          });
        }
      });
      setWlForecasts(valid);
    } catch {
      setWlForecasts([]);
    } finally {
      setWlForecastLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen && initialTicker) {
      setTicker(initialTicker);
      setSearchInput(initialTicker);
      setShowDropdown(false);
      setHoverIdx(null);
      fetchTechnical(initialTicker, period);
      // Load user's multi-watchlists for the Watchlist Forecast switcher
      dashboardService.getWatchlists()
        .then((lists) => {
          setWatchlists(lists || []);
          const targetId = initialWatchlistId || lists?.[0]?.watchlist_id || null;
          setActiveWlId(targetId);
          if (targetId) {
            return dashboardService.getWatchlist(targetId);
          }
          return [];
        })
        .then((stocks) => {
          const list = stocks || [];
          setWlStocks(list);
          loadWatchlistForecasts(list);
        })
        .catch(() => {});
    }
  }, [isOpen, initialTicker, initialWatchlistId]);

  const handleSelectWatchlistTab = async (wlId) => {
    setActiveWlId(wlId);
    try {
      const stocks = await dashboardService.getWatchlist(wlId);
      const list = stocks || [];
      setWlStocks(list);
      loadWatchlistForecasts(list);
    } catch {
      setWlStocks([]);
      setWlForecasts([]);
    }
  };

  useEffect(() => {
    const handler = (e) => {
      if (searchBoxRef.current && !searchBoxRef.current.contains(e.target)) {
        setShowDropdown(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const fetchTechnical = async (targetTicker, targetPeriod) => {
    setLoading(true);
    setError(null);
    try {
      const res = await stockService.getTechnicalAnalysis(targetTicker, targetPeriod);
      setData(res);
      setTicker(res.ticker || targetTicker);
      setHoverIdx(null);
    } catch (err) {
      console.error('Technical analysis error:', err);
      setError(
        err?.response?.data?.detail ||
          'Failed to retrieve technical indicators and historical price data.'
      );
    } finally {
      setLoading(false);
    }
  };

  /* Dual-search: instant local match + debounced live stockService.search() */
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
      (s) =>
        s.ticker.toLowerCase().includes(q) ||
        s.name.toLowerCase().includes(q)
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
        /* keep quick matches on error */
      } finally {
        setSearchLoading(false);
      }
    }, 350);
  }, []);

  const handleSelectSuggestion = (item) => {
    setSearchInput(item.ticker);
    setShowDropdown(false);
    fetchTechnical(item.ticker, period);
  };

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setShowDropdown(false);
    const cleaned = searchInput.trim().toUpperCase();
    if (cleaned) {
      fetchTechnical(cleaned, period);
    }
  };

  const handlePeriodChange = (newPeriod) => {
    setPeriod(newPeriod);
    fetchTechnical(ticker, newPeriod);
  };

  if (!isOpen) return null;

  const currSym = data?.currency_symbol || '₹';
  const pt = data?.price_trend || {};
  const ma = data?.moving_averages || {};
  const osc = data?.oscillators || {};
  const vol = data?.volatility || {};
  const series = data?.chart_series || [];
  const conditions = data?.conditions || [];

  const verdict = data?.trend_verdict || 'Mixed Signals';
  const verdictStyles =
    verdict === 'Upward Trend'
      ? {
          bg: 'bg-emerald-500/15',
          border: 'border-emerald-500/40',
          text: 'text-emerald-300',
          icon: <TrendingUp className="w-4 h-4 text-emerald-400" />,
        }
      : verdict === 'Downward Trend'
      ? {
          bg: 'bg-red-500/15',
          border: 'border-red-500/40',
          text: 'text-red-300',
          icon: <TrendingDown className="w-4 h-4 text-red-400" />,
        }
      : {
          bg: 'bg-amber-500/15',
          border: 'border-amber-500/40',
          text: 'text-amber-300',
          icon: <Activity className="w-4 h-4 text-amber-400" />,
        };

  const range52W = (() => {
    const low = pt.low_52w || 0;
    const high = pt.high_52w || 1;
    const price = pt.current_price || 0;
    if (high <= low) return 50;
    return Math.min(100, Math.max(0, ((price - low) / (high - low)) * 100));
  })();

  // Window stats derived from chart_series
  const windowStats = (() => {
    if (!series.length) return { periodHigh: null, periodLow: null, periodAvg: null, periodReturn: null, maxVol: null, minVol: null };
    const closes = series.map((s) => s.close).filter((v) => v != null);
    const vols = series.map((s) => s.volatility_20d).filter((v) => v != null);
    const firstClose = closes[0];
    const lastClose = closes[closes.length - 1];
    return {
      periodHigh: closes.length ? Math.max(...closes) : null,
      periodLow: closes.length ? Math.min(...closes) : null,
      periodAvg: closes.length ? closes.reduce((a, b) => a + b, 0) / closes.length : null,
      periodReturn: firstClose && lastClose ? ((lastClose - firstClose) / firstClose) * 100 : null,
      maxVol: vols.length ? Math.max(...vols) : null,
      minVol: vols.length ? Math.min(...vols) : null,
    };
  })();

  const activePoint =
    hoverIdx !== null && series[hoverIdx]
      ? series[hoverIdx]
      : series.length
      ? series[series.length - 1]
      : null;

  // SVG Chart helper with explicit left/right/top/bottom padding for axes
  const buildPolyline = (points, key, minVal, maxVal, width, height, padL = 56, padR = 16, padT = 16, padB = 24) => {
    const span = maxVal - minVal || 1;
    const usableW = width - padL - padR;
    const usableH = height - padT - padB;
    const coords = [];
    points.forEach((p, idx) => {
      const v = p[key];
      if (v === null || v === undefined) return;
      const x = padL + (idx / Math.max(1, points.length - 1)) * usableW;
      const y = padT + usableH - ((v - minVal) / span) * usableH;
      coords.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    });
    return coords.join(' ');
  };

  // Build filled area polygon under close price
  const buildAreaPath = (points, key, minVal, maxVal, width, height, padL = 56, padR = 16, padT = 16, padB = 24) => {
    const linePts = buildPolyline(points, key, minVal, maxVal, width, height, padL, padR, padT, padB);
    if (!linePts) return '';
    const bottomY = height - padB;
    const rightX = width - padR;
    return `${padL},${bottomY} ${linePts} ${rightX},${bottomY}`;
  };

  // Shared mouse-move handler for synchronized chart crosshair
  const handleChartMouseMove = (e, width, padL = 56, padR = 16) => {
    if (!series.length) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * width;
    const norm = Math.max(0, Math.min(1, (relX - padL) / (width - padL - padR)));
    setHoverIdx(Math.round(norm * (series.length - 1)));
  };

  // Date ticks for X-axis
  const getDateTicks = () => {
    if (series.length < 3) return [];
    const mid = Math.floor(series.length / 2);
    return [
      { idx: 0, label: series[0].date },
      { idx: mid, label: series[mid].date },
      { idx: series.length - 1, label: series[series.length - 1].date },
    ];
  };

  // 1. Detailed Main Price + SMA/EMA Chart
  const renderPriceOverlayChart = () => {
    if (series.length < 2) return null;
    const W = 860;
    const H = 300;
    const padL = 58;
    const padR = 16;
    const padT = 18;
    const padB = 26;

    const keysToCheck = ['close'];
    Object.entries(overlays).forEach(([k, active]) => {
      if (active) keysToCheck.push(k);
    });

    let minVal = Infinity;
    let maxVal = -Infinity;
    series.forEach((p) => {
      keysToCheck.forEach((k) => {
        if (p[k] !== null && p[k] !== undefined) {
          if (p[k] < minVal) minVal = p[k];
          if (p[k] > maxVal) maxVal = p[k];
        }
      });
    });
    if (!isFinite(minVal) || !isFinite(maxVal)) return null;
    const padRange = (maxVal - minVal) * 0.06 || 1;
    minVal -= padRange;
    maxVal += padRange;

    const closePts = buildPolyline(series, 'close', minVal, maxVal, W, H, padL, padR, padT, padB);
    const closeArea = buildAreaPath(series, 'close', minVal, maxVal, W, H, padL, padR, padT, padB);

    const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => ({
      y: padT + (H - padT - padB) * f,
      val: maxVal - (maxVal - minVal) * f,
    }));

    const hoverX =
      hoverIdx !== null
        ? padL + (hoverIdx / Math.max(1, series.length - 1)) * (W - padL - padR)
        : null;
    const hoverY =
      hoverIdx !== null && activePoint?.close != null
        ? padT + (H - padT - padB) - ((activePoint.close - minVal) / (maxVal - minVal || 1)) * (H - padT - padB)
        : null;

    return (
      <div className="space-y-3">
        {/* Interactive Toggle Pills & Synchronized Crosshair Readout */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2.5 py-1 rounded-lg bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 font-semibold">
              Close: {currSym}{activePoint?.close?.toLocaleString()}
            </span>
            {[
              { key: 'sma_20', label: 'SMA 20', color: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
              { key: 'sma_50', label: 'SMA 50', color: 'text-orange-300 border-orange-500/40 bg-orange-500/10' },
              { key: 'sma_200', label: 'SMA 200', color: 'text-rose-300 border-rose-500/40 bg-rose-500/10' },
              { key: 'ema_12', label: 'EMA 12', color: 'text-purple-300 border-purple-500/40 bg-purple-500/10' },
              { key: 'ema_26', label: 'EMA 26', color: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10' },
            ].map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setOverlays((prev) => ({ ...prev, [item.key]: !prev[item.key] }))}
                className={`px-2 py-1 rounded-lg border transition-all ${
                  overlays[item.key]
                    ? item.color
                    : 'text-slate-500 border-[#232f42] bg-[#0e141d] opacity-60'
                }`}
              >
                {item.label}
                {overlays[item.key] && activePoint?.[item.key] != null
                  ? `: ${currSym}${activePoint[item.key]}`
                  : ''}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-3 text-slate-400 font-mono text-[11px]">
            {activePoint?.volume != null && (
              <span>Vol: {(activePoint.volume / 1e6).toFixed(2)}M</span>
            )}
            <span className="text-cyan-300 font-semibold">{activePoint?.date}</span>
          </div>
        </div>

        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          className="w-full h-72 bg-[#080c12] rounded-xl border border-[#1c2533] cursor-crosshair"
          onMouseMove={(e) => handleChartMouseMove(e, W, padL, padR)}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id="priceAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.01" />
            </linearGradient>
          </defs>

          {/* Y-Axis Grid & Price Labels */}
          {yTicks.map((t, i) => (
            <g key={i}>
              <line x1={padL} y1={t.y} x2={W - padR} y2={t.y} stroke="#1e293b" strokeDasharray="3 3" strokeWidth="1" />
              <text x={padL - 6} y={t.y + 3} textAnchor="end" fill="#64748b" fontSize="9.5" fontFamily="monospace">
                {currSym}{t.val >= 1000 ? Math.round(t.val).toLocaleString() : t.val.toFixed(1)}
              </text>
            </g>
          ))}

          {/* X-Axis Date Labels */}
          {getDateTicks().map((dt, i) => {
            const x = padL + (dt.idx / Math.max(1, series.length - 1)) * (W - padL - padR);
            const anchor = i === 0 ? 'start' : i === 2 ? 'end' : 'middle';
            return (
              <text key={dt.idx} x={x} y={H - 7} textAnchor={anchor} fill="#64748b" fontSize="9.5" fontFamily="monospace">
                {dt.label}
              </text>
            );
          })}

          {/* Price Area & Overlays */}
          <polygon points={closeArea} fill="url(#priceAreaGrad)" />
          {overlays.sma_200 && (
            <polyline fill="none" stroke="#f43f5e" strokeWidth="1.5" strokeDasharray="5 3" points={buildPolyline(series, 'sma_200', minVal, maxVal, W, H, padL, padR, padT, padB)} />
          )}
          {overlays.sma_50 && (
            <polyline fill="none" stroke="#fb923c" strokeWidth="1.5" points={buildPolyline(series, 'sma_50', minVal, maxVal, W, H, padL, padR, padT, padB)} />
          )}
          {overlays.sma_20 && (
            <polyline fill="none" stroke="#facc15" strokeWidth="1.3" points={buildPolyline(series, 'sma_20', minVal, maxVal, W, H, padL, padR, padT, padB)} />
          )}
          {overlays.ema_26 && (
            <polyline fill="none" stroke="#10b981" strokeWidth="1.3" points={buildPolyline(series, 'ema_26', minVal, maxVal, W, H, padL, padR, padT, padB)} />
          )}
          {overlays.ema_12 && (
            <polyline fill="none" stroke="#a78bfa" strokeWidth="1.3" points={buildPolyline(series, 'ema_12', minVal, maxVal, W, H, padL, padR, padT, padB)} />
          )}
          <polyline fill="none" stroke="#38bdf8" strokeWidth="2.2" points={closePts} />

          {/* Crosshair & Active Dot */}
          {hoverX !== null && hoverY !== null && (
            <g>
              <line x1={hoverX} y1={padT} x2={hoverX} y2={H - padB} stroke="#64748b" strokeDasharray="3 3" strokeWidth="1" />
              <line x1={padL} y1={hoverY} x2={W - padR} y2={hoverY} stroke="#64748b" strokeDasharray="3 3" strokeWidth="1" />
              <circle cx={hoverX} cy={hoverY} r="4.5" fill="#38bdf8" stroke="#070a0e" strokeWidth="2" />
            </g>
          )}
        </svg>
      </div>
    );
  };

  // 2. Detailed RSI-14 Chart with Y-Axis, Zones & Crosshair
  const renderRSIChart = () => {
    if (series.length < 2) return null;
    const W = 440;
    const H = 165;
    const padL = 36;
    const padR = 12;
    const padT = 14;
    const padB = 22;
    const usableH = H - padT - padB;
    const yFor = (val) => padT + usableH * (1 - val / 100);
    const pts = buildPolyline(series, 'rsi_14', 0, 100, W, H, padL, padR, padT, padB);
    const hoverX = hoverIdx !== null ? padL + (hoverIdx / Math.max(1, series.length - 1)) * (W - padL - padR) : null;

    return (
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-44 bg-[#080c12] rounded-xl border border-[#1c2533] cursor-crosshair"
        onMouseMove={(e) => handleChartMouseMove(e, W, padL, padR)}
        onMouseLeave={() => setHoverIdx(null)}
      >
        <rect x={padL} y={padT} width={W - padL - padR} height={yFor(70) - padT} fill="#ef4444" opacity="0.08" />
        <rect x={padL} y={yFor(70)} width={W - padL - padR} height={yFor(30) - yFor(70)} fill="#1e293b" opacity="0.22" />
        <rect x={padL} y={yFor(30)} width={W - padL - padR} height={yFor(0) - yFor(30)} fill="#10b981" opacity="0.08" />

        {[100, 70, 50, 30, 0].map((v) => (
          <g key={v}>
            <line
              x1={padL}
              y1={yFor(v)}
              x2={W - padR}
              y2={yFor(v)}
              stroke={v === 70 ? '#ef4444' : v === 30 ? '#10b981' : '#1e293b'}
              strokeDasharray={v === 70 || v === 30 ? '4 3' : '2 3'}
              strokeWidth="1"
            />
            <text x={padL - 5} y={yFor(v) + 3} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
              {v}
            </text>
          </g>
        ))}

        <text x={padL + 4} y={yFor(70) - 3} fill="#ef4444" fontSize="8.5">Overbought (70)</text>
        <text x={padL + 4} y={yFor(30) + 10} fill="#10b981" fontSize="8.5">Oversold (30)</text>
        <polyline fill="none" stroke="#22d3ee" strokeWidth="1.9" points={pts} />

        {hoverX !== null && (
          <line x1={hoverX} y1={padT} x2={hoverX} y2={H - padB} stroke="#64748b" strokeDasharray="3 3" strokeWidth="1" />
        )}
      </svg>
    );
  };

  // 3. Detailed MACD (12, 26, 9) Chart with Y-Axis, Histogram & Crosshair
  const renderMACDChart = () => {
    if (series.length < 2) return null;
    const W = 440;
    const H = 165;
    const padL = 42;
    const padR = 12;
    const padT = 14;
    const padB = 22;
    let minV = 0;
    let maxV = 0;
    series.forEach((p) => {
      ['macd_line', 'macd_signal', 'macd_hist'].forEach((k) => {
        if (p[k] != null) {
          if (p[k] < minV) minV = p[k];
          if (p[k] > maxV) maxV = p[k];
        }
      });
    });
    const span = maxV - minV || 1;
    minV -= span * 0.1;
    maxV += span * 0.1;
    const usableH = H - padT - padB;
    const yFor = (val) => padT + usableH - ((val - minV) / (maxV - minV)) * usableH;
    const zeroY = yFor(0);
    const barW = Math.max(1, (W - padL - padR) / series.length - 0.5);
    const hoverX = hoverIdx !== null ? padL + (hoverIdx / Math.max(1, series.length - 1)) * (W - padL - padR) : null;

    return (
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-44 bg-[#080c12] rounded-xl border border-[#1c2533] cursor-crosshair"
        onMouseMove={(e) => handleChartMouseMove(e, W, padL, padR)}
        onMouseLeave={() => setHoverIdx(null)}
      >
        {[maxV, 0, minV].map((v, i) => (
          <g key={i}>
            <line x1={padL} y1={yFor(v)} x2={W - padR} y2={yFor(v)} stroke={v === 0 ? '#475569' : '#1e293b'} strokeDasharray={v === 0 ? '' : '3 3'} strokeWidth="1" />
            <text x={padL - 5} y={yFor(v) + 3} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
              {v.toFixed(1)}
            </text>
          </g>
        ))}

        {series.map((p, idx) => {
          const hVal = p.macd_hist ?? 0;
          const x = padL + (idx / Math.max(1, series.length - 1)) * (W - padL - padR);
          const yVal = yFor(hVal);
          const top = Math.min(zeroY, yVal);
          const barH = Math.max(1, Math.abs(zeroY - yVal));
          return (
            <rect key={idx} x={x} y={top} width={barW} height={barH} fill={hVal >= 0 ? '#10b981' : '#ef4444'} opacity="0.55" />
          );
        })}

        <polyline fill="none" stroke="#38bdf8" strokeWidth="1.6" points={buildPolyline(series, 'macd_line', minV, maxV, W, H, padL, padR, padT, padB)} />
        <polyline fill="none" stroke="#f97316" strokeWidth="1.4" points={buildPolyline(series, 'macd_signal', minV, maxV, W, H, padL, padR, padT, padB)} />

        {hoverX !== null && (
          <line x1={hoverX} y1={padT} x2={hoverX} y2={H - padB} stroke="#64748b" strokeDasharray="3 3" strokeWidth="1" />
        )}
      </svg>
    );
  };

  // 4. Detailed Historical Volatility Chart with Y-Axis & Thresholds
  const renderVolatilityChart = () => {
    if (series.length < 2) return null;
    const W = 580;
    const H = 165;
    const padL = 42;
    const padR = 14;
    const padT = 14;
    const padB = 22;
    let maxV = 25;
    series.forEach((p) => {
      if (p.volatility_20d != null && p.volatility_20d > maxV) maxV = p.volatility_20d;
    });
    maxV *= 1.1;
    const usableH = H - padT - padB;
    const yFor = (val) => padT + usableH - (val / maxV) * usableH;
    const pts = buildPolyline(series, 'volatility_20d', 0, maxV, W, H, padL, padR, padT, padB);
    const areaPts = buildAreaPath(series, 'volatility_20d', 0, maxV, W, H, padL, padR, padT, padB);
    const hoverX = hoverIdx !== null ? padL + (hoverIdx / Math.max(1, series.length - 1)) * (W - padL - padR) : null;

    return (
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-44 bg-[#080c12] rounded-xl border border-[#1c2533] cursor-crosshair"
        onMouseMove={(e) => handleChartMouseMove(e, W, padL, padR)}
        onMouseLeave={() => setHoverIdx(null)}
      >
        <defs>
          <linearGradient id="volAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.28" />
            <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {[maxV, maxV * 0.5, 0].map((v, i) => (
          <g key={i}>
            <line x1={padL} y1={yFor(v)} x2={W - padR} y2={yFor(v)} stroke="#1e293b" strokeDasharray="3 3" strokeWidth="1" />
            <text x={padL - 5} y={yFor(v) + 3} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
              {v.toFixed(0)}%
            </text>
          </g>
        ))}
        {maxV > 35 && (
          <line x1={padL} y1={yFor(35)} x2={W - padR} y2={yFor(35)} stroke="#ef4444" strokeDasharray="4 3" strokeWidth="1" />
        )}
        {maxV > 20 && (
          <line x1={padL} y1={yFor(20)} x2={W - padR} y2={yFor(20)} stroke="#10b981" strokeDasharray="4 3" strokeWidth="1" />
        )}
        <polygon points={areaPts} fill="url(#volAreaGrad)" />
        <polyline fill="none" stroke="#f59e0b" strokeWidth="1.9" points={pts} />
        {hoverX !== null && (
          <line x1={hoverX} y1={padT} x2={hoverX} y2={H - padB} stroke="#64748b" strokeDasharray="3 3" strokeWidth="1" />
        )}
      </svg>
    );
  };

  // 5. Past | Middle Divider | ML-Predicted Future Line Graph (Single Focused Stock)
  const renderMLForecastChart = () => {
    const fc = data?.ml_forecast;
    if (!fc || !fc.past_series?.length || !fc.future_series?.length) return null;

    const past = fc.past_series;
    const future = fc.future_series;
    const W = 860;
    const H = 275;
    const padL = 62;
    const padR = 24;
    const padT = 38;
    const padB = 30;
    const usableW = W - padL - padR;
    const usableH = H - padT - padB;
    const midX = padL + usableW * 0.5;

    let minV = Infinity;
    let maxV = -Infinity;
    past.forEach((p) => {
      if (p.close != null) {
        if (p.close < minV) minV = p.close;
        if (p.close > maxV) maxV = p.close;
      }
    });
    future.forEach((f) => {
      [f.predicted_close, f.upper_band, f.lower_band].forEach((v) => {
        if (v != null) {
          if (v < minV) minV = v;
          if (v > maxV) maxV = v;
        }
      });
    });
    const pad = (maxV - minV) * 0.1 || 1;
    minV -= pad;
    maxV += pad;
    const yFor = (v) => padT + usableH - ((v - minV) / (maxV - minV || 1)) * usableH;

    const pastCoords = past.map((p, i) => {
      const x = padL + (i / Math.max(1, past.length - 1)) * (usableW * 0.5);
      return `${x.toFixed(1)},${yFor(p.close).toFixed(1)}`;
    });

    const lastPastPt = past[past.length - 1];
    const anchorCoord = `${midX.toFixed(1)},${yFor(lastPastPt.close).toFixed(1)}`;
    const futureCoords = [anchorCoord].concat(
      future.map((f, i) => {
        const x = midX + ((i + 1) / future.length) * (usableW * 0.5);
        return `${x.toFixed(1)},${yFor(f.predicted_close).toFixed(1)}`;
      })
    );

    const upperCoords = [anchorCoord].concat(
      future.map((f, i) => {
        const x = midX + ((i + 1) / future.length) * (usableW * 0.5);
        return `${x.toFixed(1)},${yFor(f.upper_band).toFixed(1)}`;
      })
    );
    const lowerCoordsReversed = future
      .map((f, i) => {
        const x = midX + ((i + 1) / future.length) * (usableW * 0.5);
        return `${x.toFixed(1)},${yFor(f.lower_band).toFixed(1)}`;
      })
      .reverse();
    const conePoly = [...upperCoords, ...lowerCoordsReversed, anchorCoord].join(' ');

    const isUp = (fc.predicted_change_pct || 0) >= 0;
    const futureColor = isUp ? '#10b981' : '#f43f5e';
    const yTicks = [maxV, (maxV + minV) / 2, minV];
    const endTarget = future[future.length - 1].predicted_close;

    return (
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-72 bg-[#080c12] rounded-xl border border-[#1c2533]">
        {/* Shaded Future Half Background */}
        <rect x={midX} y={padT} width={usableW * 0.5} height={usableH} fill="#a855f7" opacity="0.06" />

        {/* Clean Non-Overlapping Section Headers */}
        <text x={padL + usableW * 0.25} y={18} textAnchor="middle" fill="#38bdf8" fontSize="10.5" fontWeight="bold">
          ← HISTORICAL PAST ({past.length} DAYS)
        </text>
        <rect x={midX - 28} y={6} width="56" height="17" rx="6" fill="#facc15" opacity="0.18" stroke="#facc15" strokeWidth="0.8" />
        <text x={midX} y={18} textAnchor="middle" fill="#facc15" fontSize="10" fontWeight="bold">
          TODAY
        </text>
        <text x={midX + usableW * 0.25} y={18} textAnchor="middle" fill="#c084fc" fontSize="10.5" fontWeight="bold">
          ML PREDICTED FUTURE ({fc.horizon_label.toUpperCase()}) →
        </text>

        {/* Y-Axis Grid & Labels */}
        {yTicks.map((v, i) => (
          <g key={i}>
            <line x1={padL} y1={yFor(v)} x2={W - padR} y2={yFor(v)} stroke="#1e293b" strokeDasharray="3 3" strokeWidth="1" />
            <text x={padL - 6} y={yFor(v) + 3} textAnchor="end" fill="#64748b" fontSize="9.5" fontFamily="monospace">
              {currSym}{v >= 1000 ? Math.round(v).toLocaleString() : v.toFixed(1)}
            </text>
          </g>
        ))}

        {/* Middle Divider Line */}
        <line x1={midX} y1={padT - 4} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="5 4" strokeWidth="1.6" />

        {/* Confidence Band & Lines */}
        <polygon points={conePoly} fill={futureColor} opacity="0.15" />
        <polyline fill="none" stroke="#38bdf8" strokeWidth="2.4" points={pastCoords.join(' ')} />
        <polyline fill="none" stroke={futureColor} strokeWidth="2.4" strokeDasharray="6 4" points={futureCoords.join(' ')} />

        {/* Anchor Dot & Target Dot with Price Labels */}
        <circle cx={midX} cy={yFor(lastPastPt.close)} r="4.5" fill="#facc15" stroke="#070a0e" strokeWidth="1.5" />
        <text x={midX - 8} y={yFor(lastPastPt.close) - 8} textAnchor="end" fill="#facc15" fontSize="9.5" fontFamily="monospace" fontWeight="bold">
          {currSym}{lastPastPt.close?.toLocaleString()}
        </text>

        <circle cx={W - padR} cy={yFor(endTarget)} r="4.5" fill={futureColor} stroke="#070a0e" strokeWidth="1.5" />
        <text x={W - padR - 6} y={yFor(endTarget) - 8} textAnchor="end" fill={futureColor} fontSize="9.5" fontFamily="monospace" fontWeight="bold">
          {currSym}{endTarget?.toLocaleString()} ({fc.predicted_change_pct >= 0 ? '+' : ''}{fc.predicted_change_pct}%)
        </text>

        {/* X-Axis Dates */}
        <text x={padL} y={H - 8} textAnchor="start" fill="#64748b" fontSize="9.5" fontFamily="monospace">
          {past[0].date}
        </text>
        <text x={midX} y={H - 8} textAnchor="middle" fill="#facc15" fontSize="9.5" fontFamily="monospace">
          {fc.divider_date}
        </text>
        <text x={W - padR} y={H - 8} textAnchor="end" fill="#c084fc" fontSize="9.5" fontFamily="monospace">
          {future[future.length - 1].date}
        </text>
      </svg>
    );
  };

  // 5b. Multi-Company Watchlist Normalized (% Change from Today) Past | TODAY | Future Chart
  const SERIES_COLORS = ['#38bdf8', '#10b981', '#f59e0b', '#ec4899', '#a78bfa', '#22d3ee', '#fb7185', '#34d399'];

  const renderMultiWatchlistForecastChart = () => {
    if (!wlForecasts.length) return null;

    const W = 860;
    const H = 290;
    const padL = 56;
    const padR = 24;
    const padT = 38;
    const padB = 30;
    const usableW = W - padL - padR;
    const usableH = H - padT - padB;
    const midX = padL + usableW * 0.5;
    const maxHorizonDays = 21; // 1 Month = 21 trading days; 1 Week = 5 trading days stops at 5/21

    // Convert each stock's past & future into % change relative to Today (0%)
    const normalizedStocks = wlForecasts.map((item, idx) => {
      const fc = item.ml_forecast;
      const base = fc.current_price || 1;
      const pastPts = (fc.past_series || []).map((p, i, arr) => {
        const dayOffset = -(arr.length - 1 - i); // -20 .. 0
        const pct = ((p.close - base) / base) * 100;
        return { dayOffset, pct };
      });
      const futurePts = (fc.future_series || []).map((f, i) => ({
        dayOffset: i + 1, // +1 .. +5 (1W) or +1 .. +21 (1M)
        pct: ((f.predicted_close - base) / base) * 100,
      }));
      return {
        ...item,
        color: SERIES_COLORS[idx % SERIES_COLORS.length],
        pastPts,
        futurePts,
      };
    });

    let minPct = -2;
    let maxPct = 2;
    normalizedStocks.forEach((st) => {
      st.pastPts.forEach((p) => {
        if (p.pct < minPct) minPct = p.pct;
        if (p.pct > maxPct) maxPct = p.pct;
      });
      st.futurePts.forEach((p) => {
        if (p.pct < minPct) minPct = p.pct;
        if (p.pct > maxPct) maxPct = p.pct;
      });
    });
    const pad = (maxPct - minPct) * 0.12 || 1;
    minPct -= pad;
    maxPct += pad;

    const yFor = (pct) => padT + usableH - ((pct - minPct) / (maxPct - minPct || 1)) * usableH;
    const xForPast = (dayOffset) => midX + (dayOffset / maxHorizonDays) * (usableW * 0.5);
    const xForFuture = (dayOffset) => midX + (dayOffset / maxHorizonDays) * (usableW * 0.5);
    const week1X = xForFuture(5);

    return (
      <div className="space-y-3">
        {/* Color Legend Pills */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {normalizedStocks.map((st) => (
            <button
              key={st.ticker}
              type="button"
              onClick={() => {
                setSearchInput(st.ticker);
                fetchTechnical(st.ticker, period);
                setForecastViewMode('single');
              }}
              className="inline-flex items-center gap-2 px-2.5 py-1 rounded-lg bg-[#080c12] border border-[#1c2533] hover:border-slate-500 transition-all"
              title="Click to inspect full price chart"
            >
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: st.color }} />
              <span className="font-mono font-bold text-white">{st.ticker}</span>
              <span className="text-[10px] text-slate-400">
                ({st.ml_forecast.horizon_label} • {st.ml_forecast.predicted_change_pct >= 0 ? '+' : ''}{st.ml_forecast.predicted_change_pct}%)
              </span>
            </button>
          ))}
        </div>

        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-72 bg-[#080c12] rounded-xl border border-[#1c2533]">
          {/* Shaded Future Half Background */}
          <rect x={midX} y={padT} width={usableW * 0.5} height={usableH} fill="#a855f7" opacity="0.06" />

          {/* Clean Non-Overlapping Section Headers */}
          <text x={padL + usableW * 0.25} y={18} textAnchor="middle" fill="#38bdf8" fontSize="10.5" fontWeight="bold">
            ← HISTORICAL PAST (% CHANGE)
          </text>
          <rect x={midX - 36} y={6} width="72" height="17" rx="6" fill="#facc15" opacity="0.18" stroke="#facc15" strokeWidth="0.8" />
          <text x={midX} y={18} textAnchor="middle" fill="#facc15" fontSize="10" fontWeight="bold">
            TODAY (0%)
          </text>
          <text x={midX + usableW * 0.25} y={18} textAnchor="middle" fill="#c084fc" fontSize="10.5" fontWeight="bold">
            ML PREDICTED FUTURE (1W vs 1M) →
          </text>

          {/* Horizontal 0% Baseline & Min/Max Grid */}
          {[maxPct, 0, minPct].map((v, i) => (
            <g key={i}>
              <line
                x1={padL}
                y1={yFor(v)}
                x2={W - padR}
                y2={yFor(v)}
                stroke={v === 0 ? '#475569' : '#1e293b'}
                strokeDasharray={v === 0 ? '' : '3 3'}
                strokeWidth="1"
              />
              <text x={padL - 6} y={yFor(v) + 3} textAnchor="end" fill="#64748b" fontSize="9.5" fontFamily="monospace">
                {v >= 0 ? '+' : ''}{v.toFixed(1)}%
              </text>
            </g>
          ))}

          {/* 1-Week Marker & Middle Divider */}
          <line x1={week1X} y1={padT} x2={week1X} y2={H - padB} stroke="#f59e0b" strokeDasharray="3 4" strokeWidth="1" opacity="0.55" />
          <text x={week1X} y={H - 8} textAnchor="middle" fill="#f59e0b" fontSize="9" fontFamily="monospace">
            +1 Week (High Vol)
          </text>
          <line x1={midX} y1={padT - 4} x2={midX} y2={H - padB} stroke="#facc15" strokeDasharray="5 4" strokeWidth="1.6" />

          {/* Plot Every Company in Watchlist */}
          {normalizedStocks.map((st) => {
            const pastLine = st.pastPts.map((p) => `${xForPast(p.dayOffset).toFixed(1)},${yFor(p.pct).toFixed(1)}`).join(' ');
            const anchor = `${midX.toFixed(1)},${yFor(0).toFixed(1)}`;
            const futLine = [anchor].concat(
              st.futurePts.map((p) => `${xForFuture(p.dayOffset).toFixed(1)},${yFor(p.pct).toFixed(1)}`)
            ).join(' ');
            const lastFut = st.futurePts[st.futurePts.length - 1];
            const endX = xForFuture(lastFut.dayOffset);
            const endY = yFor(lastFut.pct);

            return (
              <g key={st.ticker}>
                <polyline fill="none" stroke={st.color} strokeWidth="2" opacity="0.85" points={pastLine} />
                <polyline fill="none" stroke={st.color} strokeWidth="2.2" strokeDasharray="5 3" points={futLine} />
                <circle cx={endX} cy={endY} r="4" fill={st.color} stroke="#070a0e" strokeWidth="1.5" />
                <text x={endX + 5} y={endY + 3} fill={st.color} fontSize="9" fontFamily="monospace" fontWeight="bold">
                  {st.ticker.replace('.NS', '')}
                </text>
              </g>
            );
          })}

          {/* Anchor 0% Dot at Today */}
          <circle cx={midX} cy={yFor(0)} r="4.5" fill="#facc15" stroke="#070a0e" strokeWidth="1.5" />

          {/* X-Axis Labels */}
          <text x={padL} y={H - 8} textAnchor="start" fill="#64748b" fontSize="9.5" fontFamily="monospace">
            -21 Trading Days
          </text>
          <text x={midX} y={H - 8} textAnchor="middle" fill="#facc15" fontSize="9.5" fontFamily="monospace">
            TODAY
          </text>
          <text x={W - padR} y={H - 8} textAnchor="end" fill="#c084fc" fontSize="9.5" fontFamily="monospace">
            +1 Month (Stable)
          </text>
        </svg>
      </div>
    );
  };

  // Tally predefined condition counts
  const bullCount = conditions.filter((c) => c.status === 'bullish').length;
  const bearCount = conditions.filter((c) => c.status === 'bearish').length;
  const neutCount = conditions.filter((c) => c.status === 'neutral').length;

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
            <Activity className="w-5 h-5 text-cyan-400" />
            <h1 className="text-base sm:text-lg font-bold text-white tracking-tight">
              Technical Analysis Agent
            </h1>
          </div>
        </div>

        {/* Dual-Search Ticker/Company Autocomplete & Timeframe Controls */}
        <div className="flex items-center gap-2 flex-wrap">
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
                  className="pl-8 pr-3 py-1.5 text-xs rounded-xl bg-[#070a0e] border border-[#232f42] text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500/60 w-56 sm:w-64"
                />
              </div>
              <button
                type="submit"
                className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40 transition-all"
              >
                Analyze
              </button>
            </form>

            {showDropdown && (suggestions.length > 0 || searchLoading) && (
              <div className="absolute left-0 right-0 mt-1.5 bg-[#0b0f15] border border-[#232f42] rounded-xl shadow-2xl overflow-hidden z-50 max-h-64 overflow-y-auto">
                {searchLoading && (
                  <div className="px-3 py-2 text-[11px] text-cyan-400 flex items-center gap-2 border-b border-[#1c2533]">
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
                      <div className="text-xs font-bold text-white font-mono">
                        {item.ticker}
                      </div>
                      <div className="text-[11px] text-slate-400 truncate">
                        {item.name}
                      </div>
                    </div>
                    {item.exchange && (
                      <span className="text-[10px] text-cyan-300/80 bg-cyan-500/10 border border-cyan-500/20 px-1.5 py-0.5 rounded shrink-0">
                        {item.exchange}
                      </span>
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="flex items-center bg-[#070a0e] border border-[#232f42] rounded-xl p-0.5">
            {['3mo', '6mo', '1y', '2y'].map((p) => (
              <button
                key={p}
                onClick={() => handlePeriodChange(p)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-all ${
                  period === p
                    ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {p.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
      </header>

      {/* Main Scrollable Workspace */}
      <main className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-6 max-w-7xl w-full mx-auto space-y-6">
        {/* Quick Stock Pills */}
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs text-slate-400">Quick Switch:</span>
          {QUICK_TICKERS.map((q) => (
            <button
              key={q.ticker}
              onClick={() => {
                setSearchInput(q.ticker);
                setShowDropdown(false);
                fetchTechnical(q.ticker, period);
              }}
              className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-all ${
                ticker === q.ticker
                  ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40'
                  : 'bg-[#0b0f15] text-slate-300 border-[#1c2533] hover:border-slate-600'
              }`}
            >
              {q.ticker}
            </button>
          ))}
        </div>

        {/* Mandatory Historical-Only Disclaimer Banner */}
        <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-3.5 flex items-start gap-3">
          <Info className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <p className="text-xs text-amber-200/90 leading-relaxed">
            <strong>Historical Market Analysis Notice:</strong> Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.
          </p>
        </div>

        {loading && (
          <div className="py-20 flex flex-col items-center justify-center gap-3 text-slate-400">
            <RefreshCw className="w-7 h-7 animate-spin text-cyan-400" />
            <p className="text-sm">Computing SMA, EMA, RSI, MACD & Historical Volatility...</p>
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
            {/* 1. HISTORICAL PRICE TREND ANALYSIS & VERDICT */}
            <section className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 sm:p-6 space-y-4">
              <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <h2 className="text-xl sm:text-2xl font-bold text-white">
                      {data.company_name}
                    </h2>
                    <span className="px-2.5 py-0.5 rounded-lg text-xs font-mono bg-[#141b25] text-cyan-300 border border-[#232f42]">
                      {data.ticker}
                    </span>
                    <span className="text-xs text-slate-400">{data.exchange} • As of {data.as_of_date}</span>
                  </div>
                  <p className="text-sm text-slate-300 leading-relaxed max-w-3xl">
                    {data.summary_explanation}
                  </p>
                </div>

                <div className="flex flex-col sm:flex-row lg:flex-col items-start sm:items-center lg:items-end gap-2 shrink-0">
                  <div className="flex items-baseline gap-2.5">
                    <span className="text-2xl sm:text-3xl font-bold text-white font-mono">
                      {currSym}{pt.current_price?.toLocaleString()}
                    </span>
                    <span
                      className={`text-sm font-semibold ${
                        (pt.daily_change_pct || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'
                      }`}
                    >
                      {(pt.daily_change_pct || 0) >= 0 ? '+' : ''}
                      {pt.daily_change_pct}% (1D)
                    </span>
                  </div>
                  <div
                    className={`flex items-center gap-2 px-3 py-1 rounded-full border text-xs font-bold ${verdictStyles.bg} ${verdictStyles.border} ${verdictStyles.text}`}
                  >
                    {verdictStyles.icon}
                    <span>{verdict}</span>
                    <span className="opacity-75">({data.confidence_score})</span>
                  </div>
                </div>
              </div>

              {/* Detailed Historical Price Trend KPI Grid */}
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 pt-3 border-t border-[#1c2533]">
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">20-Day Return</div>
                  <div className={`text-base font-bold font-mono ${(pt.return_20d_pct || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {(pt.return_20d_pct || 0) >= 0 ? '+' : ''}{pt.return_20d_pct}%
                  </div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">60-Day Return</div>
                  <div className={`text-base font-bold font-mono ${(pt.return_60d_pct || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {(pt.return_60d_pct || 0) >= 0 ? '+' : ''}{pt.return_60d_pct}%
                  </div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">{period.toUpperCase()} Return</div>
                  <div className={`text-base font-bold font-mono ${(windowStats.periodReturn || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                    {windowStats.periodReturn != null ? `${windowStats.periodReturn >= 0 ? '+' : ''}${windowStats.periodReturn.toFixed(2)}%` : 'N/A'}
                  </div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3">
                  <div className="text-[11px] text-slate-400">{period.toUpperCase()} High / Low</div>
                  <div className="text-xs font-bold font-mono text-white mt-0.5">
                    {currSym}{windowStats.periodHigh?.toFixed(1)} / {currSym}{windowStats.periodLow?.toFixed(1)}
                  </div>
                </div>
                <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 col-span-2">
                  <div className="flex items-center justify-between text-[11px] text-slate-400 mb-1.5">
                    <span>52W Low: {currSym}{pt.low_52w?.toLocaleString()}</span>
                    <span className="text-cyan-300">From High: {pt.pct_from_52w_high}%</span>
                    <span>52W High: {currSym}{pt.high_52w?.toLocaleString()}</span>
                  </div>
                  <div className="relative w-full h-2.5 bg-[#161e2b] rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-cyan-500 to-emerald-400 rounded-full"
                      style={{ width: `${range52W}%` }}
                    />
                  </div>
                </div>
              </div>
            </section>

            {/* 2. PRICE & INDICATOR CHART (SMA + EMA Overlays) */}
            <section className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 sm:p-6 space-y-4">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="flex items-center gap-2">
                  <BarChart3 className="w-5 h-5 text-cyan-400" />
                  <h3 className="text-base font-bold text-white">
                    Historical Price & Moving Average Trajectory ({period.toUpperCase()})
                  </h3>
                </div>
                <span className="text-xs text-slate-400">
                  Synchronized hover across all charts • Click SMA/EMA badges to toggle
                </span>
              </div>
              {renderPriceOverlayChart()}
            </section>

            {/* 3. DETAILED SMA & EMA BREAKDOWN CARDS */}
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Simple Moving Averages (SMA) */}
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Layers className="w-4 h-4 text-amber-400" />
                    <h3 className="text-sm font-bold text-white">Simple Moving Averages (SMA)</h3>
                  </div>
                  <span className="text-[11px] text-slate-400">Equal-weighted historical price mean</span>
                </div>
                <div className="space-y-2.5">
                  {[
                    { label: 'SMA 20 (Short-Term)', val: ma.sma_20, diff: ma.price_vs_sma20_pct },
                    { label: 'SMA 50 (Medium-Term)', val: ma.sma_50, diff: ma.price_vs_sma50_pct },
                    { label: 'SMA 200 (Long-Term)', val: ma.sma_200, diff: ma.price_vs_sma200_pct },
                  ].map((row) => {
                    const bullish = (row.diff ?? 0) >= 0;
                    return (
                      <div key={row.label} className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 flex items-center justify-between gap-3">
                        <div>
                          <div className="text-xs font-semibold text-slate-200">{row.label}</div>
                          <div className="text-[11px] text-slate-400">
                            {row.diff != null
                              ? `Price is ${Math.abs(row.diff).toFixed(2)}% ${bullish ? 'above' : 'below'} average`
                              : 'Insufficient history'}
                          </div>
                        </div>
                        <div className="flex items-center gap-2.5">
                          <span className="text-sm font-bold font-mono text-white">
                            {row.val != null ? `${currSym}${row.val.toLocaleString()}` : 'N/A'}
                          </span>
                          {row.diff != null && (
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                                bullish
                                  ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                                  : 'bg-red-500/15 text-red-300 border-red-500/40'
                              }`}
                            >
                              {bullish ? 'Above' : 'Below'}
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Exponential Moving Averages (EMA) */}
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <TrendingUp className="w-4 h-4 text-purple-400" />
                    <h3 className="text-sm font-bold text-white">Exponential Moving Averages (EMA)</h3>
                  </div>
                  <span className="text-[11px] text-slate-400">Recency-weighted price trend</span>
                </div>
                <div className="space-y-2.5">
                  {[
                    { label: 'EMA 12 (Fast Momentum)', val: ma.ema_12 },
                    { label: 'EMA 26 (MACD Baseline)', val: ma.ema_26 },
                    { label: 'EMA 50 (Medium Trend)', val: ma.ema_50 },
                  ].map((row) => {
                    const diff =
                      row.val && pt.current_price
                        ? ((pt.current_price - row.val) / row.val) * 100
                        : null;
                    const bullish = (diff ?? 0) >= 0;
                    return (
                      <div key={row.label} className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 flex items-center justify-between gap-3">
                        <div>
                          <div className="text-xs font-semibold text-slate-200">{row.label}</div>
                          <div className="text-[11px] text-slate-400">
                            {diff != null
                              ? `Price is ${Math.abs(diff).toFixed(2)}% ${bullish ? 'above' : 'below'} EMA`
                              : 'N/A'}
                          </div>
                        </div>
                        <div className="flex items-center gap-2.5">
                          <span className="text-sm font-bold font-mono text-white">
                            {row.val != null ? `${currSym}${row.val.toLocaleString()}` : 'N/A'}
                          </span>
                          {diff != null && (
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                                bullish
                                  ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                                  : 'bg-red-500/15 text-red-300 border-red-500/40'
                              }`}
                            >
                              {bullish ? 'Above' : 'Below'}
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </section>

            {/* 4. RSI-14 & MACD (12, 26, 9) DETAILED OSCILLATOR PANELS */}
            <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* RSI-14 */}
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-white">Relative Strength Index (RSI-14)</h3>
                    <p className="text-[11px] text-slate-400">Hover Value: {activePoint?.rsi_14 ?? osc.rsi_14} ({activePoint?.date || data.as_of_date})</p>
                  </div>
                  <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-cyan-500/15 text-cyan-300 border border-cyan-500/30 font-semibold">
                    {osc.rsi_14} • {osc.rsi_zone}
                  </span>
                </div>
                {renderRSIChart()}
                {/* RSI Scale Bar */}
                <div className="space-y-1 pt-1">
                  <div className="flex justify-between text-[10px] text-slate-400 font-mono">
                    <span>0 (Oversold &lt;30)</span>
                    <span>50 (Neutral)</span>
                    <span>100 (Overbought &gt;70)</span>
                  </div>
                  <div className="relative h-2 rounded-full bg-gradient-to-r from-emerald-500 via-amber-400 to-red-500">
                    <div
                      className="absolute top-1/2 -translate-y-1/2 w-3 h-3 rounded-full bg-white border-2 border-[#070a0e] shadow"
                      style={{ left: `calc(${Math.min(100, Math.max(0, osc.rsi_14 || 50))}% - 6px)` }}
                    />
                  </div>
                </div>
              </div>

              {/* MACD */}
              <div className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-white">MACD (12, 26, 9) Momentum</h3>
                    <p className="text-[11px] text-slate-400">
                      Hover: Line {activePoint?.macd_line ?? osc.macd_line} | Sig {activePoint?.macd_signal ?? osc.macd_signal} | Hist {activePoint?.macd_hist ?? osc.macd_hist}
                    </p>
                  </div>
                  <span
                    className={`text-xs font-mono px-2.5 py-1 rounded-lg border font-semibold ${
                      osc.macd_crossover === 'Bullish'
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                        : 'bg-red-500/15 text-red-300 border-red-500/30'
                    }`}
                  >
                    {osc.macd_crossover} Crossover
                  </span>
                </div>
                {renderMACDChart()}
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-lg py-1.5 px-2">
                    <div className="text-[10px] text-slate-400">MACD Line</div>
                    <div className="font-mono font-bold text-cyan-300">{osc.macd_line}</div>
                  </div>
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-lg py-1.5 px-2">
                    <div className="text-[10px] text-slate-400">Signal Line</div>
                    <div className="font-mono font-bold text-orange-300">{osc.macd_signal}</div>
                  </div>
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-lg py-1.5 px-2">
                    <div className="text-[10px] text-slate-400">Histogram</div>
                    <div className={`font-mono font-bold ${(osc.macd_hist || 0) >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {osc.macd_hist >= 0 ? '+' : ''}{osc.macd_hist}
                    </div>
                  </div>
                </div>
              </div>
            </section>

            {/* 5. HISTORICAL VOLATILITY CALCULATION & RISK REGIME */}
            <section className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 sm:p-6 space-y-4">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="flex items-center gap-2">
                  <Gauge className="w-5 h-5 text-amber-400" />
                  <div>
                    <h3 className="text-base font-bold text-white">Historical Volatility Calculation (Annualized)</h3>
                    <p className="text-xs text-slate-400">Rolling 20-day standard deviation of daily log returns scaled by √252</p>
                  </div>
                </div>
                <span className="text-xs font-mono px-2.5 py-1 rounded-lg bg-amber-500/15 text-amber-300 border border-amber-500/30 font-semibold">
                  {vol.volatility_20d_pct}% • {vol.regime}
                </span>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
                <div className="lg:col-span-2">{renderVolatilityChart()}</div>
                <div className="space-y-2.5">
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 flex items-center justify-between">
                    <span className="text-xs text-slate-400">20-Day Annualized Vol</span>
                    <span className="text-sm font-bold font-mono text-amber-300">{vol.volatility_20d_pct}%</span>
                  </div>
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 flex items-center justify-between">
                    <span className="text-xs text-slate-400">60-Day Baseline Vol</span>
                    <span className="text-sm font-bold font-mono text-white">{vol.volatility_60d_pct}%</span>
                  </div>
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 flex items-center justify-between">
                    <span className="text-xs text-slate-400">{period.toUpperCase()} Peak / Min Vol</span>
                    <span className="text-xs font-bold font-mono text-slate-200">
                      {windowStats.maxVol != null ? `${windowStats.maxVol.toFixed(1)}% / ${windowStats.minVol.toFixed(1)}%` : 'N/A'}
                    </span>
                  </div>
                </div>
              </div>
            </section>

            {/* 5b. WATCHLIST ML TRAJECTORY & FUTURE FORECAST (PAST | DIVIDER | FUTURE) */}
            {data.ml_forecast && (
              <section className="bg-[#0b0f15] border border-purple-500/30 rounded-2xl p-5 sm:p-6 space-y-4">
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <Sparkles className="w-5 h-5 text-purple-400" />
                    <div>
                      <h3 className="text-base font-bold text-white">
                        Watchlist ML Future Trajectory ({data.ml_forecast.horizon_label} Horizon)
                      </h3>
                      <p className="text-xs text-slate-400">
                        Divided at Today: Historical Past (Left) vs ML-Predicted Future (Right)
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap">
                    {wlForecasts.length > 0 && (
                      <div className="flex items-center bg-[#070a0e] border border-[#232f42] rounded-xl p-0.5 text-xs">
                        <button
                          type="button"
                          onClick={() => setForecastViewMode('all')}
                          className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                            forecastViewMode === 'all'
                              ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40'
                              : 'text-slate-400 hover:text-white'
                          }`}
                        >
                          All Watchlist ({wlForecasts.length})
                        </button>
                        <button
                          type="button"
                          onClick={() => setForecastViewMode('single')}
                          className={`px-2.5 py-1 rounded-lg font-semibold transition-all ${
                            forecastViewMode === 'single'
                              ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
                              : 'text-slate-400 hover:text-white'
                          }`}
                        >
                          {ticker} Price
                        </button>
                      </div>
                    )}
                    <span
                      className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border ${
                        data.ml_forecast.horizon_label === '1 Week'
                          ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                          : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                      }`}
                    >
                      <Clock className="w-3.5 h-3.5" />
                      {data.ml_forecast.horizon_label} ({data.ml_forecast.horizon_days} Days) • {data.ml_forecast.volatility_category}
                    </span>
                  </div>
                </div>

                {/* Multi-Watchlist Tabs & Company Selector */}
                {watchlists.length > 0 && (
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3 space-y-2.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-[11px] text-slate-400 flex items-center gap-1">
                        <Star className="w-3.5 h-3.5 text-amber-400 fill-amber-400" />
                        Watchlist Tabs:
                      </span>
                      {watchlists.map((wl) => (
                        <button
                          key={wl.watchlist_id}
                          type="button"
                          onClick={() => handleSelectWatchlistTab(wl.watchlist_id)}
                          className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-all ${
                            activeWlId === wl.watchlist_id
                              ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                              : 'bg-[#0b0f15] text-slate-400 border-[#1c2533] hover:text-white'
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
                            onClick={() => {
                              setSearchInput(s.ticker);
                              fetchTechnical(s.ticker, period);
                              setForecastViewMode('single');
                            }}
                            className={`px-2.5 py-1 rounded-lg text-xs font-mono border transition-all ${
                              ticker === s.ticker
                                ? 'bg-purple-500/20 text-purple-200 border-purple-500/50'
                                : 'bg-[#0b0f15] text-slate-300 border-[#1c2533] hover:border-slate-600'
                            }`}
                          >
                            {s.ticker}
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}

                {/* Past | Middle Divider | Future Line Graph */}
                {wlForecastLoading && forecastViewMode === 'all' ? (
                  <div className="py-10 flex items-center justify-center gap-2 text-xs text-slate-400">
                    <RefreshCw className="w-4 h-4 animate-spin text-purple-400" />
                    <span>Computing ML trajectories for all watchlist companies...</span>
                  </div>
                ) : forecastViewMode === 'all' && wlForecasts.length > 0 ? (
                  <>
                    {renderMultiWatchlistForecastChart()}
                    {/* Per-Company Watchlist Breakdown Table */}
                    <div className="overflow-x-auto bg-[#080c12] border border-[#1c2533] rounded-xl">
                      <table className="w-full text-left text-xs">
                        <thead className="text-[11px] text-slate-400 border-b border-[#1c2533]">
                          <tr>
                            <th className="py-2.5 px-3">Company</th>
                            <th className="py-2.5 px-3">Volatility (20D)</th>
                            <th className="py-2.5 px-3">Forecast Horizon</th>
                            <th className="py-2.5 px-3">ML Verdict</th>
                            <th className="py-2.5 px-3">Projected Target</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#1c2533]/60">
                          {wlForecasts.map((st) => {
                            const fc = st.ml_forecast;
                            const isUp = (fc.predicted_change_pct || 0) >= 0;
                            return (
                              <tr key={st.ticker} className="hover:bg-[#0e141d]">
                                <td className="py-2.5 px-3 font-mono font-bold text-white">{st.ticker}</td>
                                <td className="py-2.5 px-3 font-mono text-amber-300">{fc.volatility_20d_pct}% ({fc.volatility_category})</td>
                                <td className="py-2.5 px-3">
                                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                                    fc.horizon_label === '1 Week'
                                      ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                                      : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                                  }`}>
                                    {fc.horizon_label} ({fc.horizon_days}d)
                                  </span>
                                </td>
                                <td className="py-2.5 px-3 text-slate-200">{fc.trend_verdict} ({fc.confidence_score})</td>
                                <td className={`py-2.5 px-3 font-mono font-bold ${isUp ? 'text-emerald-400' : 'text-red-400'}`}>
                                  {st.currency_symbol}{fc.predicted_end_price?.toLocaleString()} ({isUp ? '+' : ''}{fc.predicted_change_pct}%)
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </>
                ) : (
                  renderMLForecastChart()
                )}

                {/* Duration Reasoning & Mandatory ML Disclaimer */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div className="bg-[#080c12] border border-[#1c2533] rounded-xl p-3.5 space-y-1">
                    <div className="font-semibold text-cyan-300">Why {data.ml_forecast.horizon_label} Forecast Duration?</div>
                    <p className="text-slate-300 leading-relaxed">{data.ml_forecast.duration_reason}</p>
                  </div>
                  <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-3.5 space-y-1">
                    <div className="font-semibold text-amber-300">ML Model Projection Disclaimer</div>
                    <p className="text-amber-200/90 leading-relaxed">{data.ml_forecast.ml_disclaimer}</p>
                  </div>
                </div>
              </section>
            )}

            {/* 6. IDENTIFICATION OF PREDEFINED TECHNICAL CONDITIONS */}
            <section className="bg-[#0b0f15] border border-[#1c2533] rounded-2xl p-5 sm:p-6 space-y-4">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-5 h-5 text-emerald-400" />
                  <h3 className="text-base font-bold text-white">
                    Identification of Predefined Technical Conditions
                  </h3>
                </div>
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                    {bullCount} Bullish
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full bg-red-500/15 text-red-300 border border-red-500/30">
                    {bearCount} Bearish
                  </span>
                  <span className="px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                    {neutCount} Neutral
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {conditions.map((cond, idx) => {
                  const isBull = cond.status === 'bullish';
                  const isBear = cond.status === 'bearish';
                  return (
                    <div
                      key={idx}
                      className="bg-[#080c12] border border-[#1c2533] rounded-xl p-4 space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-slate-200">{cond.name}</span>
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border shrink-0 ${
                            isBull
                              ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                              : isBear
                              ? 'bg-red-500/15 text-red-300 border-red-500/40'
                              : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                          }`}
                        >
                          {isBull ? (
                            <CheckCircle2 className="w-3 h-3" />
                          ) : isBear ? (
                            <XCircle className="w-3 h-3" />
                          ) : (
                            <MinusCircle className="w-3 h-3" />
                          )}
                          {cond.badge}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 leading-relaxed">{cond.detail}</p>
                    </div>
                  );
                })}
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
};

export default TechnicalAnalysisModal;
