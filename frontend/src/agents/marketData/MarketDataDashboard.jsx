import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  BarChart2,
  Search,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Download,
  Clock,
  Layers,
} from 'lucide-react';
import StockPerformanceChart, { ChartErrorBoundary } from '../../components/market/StockPerformanceChart';
import CandlesTable from '../../components/market/CandlesTable';
import { normalizeCandles } from '../../components/market/chartHelpers';
import PDFExportButton from '../../components/ui/PDFExportButton';
import CompanyAutocompleteInput from '../../components/ui/CompanyAutocompleteInput';
import AlertBanner from '../../components/ui/AlertBanner';
import Spinner from '../../components/ui/Spinner';

const EXCHANGES = ['NSE', 'BSE', 'NASDAQ', 'NYSE'];
const PERIODS = [
  { label: '1M', value: '1mo' },
  { label: '3M', value: '3mo' },
  { label: '6M', value: '6mo' },
  { label: '1Y', value: '1y' },
  { label: '2Y', value: '2y' },
  { label: '5Y', value: '5y' },
  { label: 'MAX', value: 'max' },
  { label: 'Intraday (1D)', value: 'intraday' },
];
const QUICK_TICKERS = [
  { ticker: 'INFY.NS', exchange: 'NSE' },
  { ticker: 'TCS.NS', exchange: 'NSE' },
  { ticker: 'RELIANCE.NS', exchange: 'NSE' },
  { ticker: 'AAPL', exchange: 'NASDAQ' },
  { ticker: 'MSFT', exchange: 'NASDAQ' },
  { ticker: 'NVDA', exchange: 'NASDAQ' },
];

