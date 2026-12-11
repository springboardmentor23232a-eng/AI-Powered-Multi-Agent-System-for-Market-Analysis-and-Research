import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import {
  Layers,
  Plus,
  Trash2,
} from 'lucide-react';
import Spinner from '../../../components/ui/Spinner';
import AlertBanner from '../../../components/ui/AlertBanner';
import PDFExportButton from '../../../components/ui/PDFExportButton';
import CompanyAutocompleteInput from '../../../components/ui/CompanyAutocompleteInput';
import {
  fetchStockHistory,
  fetchPriceTrend,
  fetchRSI,
  fetchHistoricalVolatility,
  fetchTechnicalConditions,
  cleanTicker,
} from '../services/technicalAnalysisService';
import {
  buildDiscontinuousLinePath,
  computeYRange,
  formatPercentageValue,
  formatCurrencyValue,
  formatAxisDate,
} from './chartUtils';

const STOCK_PALETTE = ['#06b6d4', '#f59e0b', '#10b981', '#ec4899']; // Cyan, Amber, Emerald, Pink
const POPULAR_COMPARE_PAIRS = [
  ['INFY.NS', 'TCS.NS'],
  ['AAPL', 'MSFT'],
  ['NVDA', 'MSFT'],
  ['RELIANCE.NS', 'TCS.NS'],
];

const getDefaultComparePair = (primary) => {
  const cleanPrimary = cleanTicker(primary) || 'INFY.NS';
  const secondary = cleanPrimary.includes('.NS')
    ? (cleanPrimary === 'TCS.NS' ? 'INFY.NS' : 'TCS.NS')
    : (cleanPrimary === 'MSFT' ? 'AAPL' : 'MSFT');
  return Array.from(new Set([cleanPrimary, secondary]));
};

