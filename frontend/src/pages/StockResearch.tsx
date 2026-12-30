import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  Bookmark,
  BookmarkCheck,
  Clock,
  ExternalLink,
  Loader2,
  Newspaper,
  Play,
  Search,
  Shield,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { AgentStatusGrid } from '../components/AgentStatusGrid';
import { ReportView } from '../components/ReportView';
import { StockChartsPanel } from '../components/StockChartsPanel';
import {
  extractErrorMessage,
  preferenceApi,
  researchApi,
  stocksApi,
  watchlistApi,
} from '../services/api';
import type {
  MarketOption,
  PeriodOption,
  ResearchTaskResponse,
  StockFinancialsResponse,
  StockHistoryResponse,
  StockQuote,
  StockSearchItem,
} from '../types';
import { coerceMarket, coercePeriod } from '../types';

type ActiveTab = 'report' | 'fundamental' | 'technical' | 'news' | 'risk';

function formatLargeNumber(num?: number | null): string {
  if (num === null || num === undefined) return 'Unavailable';
  const abs = Math.abs(num);
  if (abs >= 1e12) return `${(num / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${(num / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(num / 1e6).toFixed(2)}M`;
  return num.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

function formatRatioPct(num?: number | null): string {
  if (num === null || num === undefined) return 'Unavailable';
  return `${(num * 100).toFixed(2)}%`;
}

function normalizeTickerClient(ticker: string, market?: MarketOption): string {
  const cleaned = ticker.trim().toUpperCase();
  if (!cleaned || cleaned.includes('.')) return cleaned;
  if (market === 'NSE') return `${cleaned}.NS`;
  if (market === 'BSE') return `${cleaned}.BO`;
  return cleaned;
}

export const StockResearch: React.FC = () => {
  const [searchParams] = useSearchParams();

  const [query, setQuery] = useState(searchParams.get('ticker') || 'AAPL');
  const [market, setMarket] = useState<MarketOption>(
    (searchParams.get('market') as MarketOption) || 'NASDAQ'
  );
  const [period, setPeriod] = useState<PeriodOption>(
    (searchParams.get('period') as PeriodOption) || '1y'
  );

  const [suggestions, setSuggestions] = useState<StockSearchItem[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);

  const [quote, setQuote] = useState<StockQuote | null>(null);
  const [history, setHistory] = useState<StockHistoryResponse | null>(null);
  const [financials, setFinancials] = useState<StockFinancialsResponse | null>(null);
  const [task, setTask] = useState<ResearchTaskResponse | null>(null);

  const [loadingMarket, setLoadingMarket] = useState(false);
  const [runningAgents, setRunningAgents] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedToWatchlist, setSavedToWatchlist] = useState(false);
  const [activeTab, setActiveTab] = useState<ActiveTab>('report');
  const [pollingMessage, setPollingMessage] = useState<string | null>(null);

  const lastHandledUrlKeyRef = useRef<string | null>(null);
  const requestSeqRef = useRef(0);
  const loadedMarketKeyRef = useRef<string | null>(null);
  const pollingIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pollingStartRef = useRef<number>(0);

  // Clear any active polling interval when the component unmounts.
  useEffect(() => {
    return () => {
      if (pollingIntervalRef.current !== null) {
        clearInterval(pollingIntervalRef.current);
        pollingIntervalRef.current = null;
      }
    };
  }, []);

  const loadMarketData = useCallback(
    async (
      targetTicker: string,
      targetMarket: MarketOption,
      targetPeriod: PeriodOption,
      expectedSeq?: number
    ) => {
      const normalized = normalizeTickerClient(targetTicker, targetMarket);
      setLoadingMarket(true);
      setError(null);
      try {
        const [qRes, hRes, fRes] = await Promise.all([
          stocksApi.quote(targetTicker, targetMarket),
          stocksApi.history(targetTicker, targetPeriod, targetMarket),
          stocksApi.financials(targetTicker, targetMarket),
        ]);
        if (expectedSeq !== undefined && requestSeqRef.current !== expectedSeq) {
          return false;
        }
        setQuote(qRes);
        setHistory(hRes);
        setFinancials(fRes);
        loadedMarketKeyRef.current = `${normalized}|${targetMarket}|${targetPeriod}`;
        return true;
      } catch (err) {
        if (expectedSeq === undefined || requestSeqRef.current === expectedSeq) {
          setError(extractErrorMessage(err, 'Failed to fetch market data for ticker.'));
        }
        return false;
      } finally {
        if (expectedSeq === undefined || requestSeqRef.current === expectedSeq) {
          setLoadingMarket(false);
        }
      }
    },
    []
  );

  const runFullResearch = useCallback(
    async (targetTicker: string, targetMarket: MarketOption, targetPeriod: PeriodOption) => {
      if (!targetTicker.trim()) return;
      const cleanTicker = targetTicker.trim().toUpperCase();
      const targetSymbol = normalizeTickerClient(cleanTicker, targetMarket);
      const marketKey = `${targetSymbol}|${targetMarket}|${targetPeriod}`;
      const prevSymbol = loadedMarketKeyRef.current?.split('|')[0] || '';
      const seq = ++requestSeqRef.current;

      // Stop any in-progress polling from a prior run.
      if (pollingIntervalRef.current !== null) {
        clearInterval(pollingIntervalRef.current);
        pollingIntervalRef.current = null;
      }

      // Clear previous research report/agent states immediately so stale cards never show while running
      setTask(null);
      setActiveTab('report');
      setRunningAgents(true);
      setError(null);
      setPollingMessage(null);
      setShowSuggestions(false);

      // Clear old market data whenever switching to a different ticker
      if (prevSymbol !== targetSymbol) {
        setQuote(null);
        setHistory(null);
        setFinancials(null);
        loadedMarketKeyRef.current = null;
      }

      // Start market data preview and backend research concurrently.
      const needsMarketFetch = loadedMarketKeyRef.current !== marketKey;
      const marketPromise = needsMarketFetch
        ? loadMarketData(cleanTicker, targetMarket, targetPeriod, seq)
        : Promise.resolve(true);

      const researchPromise = (async () => {
        let submittedTask: ResearchTaskResponse | null = null;
        try {
          submittedTask = await researchApi.create(cleanTicker, targetMarket, targetPeriod);
        } catch (err) {
          if (requestSeqRef.current === seq) {
            setError(extractErrorMessage(err, 'Multi-agent research workflow failed.'));
            setRunningAgents(false);
            setPollingMessage(null);
          }
          return;
        }

        if (requestSeqRef.current !== seq) return;

        // Backward compat: if the backend returned a completed task synchronously
        // (e.g. a fast provider returned 201 with full data), use it directly.
        if (submittedTask.status !== 'running') {
          setTask(submittedTask);
          setActiveTab('report');
          setRunningAgents(false);
          setPollingMessage(null);
          return;
        }

        // Async path: backend accepted the task (202). Start polling.
        const taskId = submittedTask.task_id;
        const POLL_INTERVAL_MS = 5000;
        const POLL_TIMEOUT_MS = 5 * 60 * 1000; // 5 minutes before showing soft-timeout message
        pollingStartRef.current = Date.now();
        setPollingMessage('Analyzing… (est. 2–4 min for local Ollama)');

        pollingIntervalRef.current = setInterval(async () => {
          // Abort if a newer request has started.
          if (requestSeqRef.current !== seq) {
            if (pollingIntervalRef.current !== null) {
              clearInterval(pollingIntervalRef.current);
              pollingIntervalRef.current = null;
            }
            return;
          }

          const elapsed = Date.now() - pollingStartRef.current;
          if (elapsed > POLL_TIMEOUT_MS) {
            setPollingMessage(
              'Still analyzing… The backend is taking longer than usual. Results will appear when ready.'
            );
          }

          try {
            const statusResp = await researchApi.getTaskStatus(taskId);
            if (requestSeqRef.current !== seq) return;

            if (statusResp.status !== 'running') {
              // Done — stop polling and fetch the full task.
              if (pollingIntervalRef.current !== null) {
                clearInterval(pollingIntervalRef.current);
                pollingIntervalRef.current = null;
              }
              setPollingMessage(null);
              try {
                const fullTask = await researchApi.getTask(taskId);
                if (requestSeqRef.current === seq) {
                  setTask(fullTask);
                  setActiveTab('report');
                  setRunningAgents(false);
                }
              } catch (fetchErr) {
                if (requestSeqRef.current === seq) {
                  setError(extractErrorMessage(fetchErr, 'Failed to retrieve research results.'));
                  setRunningAgents(false);
                }
              }
            }
          } catch {
            // Transient network error during polling — keep retrying silently.
          }
        }, POLL_INTERVAL_MS);
      })();

      await Promise.all([marketPromise, researchPromise]);
    },
    [loadMarketData]
  );

  // Apply the user's saved preferences only when URL does not specify taskId or ticker/market/period.
  useEffect(() => {
    if (searchParams.get('taskId')) return;
    preferenceApi
      .get()
      .then((prefs) => {
        if (!searchParams.get('ticker')) {
          setQuery(prefs.default_ticker?.trim().toUpperCase() || 'AAPL');
        }
        if (!searchParams.get('market')) {
          setMarket(coerceMarket(prefs.preferred_market, 'NASDAQ'));
        }
        if (!searchParams.get('period')) {
          setPeriod(coercePeriod(prefs.preferred_analysis_period, '1y'));
        }
      })
      .catch(() => {
        /* Preference loading is best-effort; page defaults remain in place. */
      });
  }, [searchParams]);

  // Load saved task whenever taskId URL param changes, or autorun when ticker+autorun URL params change.
  useEffect(() => {
    const taskIdParam = searchParams.get('taskId');
    const tickerParam = searchParams.get('ticker');
    const marketParam = (searchParams.get('market') as MarketOption) || 'NASDAQ';
    const periodParam = (searchParams.get('period') as PeriodOption) || '1y';
    const autorun = searchParams.get('autorun') === '1';

    const urlKey = taskIdParam
      ? `task:${taskIdParam}`
      : tickerParam && autorun
      ? `auto:${tickerParam.trim().toUpperCase()}:${marketParam}:${periodParam}`
      : null;

    if (!urlKey || lastHandledUrlKeyRef.current === urlKey) {
      return;
    }
    lastHandledUrlKeyRef.current = urlKey;

    if (taskIdParam) {
      const seq = ++requestSeqRef.current;
      setRunningAgents(false);
      setTask(null);
      setQuote(null);
      setHistory(null);
      setFinancials(null);
      loadedMarketKeyRef.current = null;
      setError(null);
      setActiveTab('report');
      setLoadingMarket(true);

      researchApi
        .getTask(taskIdParam)
        .then((loaded) => {
          if (requestSeqRef.current !== seq) return;
          setTask(loaded);
          setQuery(loaded.ticker);
          const resolvedMarket = coerceMarket(loaded.market, 'US');
          const resolvedPeriod = coercePeriod(loaded.requested_period, '1y');
          setMarket(resolvedMarket);
          setPeriod(resolvedPeriod);
          return loadMarketData(loaded.ticker, resolvedMarket, resolvedPeriod, seq);
        })
        .catch((err) => {
          if (requestSeqRef.current === seq) {
            setError(extractErrorMessage(err, 'Failed to load saved research task.'));
          }
        })
        .finally(() => {
          if (requestSeqRef.current === seq) {
            setLoadingMarket(false);
          }
        });
      return;
    }

    if (tickerParam && autorun) {
      setQuery(tickerParam);
      setMarket(marketParam);
      setPeriod(periodParam);
      runFullResearch(tickerParam, marketParam, periodParam);
    }
  }, [searchParams, loadMarketData, runFullResearch]);

  const handleSearchInput = async (val: string) => {
    setQuery(val);
    setSavedToWatchlist(false);
    if (val.trim().length < 2) {
      setSuggestions([]);
      setShowSuggestions(false);
      return;
    }
    try {
      const res = await stocksApi.search(val.trim(), market);
      setSuggestions(res.results);
      setShowSuggestions(res.results.length > 0);
    } catch {
      setSuggestions([]);
    }
  };

  const handleSaveWatchlist = async () => {
    const target = quote?.ticker || query.trim().toUpperCase();
    if (!target) return;
    try {
      await watchlistApi.add(target, market, quote?.company_name || undefined);
      setSavedToWatchlist(true);
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to save to watchlist.'));
    }
  };

  const getAgentOutput = (agentName: string): Record<string, unknown> => {
    const found = task?.agent_results.find((a) => a.agent_name === agentName);
    return (found?.output_json as Record<string, unknown>) || {};
  };

  const fundamentalOut = getAgentOutput('Fundamental Analysis');
  const technicalOut = getAgentOutput('Technical Analysis');
  const newsOut = getAgentOutput('News Analysis');
  const riskOut = getAgentOutput('Risk Analysis');

  const isPositiveChange =
    quote?.price_change !== null && quote?.price_change !== undefined && quote.price_change >= 0;

  const savedReport = task?.report?.report_content;
  const savedTaskId = searchParams.get('taskId');
  const savedSnapshotPrice = savedReport?.verified_numerical_data?.latest_price;
  const isHistoricalSnapshot = Boolean(
    savedTaskId &&
      task?.task_id === savedTaskId &&
      savedReport &&
      quote &&
      task?.status !== 'running'
  );

  return (
    <div className="space-y-6">
      {/* Search & Control Bar */}
      <div className="bg-[#121a2d] border border-slate-800 rounded-2xl p-5">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-5 relative">
            <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
              Company Name or Ticker Symbol
            </label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
              <input
                type="text"
                value={query}
                onChange={(e) => handleSearchInput(e.target.value)}
                onFocus={() => suggestions.length > 0 && setShowSuggestions(true)}
                placeholder="AAPL, MSFT, RELIANCE.NS, TCS.NS..."
                className="w-full pl-9 pr-3 py-2.5 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
            </div>

            {showSuggestions && suggestions.length > 0 && (
              <div className="absolute z-30 left-0 right-0 mt-1 bg-[#0d1322] border border-slate-700 rounded-xl shadow-2xl max-h-60 overflow-y-auto">
                {suggestions.map((item) => (
                  <button
                    key={item.ticker}
                    type="button"
                    onClick={() => {
                      setQuery(item.ticker);
                      if (
                        item.market === 'NSE' ||
                        item.market === 'BSE' ||
                        item.market === 'NYSE' ||
                        item.market === 'NASDAQ'
                      ) {
                        setMarket(item.market as MarketOption);
                      }
                      setShowSuggestions(false);
                    }}
                    className="w-full px-3.5 py-2.5 text-left hover:bg-slate-800/80 flex items-center justify-between text-xs border-b border-slate-800/60 last:border-0"
                  >
                    <div>
                      <span className="font-mono font-semibold text-white">{item.ticker}</span>
                      <span className="text-slate-400 ml-2">{item.name}</span>
                    </div>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-blue-300">
                      {item.exchange || item.market}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="md:col-span-2">
            <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
              Market
            </label>
            <select
              value={market}
              onChange={(e) => setMarket(e.target.value as MarketOption)}
              className="w-full px-3 py-2.5 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white"
            >
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
              <option value="US">US (Auto)</option>
            </select>
          </div>

          <div className="md:col-span-2">
            <label className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1">
              Period
            </label>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value as PeriodOption)}
              className="w-full px-3 py-2.5 bg-[#070b14] border border-slate-700 rounded-lg text-sm text-white"
            >
              <option value="1mo">1 Month</option>
              <option value="3mo">3 Months</option>
              <option value="6mo">6 Months</option>
              <option value="1y">1 Year</option>
              <option value="2y">2 Years</option>
              <option value="5y">5 Years</option>
            </select>
          </div>

          <div className="md:col-span-3 flex gap-2">
            <button
              type="button"
              disabled={runningAgents || loadingMarket}
              onClick={() => runFullResearch(query, market, period)}
              className="flex-1 flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg text-sm font-semibold text-white bg-gradient-to-r from-blue-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 disabled:opacity-50"
            >
              {runningAgents ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" /> {pollingMessage ? 'Analyzing…' : 'Analyzing...'}
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" /> Run Research
                </>
              )}
            </button>
            <button
              type="button"
              onClick={handleSaveWatchlist}
              title="Save to Watchlist"
              className="px-3 py-2.5 rounded-lg bg-[#0d1322] hover:bg-slate-800 border border-slate-700 text-slate-200"
            >
              {savedToWatchlist ? (
                <BookmarkCheck className="w-4 h-4 text-emerald-400" />
              ) : (
                <Bookmark className="w-4 h-4 text-slate-300" />
              )}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-200 text-sm flex items-start gap-2.5">
          <AlertTriangle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
          <div>{error}</div>
        </div>
      )}

      {pollingMessage && runningAgents && (
        <div className="p-4 rounded-xl bg-blue-500/10 border border-blue-500/30 text-blue-200 text-sm flex items-center gap-2.5">
          <Loader2 className="w-4 h-4 text-blue-400 animate-spin shrink-0" />
          <div>{pollingMessage}</div>
        </div>
      )}

      {/* Quote Header & Market Overview Cards */}
      {quote && (
        <div className="bg-[#121a2d] border border-slate-800 rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-2xl font-bold text-white">
                  {quote.company_name || quote.ticker}
                </h1>
                <span className="px-2.5 py-0.5 rounded-md font-mono text-xs font-semibold bg-blue-500/15 text-blue-300 border border-blue-500/30">
                  {quote.ticker}
                </span>
                <span className="px-2 py-0.5 rounded-md text-xs bg-slate-800 text-slate-300">
                  {quote.exchange || quote.market}
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1">
                {quote.sector || 'Sector N/A'} · {quote.industry || 'Industry N/A'}
              </p>
            </div>

            <div className="text-right">
              <div className="text-3xl font-bold font-mono text-white">
                {quote.current_price !== null && quote.current_price !== undefined
                  ? `${quote.currency || ''} ${quote.current_price.toFixed(2)}`
                  : 'Price Unavailable'}
              </div>
              {quote.price_change !== null && quote.price_change !== undefined && (
                <div
                  className={`inline-flex items-center gap-1 text-sm font-mono font-medium ${
                    isPositiveChange ? 'text-emerald-400' : 'text-red-400'
                  }`}
                >
                  {isPositiveChange ? (
                    <TrendingUp className="w-4 h-4" />
                  ) : (
                    <TrendingDown className="w-4 h-4" />
                  )}
                  <span>
                    {isPositiveChange ? '+' : ''}
                    {quote.price_change.toFixed(2)} ({isPositiveChange ? '+' : ''}
                    {quote.price_change_percent?.toFixed(2)}%)
                  </span>
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-800/80 text-xs">
            <div className="bg-[#0d1322] rounded-lg p-3 border border-slate-800/70">
              <div className="text-slate-400">Market Cap</div>
              <div className="font-mono font-semibold text-white text-sm mt-0.5">
                {formatLargeNumber(quote.market_cap)}
              </div>
            </div>
            <div className="bg-[#0d1322] rounded-lg p-3 border border-slate-800/70">
              <div className="text-slate-400">Day Range</div>
              <div className="font-mono font-semibold text-white text-sm mt-0.5">
                {quote.day_low?.toFixed(2) ?? 'N/A'} – {quote.day_high?.toFixed(2) ?? 'N/A'}
              </div>
            </div>
            <div className="bg-[#0d1322] rounded-lg p-3 border border-slate-800/70">
              <div className="text-slate-400">Volume</div>
              <div className="font-mono font-semibold text-white text-sm mt-0.5">
                {quote.volume !== null && quote.volume !== undefined
                  ? quote.volume.toLocaleString()
                  : 'Unavailable'}
              </div>
            </div>
            <div className="bg-[#0d1322] rounded-lg p-3 border border-slate-800/70">
              <div className="text-slate-400">Overall Risk</div>
              <div className="font-semibold text-sm mt-0.5 uppercase text-purple-300">
                {(riskOut.overall_risk as string) || 'Pending Analysis'}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 pt-1">
            <div className="flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5 text-blue-400" />
              <span>
                Market Timestamp:{' '}
                {quote.market_data_timestamp
                  ? new Date(quote.market_data_timestamp).toLocaleString()
                  : 'Unavailable'}{' '}
                · Retrieved: {new Date(quote.retrieved_at).toLocaleString()} ({quote.provider})
              </span>
            </div>
            {quote.source_url && (
              <a
                href={quote.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
              >
                Provider Source <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>
          <p className="text-[11px] text-amber-300/80">{quote.data_freshness_note}</p>

          {isHistoricalSnapshot && savedReport && (
            <div
              data-testid="historical-snapshot-notice"
              className="flex items-start gap-2.5 rounded-lg bg-blue-500/10 border border-blue-500/30 p-3 text-xs text-blue-100"
            >
              <Clock className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold text-blue-300">
                  Historical Research Snapshot Notice:{' '}
                </span>
                <span>
                  The quote and charts above show live market data retrieved on{' '}
                  {new Date(quote.retrieved_at).toLocaleString()}
                  {quote.current_price !== null && quote.current_price !== undefined
                    ? ` (${quote.currency || ''} ${quote.current_price.toFixed(2)})`
                    : ''}
                  . The saved report below was generated on{' '}
                  {new Date(savedReport.research_timestamp).toLocaleString()}
                  {typeof savedSnapshotPrice === 'number'
                    ? ` (recorded snapshot price: ${quote.currency || ''} ${savedSnapshotPrice.toFixed(2)})`
                    : ''}
                  .
                </span>
              </div>
            </div>
          )}

          {/* Data quality: provider gaps, staleness, and validation notes */}
          {(quote.validation_notes?.length || quote.missing_fields.length > 0) && (
            <div
              data-testid="quote-data-quality"
              className="space-y-1.5 rounded-lg bg-[#0d1322] border border-amber-500/25 p-3"
            >
              <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                Data Quality &amp; Validation
              </div>
              {quote.staleness && quote.staleness.status !== 'current' && (
                <div className="text-[11px] text-amber-200">
                  Freshness ({quote.staleness.status.replace(/_/g, ' ')}
                  {quote.staleness.lag_market_days != null
                    ? `, lag ${quote.staleness.lag_market_days} market day(s)`
                    : ''}
                  ): {quote.staleness.note}
                </div>
              )}
              {quote.missing_fields.length > 0 && (
                <div className="text-[11px] text-amber-200">
                  Missing provider fields:{' '}
                  <span className="font-mono">{quote.missing_fields.join(', ')}</span>
                </div>
              )}
              {(quote.validation_notes || []).map((note, i) => (
                <div key={`qn-${i}`} className="text-[11px] text-slate-300">
                  • {note}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Agent Execution Status */}
      {(task || runningAgents) && (
        <AgentStatusGrid
          agents={task?.agent_results || []}
          workflowStatus={task?.status}
          isRunning={runningAgents}
          supervisorSummary={task?.report?.report_content?.supervisor_summary}
        />
      )}

      {/* Historical Charts */}
      {loadingMarket && !history && (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-10 flex items-center justify-center gap-3 text-slate-300 text-sm">
          <Loader2 className="w-5 h-5 animate-spin text-blue-400" />
          <span>Retrieving historical prices and computing technical indicators...</span>
        </div>
      )}

      {history && <StockChartsPanel history={history} />}

      {/* Empty State before first search */}
      {!quote && !loadingMarket && !runningAgents && (
        <div className="bg-[#121a2d] border border-slate-800 rounded-2xl p-10 text-center space-y-2">
          <Search className="w-8 h-8 text-blue-400 mx-auto" />
          <h3 className="text-base font-semibold text-white">Ready for Multi-Agent Analysis</h3>
          <p className="text-xs text-slate-400 max-w-lg mx-auto">
            Enter a US, NSE, or BSE ticker above (for example <code className="text-blue-300">AAPL</code> or{' '}
            <code className="text-blue-300">RELIANCE.NS</code>) and click <strong>Run Research</strong> to
            execute the LangGraph multi-agent research workflow.
          </p>
        </div>
      )}

      {/* Multi-Agent Analysis Tabs */}
      {task && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2">
            {(
              [
                { id: 'report', label: 'Consolidated Report' },
                { id: 'fundamental', label: 'Fundamental Analysis' },
                { id: 'technical', label: 'Technical Indicators' },
                { id: 'news', label: 'News & Sentiment' },
                { id: 'risk', label: 'Risk Assessment' },
              ] as { id: ActiveTab; label: string }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`px-4 py-2 rounded-lg text-xs font-semibold transition-colors ${
                  activeTab === tab.id
                    ? 'bg-gradient-to-r from-blue-600 to-purple-600 text-white'
                    : 'bg-[#121a2d] text-slate-300 hover:bg-slate-800 border border-slate-800'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {activeTab === 'report' && task.report?.report_content && (
            <ReportView
              report={task.report.report_content}
              reportId={task.report.report_id}
            />
          )}

          {activeTab === 'fundamental' && financials && (
            <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-semibold text-white">Fundamental Metrics & Ratios</h3>
                <span className="text-xs text-slate-400">
                  Currency: {financials.currency || 'N/A'}
                </span>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
                {[
                  ['Revenue', formatLargeNumber(financials.revenue)],
                  ['Net Income', formatLargeNumber(financials.net_income)],
                  ['Total Debt', formatLargeNumber(financials.total_debt)],
                  ['Total Assets', formatLargeNumber(financials.total_assets)],
                  ['P/E Ratio', financials.pe_ratio?.toFixed(2) ?? 'Unavailable'],
                  ['P/B Ratio', financials.pb_ratio?.toFixed(2) ?? 'Unavailable'],
                  ['ROE', formatRatioPct(financials.roe)],
                  ['Profit Margin', formatRatioPct(financials.profit_margin)],
                  ['Debt / Equity', financials.debt_to_equity?.toFixed(2) ?? 'Unavailable'],
                  ['Rev Growth YoY', formatRatioPct(financials.revenue_growth_yoy)],
                ].map(([label, val]) => (
                  <div key={label} className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
                    <div className="text-slate-400">{label}</div>
                    <div className="font-mono font-semibold text-white text-sm mt-1">{val}</div>
                  </div>
                ))}
              </div>

              <p className="text-sm text-slate-300 leading-relaxed">
                {(fundamentalOut.explanation as string) || ''}
              </p>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-4">
                  <div className="font-semibold text-emerald-400 mb-2">Strengths</div>
                  <ul className="list-disc list-inside space-y-1 text-slate-300">
                    {((fundamentalOut.strengths as string[]) || []).map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-4">
                  <div className="font-semibold text-red-400 mb-2">Weaknesses & Missing Data</div>
                  <ul className="list-disc list-inside space-y-1 text-slate-300">
                    {((fundamentalOut.weaknesses as string[]) || []).map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                    {financials.missing_data.length > 0 && (
                      <li className="text-amber-300">
                        Missing provider fields: {financials.missing_data.join(', ')}
                      </li>
                    )}
                  </ul>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'technical' && (
            <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-base font-semibold text-white">Technical Indicator Summary</h3>
                <span className="px-2.5 py-1 rounded-full text-xs font-semibold uppercase bg-blue-500/15 text-blue-300 border border-blue-500/30">
                  Trend: {(technicalOut.trend_interpretation as string) || 'N/A'}
                </span>
              </div>
              <p className="text-sm text-slate-300">
                {(technicalOut.explanation as string) || ''}
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                {Object.entries((technicalOut.indicator_values as Record<string, unknown>) || {})
                  .filter(([k]) => k !== 'volume_trend')
                  .map(([k, v]) => (
                    <div key={k} className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
                      <div className="text-slate-400 uppercase text-[10px]">
                        {k.replace(/_/g, ' ')}
                      </div>
                      <div className="font-mono font-semibold text-white mt-1">
                        {v === null || v === undefined ? 'Unavailable' : String(v)}
                      </div>
                    </div>
                  ))}
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-4">
                  <div className="font-semibold text-emerald-400 mb-2">Bullish Signals</div>
                  <ul className="list-disc list-inside space-y-1 text-slate-300">
                    {((technicalOut.bullish_signals as string[]) || []).map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-4">
                  <div className="font-semibold text-red-400 mb-2">Bearish Signals</div>
                  <ul className="list-disc list-inside space-y-1 text-slate-300">
                    {((technicalOut.bearish_signals as string[]) || []).map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'news' && (
            <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Newspaper className="w-5 h-5 text-blue-400" />
                  <h3 className="text-base font-semibold text-white">
                    Financial News, Company Announcements & Sentiment
                  </h3>
                </div>
                <div className="text-xs px-2.5 py-1 rounded-full bg-purple-500/15 text-purple-300 border border-purple-500/30">
                  Sentiment: {(newsOut.overall_sentiment as string) || 'neutral'} (Score:{' '}
                  {String(newsOut.sentiment_score ?? 0)})
                </div>
              </div>

              <p className="text-sm text-slate-300">{(newsOut.explanation as string) || ''}</p>

              {/* Event Breakdown Pills */}
              {Boolean(newsOut.event_breakdown) && (
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
                  {[
                    ['Earnings', (newsOut.event_breakdown as Record<string, number>)?.earnings ?? 0],
                    [
                      'Acquisitions / M&A',
                      (newsOut.event_breakdown as Record<string, number>)?.acquisition_merger ?? 0,
                    ],
                    [
                      'Regulatory',
                      (newsOut.event_breakdown as Record<string, number>)?.regulatory ?? 0,
                    ],
                    [
                      'Capital Allocation',
                      (newsOut.event_breakdown as Record<string, number>)?.capital_allocation ?? 0,
                    ],
                    [
                      'Official Announcements',
                      (newsOut.event_breakdown as Record<string, number>)?.official_announcements ?? 0,
                    ],
                  ].map(([label, count]) => (
                    <div
                      key={String(label)}
                      className="bg-[#0d1322] border border-slate-800 rounded-lg px-3 py-2"
                    >
                      <div className="text-[10px] uppercase tracking-wider text-slate-400">
                        {label}
                      </div>
                      <div className="font-mono font-semibold text-white text-sm mt-0.5">
                        {count}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {((newsOut.limitations as string[]) || []).length > 0 && (
                <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 space-y-1">
                  {((newsOut.limitations as string[]) || []).map((lim, i) => (
                    <div key={i}>• {lim}</div>
                  ))}
                </div>
              )}

              {/* Conflicting Reports & Uncertain Information */}
              {(((newsOut.contradictory_news as string[]) || []).length > 0 ||
                ((newsOut.uncertain_information as string[]) || []).length > 0) && (
                <div className="bg-[#0d1322] border border-amber-500/30 rounded-xl p-4 space-y-2 text-xs">
                  <div className="font-semibold text-amber-300">
                    Conflicting Reports & Uncertain Information
                  </div>
                  <ul className="list-disc list-inside space-y-1 text-slate-300">
                    {((newsOut.contradictory_news as string[]) || []).map((c, i) => (
                      <li key={`c-${i}`}>{c}</li>
                    ))}
                    {((newsOut.uncertain_information as string[]) || []).map((u, i) => (
                      <li key={`u-${i}`} className="text-amber-200/90">
                        {u}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Corporate Events & Investor Relevance */}
              {((newsOut.corporate_events as Record<string, unknown>[]) || []).length > 0 && (
                <div className="space-y-2.5">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300">
                    Important Corporate Events & Investor Relevance
                  </h4>
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                    {((newsOut.corporate_events as Record<string, unknown>[]) || []).map(
                      (evt, i) => (
                        <div
                          key={i}
                          className="bg-[#0d1322] border border-slate-800 rounded-lg p-3.5 space-y-2 text-xs"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-semibold text-white">
                              {String(evt.title || '')}
                            </span>
                            <span className="px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 text-[10px] font-semibold uppercase shrink-0">
                              {String(evt.event_type || 'event').replace(/_/g, ' ')}
                            </span>
                          </div>
                          <p className="text-slate-300">{String(evt.summary || '')}</p>
                          <div className="p-2.5 rounded bg-purple-500/10 border border-purple-500/20 text-purple-200">
                            <span className="font-semibold text-purple-300">
                              Why it matters to investors:{' '}
                            </span>
                            {String(evt.investor_relevance || '')}
                          </div>
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                            <span>
                              {String(evt.source || 'Source')} ·{' '}
                              {evt.published_at
                                ? new Date(String(evt.published_at)).toLocaleString()
                                : 'Date unavailable'}
                            </span>
                            {Boolean(evt.url) && (
                              <a
                                href={String(evt.url)}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
                              >
                                Read Source <ExternalLink className="w-3 h-3" />
                              </a>
                            )}
                          </div>
                        </div>
                      )
                    )}
                  </div>
                </div>
              )}

              {/* Official Company Announcements & Filings */}
              {((newsOut.company_announcements as Record<string, unknown>[]) || []).length > 0 && (
                <div className="space-y-2.5">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-purple-300">
                    Official Company Announcements & Filings
                  </h4>
                  <div className="space-y-2">
                    {((newsOut.company_announcements as Record<string, unknown>[]) || []).map(
                      (ann, i) => (
                        <div
                          key={i}
                          className="bg-[#0d1322] border border-purple-500/25 rounded-lg p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                        >
                          <div className="min-w-0">
                            <div className="font-medium text-white">
                              {String(ann.title || '')}
                            </div>
                            <div className="text-[11px] text-slate-400 mt-0.5">
                              {String(ann.source || 'Official Source')} ·{' '}
                              {ann.published_at
                                ? new Date(String(ann.published_at)).toLocaleString()
                                : 'Date unavailable'}
                            </div>
                          </div>
                          {Boolean(ann.url) && (
                            <a
                              href={String(ann.url)}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300 shrink-0"
                            >
                              View Filing / Announcement <ExternalLink className="w-3 h-3" />
                            </a>
                          )}
                        </div>
                      )
                    )}
                  </div>
                </div>
              )}

              {/* News Feed */}
              <div className="space-y-3">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Classified News Articles
                </h4>
                {[
                  ...((newsOut.positive_news as Record<string, unknown>[]) || []),
                  ...((newsOut.negative_news as Record<string, unknown>[]) || []),
                  ...((newsOut.neutral_news as Record<string, unknown>[]) || []),
                ].map((art, i) => (
                  <div
                    key={i}
                    className="bg-[#0d1322] border border-slate-800 rounded-lg p-3.5 flex flex-col gap-1.5"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <span className="text-sm font-medium text-white">
                        {String(art.title || '')}
                      </span>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {Boolean(art.category) && art.category !== 'general' && (
                          <span className="px-2 py-0.5 rounded text-[10px] font-semibold uppercase bg-blue-500/15 text-blue-300">
                            {String(art.category).replace(/_/g, ' ')}
                          </span>
                        )}
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase ${
                            art.sentiment === 'positive'
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : art.sentiment === 'negative'
                              ? 'bg-red-500/20 text-red-300'
                              : 'bg-slate-700 text-slate-300'
                          }`}
                        >
                          {String(art.sentiment || 'neutral')}
                        </span>
                      </div>
                    </div>
                    <p className="text-xs text-slate-400">{String(art.explanation || '')}</p>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                      <span>
                        {String(art.source || 'Source')} ·{' '}
                        {art.published_at
                          ? new Date(String(art.published_at)).toLocaleString()
                          : 'Date unavailable'}
                      </span>
                      {Boolean(art.url) && (
                        <a
                          href={String(art.url)}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
                        >
                          Read Source <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === 'risk' && (
            <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-5 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Shield className="w-5 h-5 text-amber-400" />
                  <h3 className="text-base font-semibold text-white">Risk Assessment Breakdown</h3>
                </div>
                <div className="text-xs px-3 py-1 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 font-semibold uppercase">
                  {String(riskOut.overall_risk || 'medium')} Risk · Score:{' '}
                  {String(riskOut.risk_score ?? 50)}/100
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
                  <div className="text-slate-400">Overall Risk</div>
                  <div className="font-semibold uppercase text-white text-sm mt-1">
                    {String(riskOut.overall_risk || 'medium')}
                  </div>
                </div>
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
                  <div className="text-slate-400">Rule-Based Score</div>
                  <div className="font-mono font-semibold text-white text-sm mt-1">
                    {String(riskOut.risk_score ?? 50)} / 100
                  </div>
                </div>
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
                  <div className="text-slate-400">Historical Volatility</div>
                  <div className="font-mono font-semibold text-white text-sm mt-1">
                    {riskOut.historical_volatility_pct !== null &&
                    riskOut.historical_volatility_pct !== undefined
                      ? `${Number(riskOut.historical_volatility_pct).toFixed(2)}%`
                      : 'Unavailable'}
                  </div>
                </div>
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-3">
                  <div className="text-slate-400">Max Drawdown</div>
                  <div className="font-mono font-semibold text-white text-sm mt-1">
                    {riskOut.max_drawdown_pct !== null && riskOut.max_drawdown_pct !== undefined
                      ? `${Number(riskOut.max_drawdown_pct).toFixed(2)}%`
                      : 'Unavailable'}
                  </div>
                </div>
              </div>

              <p className="text-sm text-slate-300">{(riskOut.explanation as string) || ''}</p>

              {/* Conflicting Findings & Missing/Outdated Data */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
                <div className="bg-[#0d1322] border border-amber-500/25 rounded-lg p-4">
                  <div className="font-semibold text-amber-300 mb-2">
                    Conflicting Findings Across Agents
                  </div>
                  {((riskOut.conflicting_evidence as string[]) || []).length === 0 ? (
                    <p className="text-slate-400">No major cross-agent conflicts detected.</p>
                  ) : (
                    <ul className="list-disc list-inside space-y-1 text-slate-300">
                      {((riskOut.conflicting_evidence as string[]) || []).map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-4">
                  <div className="font-semibold text-blue-300 mb-2">
                    Missing or Outdated Information
                  </div>
                  {((riskOut.missing_or_outdated_data as string[]) || []).length === 0 ? (
                    <p className="text-slate-400">No missing or outdated data flags raised.</p>
                  ) : (
                    <ul className="list-disc list-inside space-y-1 text-slate-300">
                      {((riskOut.missing_or_outdated_data as string[]) || []).map((m, i) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              {/* Sector Risks */}
              {((riskOut.sector_risks as string[]) || []).length > 0 && (
                <div className="bg-[#0d1322] border border-slate-800 rounded-lg p-4 text-xs">
                  <div className="font-semibold text-purple-300 mb-1.5">
                    Sector-Related Risks
                  </div>
                  <ul className="space-y-1 text-slate-300">
                    {((riskOut.sector_risks as string[]) || []).map((s, i) => (
                      <li key={i}>• {s}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Alternative Scenarios */}
              {((riskOut.alternative_scenarios as Record<string, unknown>[]) || []).length > 0 && (
                <div className="space-y-2.5">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-blue-300">
                    Alternative Scenarios Analysis
                  </h4>
                  <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 text-xs">
                    {((riskOut.alternative_scenarios as Record<string, unknown>[]) || []).map(
                      (sc, i) => (
                        <div
                          key={i}
                          className="bg-[#0d1322] border border-slate-800 rounded-lg p-3.5 space-y-1.5"
                        >
                          <div className="font-semibold text-white">{String(sc.scenario)}</div>
                          <p className="text-slate-300">
                            <span className="text-slate-400">Triggers: </span>
                            {String(sc.trigger_conditions)}
                          </p>
                          <p className="text-slate-300">
                            <span className="text-slate-400">Risk Impact: </span>
                            {String(sc.risk_implication)}
                          </p>
                          <p className="text-[11px] text-amber-300/80">{String(sc.caveat)}</p>
                        </div>
                      )
                    )}
                  </div>
                </div>
              )}

              {/* Risk Factor Breakdown */}
              <div className="space-y-2.5">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Risk Factor Score Contributions
                </h4>
                {((riskOut.risk_factors as Record<string, unknown>[]) || []).map((rf, i) => (
                  <div
                    key={i}
                    className="bg-[#0d1322] border border-slate-800 rounded-lg p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <div>
                      <span className="font-semibold text-white">{String(rf.category)}</span>
                      <p className="text-slate-400 mt-0.5">{String(rf.rationale)}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span
                        className={`px-2 py-0.5 rounded uppercase text-[10px] font-semibold ${
                          rf.severity === 'high'
                            ? 'bg-red-500/20 text-red-300'
                            : rf.severity === 'medium'
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-emerald-500/20 text-emerald-300'
                        }`}
                      >
                        {String(rf.severity)}
                      </span>
                      <span className="font-mono text-slate-300">
                        +{String(rf.score_contribution)} pts
                      </span>
                    </div>
                  </div>
                ))}
              </div>

              {/* Uncertainty & Limitations */}
              {Boolean(riskOut.uncertainty_explanation) && (
                <div className="bg-amber-500/10 border border-amber-500/25 rounded-lg p-3.5 text-xs text-amber-100/90 space-y-1">
                  <div className="font-semibold text-amber-300">Uncertainty & Limitations</div>
                  <p>{String(riskOut.uncertainty_explanation)}</p>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
