/**
 * TerminalOverviewWorkspace.jsx
 * Unified Financial Terminal Overview Workspace for SAI ANALYSIS.
 *
 * Composition:
 * - Active stock hero bar with real-time price telemetry and direct agent launch actions
 * - Multi-Agent Ecosystem Quick Access Ribbon
 * - 4-Card Bento KPI Grid with embedded SVG sparklines (MarketSnapshotBento)
 * - Large interactive SVG Stock Performance Chart & Volume bars (StockPerformanceChart)
 * - Verified OHLCV trading candles table (CandlesTable)
 * - Dual Intelligence Workspace: Recent Research Activity & Saved Stocks Watchlist
 */

import React from 'react';
import {
  TrendingUp,
  Bookmark,
  Database,
  Sparkles,
  Building2,
} from 'lucide-react';
import MarketSnapshotBento from '../market/MarketSnapshotBento';
import StockPerformanceChart, { ChartErrorBoundary } from '../market/StockPerformanceChart';
import CandlesTable from '../market/CandlesTable';
import ResearchHistorySection from '../research/ResearchHistorySection';
import WatchlistSection from '../watchlist/WatchlistSection';
import PDFExportButton from '../ui/PDFExportButton';
import UserPreferencesModal from './UserPreferencesModal';
import AlertBanner from '../ui/AlertBanner';
import Spinner from '../ui/Spinner';

