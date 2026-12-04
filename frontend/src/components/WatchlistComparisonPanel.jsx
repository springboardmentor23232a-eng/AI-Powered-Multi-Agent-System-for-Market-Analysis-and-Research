import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ArrowUpRight,
  CheckSquare,
  Eye,
  EyeOff,
  Layers,
  LoaderCircle,
  Square,
} from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import api from '../services/api';

function WatchlistCompareTooltip({ active, payload, seriesMeta }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  const shownKeys = new Set();

  return (
    <div className="ta-tooltip">
      <div className="ta-tooltip-header">
        <strong>{row.formatted_date || row.date}</strong>
        <span className="ta-seg-badge">{row.has_forecast ? 'Estimated Forecast' : 'Historical Actual'}</span>
      </div>
      {payload
        .filter((p) => p.value != null && !isNaN(p.value))
        .map((entry) => {
          const isPred = String(entry.dataKey).endsWith('__forecast');
          const baseKey = String(entry.dataKey).replace(/__(actual|forecast)$/, '');
          if (shownKeys.has(`${baseKey}:${isPred}`)) return null;
          shownKeys.add(`${baseKey}:${isPred}`);
          const meta = seriesMeta?.find((s) => s.key === baseKey);
          const rawVal = isPred ? row[`${baseKey}__raw_forecast`] : row[`${baseKey}__raw_actual`];
          const normVal = Number(entry.value);
          const pctFromStart = normVal - 100;
          return (
            <div className="ta-tooltip-row" key={entry.dataKey}>
              <span style={{ color: entry.color }}>
                {meta?.ticker || baseKey} ({isPred ? 'Est.' : 'Actual'}):
              </span>
              <strong>
                {pctFromStart >= 0 ? '+' : ''}
                {pctFromStart.toFixed(2)}% (Idx {normVal.toFixed(1)})
                {rawVal != null ? ` · ${meta?.currency || ''} ${Number(rawVal).toFixed(2)}` : ''}
              </strong>
            </div>
          );
        })}
    </div>
  );
}

