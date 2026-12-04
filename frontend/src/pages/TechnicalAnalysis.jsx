import { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Edit3,
  Eye,
  EyeOff,
  FolderPlus,
  HelpCircle,
  Info,
  LoaderCircle,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  Trash2,
  TrendingDown,
  TrendingUp,
  X,
} from 'lucide-react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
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
import { useSearchParams } from 'react-router-dom';
import api from '../services/api';

const PERIODS = ['1 Month', '3 Months', '6 Months', '1 Year', '5 Years'];
const MARKETS = ['NASDAQ', 'NYSE', 'NSE', 'BSE'];

const MANDATORY_DISCLAIMER =
  'Predicted values are machine-learning estimates based on historical data and are not guaranteed future stock prices. Actual market prices may differ significantly. Technical indicators describe historical market conditions and should not be treated as guaranteed predictions or financial advice.';

const formatPrice = (val, currency = '') => {
  if (val == null || isNaN(val)) return '—';
  return `${currency ? `${currency} ` : ''}${Number(val).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
};

function PriceForecastTooltip({ active, payload, currency, forecastPoints }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  const isForecast = row.segment === 'Predicted';
  const matchingForecast = forecastPoints?.find((f) => f.date === row.date);

  return (
    <div className="ta-tooltip">
      <div className="ta-tooltip-header">
        <strong>{row.formatted_date || row.date}</strong>
        <span className={`ta-seg-badge ${isForecast ? 'pred' : 'act'}`}>
          {isForecast ? 'Model-Based Forecast (Predicted)' : 'Actual Market Data'}
        </span>
      </div>
      {row.actual_price != null && (
        <div className="ta-tooltip-row">
          <span>Actual Adj. Price:</span>
          <strong>{formatPrice(row.actual_price, currency)}</strong>
        </div>
      )}
      {row.forecast_price != null && (isForecast || row.actual_price == null || matchingForecast) && (
        <div className="ta-tooltip-row">
          <span>Predicted Price:</span>
          <strong className="text-purple">{formatPrice(row.forecast_price, currency)}</strong>
        </div>
      )}
      {matchingForecast && (
        <>
          <div className="ta-tooltip-row">
            <span>Predicted Daily Change:</span>
            <span className={matchingForecast.predicted_daily_change_percent >= 0 ? 'text-green' : 'text-red'}>
              {matchingForecast.predicted_daily_change_percent >= 0 ? '+' : ''}
              {Number(matchingForecast.predicted_daily_change_percent).toFixed(2)}%
            </span>
          </div>
          <div className="ta-tooltip-row">
            <span>Cumulative Change:</span>
            <span className={matchingForecast.cumulative_change_percent >= 0 ? 'text-green' : 'text-red'}>
              {matchingForecast.cumulative_change_percent >= 0 ? '+' : ''}
              {Number(matchingForecast.cumulative_change_percent).toFixed(2)}%
            </span>
          </div>
        </>
      )}
    </div>
  );
}

function IndicatorTooltip({ active, payload, valueSuffix = '', currency = '' }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  const isEst = row.segment === 'Predicted';
  return (
    <div className="ta-tooltip">
      <div className="ta-tooltip-header">
        <strong>{row.formatted_date || row.date}</strong>
        <span className={`ta-seg-badge ${isEst ? 'pred' : 'act'}`}>
          {isEst ? 'Estimated Indicator Outlook' : 'Historical Indicator'}
        </span>
      </div>
      {payload
        .filter((p) => p.value != null && !isNaN(p.value))
        .map((entry) => (
          <div className="ta-tooltip-row" key={entry.dataKey}>
            <span style={{ color: entry.color }}>{entry.name}:</span>
            <strong>
              {currency ? `${currency} ` : ''}
              {Number(entry.value).toFixed(2)}
              {valueSuffix}
            </strong>
          </div>
        ))}
    </div>
  );
}

function ComparisonTooltip({ active, payload, seriesMeta }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  return (
    <div className="ta-tooltip">
      <div className="ta-tooltip-header">
        <strong>{row.formatted_date || row.date}</strong>
        <span className="ta-seg-badge act">Normalized Index (Base = 100)</span>
      </div>
      {payload
        .filter((p) => p.value != null && !isNaN(p.value))
        .map((entry) => {
          const isPred = String(entry.dataKey).endsWith('__forecast');
          const keyId = String(entry.dataKey).replace(/__(actual|forecast)$/, '');
          const meta = seriesMeta?.find((m) => m.key === keyId);
          const rawVal = isPred ? row[`${keyId}__raw_forecast`] : row[`${keyId}__raw_actual`];
          return (
            <div className="ta-tooltip-row" key={entry.dataKey}>
              <span style={{ color: entry.color }}>
                {meta?.ticker || keyId} ({isPred ? 'Predicted' : 'Actual'}):
              </span>
              <strong>
                {Number(entry.value).toFixed(2)}
                {rawVal != null ? ` (${meta?.currency || ''} ${Number(rawVal).toFixed(2)})` : ''}
              </strong>
            </div>
          );
        })}
    </div>
  );
}

export default function TechnicalAnalysis() {
  const [searchParams, setSearchParams] = useSearchParams();

  // Watchlist state
  const [watchlists, setWatchlists] = useState([]);
  const [activeWatchlistId, setActiveWatchlistId] = useState(searchParams.get('watchlist') || '');
  const [loadingWatchlists, setLoadingWatchlists] = useState(true);
  const [wlMessage, setWlMessage] = useState('');
  const [wlError, setWlError] = useState('');

  // Create / rename / delete watchlist controls
  const [showCreateWl, setShowCreateWl] = useState(false);
  const [newWlName, setNewWlName] = useState('');
  const [renamingWl, setRenamingWl] = useState(false);
  const [renameValue, setRenameValue] = useState('');
  const [confirmDeleteWl, setConfirmDeleteWl] = useState(false);

  // Add company to active watchlist
  const [showAddCompany, setShowAddCompany] = useState(false);
  const [companyQuery, setCompanyQuery] = useState('');
  const [companyMarket, setCompanyMarket] = useState('NASDAQ');
  const [companyResults, setCompanyResults] = useState([]);
  const [searchingCompanies, setSearchingCompanies] = useState(false);

  // Direct standalone stock lookup (works without watchlist requirement)
  const [customTicker, setCustomTicker] = useState('');
  const [customMarket, setCustomMarket] = useState('NASDAQ');

  // Selected company & period
  const [selectedStock, setSelectedStock] = useState(() => {
    const t = searchParams.get('ticker');
    const m = searchParams.get('market');
    return t && m ? { ticker: t.toUpperCase(), market: m.toUpperCase(), company_name: t.toUpperCase() } : null;
  });
  const [period, setPeriod] = useState('1 Year');

  // Visibility controls for multi-company comparison (client-side ONLY — never edits saved watchlists)
  const [hiddenKeys, setHiddenKeys] = useState({});
  const [showComparisonPanel, setShowComparisonPanel] = useState(false);

  // Technical analysis data
  const [analysis, setAnalysis] = useState(null);
  const [loadingAnalysis, setLoadingAnalysis] = useState(false);
  const [analysisError, setAnalysisError] = useState('');

  // Multi-company comparison data
  const [comparison, setComparison] = useState(null);
  const [loadingComparison, setLoadingComparison] = useState(false);
  const [comparisonError, setComparisonError] = useState('');

  // MA overlay toggles
  const [maVisible, setMaVisible] = useState({
    sma20: true,
    sma50: true,
    sma200: true,
    ema12: false,
    ema26: false,
  });

  const activeWatchlist = useMemo(
    () => watchlists.find((w) => w.id === activeWatchlistId) || watchlists[0] || null,
    [watchlists, activeWatchlistId]
  );

  const watchlistCompanies = activeWatchlist?.items || [];

  // Load watchlists on mount
  const fetchWatchlists = async (preferWlId = '') => {
    setLoadingWatchlists(true);
    try {
      const [{ data: wlData }, { data: prefData }] = await Promise.all([
        api.get('/watchlists'),
        api.get('/preferences').catch(() => ({ data: { default_market: 'NASDAQ', default_analysis_period: '1 Year' } })),
      ]);
      setWatchlists(wlData || []);
      if (prefData?.default_market) {
        setCompanyMarket(prefData.default_market);
        setCustomMarket(prefData.default_market);
      }

      const targetId =
        (preferWlId && wlData?.find((w) => w.id === preferWlId)?.id) ||
        (activeWatchlistId && wlData?.find((w) => w.id === activeWatchlistId)?.id) ||
        wlData?.[0]?.id ||
        '';
      setActiveWatchlistId(targetId);

      // Select initial company if none set via URL
      if (!selectedStock && targetId) {
        const wl = wlData.find((w) => w.id === targetId);
        if (wl?.items?.length) {
          setSelectedStock(wl.items[0]);
        }
      }
    } catch (err) {
      setWlError(err.response?.data?.detail || 'Unable to load watchlists.');
    } finally {
      setLoadingWatchlists(false);
    }
  };

  useEffect(() => {
    fetchWatchlists(searchParams.get('watchlist') || '');
  }, []);

  // Switch active watchlist
  const handleSelectWatchlist = (newId) => {
    setActiveWatchlistId(newId);
    setConfirmDeleteWl(false);
    setRenamingWl(false);
    setHiddenKeys({});
    const wl = watchlists.find((w) => w.id === newId);
    if (wl?.items?.length) {
      setSelectedStock(wl.items[0]);
    }
  };

  // Load individual technical analysis when selectedStock or period changes
  const fetchTechnicalAnalysis = async () => {
    if (!selectedStock?.ticker || !selectedStock?.market) return;
    setLoadingAnalysis(true);
    setAnalysisError('');
    try {
      const { data } = await api.get('/technical/analyze', {
        params: {
          ticker: selectedStock.ticker,
          market: selectedStock.market,
          period,
        },
      });
      setAnalysis(data);
    } catch (err) {
      setAnalysis(null);
      setAnalysisError(err.response?.data?.detail || 'Unable to load technical analysis for this stock.');
    } finally {
      setLoadingAnalysis(false);
    }
  };

  useEffect(() => {
    if (selectedStock) {
      fetchTechnicalAnalysis();
    }
  }, [selectedStock?.ticker, selectedStock?.market, period]);

  // Load normalized comparison whenever active watchlist items (or period) change
  const fetchComparison = async () => {
    if (!activeWatchlist || watchlistCompanies.length < 2) {
      setComparison(null);
      setComparisonError('');
      return;
    }
    setLoadingComparison(true);
    setComparisonError('');
    try {
      const { data } = await api.post('/technical/compare', {
        watchlist_id: activeWatchlist.id,
        period,
      });
      setComparison(data);
    } catch (err) {
      setComparison(null);
      setComparisonError(err.response?.data?.detail || 'Unable to generate multi-company comparison.');
    } finally {
      setLoadingComparison(false);
    }
  };

  useEffect(() => {
    if (activeWatchlist && watchlistCompanies.length >= 2) {
      fetchComparison();
    } else {
      setComparison(null);
    }
  }, [activeWatchlist?.id, watchlistCompanies.length, period]);

  // Watchlist CRUD handlers
  const handleCreateWatchlist = async (e) => {
    e.preventDefault();
    if (!newWlName.trim()) return;
    setWlError('');
    setWlMessage('');
    try {
      const { data } = await api.post('/watchlists', { name: newWlName.trim() });
      setWatchlists((prev) => [...prev, data]);
      setActiveWatchlistId(data.id);
      setNewWlName('');
      setShowCreateWl(false);
      setWlMessage(`Created watchlist "${data.name}".`);
    } catch (err) {
      setWlError(err.response?.data?.detail || 'Could not create watchlist.');
    }
  };

  const handleRenameWatchlist = async (e) => {
    e.preventDefault();
    if (!renameValue.trim() || !activeWatchlist) return;
    setWlError('');
    setWlMessage('');
    try {
      const { data } = await api.put(`/watchlists/${activeWatchlist.id}`, { name: renameValue.trim() });
      setWatchlists((prev) => prev.map((w) => (w.id === activeWatchlist.id ? data : w)));
      setRenamingWl(false);
      setWlMessage(`Renamed watchlist to "${data.name}".`);
    } catch (err) {
      setWlError(err.response?.data?.detail || 'Could not rename watchlist.');
    }
  };

  const handleDeleteWatchlist = async () => {
    if (!activeWatchlist) return;
    setWlError('');
    setWlMessage('');
    try {
      const deletedName = activeWatchlist.name;
      await api.delete(`/watchlists/${activeWatchlist.id}`);
      const remaining = watchlists.filter((w) => w.id !== activeWatchlist.id);
      setWatchlists(remaining);
      setConfirmDeleteWl(false);
      setActiveWatchlistId(remaining[0]?.id || '');
      if (remaining[0]?.items?.length) {
        setSelectedStock(remaining[0].items[0]);
      }
      setWlMessage(`Deleted watchlist "${deletedName}".`);
    } catch (err) {
      setWlError(err.response?.data?.detail || 'Could not delete watchlist.');
    }
  };

  const handleSearchCompanyToAdd = async (e) => {
    e.preventDefault();
    if (!companyQuery.trim()) return;
    setSearchingCompanies(true);
    setWlError('');
    try {
      const { data } = await api.get('/stocks/search', {
        params: { q: companyQuery.trim(), market: companyMarket },
      });
      setCompanyResults((data.results || []).slice(0, 6));
    } catch (err) {
      setWlError(err.response?.data?.detail || 'Stock search failed.');
    } finally {
      setSearchingCompanies(false);
    }
  };

  const handleAddCompany = async (item) => {
    if (!activeWatchlist) return;
    setWlError('');
    setWlMessage('');
    try {
      const { data } = await api.post(`/watchlists/${activeWatchlist.id}/stocks`, {
        ticker: item.ticker,
        company_name: item.company_name,
        market: item.market,
        provider_symbol: item.provider_symbol,
      });
      setWatchlists((prev) =>
        prev.map((w) =>
          w.id === activeWatchlist.id
            ? { ...w, stock_count: w.stock_count + 1, items: [data, ...(w.items || [])] }
            : w
        )
      );
      setSelectedStock(data);
      setWlMessage(`Added ${item.ticker} (${item.market}) to "${activeWatchlist.name}".`);
    } catch (err) {
      setWlError(err.response?.data?.detail || 'Could not add company.');
    }
  };

  const handleRemoveCompany = async (stockItem) => {
    if (!activeWatchlist) return;
    setWlError('');
    setWlMessage('');
    try {
      await api.delete(`/watchlists/${activeWatchlist.id}/stocks/${stockItem.id}`);
      const nextItems = (activeWatchlist.items || []).filter((s) => s.id !== stockItem.id);
      setWatchlists((prev) =>
        prev.map((w) =>
          w.id === activeWatchlist.id
            ? { ...w, stock_count: nextItems.length, items: nextItems }
            : w
        )
      );
      if (selectedStock?.ticker === stockItem.ticker && selectedStock?.market === stockItem.market) {
        setSelectedStock(nextItems[0] || null);
      }
      setWlMessage(`Removed ${stockItem.ticker} from "${activeWatchlist.name}".`);
    } catch (err) {
      setWlError(err.response?.data?.detail || 'Could not remove company.');
    }
  };

  const handleCustomAnalyze = (e) => {
    e.preventDefault();
    const clean = customTicker.trim().toUpperCase();
    if (!clean) return;
    setSelectedStock({ ticker: clean, market: customMarket, company_name: clean });
    setSearchParams({ ticker: clean, market: customMarket });
  };

  const toggleCompanyVisibility = (keyId) => {
    // Only controls graph visibility; never alters watchlist membership!
    setHiddenKeys((prev) => ({ ...prev, [keyId]: !prev[keyId] }));
  };

  const meta = analysis?.meta;
  const forecast = analysis?.forecast;
  const vol = analysis?.volatility;
  const signals = analysis?.technical_signals;
  const latestInd = analysis?.latest_indicators;
  const rawChartData = analysis?.combined_chart || [];
  const hasForecastOnMainChart = forecast?.status === 'ready' && (forecast?.points?.length || 0) > 0;
  const chartData = (() => {
    if (!hasForecastOnMainChart || !rawChartData.length) return rawChartData;
    const actualPts = rawChartData.filter((d) => !d.is_forecast && d.actual_price != null);
    const futurePts = rawChartData.filter((d) => d.is_forecast && d.forecast_price != null);
    if (!actualPts.length || !futurePts.length) return rawChartData;
    const out = actualPts.map((pt, i) => {
      const xPos = actualPts.length === 1 ? 50 : (i / (actualPts.length - 1)) * 50;
      const isJoin = i === actualPts.length - 1;
      return {
        ...pt,
        xPos: Number(xPos.toFixed(3)),
        forecast_price: isJoin ? pt.actual_price : null,
      };
    });
    futurePts.forEach((fp, j) => {
      const xPos = 50 + ((j + 1) / futurePts.length) * 50;
      out.push({
        ...fp,
        xPos: Number(xPos.toFixed(3)),
        actual_price: null,
      });
    });
    return out;
  })();
  const mainChartLabelMap = Object.fromEntries(chartData.map((d) => [d.xPos, d.formatted_date]));

  const lastActualFormatted = meta?.latest_trading_date_formatted || null;
  const finalForecastFormatted =
    forecast?.status === 'ready' && forecast?.points?.length
      ? forecast.points[forecast.points.length - 1].formatted_date
      : null;

  const currency = meta?.currency || '';

  return (
    <div className="ta-page">
      {/* =======================================================================
          A. PAGE HEADER
         ======================================================================= */}
      <div className="page-heading ta-header">
        <div>
          <div className="eyebrow">MODULE 4 · TECHNICAL ANALYSIS AGENT</div>
          <h1>Technical Analysis</h1>
          <p>Understand historical market trends and explore model-based future price estimates.</p>
        </div>

        <form className="ta-quick-lookup" onSubmit={handleCustomAnalyze}>
          <input
            type="text"
            placeholder="Analyze any ticker (e.g. AAPL, INFY)"
            value={customTicker}
            onChange={(e) => setCustomTicker(e.target.value)}
            maxLength={24}
          />
          <select value={customMarket} onChange={(e) => setCustomMarket(e.target.value)}>
            {MARKETS.map((m) => (
              <option key={m} value={m}>{m}</option>
            ))}
          </select>
          <button className="primary-btn compact" disabled={!customTicker.trim()}>
            <Search size={14} /> Analyze
          </button>
        </form>
      </div>

      {/* =======================================================================
          B. WATCHLIST AREA
         ======================================================================= */}
      <section className="surface-card ta-watchlist-bar">
        <div className="ta-wl-top-row">
          <div className="ta-wl-selector-group">
            <label htmlFor="ta-watchlist-select">Active Watchlist:</label>
            {loadingWatchlists ? (
              <span className="muted-caption">Loading watchlists…</span>
            ) : watchlists.length === 0 ? (
              <span className="muted-caption">No watchlists yet</span>
            ) : (
              <select
                id="ta-watchlist-select"
                value={activeWatchlist?.id || ''}
                onChange={(e) => handleSelectWatchlist(e.target.value)}
              >
                {watchlists.map((wl) => (
                  <option key={wl.id} value={wl.id}>
                    {wl.name} ({wl.stock_count})
                  </option>
                ))}
              </select>
            )}

            <button
              type="button"
              className="subtle-btn compact"
              onClick={() => {
                setShowCreateWl((v) => !v);
                setRenamingWl(false);
                setConfirmDeleteWl(false);
              }}
            >
              <FolderPlus size={14} /> Create Watchlist
            </button>

            {activeWatchlist && (
              <>
                <button
                  type="button"
                  className="subtle-btn compact"
                  onClick={() => {
                    setRenamingWl((v) => !v);
                    setRenameValue(activeWatchlist.name);
                    setShowCreateWl(false);
                  }}
                >
                  <Edit3 size={14} /> Rename
                </button>
                <button
                  type="button"
                  className="subtle-btn compact danger-outline"
                  onClick={() => setConfirmDeleteWl((v) => !v)}
                >
                  <Trash2 size={14} /> Delete
                </button>
                <button
                  type="button"
                  className="primary-btn compact"
                  onClick={() => setShowAddCompany((v) => !v)}
                >
                  <Plus size={14} /> Add Company
                </button>
              </>
            )}
          </div>

          <div className="period-pills-wrap" role="group" aria-label="Historical period">
            {PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                className={`period-pill ${period === p ? 'active' : ''}`}
                onClick={() => setPeriod(p)}
              >
                {p}
              </button>
            ))}
          </div>
        </div>

        {wlError && <div className="alert error">{wlError}</div>}
        {wlMessage && <div className="alert success">{wlMessage}</div>}

        {/* Create Watchlist Inline */}
        {showCreateWl && (
          <form className="ta-wl-subform" onSubmit={handleCreateWatchlist}>
            <input
              type="text"
              placeholder="New watchlist name (e.g. Technology Stocks, Indian Stocks)…"
              value={newWlName}
              onChange={(e) => setNewWlName(e.target.value)}
              maxLength={100}
              required
            />
            <button className="primary-btn compact">Create</button>
            <button type="button" className="subtle-btn compact" onClick={() => setShowCreateWl(false)}>
              Cancel
            </button>
          </form>
        )}

        {/* Rename Watchlist Inline */}
        {renamingWl && activeWatchlist && (
          <form className="ta-wl-subform" onSubmit={handleRenameWatchlist}>
            <input
              type="text"
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              maxLength={100}
              required
            />
            <button className="primary-btn compact">Save Name</button>
            <button type="button" className="subtle-btn compact" onClick={() => setRenamingWl(false)}>
              Cancel
            </button>
          </form>
        )}

        {/* Delete Confirmation */}
        {confirmDeleteWl && activeWatchlist && (
          <div className="alert error ta-confirm-strip">
            <span>
              Delete watchlist <strong>{activeWatchlist.name}</strong> and its {watchlistCompanies.length} stocks?
            </span>
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                type="button"
                className="primary-btn compact"
                style={{ background: '#dc2626' }}
                onClick={handleDeleteWatchlist}
              >
                Confirm Delete
              </button>
              <button type="button" className="subtle-btn compact" onClick={() => setConfirmDeleteWl(false)}>
                Cancel
              </button>
            </div>
          </div>
        )}

        {/* Add Company Search Strip */}
        {showAddCompany && activeWatchlist && (
          <div className="ta-add-company-box">
            <form className="ta-wl-subform" onSubmit={handleSearchCompanyToAdd}>
              <input
                type="text"
                placeholder="Search company or ticker to add (e.g. MSFT, RELIANCE, AAPL)…"
                value={companyQuery}
                onChange={(e) => setCompanyQuery(e.target.value)}
              />
              <select value={companyMarket} onChange={(e) => setCompanyMarket(e.target.value)}>
                {MARKETS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
              <button className="primary-btn compact" disabled={searchingCompanies || !companyQuery.trim()}>
                {searchingCompanies ? <LoaderCircle className="spin" size={14} /> : <Search size={14} />} Search
              </button>
              <button type="button" className="subtle-btn compact" onClick={() => setShowAddCompany(false)}>
                Close
              </button>
            </form>
            {companyResults.length > 0 && (
              <div className="wl-quick-results">
                {companyResults.map((res) => {
                  const alreadySaved = watchlistCompanies.some(
                    (c) => c.ticker === res.ticker && c.market === res.market
                  );
                  return (
                    <div className="wl-quick-chip" key={`${res.ticker}-${res.market}`}>
                      <div>
                        <strong>{res.ticker}</strong> <span className="market-tag">{res.market}</span>
                        <small>{res.company_name}</small>
                      </div>
                      <button
                        type="button"
                        className={alreadySaved ? 'subtle-btn compact' : 'primary-btn compact'}
                        disabled={alreadySaved}
                        onClick={() => handleAddCompany(res)}
                      >
                        {alreadySaved ? 'Saved' : <><Plus size={13} /> Add</>}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* Companies inside Selected Watchlist */}
        <div className="ta-wl-companies-row">
          {watchlistCompanies.length === 0 ? (
            <p className="muted-caption">
              {activeWatchlist
                ? `No companies in "${activeWatchlist.name}" yet. Click "Add Company" or analyze any ticker above.`
                : 'Create a watchlist or use the ticker box above to analyze any listed stock.'}
            </p>
          ) : (
            watchlistCompanies.map((item) => {
              const isSelected =
                selectedStock?.ticker === item.ticker && selectedStock?.market === item.market;
              const compKey = `${item.ticker}_${item.market}`;
              const isHidden = !!hiddenKeys[compKey];
              return (
                <div
                  key={item.id}
                  className={`ta-company-chip ${isSelected ? 'selected' : ''}`}
                >
                  <button
                    type="button"
                    className="ta-chip-select"
                    onClick={() => setSelectedStock(item)}
                    title={`Inspect technical analysis for ${item.company_name}`}
                  >
                    <strong>{item.ticker}</strong>
                    <span className="chip-mkt">{item.market}</span>
                  </button>
                  {watchlistCompanies.length >= 2 && (
                    <button
                      type="button"
                      className={`ta-chip-icon ${isHidden ? 'off' : ''}`}
                      onClick={() => toggleCompanyVisibility(compKey)}
                      title={isHidden ? 'Show in comparison graph' : 'Hide from comparison graph (keeps in watchlist)'}
                    >
                      {isHidden ? <EyeOff size={13} /> : <Eye size={13} />}
                    </button>
                  )}
                  <button
                    type="button"
                    className="ta-chip-icon remove"
                    onClick={() => handleRemoveCompany(item)}
                    title={`Remove ${item.ticker} from watchlist`}
                  >
                    <X size={13} />
                  </button>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* =======================================================================
          C. MULTI-COMPANY NORMALIZED WATCHLIST COMPARISON (Baseline = 100)
         ======================================================================= */}
      {showComparisonPanel && watchlistCompanies.length >= 2 && (
        <section id="wl-compare-section" className="surface-card ta-section-card">
          <div className="ta-section-head">
            <div>
              <div className="eyebrow">WATCHLIST COMPARISON · NORMALIZED INDEX (BASELINE = 100)</div>
              <h2>Multi-Company Price & Forecast Comparison</h2>
              <p>
                Comparing performance across {activeWatchlist?.name} on a currency-neutral Baseline = 100 index.
                Solid lines represent actual trading history up to each company&apos;s own latest trading date; dashed lines show model-based forecasts.
              </p>
            </div>
            <button
              type="button"
              className="subtle-btn compact"
              onClick={() => setShowComparisonPanel(false)}
            >
              Back to Single-Company View
            </button>
          </div>

          {showComparisonPanel && (
            <>
              {/* Graph visibility toggles (strictly visual, never alters watchlist) */}
              {comparison?.series?.length > 0 && (
                <div className="ta-visibility-bar">
                  <span className="muted-caption">Graph visibility:</span>
                  {comparison.series.map((s) => {
                    const isHidden = !!hiddenKeys[s.key];
                    return (
                      <button
                        key={s.key}
                        type="button"
                        className={`ta-vis-toggle ${isHidden ? 'hidden' : 'visible'}`}
                        onClick={() => toggleCompanyVisibility(s.key)}
                        style={{ borderColor: isHidden ? '#2b3950' : s.color }}
                      >
                        <span className="dot" style={{ background: isHidden ? '#53627a' : s.color }} />
                        <span>{s.ticker} ({s.market})</span>
                        {isHidden ? <EyeOff size={12} /> : <Eye size={12} />}
                      </button>
                    );
                  })}
                </div>
              )}

              {loadingComparison ? (
                <div className="ta-loading-box">
                  <LoaderCircle className="spin" size={24} />
                  <span>Computing normalized comparison and individual ML forecasts…</span>
                </div>
              ) : comparisonError ? (
                <div className="alert error">
                  <AlertCircle size={15} /> {comparisonError}
                </div>
              ) : comparison?.timeline?.length > 0 ? (
                <>
                  <div className="ta-chart-box" style={{ height: 320 }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={comparison.timeline} margin={{ top: 12, right: 16, left: 4, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                        <XAxis
                          dataKey="formatted_date"
                          stroke="#6c7f99"
                          fontSize={11}
                          minTickGap={38}
                          tickLine={false}
                        />
                        <YAxis
                          stroke="#6c7f99"
                          fontSize={11}
                          tickLine={false}
                          domain={['auto', 'auto']}
                          tickFormatter={(v) => Number(v).toFixed(0)}
                        />
                        <ReferenceLine y={100} stroke="#4b5e7a" strokeDasharray="3 3" label={{ value: 'Base 100', fill: '#7f93b0', fontSize: 10 }} />
                        <Tooltip content={<ComparisonTooltip seriesMeta={comparison.series} />} />
                        <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
                        {comparison.series
                          .filter((s) => !hiddenKeys[s.key])
                          .map((s) => (
                            <Line
                              key={`${s.key}__actual`}
                              type="monotone"
                              dataKey={`${s.key}__actual`}
                              name={`${s.ticker} Actual (${s.currency || s.market})`}
                              stroke={s.color}
                              strokeWidth={2.2}
                              dot={false}
                              connectNulls={false}
                            />
                          ))}
                        {comparison.series
                          .filter((s) => !hiddenKeys[s.key] && s.forecast_status === 'ready')
                          .map((s) => (
                            <Line
                              key={`${s.key}__forecast`}
                              type="monotone"
                              dataKey={`${s.key}__forecast`}
                              name={`${s.ticker} Predicted (${s.forecast_horizon}d)`}
                              stroke={s.color}
                              strokeWidth={2.2}
                              strokeDasharray="6 4"
                              dot={false}
                              connectNulls={false}
                            />
                          ))}
                      </LineChart>
                    </ResponsiveContainer>
                  </div>

                  {/* Per-company latest trading date & boundary pills */}
                  <div className="ta-boundary-list">
                    {comparison.series
                      .filter((s) => !hiddenKeys[s.key])
                      .map((s) => (
                        <div className="ta-boundary-pill" key={s.key}>
                          <span className="dot" style={{ background: s.color }} />
                          <strong>{s.ticker}</strong>
                          <span>Last Actual: {s.latest_trading_date_formatted}</span>
                          <span>Index: {s.latest_index}</span>
                          {s.final_predicted_index && (
                            <span className="pred-tag">Est. {s.forecast_horizon}d End Index: {s.final_predicted_index}</span>
                          )}
                        </div>
                      ))}
                  </div>
                </>
              ) : null}
            </>
          )}
        </section>
      )}

      {/* =======================================================================
          INDIVIDUAL SELECTED COMPANY ANALYSIS (SECTIONS D – H)
         ======================================================================= */}
      {!selectedStock ? (
        <section className="surface-card ta-empty-state">
          <div className="empty-icon"><Activity size={26} /></div>
          <h3>Select or search a stock to begin technical analysis</h3>
          <p>Choose a company from your watchlist above or enter any NSE, BSE, NASDAQ, or NYSE ticker symbol in the top-right box.</p>
        </section>
      ) : loadingAnalysis ? (
        <section className="surface-card ta-loading-box">
          <LoaderCircle className="spin" size={28} />
          <div>
            <strong>Running Technical Analysis Agent for {selectedStock.ticker} ({selectedStock.market})…</strong>
            <p className="muted-caption">Fetching historical Adjusted Close data, computing indicators, evaluating volatility regime, and executing Extra Trees recursive forecasting.</p>
          </div>
        </section>
      ) : analysisError ? (
        <section className="surface-card ta-error-card">
          <AlertCircle size={20} className="text-red" />
          <div>
            <strong>Unable to analyze {selectedStock.ticker} ({selectedStock.market})</strong>
            <p>{analysisError}</p>
          </div>
          <button className="subtle-btn compact" onClick={fetchTechnicalAnalysis}>
            <RefreshCw size={14} /> Retry
          </button>
        </section>
      ) : analysis && (
        <>
          {/* Selected Company Banner */}
          <section className="surface-card ta-company-banner">
            <div className="ta-banner-left">
              <div className="ticker-avatar large">{meta.ticker.slice(0, 2)}</div>
              <div>
                <div className="hero-meta-row">
                  <span className="market-tag">{meta.market}</span>
                  {currency && <span className="currency-pill">{currency}</span>}
                  <span className="exchange-pill">Price Basis: {meta.price_basis}</span>
                </div>
                <h2>{meta.company_name} ({meta.ticker})</h2>
                <p className="muted-caption">
                  Latest Available Trading Date: <strong>{meta.latest_trading_date_formatted}</strong> ({meta.latest_trading_date}) · {meta.displayed_trading_days} displayed sessions ({meta.total_fetched_trading_days} total fetched)
                </p>
              </div>
            </div>
            <div className="ta-banner-right">
              <button
                type="button"
                className={showComparisonPanel ? 'primary-btn compact' : 'subtle-btn compact'}
                onClick={() => setShowComparisonPanel((v) => !v)}
              >
                {showComparisonPanel ? 'Single-Company View' : 'View Watchlist'}
              </button>
              <div className="ta-price-block">
                <span className="muted-caption">Latest Actual {meta.price_basis}</span>
                <strong>{formatPrice(meta.latest_actual_price, currency)}</strong>
              </div>
              {signals && (
                <div className={`ta-trend-badge ${signals.overall_trend.toLowerCase().replace(/\s+/g, '-')}`}>
                  {signals.overall_trend === 'Upward Trend' && <TrendingUp size={16} />}
                  {signals.overall_trend === 'Downward Trend' && <TrendingDown size={16} />}
                  {signals.overall_trend === 'Mixed Signals' && <Activity size={16} />}
                  <span>
                    {signals.trend_direction ||
                      (signals.overall_trend === 'Upward Trend'
                        ? 'Upward trend'
                        : signals.overall_trend === 'Downward Trend'
                        ? 'Downward trend'
                        : 'Sideways trend')}
                  </span>
                </div>
              )}
            </div>
          </section>

          {meta.provider_note && (
            <div className="alert info">
              <Info size={15} /> {meta.provider_note}
            </div>
          )}

          {/* ===================================================================
              D. MAIN PRICE GRAPH — ACTUAL PRICE + FUTURE PREDICTION
             =================================================================== */}
          <section className="surface-card ta-main-chart-card">
            <div className="ta-section-head">
              <div>
                <div className="eyebrow">ACTUAL HISTORY & ML FORECAST</div>
                <h2>Adjusted Close Price & Recursive Daily Forecast</h2>
                <p>
                  Solid line shows actual {meta.price_basis} up to <strong>{meta.latest_trading_date_formatted}</strong>.
                  Dashed purple line inside the shaded zone shows individual daily model estimates.
                </p>
              </div>
              <div className="ta-legend-pills">
                <span className="lg-pill actual"><i /> Actual Price (Solid)</span>
                <span className="lg-pill pred"><i /> Model-Based Forecast (Dashed)</span>
              </div>
            </div>

            {forecast?.status !== 'ready' && (
              <div className="alert info">
                <AlertTriangle size={15} />{' '}
                <strong>Forecast Notice:</strong> {forecast?.message || 'ML forecast unavailable for this ticker.'}
              </div>
            )}

            <div className="ta-chart-box" style={{ height: 370 }}>
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData} margin={{ top: 24, right: 20, left: 6, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                  {hasForecastOnMainChart ? (
                    <XAxis
                      dataKey="xPos"
                      type="number"
                      domain={[0, 100]}
                      ticks={[0, 25, 50, 75, 100]}
                      stroke="#6c7f99"
                      fontSize={11}
                      tickLine={false}
                      tickFormatter={(val) => {
                        if (Math.abs(val - 50) < 1 && lastActualFormatted) return lastActualFormatted;
                        if (mainChartLabelMap[val]) return mainChartLabelMap[val];
                        let best = null;
                        let bestDist = Infinity;
                        for (const pt of chartData) {
                          const d = Math.abs((pt.xPos ?? 0) - val);
                          if (d < bestDist) {
                            bestDist = d;
                            best = pt;
                          }
                        }
                        return best?.formatted_date || '';
                      }}
                    />
                  ) : (
                    <XAxis
                      dataKey="formatted_date"
                      stroke="#6c7f99"
                      fontSize={11}
                      minTickGap={40}
                      tickLine={false}
                    />
                  )}
                  <YAxis
                    stroke="#6c7f99"
                    fontSize={11}
                    tickLine={false}
                    domain={['auto', 'auto']}
                    tickFormatter={(v) => `${Number(v).toLocaleString(undefined, { maximumFractionDigits: 1 })}`}
                  />
                  <Tooltip
                    content={
                      <PriceForecastTooltip
                        currency={currency}
                        forecastPoints={forecast?.points}
                      />
                    }
                  />
                  <Legend wrapperStyle={{ fontSize: 12, paddingTop: 6 }} />
                  {hasForecastOnMainChart ? (
                    <ReferenceArea x1={50} x2={100} fill="#8c78ff" fillOpacity={0.1} />
                  ) : (
                    lastActualFormatted && finalForecastFormatted && (
                      <ReferenceArea
                        x1={lastActualFormatted}
                        x2={finalForecastFormatted}
                        fill="#8c78ff"
                        fillOpacity={0.1}
                      />
                    )
                  )}
                  {(hasForecastOnMainChart || lastActualFormatted) && (
                    <ReferenceLine
                      x={hasForecastOnMainChart ? 50 : lastActualFormatted}
                      stroke="#f59e0b"
                      strokeWidth={1.8}
                      strokeDasharray="4 4"
                      label={{
                        value: 'TODAY / PREDICTION STARTS',
                        position: 'top',
                        fill: '#fbbf24',
                        fontSize: 10.5,
                        fontWeight: 700,
                      }}
                    />
                  )}
                  <Line
                    type="monotone"
                    dataKey="actual_price"
                    name={`Actual Price (${currency || meta.market})`}
                    stroke="#8c78ff"
                    strokeWidth={2.5}
                    dot={chartData.length <= 8 ? { r: 3, fill: '#8c78ff' } : false}
                    connectNulls={false}
                  />
                  {forecast?.status === 'ready' && (
                    <Line
                      type="monotone"
                      dataKey="forecast_price"
                      name={`Predicted Price (${forecast.horizon}d Model Estimate)`}
                      stroke="#d8b4fe"
                      strokeWidth={2.5}
                      strokeDasharray="6 4"
                      dot={{ r: 2.5, fill: '#d8b4fe' }}
                      connectNulls={false}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            {analysis?.graph_explanations?.price_trend && (
              <div className="ta-graph-explain-box">
                <strong>Price Trend Insight:</strong>{' '}
                <span>{analysis.graph_explanations.price_trend.represents} </span>
                <span className="explain-highlight">{analysis.graph_explanations.price_trend.current_insight}</span>
              </div>
            )}

            {/* Section 12 Mandatory Visible Disclaimer */}
            <div className="ta-disclaimer-box" role="note">
              <ShieldAlert size={16} />
              <span>{MANDATORY_DISCLAIMER}</span>
            </div>
          </section>

          {/* ===================================================================
              E. FORECAST SUMMARY STRIP
             =================================================================== */}
          <section className="surface-card ta-section-card">
            <div className="ta-section-head">
              <div>
                <div className="eyebrow">MODEL-BASED FORECAST SUMMARY</div>
                <h2>Volatility Classification & Forecast Horizon</h2>
              </div>
              {vol?.classification && (
                <span className={`ta-stability-pill ${vol.is_stable ? 'stable' : 'unstable'}`}>
                  {vol.classification}
                </span>
              )}
            </div>

            <div className="ta-summary-grid">
              <div className="ta-summary-cell">
                <span className="cell-label">Latest Actual Price</span>
                <strong>{formatPrice(meta.latest_actual_price, currency)}</strong>
                <small>As of {meta.latest_trading_date_formatted}</small>
              </div>
              <div className="ta-summary-cell">
                <span className="cell-label">
                  Forecast Horizon{' '}
                  <HelpCircle
                    size={12}
                    title="Stable volatility regime = 21 trading days (~1 month); Elevated volatility = 5 trading days (~1 week)."
                  />
                </span>
                <strong>{forecast?.horizon_label || `${vol?.forecast_horizon || 5} trading days`}</strong>
                <small>{vol?.latest_annualized_volatility != null ? `20D Vol: ${vol.latest_annualized_volatility}% ann.` : 'Volatility N/A'}</small>
              </div>
              <div className="ta-summary-cell">
                <span className="cell-label">First Predicted Price (Next Day)</span>
                <strong className="text-purple">
                  {forecast?.status === 'ready' ? formatPrice(forecast.first_predicted_price, currency) : 'Unavailable'}
                </strong>
                <small>{forecast?.first_predicted_date || '—'} · Model Estimate</small>
              </div>
              <div className="ta-summary-cell">
                <span className="cell-label">Final Predicted Price (Horizon End)</span>
                <strong className="text-purple">
                  {forecast?.status === 'ready' ? formatPrice(forecast.final_predicted_price, currency) : 'Unavailable'}
                </strong>
                <small>
                  {forecast?.final_predicted_date || '—'} ·{' '}
                  {forecast?.expected_total_change_percent != null
                    ? `${forecast.expected_total_change_percent >= 0 ? '+' : ''}${forecast.expected_total_change_percent}% est. (Not Guaranteed)`
                    : 'Not Guaranteed'}
                </small>
              </div>
            </div>

            <div className="ta-horizon-reason">
              <Info size={15} />
              <div>
                <strong>Why {vol?.forecast_horizon} trading days?</strong> {vol?.reason}
                {forecast?.status === 'ready' && (
                  <p style={{ marginTop: 4, marginBottom: 0 }}>{forecast.explanation}</p>
                )}
              </div>
            </div>
          </section>

          {/* ===================================================================
              F. INDICATOR CHARTS (LOGICAL ORDER, ESTIMATED FUTURE OUTLOOK)
             =================================================================== */}
          <section className="surface-card ta-section-card">
            <div className="ta-section-head">
              <div>
                <div className="eyebrow">TECHNICAL INDICATORS & ESTIMATED OUTLOOK</div>
                <h2>Historical Indicators & Estimated Future Indicator Outlook</h2>
                <p>
                  Solid lines track actual historical calculations. Dashed lines after the separator show{' '}
                  <strong>Estimated Indicator Outlook</strong> derived strictly from the predicted price path.
                </p>
              </div>
            </div>

            {/* 1. SMA & EMA Chart */}
            <div className="ta-indicator-block">
              <div className="ta-ind-head">
                <div>
                  <h3>1. Moving Averages (SMA 20 / 50 / 200 & EMA 12 / 26)</h3>
                  <p className="muted-caption">
                    Simple & Exponential Moving Averages smooth daily price fluctuations to highlight trend direction.
                  </p>
                </div>
                <div className="ta-ma-toggles">
                  {[
                    { k: 'sma20', label: 'SMA 20' },
                    { k: 'sma50', label: 'SMA 50' },
                    { k: 'sma200', label: 'SMA 200' },
                    { k: 'ema12', label: 'EMA 12' },
                    { k: 'ema26', label: 'EMA 26' },
                  ].map((m) => (
                    <button
                      key={m.k}
                      type="button"
                      className={`ta-mini-pill ${maVisible[m.k] ? 'on' : ''}`}
                      onClick={() => setMaVisible((prev) => ({ ...prev, [m.k]: !prev[m.k] }))}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="ta-chart-box" style={{ height: 270 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                    <XAxis dataKey="formatted_date" stroke="#6c7f99" fontSize={11} minTickGap={40} tickLine={false} />
                    <YAxis stroke="#6c7f99" fontSize={11} domain={['auto', 'auto']} tickLine={false} />
                    <Tooltip content={<IndicatorTooltip currency={currency} />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    {lastActualFormatted && finalForecastFormatted && (
                      <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#8c78ff" fillOpacity={0.08} />
                    )}
                    {lastActualFormatted && (
                      <ReferenceLine x={lastActualFormatted} stroke="#f59e0b" strokeDasharray="4 4" />
                    )}
                    <Line type="monotone" dataKey="actual_price" name="Actual Price" stroke="#64748b" strokeWidth={1.5} dot={false} connectNulls={false} />
                    {maVisible.sma20 && <Line type="monotone" dataKey="sma_20" name="SMA 20" stroke="#38bdf8" strokeWidth={1.8} dot={false} connectNulls={false} />}
                    {maVisible.sma20 && forecast?.status === 'ready' && <Line type="monotone" dataKey="est_sma_20" name="Est. SMA 20" stroke="#38bdf8" strokeDasharray="5 4" strokeWidth={1.8} dot={false} connectNulls={false} />}
                    {maVisible.sma50 && <Line type="monotone" dataKey="sma_50" name="SMA 50" stroke="#42d6a0" strokeWidth={1.8} dot={false} connectNulls={false} />}
                    {maVisible.sma50 && forecast?.status === 'ready' && <Line type="monotone" dataKey="est_sma_50" name="Est. SMA 50" stroke="#42d6a0" strokeDasharray="5 4" strokeWidth={1.8} dot={false} connectNulls={false} />}
                    {maVisible.sma200 && <Line type="monotone" dataKey="sma_200" name="SMA 200" stroke="#f59e0b" strokeWidth={1.8} dot={false} connectNulls={false} />}
                    {maVisible.sma200 && forecast?.status === 'ready' && <Line type="monotone" dataKey="est_sma_200" name="Est. SMA 200" stroke="#f59e0b" strokeDasharray="5 4" strokeWidth={1.8} dot={false} connectNulls={false} />}
                    {maVisible.ema12 && <Line type="monotone" dataKey="ema_12" name="EMA 12" stroke="#f472b6" strokeWidth={1.6} dot={false} connectNulls={false} />}
                    {maVisible.ema12 && forecast?.status === 'ready' && <Line type="monotone" dataKey="est_ema_12" name="Est. EMA 12" stroke="#f472b6" strokeDasharray="5 4" strokeWidth={1.6} dot={false} connectNulls={false} />}
                    {maVisible.ema26 && <Line type="monotone" dataKey="ema_26" name="EMA 26" stroke="#c084fc" strokeWidth={1.6} dot={false} connectNulls={false} />}
                    {maVisible.ema26 && forecast?.status === 'ready' && <Line type="monotone" dataKey="est_ema_26" name="Est. EMA 26" stroke="#c084fc" strokeDasharray="5 4" strokeWidth={1.6} dot={false} connectNulls={false} />}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              {analysis?.graph_explanations?.moving_average && (
                <div className="ta-graph-explain-box">
                  <strong>Moving Averages Insight:</strong>{' '}
                  <span>{analysis.graph_explanations.moving_average.represents} </span>
                  <span className="explain-highlight">{analysis.graph_explanations.moving_average.current_insight}</span>
                </div>
              )}
            </div>

            {/* 2. RSI Chart */}
            <div className="ta-indicator-block">
              <div className="ta-ind-head">
                <div>
                  <h3>2. Relative Strength Index (RSI 14)</h3>
                  <p className="muted-caption">
                    Measures momentum speed on a 0–100 scale. Above 70 indicates Overbought; below 30 indicates Oversold. Latest RSI: <strong>{latestInd?.rsi_14 ?? 'N/A'}</strong> ({latestInd?.rsi_condition})
                  </p>
                </div>
                <span className="est-outlook-tag">Estimated Outlook Included</span>
              </div>
              <div className="ta-chart-box" style={{ height: 220 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                    <XAxis dataKey="formatted_date" stroke="#6c7f99" fontSize={11} minTickGap={40} tickLine={false} />
                    <YAxis stroke="#6c7f99" fontSize={11} domain={[0, 100]} tickLine={false} />
                    <Tooltip content={<IndicatorTooltip />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="3 3" label={{ value: 'Overbought (70)', fill: '#f87171', fontSize: 10 }} />
                    <ReferenceLine y={30} stroke="#10b981" strokeDasharray="3 3" label={{ value: 'Oversold (30)', fill: '#34d399', fontSize: 10 }} />
                    {lastActualFormatted && finalForecastFormatted && (
                      <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#8c78ff" fillOpacity={0.08} />
                    )}
                    {lastActualFormatted && (
                      <ReferenceLine x={lastActualFormatted} stroke="#f59e0b" strokeDasharray="4 4" />
                    )}
                    <Line type="monotone" dataKey="rsi_14" name="RSI 14 (Historical)" stroke="#38bdf8" strokeWidth={2} dot={false} connectNulls={false} />
                    {forecast?.status === 'ready' && (
                      <Line type="monotone" dataKey="est_rsi_14" name="Estimated RSI 14 Outlook" stroke="#c084fc" strokeDasharray="5 4" strokeWidth={2} dot={false} connectNulls={false} />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              {analysis?.graph_explanations?.rsi && (
                <div className="ta-graph-explain-box">
                  <strong>RSI (14) Insight:</strong>{' '}
                  <span>{analysis.graph_explanations.rsi.represents} </span>
                  <span className="explain-highlight">{analysis.graph_explanations.rsi.current_insight}</span>
                </div>
              )}
            </div>

            {/* 3. MACD Chart */}
            <div className="ta-indicator-block">
              <div className="ta-ind-head">
                <div>
                  <h3>3. MACD (12, 26, 9)</h3>
                  <p className="muted-caption">
                    Compares EMA 12 vs EMA 26 alongside its 9-day Signal Line and Histogram.
                    {latestInd?.latest_macd_crossover && (
                      <> Last crossover: <strong>{latestInd.latest_macd_crossover.type}</strong> on {latestInd.latest_macd_crossover.date}.</>
                    )}
                  </p>
                </div>
                <span className="est-outlook-tag">Estimated Outlook Included</span>
              </div>
              <div className="ta-chart-box" style={{ height: 235 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                    <XAxis dataKey="formatted_date" stroke="#6c7f99" fontSize={11} minTickGap={40} tickLine={false} />
                    <YAxis stroke="#6c7f99" fontSize={11} domain={['auto', 'auto']} tickLine={false} />
                    <Tooltip content={<IndicatorTooltip />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <ReferenceLine y={0} stroke="#475569" />
                    {lastActualFormatted && finalForecastFormatted && (
                      <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#8c78ff" fillOpacity={0.08} />
                    )}
                    {lastActualFormatted && (
                      <ReferenceLine x={lastActualFormatted} stroke="#f59e0b" strokeDasharray="4 4" />
                    )}
                    <Bar dataKey="macd_histogram" name="MACD Histogram" fill="#42d6a0" opacity={0.45} />
                    {forecast?.status === 'ready' && (
                      <Bar dataKey="est_macd_histogram" name="Est. Histogram" fill="#c084fc" opacity={0.4} />
                    )}
                    <Line type="monotone" dataKey="macd_line" name="MACD Line" stroke="#38bdf8" strokeWidth={1.9} dot={false} connectNulls={false} />
                    <Line type="monotone" dataKey="macd_signal" name="Signal Line" stroke="#f59e0b" strokeWidth={1.7} dot={false} connectNulls={false} />
                    {forecast?.status === 'ready' && (
                      <>
                        <Line type="monotone" dataKey="est_macd_line" name="Est. MACD Line" stroke="#38bdf8" strokeDasharray="5 4" strokeWidth={1.9} dot={false} connectNulls={false} />
                        <Line type="monotone" dataKey="est_macd_signal" name="Est. Signal Line" stroke="#f59e0b" strokeDasharray="5 4" strokeWidth={1.7} dot={false} connectNulls={false} />
                      </>
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              {analysis?.graph_explanations?.macd && (
                <div className="ta-graph-explain-box">
                  <strong>MACD Insight:</strong>{' '}
                  <span>{analysis.graph_explanations.macd.represents} </span>
                  <span className="explain-highlight">{analysis.graph_explanations.macd.current_insight}</span>
                </div>
              )}
            </div>

            {/* 4. Historical Volatility Chart */}
            <div className="ta-indicator-block">
              <div className="ta-ind-head">
                <div>
                  <h3>4. Historical Volatility (20-Trading-Day Annualized %)</h3>
                  <p className="muted-caption">
                    Annualized rolling standard deviation (daily std × √252). Cross-market elevated threshold: {vol?.universe_p75_benchmark ?? 38.99}%.
                  </p>
                </div>
                <span className="est-outlook-tag">Annualized (√252)</span>
              </div>
              <div className="ta-chart-box" style={{ height: 220 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={chartData} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                    <XAxis dataKey="formatted_date" stroke="#6c7f99" fontSize={11} minTickGap={40} tickLine={false} />
                    <YAxis stroke="#6c7f99" fontSize={11} domain={[0, 'auto']} tickLine={false} tickFormatter={(v) => `${v}%`} />
                    <Tooltip content={<IndicatorTooltip valueSuffix="%" />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <ReferenceLine
                      y={vol?.universe_p75_benchmark ?? 38.99}
                      stroke="#ef4444"
                      strokeDasharray="3 3"
                      label={{ value: `High Volatility Benchmark (${vol?.universe_p75_benchmark ?? 38.99}%)`, fill: '#f87171', fontSize: 10 }}
                    />
                    {lastActualFormatted && finalForecastFormatted && (
                      <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#8c78ff" fillOpacity={0.08} />
                    )}
                    {lastActualFormatted && (
                      <ReferenceLine x={lastActualFormatted} stroke="#f59e0b" strokeDasharray="4 4" />
                    )}
                    <Line type="monotone" dataKey="volatility_20_annualized" name="20D Annualized Volatility %" stroke="#f59e0b" strokeWidth={2} dot={false} connectNulls={false} />
                    {forecast?.status === 'ready' && (
                      <Line type="monotone" dataKey="est_volatility_20_annualized" name="Estimated Volatility % Outlook" stroke="#d8b4fe" strokeDasharray="5 4" strokeWidth={2} dot={false} connectNulls={false} />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              {analysis?.graph_explanations?.volatility && (
                <div className="ta-graph-explain-box">
                  <strong>Volatility Insight:</strong>{' '}
                  <span>{analysis.graph_explanations.volatility.represents} </span>
                  <span className="explain-highlight">{analysis.graph_explanations.volatility.current_insight}</span>
                </div>
              )}
            </div>
          </section>

          {/* ===================================================================
              G. TECHNICAL SIGNAL SUMMARY
             =================================================================== */}
          {signals && (
            <section className="surface-card ta-section-card">
              <div className="ta-section-head">
                <div>
                  <div className="eyebrow">RULE-BASED INDICATOR CONSENSUS</div>
                  <h2>Technical Signal Summary</h2>
                </div>
                <span className={`ta-trend-badge ${signals.overall_trend.toLowerCase().replace(/\s+/g, '-')}`}>
                  {signals.overall_trend}
                </span>
              </div>

              <div className="ta-signal-explanation">
                <p>{signals.explanation}</p>
              </div>

              <div className="ta-signals-grid">
                <div className="ta-signal-col bullish">
                  <h4><TrendingUp size={15} /> Bullish Conditions ({signals.bullish_conditions.length})</h4>
                  {signals.bullish_conditions.length === 0 ? (
                    <p className="muted-caption">No active bullish indicator conditions detected.</p>
                  ) : (
                    <ul>
                      {signals.bullish_conditions.map((c, i) => (
                        <li key={i}><CheckCircle2 size={13} /> <span>{c}</span></li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="ta-signal-col bearish">
                  <h4><TrendingDown size={15} /> Bearish Conditions ({signals.bearish_conditions.length})</h4>
                  {signals.bearish_conditions.length === 0 ? (
                    <p className="muted-caption">No active bearish indicator conditions detected.</p>
                  ) : (
                    <ul>
                      {signals.bearish_conditions.map((c, i) => (
                        <li key={i}><AlertCircle size={13} /> <span>{c}</span></li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="ta-signal-col warnings">
                  <h4><AlertTriangle size={15} /> Risk & Momentum Warnings ({signals.warnings.length})</h4>
                  {signals.warnings.length === 0 ? (
                    <p className="muted-caption">No extreme overbought, oversold, or conflict warnings.</p>
                  ) : (
                    <ul>
                      {signals.warnings.map((w, i) => (
                        <li key={i}><AlertTriangle size={13} /> <span>{w}</span></li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </section>
          )}

          {/* ===================================================================
              H. FORECAST VALUES TABLE
             =================================================================== */}
          {forecast?.status === 'ready' && forecast?.points?.length > 0 && (
            <section className="surface-card ta-section-card">
              <div className="ta-section-head">
                <div>
                  <div className="eyebrow">RECURSIVE DAILY MODEL ESTIMATES</div>
                  <h2>Daily Future Predicted Values ({forecast.horizon} Trading Days)</h2>
                  <p>Individual predicted {meta.price_basis} prices for every trading day in the forecast horizon (model estimates, not guaranteed).</p>
                </div>
                <span className="est-outlook-tag">Predicted Daily Trajectory</span>
              </div>

              <div className="table-scroll">
                <table className="ohlcv-table">
                  <thead>
                    <tr>
                      <th>STEP</th>
                      <th>FUTURE TRADING DATE</th>
                      <th className="num-col">PREDICTED {meta.price_basis.toUpperCase()} ({currency || 'PRICE'})</th>
                      <th className="num-col">PREDICTED DAILY % CHANGE</th>
                      <th className="num-col">CUMULATIVE CHANGE VS ACTUAL</th>
                    </tr>
                  </thead>
                  <tbody>
                    {forecast.points.map((pt) => (
                      <tr key={pt.date}>
                        <td>Day {pt.step}</td>
                        <td><strong>{pt.formatted_date}</strong> <small className="muted-caption">({pt.date})</small></td>
                        <td className="num-col font-bold text-purple">
                          {formatPrice(pt.predicted_price, currency)}
                        </td>
                        <td className={`num-col ${pt.predicted_daily_change_percent >= 0 ? 'text-green' : 'text-red'}`}>
                          {pt.predicted_daily_change_percent >= 0 ? '+' : ''}
                          {Number(pt.predicted_daily_change_percent).toFixed(2)}%
                        </td>
                        <td className={`num-col ${pt.cumulative_change_percent >= 0 ? 'text-green' : 'text-red'}`}>
                          {pt.cumulative_change_percent >= 0 ? '+' : ''}
                          {Number(pt.cumulative_change_percent).toFixed(2)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