export default function TerminalOverviewWorkspace({
  overview,
  history,
  normalizedCandles = [],
  period = '1mo',
  onPeriodChange = () => {},
  activeStock,
  selectedStock,
  loading = false,
  error = null,
  onClearError = () => {},
  showRawTable = false,
  setShowRawTable = () => {},
  researchHistory = [],
  loadingHistory = false,
  historyError = null,
  fetchResearchHistory = () => {},
  onSelectReport = () => {},
  watchlist = [],
  loadingWatchlist = false,
  watchlistError = null,
  watchlistSuccess = null,
  addingWatchlist = false,
  onAddToWatchlist = () => {},
  onRemoveFromWatchlist = () => {},
  onSelectStockFromWatchlist = () => {},
  actionLoadingId = null,
  user = {},
  onSelectWorkspace = () => {},
  // User Preferences
  market = 'NSE',
  setMarket = () => {},
  setPeriod = () => {},
  preferenceId = null,
  preferenceUpdatedAt = null,
  loadingPreferences = false,
  savingPreferences = false,
  preferenceSuccess = null,
  setPreferenceSuccess = () => {},
  preferenceError = null,
  onSavePreferences = () => {},
  onResetPreferences = () => {},
}) {
  const currentTicker = overview?.ticker || activeStock?.ticker || selectedStock?.ticker || '';
  const currentCompany = overview?.company_name || activeStock?.company_name || selectedStock?.company_name || currentTicker;
  const currency = overview?.currency || 'USD';

  const isAlreadyInWatchlist = Boolean(
    currentTicker &&
      watchlist.some((w) => w.ticker?.toUpperCase() === currentTicker.toUpperCase())
  );

  return (
    <div className="space-y-6">
      {/* ── Global Error Banner ── */}
      {error && (
        <AlertBanner
          message={error}
          onClose={onClearError}
          type="error"
        />
      )}

      {/* ── Research Execution Loading State ── */}
      {loading && (
        <div className="neu-card flex items-center justify-center p-6">
          <div className="flex items-center gap-3">
            <Spinner className="h-5 w-5 text-blue-600" />
            <p className="text-xs font-mono text-slate-600">
              Executing multi-agent research pipeline for <span className="text-slate-900 font-bold">{currentTicker || 'target'}</span>…
            </p>
          </div>
        </div>
      )}

      {/* ── Active Stock Hero Bar & Agent Action Triggers ── */}
      {currentTicker ? (
        <div className="neu-card p-4 sm:p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl neu-inset text-blue-600 font-bold shrink-0 font-mono text-base">
              {currentTicker.slice(0, 2)}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-mono text-base font-extrabold text-slate-900 tracking-tight">
                  {currentTicker}
                </span>
                <span className="px-2 py-0.5 rounded-lg text-[10px] font-mono font-semibold bg-blue-50 text-blue-700 border border-blue-200">
                  {overview?.market || activeStock?.market || selectedStock?.market || 'NSE'}
                </span>
                <span className="text-[10px] font-mono text-slate-500">
                  {currency}
                </span>
              </div>
              <p className="text-xs text-slate-500 truncate max-w-md pt-0.5" title={currentCompany}>
                {currentCompany}
              </p>
            </div>
          </div>

          {/* Quick Price & Action Buttons */}
          <div className="flex items-center gap-3 flex-wrap sm:flex-nowrap justify-between lg:justify-end">
            {overview?.current_price !== undefined && (
              <div className="text-right pr-2">
                <div className="text-lg font-mono font-extrabold text-slate-900">
                  {currency === 'INR' ? '₹' : '$'}
                  {Number(overview.current_price).toLocaleString(undefined, {
                    minimumFractionDigits: 2,
                    maximumFractionDigits: 2,
                  })}
                </div>
                <div
                  className={`text-xs font-mono font-semibold ${
                    (overview.change || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                >
                  {(overview.change || 0) >= 0 ? '+' : ''}
                  {Number(overview.change || 0).toFixed(2)} (
                  {(overview.change_percent || 0) >= 0 ? '+' : ''}
                  {Number(overview.change_percent || 0).toFixed(2)}%)
                </div>
              </div>
            )}

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onAddToWatchlist(currentTicker)}
                disabled={addingWatchlist || isAlreadyInWatchlist}
                className={`px-3 py-2 rounded-xl text-xs font-medium border transition-all flex items-center gap-1.5 ${
                  isAlreadyInWatchlist
                    ? 'bg-teal-50 text-teal-700 border-teal-200'
                    : 'btn-secondary py-2 px-3'
                }`}
                title={isAlreadyInWatchlist ? 'Saved in Watchlist' : 'Add to Watchlist'}
              >
                {addingWatchlist ? (
                  <Spinner className="h-3.5 w-3.5" />
                ) : (
                  <Bookmark className={`h-3.5 w-3.5 ${isAlreadyInWatchlist ? 'text-teal-600 fill-teal-600' : 'text-blue-600'}`} />
                )}
                <span className="hidden sm:inline">
                  {addingWatchlist ? 'Saving...' : isAlreadyInWatchlist ? 'In Watchlist' : 'Add to Watchlist'}
                </span>
              </button>

              <button
                type="button"
                onClick={() => onSelectWorkspace('fundamental-analysis-agent')}
                className="btn-primary py-2 px-3 text-xs flex items-center gap-1.5"
                title="Launch Full Fundamental Analysis Agent"
              >
                <TrendingUp className="h-3.5 w-3.5" />
                <span>Fundamental Agent</span>
              </button>

              <button
                type="button"
                onClick={() => onSelectWorkspace('dataset-validation-agent')}
                className="btn-secondary py-2 px-3 text-xs flex items-center gap-1.5"
                title="Launch Dataset Validation Agent"
              >
                <Database className="h-3.5 w-3.5 text-teal-600" />
                <span>Validation</span>
              </button>

              <PDFExportButton
                disabled={!overview}
                buildReport={() => ({
                  title: 'Terminal Overview & Market Research Report',
                  sectionName: 'Terminal Overview',
                  ticker: currentTicker,
                  companyName: currentCompany,
                  exchange: overview?.exchange || overview?.market || market,
                  period,
                  dataSource: history?.data_source || overview?.data_source || 'Market API',
                  executiveSummary: overview?.business_summary || '',
                  kpis: [
                    { label: 'Current Price', value: overview?.current_price !== undefined ? `${currency} ${overview.current_price}` : 'Unavailable' },
                    { label: 'Previous Close', value: overview?.previous_close ?? 'Unavailable' },
                    { label: 'Market Cap', value: overview?.market_cap ? Number(overview.market_cap).toLocaleString() : 'Unavailable' },
                    { label: 'P/E Ratio', value: overview?.pe_ratio ?? 'Unavailable' },
                    { label: '52W High / Low', value: `${overview?.week_52_high ?? 'N/A'} / ${overview?.week_52_low ?? 'N/A'}` },
                    { label: 'Dividend Yield', value: overview?.dividend_yield !== undefined && overview?.dividend_yield !== null ? `${(Number(overview.dividend_yield) * 100).toFixed(2)}%` : 'Unavailable' },
                    { label: 'Volume / Avg Volume', value: `${overview?.volume ? Number(overview.volume).toLocaleString() : 'N/A'} / ${overview?.average_volume ? Number(overview.average_volume).toLocaleString() : 'N/A'}` },
                    { label: 'Sector / Industry', value: `${overview?.sector || 'N/A'} / ${overview?.industry || 'N/A'}` },
                  ],
                  chartSelectors: [{ selector: '#chart-section svg', title: `${currentTicker} Price & Volume Chart (${period})` }],
                  sections: [
                    {
                      heading: `Recent Historical OHLCV Records (${Math.min(normalizedCandles.length, 30)} of ${normalizedCandles.length} days)`,
                      columns: ['Date', 'Open', 'High', 'Low', 'Close', 'Volume'],
                      rows: normalizedCandles.slice(-30).reverse().map((c) => [
                        c.date,
                        c.open !== null && c.open !== undefined ? Number(c.open).toFixed(2) : 'Unavailable',
                        c.high !== null && c.high !== undefined ? Number(c.high).toFixed(2) : 'Unavailable',
                        c.low !== null && c.low !== undefined ? Number(c.low).toFixed(2) : 'Unavailable',
                        c.close !== null && c.close !== undefined ? Number(c.close).toFixed(2) : 'Unavailable',
                        c.volume !== null && c.volume !== undefined ? Number(c.volume).toLocaleString() : 'Unavailable',
                      ]),
                      emptyNote: 'Historical candle records unavailable for this period.',
                    },
                    ...(watchlist.length > 0 ? [{
                      heading: `User Watchlist Summary (${watchlist.length} stocks)`,
                      columns: ['Ticker', 'Company', 'Exchange'],
                      rows: watchlist.map((w) => [w.ticker, w.company_name || w.ticker, w.exchange || 'N/A']),
                    }] : []),
                  ],
                })}
              />
            </div>
          </div>
        </div>
      ) : (
        <div className="neu-card p-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl neu-inset text-blue-600">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <p className="text-xs font-bold text-slate-900">
                Terminal Ready • Select or search any ticker above to initiate research
              </p>
              <p className="text-[11px] text-slate-500 font-mono">
                Suggested benchmarks: INFY.NS, TCS.NS, AAPL, MSFT, NVDA, RELIANCE.NS
              </p>
            </div>
          </div>
        </div>
      )}

      {/* ── Primary Full-Width Stock Chart (Most Prominent Dashboard Element) ── */}
      <div id="chart-section" className="w-full">
        <ChartErrorBoundary>
          <StockPerformanceChart
            history={history}
            period={period}
            onPeriodChange={onPeriodChange}
            currency={currency}
            loading={loading}
            error={error}
          />
        </ChartErrorBoundary>
      </div>

      {/* ── Compact Company Overview & Financial KPIs ── */}
      {overview && (
        <section className="neu-card p-5 space-y-3">
          <div className="flex items-center justify-between border-b border-slate-300/70 pb-2.5">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-blue-600" />
              <h3 className="text-sm font-bold text-slate-900">Company Overview</h3>
            </div>
            <span className="text-xs font-mono text-slate-600">
              {overview.sector || 'Equity'} {overview.industry ? `• ${overview.industry}` : ''}
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            <div className="neu-inset p-3">
              <span className="text-xs text-slate-600 block">Market Cap</span>
              <span className="text-sm font-bold font-mono text-slate-900">
                {overview.market_cap ? Number(overview.market_cap).toLocaleString() : 'N/A'}
              </span>
            </div>
            <div className="neu-inset p-3">
              <span className="text-xs text-slate-600 block">P/E Ratio</span>
              <span className="text-sm font-bold font-mono text-slate-900">
                {overview.pe_ratio !== undefined && overview.pe_ratio !== null ? Number(overview.pe_ratio).toFixed(2) : 'N/A'}
              </span>
            </div>
            <div className="neu-inset p-3">
              <span className="text-xs text-slate-600 block">52W High</span>
              <span className="text-sm font-bold font-mono text-teal-700">
                {overview.week_52_high !== undefined && overview.week_52_high !== null ? Number(overview.week_52_high).toFixed(2) : 'N/A'}
              </span>
            </div>
            <div className="neu-inset p-3">
              <span className="text-xs text-slate-600 block">52W Low</span>
              <span className="text-sm font-bold font-mono text-red-600">
                {overview.week_52_low !== undefined && overview.week_52_low !== null ? Number(overview.week_52_low).toFixed(2) : 'N/A'}
              </span>
            </div>
            <div className="neu-inset p-3">
              <span className="text-xs text-slate-600 block">Div. Yield</span>
              <span className="text-sm font-bold font-mono text-slate-900">
                {overview.dividend_yield !== undefined && overview.dividend_yield !== null ? `${(Number(overview.dividend_yield) * 100).toFixed(2)}%` : 'N/A'}
              </span>
            </div>
            <div className="neu-inset p-3">
              <span className="text-xs text-slate-600 block">Avg Volume</span>
              <span className="text-sm font-bold font-mono text-slate-900">
                {overview.average_volume ? Number(overview.average_volume).toLocaleString() : 'N/A'}
              </span>
            </div>
          </div>
        </section>
      )}

      {/* ── Market Snapshot Bento Grid (with Mini Sparklines) ── */}
      <MarketSnapshotBento
        overview={overview}
        recentCloses={normalizedCandles.slice(-20).map((c) => c.close).filter((v) => typeof v === 'number')}
        recentVolumes={normalizedCandles.slice(-20).map((c) => c.volume).filter((v) => typeof v === 'number')}
        currency={currency}
      />

      {/* ── User Preferences (Market & Analysis Period) ── */}
      <UserPreferencesModal
        market={market}
        setMarket={setMarket}
        period={period}
        setPeriod={setPeriod}
        preferenceId={preferenceId}
        preferenceUpdatedAt={preferenceUpdatedAt}
        loadingPreferences={loadingPreferences}
        savingPreferences={savingPreferences}
        preferenceSuccess={preferenceSuccess}
        setPreferenceSuccess={setPreferenceSuccess}
        preferenceError={preferenceError}
        onSavePreferences={onSavePreferences}
        onResetPreferences={onResetPreferences}
        userEmail={user?.email}
      />

      {/* ── Expandable Trading Candles Table ── */}
      <CandlesTable
        candles={normalizedCandles}
        isOpen={showRawTable}
        onToggle={() => setShowRawTable(!showRawTable)}
      />

      {/* ── Row 3: Dual Intelligence Workspace (History + Watchlist) ── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left Column: Research Activity History */}
        <div id="history-section">
          <ResearchHistorySection
            history={researchHistory}
            loading={loadingHistory}
            error={historyError}
            onRefresh={fetchResearchHistory}
            onSelectReport={onSelectReport}
            userEmail={user.email}
          />
        </div>

        {/* Right Column: Watchlist */}
        <div id="watchlist-section">
          <WatchlistSection
            watchlist={watchlist}
            loading={loadingWatchlist}
            error={watchlistError}
            success={watchlistSuccess}
            onSelect={onSelectStockFromWatchlist}
            onAdd={onAddToWatchlist}
            onRemove={onRemoveFromWatchlist}
            actionLoadingId={actionLoadingId}
            userKey={user?.user_id || user?.email}
          />
        </div>
      </div>
    </div>
  );
}