export default function MarketDataDashboard({
  ticker: propTicker,
  period: propPeriod,
} = {}) {
  const initialTicker = propTicker || 'AAPL';
  const [tickerInput, setTickerInput] = useState(initialTicker);
  const [activeTicker, setActiveTicker] = useState(initialTicker);
  const [exchange, setExchange] = useState(() => {
    if (initialTicker.endsWith('.NS')) return 'NSE';
    if (initialTicker.endsWith('.BO')) return 'BSE';
    return 'NASDAQ';
  });
  const [period, setPeriod] = useState(propPeriod || '6mo');
  const [providerMode, setProviderMode] = useState('failover'); // 'failover' | 'primary'

  const [overview, setOverview] = useState(null);
  const [history, setHistory] = useState(null);
  const [validationReport, setValidationReport] = useState(null);
  const [showTable, setShowTable] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [intradayNotice, setIntradayNotice] = useState(null);

  const normalizeTickerForExchange = (sym, exch) => {
    const clean = (sym || '').trim().toUpperCase();
    if (!clean) return '';
    if (exch === 'NSE' && !clean.includes('.')) return `${clean}.NS`;
    if (exch === 'BSE' && !clean.includes('.')) return `${clean}.BO`;
    return clean;
  };

  const collectMarketData = useCallback(async (sym, exch, per, mode) => {
    const clean = normalizeTickerForExchange(sym, exch);
    if (!clean) {
      setError('Please enter a valid stock ticker symbol.');
      return;
    }

    if (per === 'intraday') {
      setIntradayNotice(
        'Intraday intervals (1m/5m/15m) are not supported by the current /api/stocks/{ticker}/history endpoint. Select 1M–MAX for verified daily OHLCV candles.'
      );
      return;
    }

    setIntradayNotice(null);
    setLoading(true);
    setError(null);

    try {
      const requests = [
        fetch(`/api/stocks/${encodeURIComponent(clean)}/overview`, { credentials: 'include' }),
        fetch(`/api/stocks/${encodeURIComponent(clean)}/history?period=${encodeURIComponent(per)}`, {
          credentials: 'include',
        }),
      ];
      if (mode === 'failover') {
        requests.push(
          fetch('/api/dataset/collect-and-validate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify({ ticker: clean, period: per, market: exch }),
          })
        );
      }

      const [ovRes, histRes, valRes] = await Promise.all(requests);

      if (!histRes.ok) {
        const errData = await histRes.json().catch(() => ({}));
        throw new Error(errData.detail || `Unable to retrieve OHLCV history for ${clean}.`);
      }

      const histJson = await histRes.json();
      setHistory(histJson);

      if (ovRes.ok) {
        setOverview(await ovRes.json());
      } else {
        setOverview(null);
      }

      if (valRes && valRes.ok) {
        setValidationReport(await valRes.json());
      } else {
        setValidationReport(null);
      }
    } catch (err) {
      setError(err?.message || 'Failed to collect market data.');
      setHistory(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    collectMarketData(activeTicker, exchange, period, providerMode);
  }, [activeTicker, exchange, period, providerMode, collectMarketData]);

  const candles = useMemo(() => normalizeCandles(history?.candles), [history?.candles]);

  const chronologicalVerified = useMemo(() => {
    if (candles.length <= 1) return candles.length === 1;
    for (let i = 1; i < candles.length; i++) {
      if ((candles[i].date || '') < (candles[i - 1].date || '')) return false;
    }
    return true;
  }, [candles]);

  const currency = useMemo(() => {
    const sym = activeTicker.toUpperCase();
    if (overview?.currency) return overview.currency;
    return sym.endsWith('.NS') || sym.endsWith('.BO') ? 'INR' : 'USD';
  }, [activeTicker, overview?.currency]);

  const activeProvider =
    validationReport?.active_provider || history?.data_source || overview?.data_source || 'yfinance';
  const retrievedAt =
    validationReport?.retrieval_timestamp || history?.retrieved_at || overview?.retrieved_at || null;

  const handleSubmit = (e) => {
    e.preventDefault();
    const normalized = normalizeTickerForExchange(tickerInput, exchange);
    if (!normalized) {
      setError('Please enter a stock ticker symbol.');
      return;
    }
    setTickerInput(normalized);
    setActiveTicker(normalized);
  };

  const handleExportCSV = () => {
    if (candles.length === 0) return;
    const header = 'Date,Open,High,Low,Close,Volume\n';
    const body = candles
      .map((c) => `${c.date},${c.open ?? ''},${c.high ?? ''},${c.low ?? ''},${c.close ?? ''},${c.volume ?? ''}`)
      .join('\n');
    const blob = new Blob([header + body], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `SAI_ANALYSIS_${activeTicker.replace(/[^A-Za-z0-9_-]/g, '_')}_OHLCV_${period}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div id="market-data-root" className="space-y-5">
      {/* Header & Controls Card */}
      <div className="neu-card p-5 sm:p-6 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-300/70">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl neu-inset text-blue-600 shrink-0">
              <BarChart2 className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-base font-bold text-slate-900 tracking-tight">
                  Market Data Collection Agent
                </h2>
                <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold bg-teal-50 text-teal-800 border border-teal-200">
                  MODULE 2 ACTIVE
                </span>
              </div>
              <p className="text-xs text-slate-600 mt-0.5">
                Multi-exchange OHLCV ingestion, provider failover, chronological verification & CSV/PDF export.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={handleExportCSV}
              disabled={candles.length === 0}
              className="btn-secondary py-1.5 px-3 text-xs"
            >
              <Download className="h-3.5 w-3.5 text-teal-700" />
              <span>Export CSV</span>
            </button>
            <PDFExportButton
              disabled={candles.length === 0}
              buildReport={() => ({
                title: 'Market Data OHLCV Collection Report',
                sectionName: 'Module 2 — Market Data Agent',
                ticker: activeTicker,
                companyName: overview?.company_name || activeTicker,
                exchange,
                period,
                dataSource: activeProvider,
                kpis: [
                  { label: 'Active Provider', value: activeProvider },
                  { label: 'Trading Days Collected', value: candles.length },
                  { label: 'Chronological Order', value: chronologicalVerified ? 'Verified' : 'Warning' },
                  { label: 'Quality Score', value: (validationReport?.quality_metrics?.data_quality_score ?? validationReport?.quality_score) !== undefined ? `${validationReport?.quality_metrics?.data_quality_score ?? validationReport?.quality_score}/100` : 'N/A' },
                  { label: 'Retrieved At', value: retrievedAt || 'N/A' },
                ],
                chartSelectors: [{ selector: '#market-data-root svg', title: `${activeTicker} OHLCV Price & Volume Chart` }],
                sections: [
                  {
                    heading: `Normalized OHLCV Records (${Math.min(candles.length, 40)} of ${candles.length})`,
                    columns: ['Date', 'Open', 'High', 'Low', 'Close', 'Volume'],
                    rows: candles.slice(-40).reverse().map((c) => [
                      c.date,
                      c.open ?? 'N/A',
                      c.high ?? 'N/A',
                      c.low ?? 'N/A',
                      c.close ?? 'N/A',
                      c.volume ?? 'N/A',
                    ]),
                  },
                ],
              })}
            />
          </div>
        </div>

        {/* Query Form */}
        <form onSubmit={handleSubmit} className="p-4 rounded-2xl neu-inset space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <div className="md:col-span-2 space-y-1">
              <label htmlFor="md-ticker" className="text-xs font-semibold text-slate-700 uppercase tracking-wider">
                Company / Ticker
              </label>
              <CompanyAutocompleteInput
                id="md-ticker"
                value={tickerInput}
                onChange={setTickerInput}
                onSelect={(item) => {
                  const chosen = item.ticker;
                  const nextEx = EXCHANGES.includes(item.exchange)
                    ? item.exchange
                    : EXCHANGES.includes(item.market)
                    ? item.market
                    : chosen.endsWith('.NS')
                    ? 'NSE'
                    : chosen.endsWith('.BO')
                    ? 'BSE'
                    : exchange;
                  setExchange(nextEx);
                  setTickerInput(chosen);
                  setActiveTicker(chosen);
                }}
                placeholder="Search company or ticker (e.g. Infosys, AAPL)"
                ariaLabel="Market Data company or ticker search"
                inputClassName="input-base py-2 px-3 text-xs font-mono"
              />
            </div>

            <div className="space-y-1">
              <label htmlFor="md-exchange" className="text-xs font-semibold text-slate-700 uppercase tracking-wider">
                Exchange
              </label>
              <select
                id="md-exchange"
                value={exchange}
                onChange={(e) => setExchange(e.target.value)}
                className="input-base py-2 px-3 text-xs font-mono cursor-pointer"
              >
                {EXCHANGES.map((ex) => (
                  <option key={ex} value={ex}>
                    {ex}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1">
              <label htmlFor="md-provider" className="text-xs font-semibold text-slate-700 uppercase tracking-wider">
                Provider Mode
              </label>
              <select
                id="md-provider"
                value={providerMode}
                onChange={(e) => setProviderMode(e.target.value)}
                className="input-base py-2 px-3 text-xs font-mono cursor-pointer"
              >
                <option value="failover">Auto Failover (yfinance + Stooq)</option>
                <option value="primary">Primary Market API</option>
              </select>
            </div>

            <div className="flex items-end">
              <button
                type="submit"
                disabled={loading}
                className="btn-primary w-full py-2 px-4 text-xs"
              >
                {loading ? <Spinner className="h-3.5 w-3.5" /> : <Search className="h-3.5 w-3.5" />}
                <span>{loading ? 'Collecting...' : 'Collect Data'}</span>
              </button>
            </div>
          </div>

          {/* Quick Tickers & Period Bar */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-2 border-t border-slate-300/60">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-xs font-mono font-semibold text-slate-600">PRESETS:</span>
              {QUICK_TICKERS.map((qt) => (
                <button
                  key={qt.ticker}
                  type="button"
                  onClick={() => {
                    setExchange(qt.exchange);
                    setTickerInput(qt.ticker);
                    setActiveTicker(qt.ticker);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-all ${
                    activeTicker === qt.ticker
                      ? 'bg-blue-600 text-white font-semibold'
                      : 'bg-white/70 text-slate-700 hover:bg-white'
                  }`}
                >
                  {qt.ticker}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-1 flex-wrap">
              {PERIODS.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => setPeriod(p.value)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-mono font-semibold transition-all ${
                    period === p.value
                      ? 'bg-blue-600 text-white shadow-sm'
                      : 'text-slate-700 hover:bg-white/70'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </form>

        {intradayNotice && <AlertBanner type="warning" message={intradayNotice} />}
        {error && <AlertBanner type="error" message={error} />}

        {/* Telemetry & Chronological Verification Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          <div className="neu-inset p-3">
            <span className="text-xs text-slate-600 block">Active Provider</span>
            <span className="text-sm font-bold font-mono text-slate-900 flex items-center gap-1.5">
              <Layers className="h-3.5 w-3.5 text-blue-600" />
              {activeProvider}
            </span>
          </div>
          <div className="neu-inset p-3">
            <span className="text-xs text-slate-600 block">Chronological Order</span>
            <span className={`text-sm font-bold font-mono flex items-center gap-1.5 ${chronologicalVerified ? 'text-teal-700' : 'text-amber-700'}`}>
              {chronologicalVerified ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
              {candles.length === 0 ? 'Pending' : chronologicalVerified ? 'Verified' : 'Out of Order'}
            </span>
          </div>
          <div className="neu-inset p-3">
            <span className="text-xs text-slate-600 block">Records Collected</span>
            <span className="text-sm font-bold font-mono text-slate-900">
              {candles.length} candles
            </span>
          </div>
          <div className="neu-inset p-3">
            <span className="text-xs text-slate-600 block">Retrieval Timestamp</span>
            <span className="text-xs font-semibold font-mono text-slate-800 flex items-center gap-1 truncate">
              <Clock className="h-3.5 w-3.5 text-slate-500 shrink-0" />
              {retrievedAt ? new Date(retrievedAt).toLocaleTimeString() : 'N/A'}
            </span>
          </div>
        </div>
      </div>

      {/* Historical Price & Volume Chart */}
      <ChartErrorBoundary>
        <StockPerformanceChart
          history={history}
          period={period === 'intraday' ? '6mo' : period}
          onPeriodChange={(p) => setPeriod(p)}
          currency={currency}
          loading={loading}
          error={error}
        />
      </ChartErrorBoundary>

      {/* Collected OHLCV Table */}
      <CandlesTable
        candles={candles}
        showTable={showTable}
        onToggle={() => setShowTable((v) => !v)}
      />

      {!loading && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => collectMarketData(activeTicker, exchange, period, providerMode)}
            className="btn-secondary text-xs py-1.5 px-3"
          >
            <RefreshCw className="h-3.5 w-3.5 text-blue-600" />
            <span>Re-run Market Data Collection</span>
          </button>
        </div>
      )}
    </div>
  );
}