const fmtCompact = (val, currency = '') => {
  if (val == null || isNaN(val)) return '—';
  const n = Number(val);
  if (Math.abs(n) >= 1e12) return `${currency ? `${currency} ` : ''}${(n / 1e12).toFixed(2)}T`;
  if (Math.abs(n) >= 1e9) return `${currency ? `${currency} ` : ''}${(n / 1e9).toFixed(2)}B`;
  if (Math.abs(n) >= 1e6) return `${currency ? `${currency} ` : ''}${(n / 1e6).toFixed(2)}M`;
  return `${currency ? `${currency} ` : ''}${n.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
};

function buildSplitTimeline(rawTimeline, series) {
  if (!rawTimeline || !rawTimeline.length) return { points: [], hasAnyForecast: false, ticks: [0, 50, 100] };

  // Find boundary: rows strictly having any actual value vs purely future forecast rows
  const actualRows = [];
  const forecastOnlyRows = [];
  for (const row of rawTimeline) {
    const hasActual = (series || []).some((s) => row[`${s.key}__actual`] != null);
    if (hasActual) {
      actualRows.push(row);
    } else {
      forecastOnlyRows.push(row);
    }
  }

  const hasAnyForecast = forecastOnlyRows.length > 0 && actualRows.length > 0;
  const maxActX = hasAnyForecast ? 50 : 100;

  const actMapped = actualRows.map((row, idx) => ({
    ...row,
    xPos: actualRows.length === 1 ? maxActX : (idx / (actualRows.length - 1)) * maxActX,
  }));

  const predMapped = hasAnyForecast
    ? forecastOnlyRows.map((row, idx) => ({
        ...row,
        xPos: 50 + ((idx + 1) / forecastOnlyRows.length) * 50,
      }))
    : [];

  return {
    points: [...actMapped, ...predMapped],
    hasAnyForecast,
    ticks: hasAnyForecast ? [0, 16.5, 33.5, 50, 66.5, 83.5, 100] : [0, 25, 50, 75, 100],
  };
}

function MiniCompanyChart({ timeline, seriesMeta }) {
  if (!seriesMeta || !timeline?.length) return null;
  const key = seriesMeta.key;
  const actKey = `${key}__raw_actual`;
  const predKey = `${key}__raw_forecast`;

  const actPts = timeline.filter((r) => r[actKey] != null);
  const predPts = timeline.filter((r) => r[actKey] == null && r[predKey] != null);
  if (!actPts.length) return null;

  const hasPred = predPts.length > 0;
  const maxActX = hasPred ? 50 : 100;

  const chartPts = [
    ...actPts.map((r, i) => ({
      date: r.formatted_date || r.date,
      actual: r[actKey],
      forecast: hasPred && i === actPts.length - 1 ? r[actKey] : null,
      xPos: actPts.length === 1 ? maxActX : (i / (actPts.length - 1)) * maxActX,
    })),
    ...predPts.map((r, i) => ({
      date: r.formatted_date || r.date,
      actual: null,
      forecast: r[predKey],
      xPos: 50 + ((i + 1) / predPts.length) * 50,
    })),
  ];

  return (
    <div className="wdc-mini-chart">
      <div className="wdc-mini-head">
        <span>Price History{hasPred ? ' & Forecast' : ''}</span>
        {hasPred && <small>Left: Actual · Right: Est.</small>}
      </div>
      <div style={{ height: 115, width: '100%' }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartPts} margin={{ top: 6, right: 8, left: 2, bottom: 2 }}>
            <XAxis dataKey="xPos" type="number" domain={[0, 100]} hide />
            <YAxis domain={['auto', 'auto']} hide />
            <Tooltip
              formatter={(v, name) => [`${seriesMeta.currency || ''} ${Number(v).toFixed(2)}`, name]}
              labelFormatter={(_, p) => p?.[0]?.payload?.date || ''}
            />
            {hasPred && <ReferenceLine x={50} stroke="#fbbf24" strokeDasharray="3 3" />}
            <Line type="monotone" dataKey="actual" name="Actual" stroke={seriesMeta.color || '#38bdf8'} strokeWidth={2} dot={false} connectNulls />
            {hasPred && (
              <Line type="monotone" dataKey="forecast" name="Estimated" stroke="#e879f9" strokeWidth={2} strokeDasharray="4 3" dot={false} connectNulls />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export default function WatchlistComparisonPanel({
  currentStock = null,
  defaultPeriod = '6 Months',
  initialWatchlistId = '',
  lockWatchlist = false,
  closeLabel = 'Back to Single-Company View',
  onClose,
}) {
  const [watchlists, setWatchlists] = useState([]);
  const [selectedWlId, setSelectedWlId] = useState(initialWatchlistId || '');
  const [period, setPeriod] = useState(
    ['1 Month', '3 Months', '6 Months', '1 Year'].includes(defaultPeriod) ? defaultPeriod : '6 Months'
  );
  const [includeCurrentStock, setIncludeCurrentStock] = useState(!!currentStock);
  const [selectedKeys, setSelectedKeys] = useState({});

  const [loadingWatchlists, setLoadingWatchlists] = useState(true);
  const [loadingCompare, setLoadingCompare] = useState(false);
  const [comparison, setComparison] = useState(null);
  const [companyDetails, setCompanyDetails] = useState([]);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setLoadingWatchlists(true);
    api
      .get('/watchlists')
      .then(({ data }) => {
        if (!active) return;
        const list = data || [];
        setWatchlists(list);
        if (initialWatchlistId) {
          setSelectedWlId(initialWatchlistId);
        } else if (list.length > 0) {
          const nonEmpty = list.find((w) => (w.items || []).length > 0) || list[0];
          setSelectedWlId(nonEmpty.id);
        }
      })
      .catch(() => {
        if (active) setError('Unable to load saved watchlists.');
      })
      .finally(() => {
        if (active) setLoadingWatchlists(false);
      });
    return () => {
      active = false;
    };
  }, [initialWatchlistId]);

  const activeWatchlist = useMemo(
    () => watchlists.find((w) => w.id === selectedWlId) || watchlists[0] || null,
    [watchlists, selectedWlId]
  );

  const candidateCompanies = useMemo(() => {
    const items = activeWatchlist?.items || [];
    const seen = new Set();
    const list = [];

    if (includeCurrentStock && currentStock?.ticker && currentStock?.market) {
      const k = `${currentStock.ticker.toUpperCase()}::${currentStock.market.toUpperCase()}`;
      seen.add(k);
      list.push({
        key: k,
        ticker: currentStock.ticker.toUpperCase(),
        market: currentStock.market.toUpperCase(),
        company_name: currentStock.company_name || currentStock.ticker.toUpperCase(),
      });
    }

    for (const item of items) {
      const k = `${item.ticker.toUpperCase()}::${item.market.toUpperCase()}`;
      if (seen.has(k)) continue;
      seen.add(k);
      list.push({
        key: k,
        ticker: item.ticker.toUpperCase(),
        market: item.market.toUpperCase(),
        company_name: item.company_name || item.ticker.toUpperCase(),
      });
    }
    return list.slice(0, 10);
  }, [activeWatchlist, includeCurrentStock, currentStock]);

  useEffect(() => {
    const init = {};
    for (const c of candidateCompanies) {
      init[c.key] = true;
    }
    setSelectedKeys(init);
  }, [selectedWlId, includeCurrentStock, activeWatchlist?.id]);

  const activeSelectedCompanies = useMemo(
    () => candidateCompanies.filter((c) => selectedKeys[c.key] !== false).map(({ ticker, market, company_name }) => ({ ticker, market, company_name })),
    [candidateCompanies, selectedKeys]
  );

  useEffect(() => {
    if (!activeSelectedCompanies.length) {
      setComparison(null);
      setCompanyDetails([]);
      return;
    }
    let active = true;
    setLoadingCompare(true);
    setError('');

    Promise.all([
      api.post('/technical/compare', { companies: activeSelectedCompanies, period }),
      api.post('/watchlists/company-details', { companies: activeSelectedCompanies, period }).catch(() => ({ data: { companies: [] } })),
    ])
      .then(([cmpRes, detRes]) => {
        if (!active) return;
        setComparison(cmpRes.data);
        setCompanyDetails(detRes.data?.companies || []);
      })
      .catch((err) => {
        if (!active) return;
        setComparison(null);
        setCompanyDetails([]);
        setError(err.response?.data?.detail || 'Unable to generate watchlist trend comparison.');
      })
      .finally(() => {
        if (active) setLoadingCompare(false);
      });

    return () => {
      active = false;
    };
  }, [activeSelectedCompanies, period]);

  const toggleCompanySelection = (key) => {
    setSelectedKeys((prev) => ({ ...prev, [key]: prev[key] === false }));
  };

  const splitChart = useMemo(
    () => buildSplitTimeline(comparison?.timeline || [], comparison?.series || []),
    [comparison]
  );

  const formatTimelineTick = (val) => {
    const pts = splitChart.points;
    if (!pts.length) return '';
    let closest = pts[0];
    let minD = Math.abs(pts[0].xPos - val);
    for (let i = 1; i < pts.length; i += 1) {
      const d = Math.abs(pts[i].xPos - val);
      if (d < minD) {
        minD = d;
        closest = pts[i];
      }
    }
    return closest?.formatted_date || closest?.date || '';
  };

  return (
    <section className="report-section-block wl-compare-panel">
      <div className="ta-section-head">
        <div>
          <div className="eyebrow">WATCHLIST MULTI-COMPANY COMPARISON (BASELINE = 100)</div>
          <h3>Compare Selected Watchlist Companies</h3>
          <p className="muted-caption" style={{ marginTop: 4 }}>
            Only selected companies appear in the normalized comparison graph and detail cards below.
          </p>
        </div>
        {onClose && (
          <button type="button" className="subtle-btn compact" onClick={onClose}>
            <ArrowLeft size={14} /> {closeLabel}
          </button>
        )}
      </div>

      {loadingWatchlists ? (
        <div className="ta-loading-box">
          <LoaderCircle className="spin" size={22} />
          <span>Loading your saved watchlists…</span>
        </div>
      ) : watchlists.length === 0 ? (
        <div className="alert info">
          <Layers size={15} /> You do not have any saved watchlists yet. Save stocks on your Watchlists page to compare them here.
        </div>
      ) : (
        <>
          <div className="wl-compare-controls">
            {!lockWatchlist && (
              <div className="wl-control-group">
                <label htmlFor="wl-compare-select">Saved Watchlist</label>
                <select
                  id="wl-compare-select"
                  value={activeWatchlist?.id || ''}
                  onChange={(e) => setSelectedWlId(e.target.value)}
                >
                  {watchlists.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name} ({(w.items || []).length} {(w.items || []).length === 1 ? 'company' : 'companies'})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <div className="wl-control-group">
              <label htmlFor="wl-period-select">Comparison Period</label>
              <select id="wl-period-select" value={period} onChange={(e) => setPeriod(e.target.value)}>
                <option value="1 Month">1 Month</option>
                <option value="3 Months">3 Months</option>
                <option value="6 Months">6 Months</option>
                <option value="1 Year">1 Year</option>
              </select>
            </div>

            {currentStock?.ticker && (
              <label className="wl-include-check">
                <input
                  type="checkbox"
                  checked={includeCurrentStock}
                  onChange={(e) => setIncludeCurrentStock(e.target.checked)}
                />
                <span>Include {currentStock.ticker}</span>
              </label>
            )}
          </div>

          {candidateCompanies.length === 0 ? (
            <div className="alert info" style={{ marginTop: 12 }}>
              Selected watchlist has no saved companies yet. Add companies or check &quot;Include {currentStock?.ticker}&quot;.
            </div>
          ) : (
            <>
              <div className="ta-visibility-bar" style={{ marginTop: 12 }}>
                <span className="muted-caption">Select companies ({activeSelectedCompanies.length} selected):</span>
                {candidateCompanies.map((c) => {
                  const isSelected = selectedKeys[c.key] !== false;
                  const seriesMeta = comparison?.series?.find((s) => `${s.ticker}::${s.market}` === c.key);
                  return (
                    <button
                      key={c.key}
                      type="button"
                      className={`ta-vis-toggle ${isSelected ? 'visible' : 'hidden'}`}
                      onClick={() => toggleCompanySelection(c.key)}
                      style={{ borderColor: isSelected ? (seriesMeta?.color || '#8c78ff') : '#2b3950' }}
                    >
                      {isSelected ? <CheckSquare size={12} /> : <Square size={12} />}
                      <span>
                        {c.ticker} ({c.market})
                      </span>
                      {isSelected ? <Eye size={12} /> : <EyeOff size={12} />}
                    </button>
                  );
                })}
              </div>

              {activeSelectedCompanies.length === 0 ? (
                <div className="alert info" style={{ marginTop: 12 }}>
                  Select at least one company above to view its normalized performance chart and company details.
                </div>
              ) : loadingCompare ? (
                <div className="ta-loading-box">
                  <LoaderCircle className="spin" size={24} />
                  <span>Loading normalized comparison and individual company metrics…</span>
                </div>
              ) : error ? (
                <div className="alert error" style={{ marginTop: 12 }}>
                  <AlertCircle size={15} /> {error}
                </div>
              ) : (
                <>
                  {splitChart.points.length > 0 && (
                    <div className="ta-chart-box" style={{ height: 350, marginTop: 12 }}>
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={splitChart.points} margin={{ top: 26, right: 20, left: 6, bottom: 8 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                          <XAxis
                            dataKey="xPos"
                            type="number"
                            domain={[0, 100]}
                            ticks={splitChart.ticks}
                            tickFormatter={formatTimelineTick}
                            stroke="#7588a3"
                            fontSize={11}
                            tickLine={false}
                          />
                          <YAxis
                            stroke="#7588a3"
                            fontSize={11}
                            tickLine={false}
                            domain={['auto', 'auto']}
                            tickFormatter={(v) => `${Number(v - 100) >= 0 ? '+' : ''}${Number(v - 100).toFixed(0)}%`}
                          />
                          <ReferenceLine
                            y={100}
                            stroke="#4b5e7a"
                            strokeDasharray="3 3"
                            label={{ value: 'Start (0% / Base 100)', fill: '#7f93b0', fontSize: 10 }}
                          />
                          {splitChart.hasAnyForecast && (
                            <ReferenceArea x1={50} x2={100} fill="#e879f9" fillOpacity={0.07} />
                          )}
                          {splitChart.hasAnyForecast && (
                            <ReferenceLine
                              x={50}
                              stroke="#fbbf24"
                              strokeWidth={2}
                              strokeDasharray="4 4"
                              label={{ value: 'TODAY / PREDICTION STARTS', position: 'top', fill: '#fbbf24', fontSize: 10.5, fontWeight: 700 }}
                            />
                          )}
                          <Tooltip content={<WatchlistCompareTooltip seriesMeta={comparison.series} />} />
                          <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
                          {(comparison.series || []).map((s) => (
                            <Line
                              key={`${s.key}__actual`}
                              type="monotone"
                              dataKey={`${s.key}__actual`}
                              name={`${s.ticker} Actual (${s.currency || s.market})`}
                              stroke={s.color}
                              strokeWidth={2.2}
                              dot={false}
                              connectNulls
                            />
                          ))}
                          {(comparison.series || [])
                            .filter((s) => s.forecast_status === 'ready')
                            .map((s) => (
                              <Line
                                key={`${s.key}__forecast`}
                                type="monotone"
                                dataKey={`${s.key}__forecast`}
                                name={`${s.ticker} Est. (${s.forecast_horizon}d)`}
                                stroke={s.color}
                                strokeWidth={2.1}
                                strokeDasharray="5 4"
                                dot={false}
                                connectNulls
                              />
                            ))}
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  )}

                  {comparison?.errors?.length > 0 && (
                    <div className="alert info" style={{ marginTop: 10 }}>
                      <AlertCircle size={15} /> Unavailable series: {comparison.errors.map((e) => `${e.ticker} (${e.reason})`).join('; ')}
                    </div>
                  )}

                  {/* Selected Individual Company Details with Price Charts (Section 5) */}
                  {companyDetails.length > 0 && (
                    <div className="wl-details-section">
                      <div className="eyebrow" style={{ marginBottom: 10 }}>
                        SELECTED COMPANY DETAILS ({companyDetails.length})
                      </div>
                      <div className="wl-detail-cards-grid">
                        {companyDetails.map((co) => {
                          const fund = co.fundamental_metrics || {};
                          const tech = co.technical_indicators || {};
                          const res = co.latest_research;
                          const seriesMeta = (comparison?.series || []).find(
                            (s) => s.ticker === co.ticker && s.market === co.market
                          );
                          return (
                            <article key={`${co.ticker}-${co.market}`} className="wl-detail-card">
                              <div className="wdc-top">
                                <div>
                                  <h4>{co.company_name}</h4>
                                  <div className="wdc-badges">
                                    <span className="market-tag">{co.ticker}</span>
                                    <span className="event-type-tag">{co.exchange || co.market}</span>
                                    {co.sector && <span className="event-type-tag">{co.sector}</span>}
                                  </div>
                                </div>
                                <div className="wdc-price-col">
                                  <strong>
                                    {co.current_price != null
                                      ? `${co.currency || ''} ${Number(co.current_price).toLocaleString(undefined, { maximumFractionDigits: 2 })}`
                                      : 'Quote unavailable'}
                                  </strong>
                                  {co.change_percent != null && (
                                    <span className={co.change_percent >= 0 ? 'text-green' : 'text-red'}>
                                      {co.price_change != null ? `${co.price_change >= 0 ? '+' : ''}${Number(co.price_change).toFixed(2)} (` : ''}
                                      {co.change_percent >= 0 ? '+' : ''}
                                      {Number(co.change_percent).toFixed(2)}%
                                      {co.price_change != null ? ')' : ''}
                                    </span>
                                  )}
                                </div>
                              </div>

                              <MiniCompanyChart timeline={comparison?.timeline} seriesMeta={seriesMeta} />

                              {co.error ? (
                                <div className="alert error" style={{ marginTop: 8 }}>{co.error}</div>
                              ) : (
                                <>
                                  {co.description && (
                                    <p className="wdc-desc">{co.description.slice(0, 160)}{co.description.length > 160 ? '…' : ''}</p>
                                  )}
                                  <div className="wdc-metrics-grid">
                                    <div><span>Market Cap</span><strong>{fmtCompact(fund.market_cap, co.currency || '')}</strong></div>
                                    <div><span>P/E Ratio</span><strong>{fund.pe_ratio != null ? Number(fund.pe_ratio).toFixed(2) : '—'}</strong></div>
                                    <div><span>P/B Ratio</span><strong>{fund.pb_ratio != null ? Number(fund.pb_ratio).toFixed(2) : '—'}</strong></div>
                                    <div><span>Trend</span><strong>{tech.trend_direction || '—'}</strong></div>
                                    <div><span>RSI (14)</span><strong>{tech.rsi_14 != null ? `${Number(tech.rsi_14).toFixed(1)} (${tech.rsi_condition || ''})` : '—'}</strong></div>
                                    <div><span>SMA 20 / 50</span><strong>{tech.sma_20 != null ? `${Number(tech.sma_20).toFixed(1)} / ${tech.sma_50 != null ? Number(tech.sma_50).toFixed(1) : '—'}` : '—'}</strong></div>
                                  </div>
                                </>
                              )}

                              <div className="wdc-footer">
                                <Link to={`/stocks/${co.market}/${co.ticker}`} className="subtle-btn compact">
                                  Single Company View <ArrowUpRight size={12} />
                                </Link>
                                {res && (
                                  <Link to={`/research/${res.task_id}`} className="subtle-btn compact">
                                    Latest Research ({res.status.replace(/_/g, ' ')}) <ArrowUpRight size={12} />
                                  </Link>
                                )}
                              </div>
                            </article>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </section>
  );
}