export default function MultiStockComparisonView({
  baseTicker = 'INFY.NS',
  period = '6mo',
  onSelectTicker,
}) {
  const [tickers, setTickers] = useState(() => getDefaultComparePair(baseTicker));
  const [newTickerInput, setNewTickerInput] = useState('');
  const [comparisonData, setComparisonData] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [hoveredIdx, setHoveredIdx] = useState(null);
  const svgRef = useRef(null);

  // Fetch comparison telemetry for all selected tickers
  const loadComparison = useCallback(async (tickersToFetch) => {
    if (!tickersToFetch || tickersToFetch.length === 0) return;
    setLoading(true);
    setError(null);

    try {
      const results = {};
      await Promise.all(
        tickersToFetch.map(async (t) => {
          const sym = cleanTicker(t);
          if (!sym) return;

          try {
            const [history, trend, rsi, vol, cond] = await Promise.allSettled([
              fetchStockHistory(sym, period),
              fetchPriceTrend(sym, period),
              fetchRSI(sym, period, 14),
              fetchHistoricalVolatility(sym, period, 20),
              fetchTechnicalConditions(sym, period),
            ]);

            results[sym] = {
              ticker: sym,
              history: history.status === 'fulfilled' ? history.value : null,
              trend: trend.status === 'fulfilled' ? trend.value : null,
              rsi: rsi.status === 'fulfilled' ? rsi.value : null,
              vol: vol.status === 'fulfilled' ? vol.value : null,
              conditions: cond.status === 'fulfilled' ? cond.value : null,
            };
          } catch (itemErr) {
            results[sym] = { ticker: sym, error: itemErr.message };
          }
        })
      );

      setComparisonData(results);
    } catch (err) {
      setError(err.message || 'Failed to fetch comparison data');
    } finally {
      setLoading(false);
    }
  }, [period]);

  useEffect(() => {
    loadComparison(tickers);
  }, [tickers, loadComparison]);

  const handleAddTicker = (e) => {
    if (e && e.preventDefault) e.preventDefault();
    const clean = cleanTicker(newTickerInput);
    if (!clean) return;
    if (tickers.includes(clean)) {
      setNewTickerInput('');
      return;
    }
    if (tickers.length >= 4) {
      setError('You can compare a maximum of 4 stocks at the same time.');
      return;
    }
    setTickers((prev) => [...prev, clean]);
    setNewTickerInput('');
  };

  const handleRemoveTicker = (sym) => {
    if (tickers.length <= 1) return;
    setTickers((prev) => prev.filter((t) => t !== sym));
  };

  // Build normalized price performance series (% change from Day 0 = 0.0%)
  const normalizedSeries = useMemo(() => {
    const list = {};

    tickers.forEach((sym) => {
      const item = comparisonData[sym];
      const candles = item?.history?.candles || [];
      if (candles.length === 0) {
        list[sym] = [];
        return;
      }

      // Find first valid close as baseline (P0)
      const firstValid = candles.find((c) => typeof c.close === 'number' && c.close > 0);
      const p0 = firstValid ? firstValid.close : null;

      list[sym] = candles.map((c, i) => {
        const isValid = typeof c.close === 'number' && c.close > 0 && p0 !== null;
        const normPct = isValid ? ((c.close - p0) / p0) * 100 : null;
        return {
          date: c.date || `Day-${i + 1}`,
          close: c.close,
          normPct,
          isValid,
        };
      });
    });

    return list;
  }, [tickers, comparisonData]);

  // Aggregate all normalized percentage points for Y-axis scale
  const allNormValues = useMemo(() => {
    const vals = [0]; // baseline zero
    Object.values(normalizedSeries).forEach((series) => {
      series.forEach((pt) => {
        if (typeof pt.normPct === 'number' && Number.isFinite(pt.normPct)) {
          vals.push(pt.normPct);
        }
      });
    });
    return vals;
  }, [normalizedSeries]);

  const width = 850;
  const height = 320;
  const padding = { top: 25, bottom: 40, left: 55, right: 25 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;

  const yRange = useMemo(() => computeYRange(allNormValues, 0.1, 5), [allNormValues]);
  const zeroY = padding.top + (1 - (0 - yRange.min) / yRange.span) * chartHeight;

  // Compute chart points and SVG line paths for each stock
  const stockLines = useMemo(() => {
    return tickers.map((sym, colorIdx) => {
      const series = normalizedSeries[sym] || [];
      const n = series.length;
      const points = series.map((pt, i) => {
        const x = padding.left + (i / Math.max(n - 1, 1)) * chartWidth;
        const y = pt.normPct !== null
          ? padding.top + (1 - (pt.normPct - yRange.min) / yRange.span) * chartHeight
          : null;
        return { ...pt, x, y, value: pt.normPct };
      });

      const path = buildDiscontinuousLinePath(points);
      const color = STOCK_PALETTE[colorIdx % STOCK_PALETTE.length];
      const latestPt = points.length > 0 ? points[points.length - 1] : null;

      return {
        sym,
        points,
        path,
        color,
        latestPt,
      };
    });
  }, [tickers, normalizedSeries, yRange, chartWidth, chartHeight, padding.left, padding.top]);

  // Master date scale from the series with the most points
  const masterPoints = useMemo(() => {
    let longest = [];
    stockLines.forEach((s) => {
      if (s.points.length > longest.length) longest = s.points;
    });
    return longest;
  }, [stockLines]);

  const handleMouseMove = (e) => {
    if (!svgRef.current || masterPoints.length === 0) return;
    const rect = svgRef.current.getBoundingClientRect();
    const clientX = e.clientX - rect.left;
    const scaleX = width / rect.width;
    const svgX = clientX * scaleX;
    const boundedX = Math.max(padding.left, Math.min(width - padding.right, svgX));
    const ratio = (boundedX - padding.left) / chartWidth;
    const nearestIdx = Math.round(ratio * (masterPoints.length - 1));
    setHoveredIdx(Math.max(0, Math.min(masterPoints.length - 1, nearestIdx)));
  };

  const handleMouseLeave = () => {
    setHoveredIdx(null);
  };

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-5">
      {/* Header and Ticker Chips */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-white/[0.06] pb-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <Layers className="h-4 w-4" />
            </div>
            <h3 className="text-sm font-bold text-white tracking-tight">
              Multi-Stock Performance Comparison
            </h3>
            <PDFExportButton
              disabled={tickers.length === 0 || Object.keys(comparisonData).length === 0}
              buildReport={() => {
                const getReturnText = (t) => {
                  const d = comparisonData[t];
                  const apiRet = d?.trend?.price_change_pct ?? d?.trend?.total_return_pct;
                  if (apiRet !== undefined && apiRet !== null) {
                    return `${Number(apiRet).toFixed(2)}%`;
                  }
                  const validPts = (normalizedSeries[t] || []).filter((pt) => pt.isValid && typeof pt.normPct === 'number');
                  if (validPts.length >= 2) {
                    return `${validPts[validPts.length - 1].normPct.toFixed(2)}%`;
                  }
                  return 'Unavailable';
                };

                return {
                  title: 'Multi-Stock Performance Comparison Report',
                  sectionName: 'Normalized Return & Risk Comparison',
                  ticker: tickers.join('_'),
                  period,
                  kpis: tickers.map((t) => ({
                    label: `${t} Total Return`,
                    value: getReturnText(t),
                  })),
                  chartSelectors: [{ selector: 'main svg', title: 'Multi-Stock Normalized Performance Chart' }],
                  sections: [
                    {
                      heading: 'Cross-Stock Comparison Matrix',
                      columns: ['Ticker', 'Total Return', 'Volatility', 'RSI', 'Conditions'],
                      rows: tickers.map((t) => {
                        const d = comparisonData[t] || {};
                        const volRaw = d.vol?.annualized_volatility ?? d.vol?.latest_rolling_volatility ?? d.volatility?.annualized_volatility;
                        return [
                          t,
                          getReturnText(t),
                          volRaw !== undefined && volRaw !== null ? `${Number(volRaw).toFixed(2)}%` : 'Unavailable',
                          d.rsi?.latest_rsi !== undefined && d.rsi?.latest_rsi !== null ? Number(d.rsi.latest_rsi).toFixed(2) : 'Unavailable',
                          d.conditions?.overall_signal || d.trend?.trend_classification || (d.conditions?.detected_count !== undefined ? `${d.conditions.detected_count} signals` : 'Unavailable'),
                        ];
                      }),
                    },
                  ],
                };
              }}
            />
            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-white/[0.05] text-zinc-300 border border-white/[0.08]">
              Normalized Baseline (0.0%)
            </span>
          </div>
          <p className="text-[11px] text-zinc-400 font-mono mt-1">
            Compare relative price action, momentum, and volatility across up to 4 securities on a shared % scale.
          </p>
        </div>

        {/* Ticker Management Input */}
        <form onSubmit={handleAddTicker} className="flex items-center gap-2">
          <CompanyAutocompleteInput
            value={newTickerInput}
            onChange={setNewTickerInput}
            onSelect={(item) => {
              const clean = cleanTicker(item.ticker);
              if (!clean) return;
              if (tickers.includes(clean)) {
                setNewTickerInput('');
                return;
              }
              if (tickers.length >= 4) {
                setError('You can compare a maximum of 4 stocks at the same time.');
                return;
              }
              setTickers((prev) => [...prev, clean]);
              setNewTickerInput('');
            }}
            placeholder="Add company or ticker (e.g. Microsoft)"
            ariaLabel="Add company or ticker to comparison"
            inputClassName="input-base w-44 sm:w-52 py-1.5 px-3 text-xs font-mono"
          />
          <button
            type="submit"
            className="btn-secondary py-1.5 px-3 text-xs font-mono flex items-center gap-1 text-cyan-300 border-cyan-500/30"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add</span>
          </button>
        </form>
      </div>

      {error && <AlertBanner type="warning" message={error} />}

      {/* Selected Ticker Chips */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          {stockLines.map((stk) => {
            const latestPct = stk.latestPt?.normPct;
            return (
              <div
                key={stk.sym}
                className="flex items-center gap-2 px-3 py-1.5 rounded-xl border bg-black/40 text-xs font-mono"
                style={{ borderColor: `${stk.color}50` }}
              >
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: stk.color }} />
                <span className="font-bold text-white">{stk.sym}</span>
                <span
                  className={`font-semibold text-[11px] ${
                    latestPct !== null && latestPct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                >
                  {formatPercentageValue(latestPct)}
                </span>
                {tickers.length > 1 && (
                  <button
                    type="button"
                    onClick={() => handleRemoveTicker(stk.sym)}
                    className="text-zinc-500 hover:text-rose-400 ml-1 transition-colors"
                    title={`Remove ${stk.sym}`}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                )}
              </div>
            );
          })}
        </div>

        {/* Quick Comparison Presets */}
        <div className="flex items-center gap-1.5 text-[10px] font-mono text-zinc-500">
          <span>PAIRS:</span>
          {POPULAR_COMPARE_PAIRS.map((pair, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setTickers(pair)}
              className="px-2 py-0.5 rounded bg-white/[0.03] hover:bg-white/[0.08] text-zinc-400 hover:text-white transition-colors"
            >
              {pair.join(' vs ')}
            </button>
          ))}
        </div>
      </div>

      {/* Loading state */}
      {loading && (
        <div className="py-16 flex flex-col items-center justify-center gap-2 text-zinc-400">
          <Spinner size="md" />
          <span className="text-xs font-mono">Fetching comparison datasets across selected stocks…</span>
        </div>
      )}

      {/* Normalized SVG Chart Canvas */}
      {!loading && (
        <div className="relative w-full overflow-hidden select-none">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${width} ${height}`}
            className="w-full h-auto cursor-crosshair overflow-visible"
            onMouseMove={handleMouseMove}
            onMouseLeave={handleMouseLeave}
          >
            {/* Zero Baseline Line */}
            <line
              x1={padding.left}
              y1={zeroY}
              x2={width - padding.right}
              y2={zeroY}
              stroke="rgba(255, 255, 255, 0.25)"
              strokeDasharray="4 4"
            />
            <text
              x={padding.left - 8}
              y={zeroY + 3.5}
              textAnchor="end"
              className="text-[9px] font-mono fill-zinc-400 font-bold"
            >
              0.0%
            </text>

            {/* Y-Axis Grid Lines */}
            {[0, 0.25, 0.5, 0.75, 1].map((pct, i) => {
              const y = padding.top + pct * chartHeight;
              const val = yRange.max - pct * yRange.span;
              if (Math.abs(val) < 0.5) return null; // zero handled above
              return (
                <g key={`y-${i}`}>
                  <line
                    x1={padding.left}
                    y1={y}
                    x2={width - padding.right}
                    y2={y}
                    stroke="rgba(255, 255, 255, 0.05)"
                    strokeDasharray="3 3"
                  />
                  <text
                    x={padding.left - 8}
                    y={y + 3.5}
                    textAnchor="end"
                    className="text-[9px] font-mono fill-zinc-500"
                  >
                    {val >= 0 ? '+' : ''}{val.toFixed(1)}%
                  </text>
                </g>
              );
            })}

            {/* Normalized Lines */}
            {stockLines.map((stk) => {
              if (!stk.path) return null;
              return (
                <path
                  key={`path-${stk.sym}`}
                  d={stk.path}
                  fill="none"
                  stroke={stk.color}
                  strokeWidth={2.5}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              );
            })}

            {/* Crosshair on Hover */}
            {hoveredIdx !== null && masterPoints[hoveredIdx] && (
              <g>
                <line
                  x1={masterPoints[hoveredIdx].x}
                  y1={padding.top}
                  x2={masterPoints[hoveredIdx].x}
                  y2={height - padding.bottom}
                  stroke="rgba(255, 255, 255, 0.3)"
                  strokeDasharray="2 2"
                  strokeWidth={1}
                />
                {stockLines.map((stk) => {
                  const pt = stk.points[hoveredIdx];
                  if (!pt || pt.y === null) return null;
                  return (
                    <circle
                      key={`dot-${stk.sym}`}
                      cx={pt.x}
                      cy={pt.y}
                      r={4}
                      fill="#ffffff"
                      stroke={stk.color}
                      strokeWidth={2}
                    />
                  );
                })}
              </g>
            )}

            {/* X-Axis Dates */}
            {masterPoints.length > 0 &&
              [0, 1, 2, 3, 4].map((stepIdx) => {
                const idx = Math.round(stepIdx * ((masterPoints.length - 1) / 4));
                const pt = masterPoints[idx];
                if (!pt) return null;
                return (
                  <text
                    key={`date-${stepIdx}`}
                    x={pt.x}
                    y={height - padding.bottom + 18}
                    textAnchor="middle"
                    className="text-[10px] font-mono fill-zinc-500"
                  >
                    {formatAxisDate(pt.date)}
                  </text>
                );
              })}
          </svg>
        </div>
      )}

      {/* Multi-Stock Side-by-Side Comparison Table */}
      <div className="overflow-x-auto rounded-xl border border-white/[0.06]">
        <table className="w-full text-left text-xs font-mono">
          <thead className="bg-white/[0.02] text-zinc-400 text-[10px] uppercase tracking-wider border-b border-white/[0.06]">
            <tr>
              <th className="py-2.5 px-3">Symbol</th>
              <th className="py-2.5 px-3">Latest Close</th>
              <th className="py-2.5 px-3">Period Return</th>
              <th className="py-2.5 px-3">Trend</th>
              <th className="py-2.5 px-3">RSI (14)</th>
              <th className="py-2.5 px-3">Hist Volatility</th>
              <th className="py-2.5 px-3">Conditions</th>
              <th className="py-2.5 px-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.04]">
            {tickers.map((sym, i) => {
              const item = comparisonData[sym];
              const color = STOCK_PALETTE[i % STOCK_PALETTE.length];
              const candles = item?.history?.candles || [];
              const latestCandle = candles[candles.length - 1];
              const closeVal = latestCandle?.close ?? item?.trend?.latest_close;
              const cur = sym.endsWith('.NS') || sym.endsWith('.BO') ? 'INR' : 'USD';
              const returnPct = item?.trend?.price_change_pct;
              const trendClass = item?.trend?.trend_classification;
              const rsiVal = item?.rsi?.latest_rsi;
              const volVal = item?.vol?.latest_rolling_volatility ?? item?.vol?.annualized_volatility;
              const detected = item?.conditions?.detected_count ?? '—';

              return (
                <tr key={sym} className="hover:bg-white/[0.02] transition-colors">
                  <td className="py-2.5 px-3">
                    <div className="flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
                      <span className="font-bold text-white">{sym}</span>
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-zinc-200">
                    {formatCurrencyValue(closeVal, cur)}
                  </td>
                  <td className={`py-2.5 px-3 font-semibold ${returnPct !== undefined && returnPct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                    {formatPercentageValue(returnPct)}
                  </td>
                  <td className="py-2.5 px-3 text-zinc-300">
                    {trendClass || '—'}
                  </td>
                  <td className="py-2.5 px-3 text-zinc-200">
                    {rsiVal !== null && rsiVal !== undefined ? rsiVal.toFixed(1) : '—'}
                  </td>
                  <td className="py-2.5 px-3 text-amber-400">
                    {volVal !== null && volVal !== undefined ? `${volVal.toFixed(1)}%` : '—'}
                  </td>
                  <td className="py-2.5 px-3 text-emerald-400 font-semibold">
                    {detected} / 25
                  </td>
                  <td className="py-2.5 px-3 text-right">
                    {onSelectTicker && (
                      <button
                        type="button"
                        onClick={() => onSelectTicker(sym)}
                        className="px-2 py-0.5 text-[10px] rounded bg-white/[0.04] hover:bg-cyan-500/20 text-zinc-300 hover:text-cyan-300 transition-colors"
                      >
                        Analyze
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
