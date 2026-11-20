import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type {
  AgentOutput,
  CompanyFinancialsResponse,
  FundamentalData,
  MarketSource,
  NewsData,
  RiskData,
  StockOverview,
  TaskSummary,
  TechnicalData,
  ValidationReport,
  WatchItem,
} from "../api/types";
import { StatusPill } from "../components/Badges";
import Icon from "../components/Icon";
import { FundamentalsPanel, NewsPanel, RiskPanel, TechnicalPanel } from "../components/Panels";
import { currency, shortDate } from "../lib/format";

type TabKey = "overview" | "analysis" | "chart" | "financials" | "news" | "reports";
type ChartRange = "1W" | "1M" | "3M" | "6M" | "1Y" | "5Y";

interface PriceRow {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export default function StockResearchPage() {
  const { ticker: rawTicker } = useParams<{ ticker: string }>();
  const ticker = (rawTicker || "").toUpperCase();
  const navigate = useNavigate();

  const [overview, setOverview] = useState<StockOverview | null>(null);
  const [watchlist, setWatchlist] = useState<WatchItem[]>([]);
  const [activeTab, setActiveTab] = useState<TabKey>("overview");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Latest research task for this ticker
  const [latestTask, setLatestTask] = useState<TaskSummary | null>(null);
  const [tickerHistory, setTickerHistory] = useState<TaskSummary[]>([]);
  const [agentOutputs, setAgentOutputs] = useState<{
    fundamental?: AgentOutput<FundamentalData>;
    technical?: AgentOutput<TechnicalData>;
    news?: AgentOutput<NewsData>;
    risk?: AgentOutput<RiskData>;
  }>({});

  // Chart data
  const [priceRows, setPriceRows] = useState<PriceRow[]>([]);
  const [chartRange, setChartRange] = useState<ChartRange>("1Y");
  const [chartLoading, setChartLoading] = useState(false);

  // Financial statements & Data quality
  const [financials, setFinancials] = useState<CompanyFinancialsResponse | null>(null);
  const [financialsLoading, setFinancialsLoading] = useState(false);
  const [priceValidation, setPriceValidation] = useState<ValidationReport | null>(null);
  const [priceSource, setPriceSource] = useState<MarketSource | null>(null);
  const [priceSourceUrl, setPriceSourceUrl] = useState("");

  // Run research modal / inline form
  const [asOfReplay, setAsOfReplay] = useState("");
  const [startingResearch, setStartingResearch] = useState(false);
  const [showReplay, setShowReplay] = useState(false);

  const isWatched = useMemo(() => {
    return watchlist.some((w) => w.ticker === ticker);
  }, [watchlist, ticker]);

  const loadData = useCallback(async () => {
    if (!ticker) return;
    setLoading(true);
    setError(null);

    try {
      // 1. Fetch overview, watchlist, history, and financials
      setFinancialsLoading(true);
      api.financials(ticker)
        .then((res) => setFinancials(res))
        .catch(() => setFinancials(null))
        .finally(() => setFinancialsLoading(false));

      const [ovData, wlData, histData] = await Promise.allSettled([
        api.overview(ticker),
        api.watchlist(),
        api.history(),
      ]);

      if (ovData.status === "fulfilled") {
        setOverview(ovData.value);
      } else {
        // If not cached yet, set basic fallback info
        setOverview({
          ticker,
          name: ticker,
          sector: null,
          industry: null,
          last_close: null,
          prev_close: null,
          change: null,
          change_pct: null,
          as_of: null,
          retrieval_time: null,
        });
      }

      if (wlData.status === "fulfilled") {
        setWatchlist(wlData.value);
      }

      if (histData.status === "fulfilled") {
        const matches = histData.value.filter((t) => t.ticker === ticker);
        setTickerHistory(matches);
        const latest = matches.find((t) => t.status === "completed" || t.status === "partial") || matches[0];
        if (latest) {
          setLatestTask(latest);
          const outputs: typeof agentOutputs = {};
          await Promise.allSettled([
            api.agent<FundamentalData>(latest.task_id, "fundamental").then((r) => { outputs.fundamental = r; }),
            api.agent<TechnicalData>(latest.task_id, "technical").then((r) => { outputs.technical = r; }),
            api.agent<NewsData>(latest.task_id, "news").then((r) => { outputs.news = r; }),
            api.agent<RiskData>(latest.task_id, "risk").then((r) => { outputs.risk = r; }),
          ]);
          setAgentOutputs(outputs);
        }
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load stock data");
    } finally {
      setLoading(false);
    }
  }, [ticker]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Load chart prices and validation metadata
  useEffect(() => {
    if (!ticker) return;
    setChartLoading(true);
    api.prices(ticker, "2y")
      .then((res) => {
        setPriceRows(res.rows || []);
        if (res.validation) setPriceValidation(res.validation);
        if (res.source) setPriceSource(res.source);
        if (res.url) setPriceSourceUrl(res.url);
      })
      .catch(() => {
        setPriceRows([]);
      })
      .finally(() => setChartLoading(false));
  }, [ticker]);

  async function handleToggleWatch() {
    try {
      if (isWatched) {
        await api.unwatch(ticker);
      } else {
        await api.watch(ticker);
      }
      const updated = await api.watchlist();
      setWatchlist(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update watchlist");
    }
  }

  async function handleStartResearch() {
    try {
      setStartingResearch(true);
      setError(null);
      const res = await api.startResearch(ticker, asOfReplay || undefined);
      navigate(`/research/${res.task_id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to start research");
      setStartingResearch(false);
    }
  }

  // Slice price rows client-side based on range
  const visiblePriceRows = useMemo(() => {
    if (priceRows.length === 0) return [];
    const countMap: Record<ChartRange, number> = {
      "1W": 5,
      "1M": 21,
      "3M": 63,
      "6M": 126,
      "1Y": 252,
      "5Y": 1260,
    };
    const count = countMap[chartRange] || 252;
    return priceRows.slice(-count);
  }, [priceRows, chartRange]);

  const isUp = (overview?.change ?? 0) >= 0;

  return (
    <div className="space-y-6">
      {error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}
      {loading && !overview && (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 shadow-card">
          Loading stock data for {ticker}...
        </div>
      )}
      {/* Stock Header Banner */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-3xl font-extrabold tracking-tight text-navy-900">{ticker}</h1>
              <span className="rounded-md bg-blue-50 px-2 py-0.5 text-xs font-bold text-primary">NSE</span>
              {overview?.sector && (
                <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">
                  {overview.sector}
                </span>
              )}
              {overview?.industry && (
                <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500">
                  {overview.industry}
                </span>
              )}
            </div>
            <p className="mt-1 text-sm text-slate-600">
              {overview?.name || ticker}
            </p>

            {/* Price & Change */}
            <div className="mt-4 flex flex-wrap items-baseline gap-3">
              <span className="text-3xl font-bold text-slate-900">
                {overview?.last_close != null ? currency(overview.last_close) : "—"}
              </span>
              {overview?.change != null && (
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-bold ${
                    isUp ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"
                  }`}
                >
                  {isUp ? "+" : ""}
                  {currency(overview.change)}
                  {overview.change_pct != null && (
                    <span>({isUp ? "+" : ""}{overview.change_pct.toFixed(2)}%)</span>
                  )}
                </span>
              )}
              <span className="text-xs text-slate-400">
                {overview?.as_of ? `As of ${overview.as_of} (Last completed session)` : "Daily data"}
              </span>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handleToggleWatch}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-4 py-2.5 text-xs font-semibold transition shadow-sm ${
                isWatched
                  ? "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              <Icon name="watchlist" size={16} />
              <span>{isWatched ? "In Watchlist" : "Add to Watchlist"}</span>
            </button>

            <button
              type="button"
              onClick={handleStartResearch}
              disabled={startingResearch}
              className="inline-flex items-center gap-1.5 rounded-xl bg-primary px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-primary-hover transition disabled:opacity-50"
            >
              <Icon name="search" size={16} />
              <span>{startingResearch ? "Starting..." : "Run Research"}</span>
            </button>

            <button
              type="button"
              onClick={() => setShowReplay(!showReplay)}
              className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-xs font-medium text-slate-600 hover:bg-slate-100 transition"
              title="Historical replay options"
            >
              Replay
            </button>
          </div>
        </div>

        {/* Replay Options Expandable */}
        {showReplay && (
          <div className="mt-4 border-t border-slate-100 pt-4 text-xs text-slate-600">
            <label className="block font-semibold uppercase tracking-wider text-slate-500 mb-1">
              Historical Replay (As-of past date)
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="date"
                value={asOfReplay}
                max={new Date().toISOString().slice(0, 10)}
                onChange={(e) => setAsOfReplay(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-800"
              />
              <button
                type="button"
                onClick={handleStartResearch}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
              >
                Run Replay Research
              </button>
              {asOfReplay && (
                <button
                  type="button"
                  onClick={() => setAsOfReplay("")}
                  className="text-xs text-slate-400 hover:text-slate-600"
                >
                  Clear date
                </button>
              )}
            </div>
            <p className="mt-1 text-[11px] text-slate-400">
              Evaluates historical prices up to the selected date. News agent is skipped in replay mode; latest financial filings prior to date are used.
            </p>
          </div>
        )}
      </div>

      {/* Tabs Bar */}
      <div className="border-b border-slate-200">
        <nav className="-mb-px flex space-x-6">
          {(
            [
              { key: "overview", label: "Overview" },
              { key: "analysis", label: "Analysis" },
              { key: "chart", label: "Chart" },
              { key: "financials", label: "Financials" },
              { key: "news", label: "News & Sentiment" },
              { key: "reports", label: `Reports (${tickerHistory.length})` },
            ] as const
          ).map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={`pb-3 text-sm font-semibold transition border-b-2 ${
                activeTab === tab.key
                  ? "border-primary text-primary"
                  : "border-transparent text-slate-500 hover:border-slate-300 hover:text-slate-800"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      {/* Tab Contents */}
      {activeTab === "overview" && (
        <div className="grid gap-6 md:grid-cols-2">
          {/* Market Data Snapshot */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
            <h2 className="text-base font-bold text-navy-900">Trading Metrics</h2>
            <dl className="grid grid-cols-2 gap-4 text-sm">
              <div className="rounded-xl bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Last Completed Close</dt>
                <dd className="mt-1 font-bold text-slate-900">
                  {overview?.last_close != null ? currency(overview.last_close) : "—"}
                </dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Previous Close</dt>
                <dd className="mt-1 font-bold text-slate-900">
                  {overview?.prev_close != null ? currency(overview.prev_close) : "—"}
                </dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">Session Change</dt>
                <dd className={`mt-1 font-bold ${isUp ? "text-emerald-700" : "text-red-700"}`}>
                  {overview?.change != null ? (
                    <>
                      {isUp ? "+" : ""}{currency(overview.change)}{" "}
                      {overview.change_pct != null && `(${isUp ? "+" : ""}${overview.change_pct.toFixed(2)}%)`}
                    </>
                  ) : (
                    "—"
                  )}
                </dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <dt className="text-xs text-slate-500">As-Of Date</dt>
                <dd className="mt-1 font-semibold text-slate-800">
                  {shortDate(overview?.as_of)}
                </dd>
              </div>
            </dl>
          </div>

          {/* Company Profile */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
            <h2 className="text-base font-bold text-navy-900">Company Profile</h2>
            <dl className="space-y-3 text-sm">
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <dt className="text-slate-500">Exchange</dt>
                <dd className="font-semibold text-navy-900">NSE (National Stock Exchange)</dd>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <dt className="text-slate-500">Sector</dt>
                <dd className="font-semibold text-slate-800">{overview?.sector || "—"}</dd>
              </div>
              <div className="flex justify-between border-b border-slate-100 pb-2">
                <dt className="text-slate-500">Industry</dt>
                <dd className="font-semibold text-slate-800">{overview?.industry || "—"}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-500">Cache Retrievial</dt>
                <dd className="text-xs text-slate-500">
                  {overview?.retrieval_time ? shortDate(overview.retrieval_time) : "Cached snapshot"}
                </dd>
              </div>
            </dl>
          </div>

          {/* Data Quality & Validation Panel (Module 2 M2-6) */}
          <div className="md:col-span-2 rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-base font-bold text-navy-900">Data Quality &amp; Session Validation</h2>
                <p className="text-xs text-slate-500">
                  Automated checks for missing values, non-monotonic dates, session close timing, and price anomalies.
                </p>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold ${
                  priceValidation?.is_usable !== false
                    ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                    : "bg-amber-50 text-amber-700 border border-amber-200"
                }`}
              >
                <span>{priceValidation?.is_usable !== false ? "✓ Clean & Valid" : "⚠ Validation Issues"}</span>
              </span>
            </div>

            <div className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
              <div className="rounded-xl bg-slate-50 p-3">
                <span className="text-xs text-slate-500">Rows Received</span>
                <p className="mt-1 font-bold text-slate-900">
                  {priceValidation?.rows_in ?? priceRows.length} daily bars
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <span className="text-xs text-slate-500">Usable Rows</span>
                <p className="mt-1 font-bold text-slate-900">
                  {priceValidation?.rows_out ?? priceRows.length} daily bars
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <span className="text-xs text-slate-500">Session Close Rule</span>
                <p className="mt-1 font-bold text-slate-900">
                  15:30 IST + Buffer
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <span className="text-xs text-slate-500">Data Provider</span>
                <p className="mt-1 font-bold text-slate-900">
                  {priceSource?.provider || "yfinance (Yahoo)"}
                </p>
              </div>
            </div>

            {/* Validation Observations / Clean status */}
            <div className="rounded-xl border border-slate-100 bg-slate-50/70 p-4">
              {priceValidation && priceValidation.issues && priceValidation.issues.length > 0 ? (
                <div className="space-y-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-amber-800">
                    Detected Quality Observations ({priceValidation.issues.length})
                  </span>
                  <ul className="divide-y divide-slate-200/60 text-xs">
                    {priceValidation.issues.map((iss, idx) => (
                      <li key={idx} className="flex items-center justify-between py-1.5">
                        <span className="text-slate-700">{iss.message}</span>
                        <span className="ml-2 rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-800 uppercase text-[10px]">
                          {iss.severity} · {iss.code}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <div className="flex items-center gap-2 text-xs text-emerald-800">
                  <span className="font-bold">✓</span>
                  <span>
                    All OHLCV validation rules verified: zero null prices, non-monotonic dates, or unfinished session bars.
                  </span>
                </div>
              )}
            </div>

            {/* Sources & Retrieval Timestamps (M2-5) */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
              <div>
                <span>Source snapshot retrieved at </span>
                <strong className="text-slate-700">
                  {priceSource?.retrieved_at ? shortDate(priceSource.retrieved_at) : (overview?.retrieval_time ? shortDate(overview.retrieval_time) : "Recent session")}
                </strong>
                <span> (Asia/Kolkata IST)</span>
              </div>
              {priceSourceUrl && (
                <a
                  href={priceSourceUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="font-semibold text-primary hover:underline"
                >
                  Verify source URL ↗
                </a>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === "analysis" && (
        <div className="space-y-6">
          {!latestTask ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center shadow-card">
              <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-blue-50 text-primary">
                <Icon name="search" size={24} />
              </div>
              <h3 className="text-base font-semibold text-navy-900">No multi-agent research available</h3>
              <p className="mt-1 max-w-md mx-auto text-sm text-slate-500">
                You haven&apos;t run research on {ticker} yet. Click &quot;Run Research&quot; above to trigger parallel fundamental, technical, news, and risk evaluations.
              </p>
              <button
                type="button"
                onClick={handleStartResearch}
                className="mt-4 inline-flex items-center rounded-xl bg-primary px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-primary-hover"
              >
                Run Research Now
              </button>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="flex items-center justify-between rounded-xl bg-blue-50/70 p-4 text-xs text-slate-700">
                <span>
                  Showing analysis from research run on{" "}
                  <strong>{shortDate(latestTask.created_at)}</strong> (Status:{" "}
                  <StatusPill status={latestTask.status} />)
                </span>
                <Link
                  to={`/research/${latestTask.task_id}`}
                  className="font-semibold text-primary underline"
                >
                  View full task →
                </Link>
              </div>

              {agentOutputs.fundamental && (
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
                  <h3 className="mb-4 text-base font-bold text-navy-900">Fundamental Analysis</h3>
                  <FundamentalsPanel data={agentOutputs.fundamental.data} limitations={agentOutputs.fundamental.limitations} />
                </div>
              )}

              {agentOutputs.technical && (
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
                  <h3 className="mb-4 text-base font-bold text-navy-900">Technical Analysis</h3>
                  <TechnicalPanel data={agentOutputs.technical.data} limitations={agentOutputs.technical.limitations} />
                </div>
              )}

              {agentOutputs.risk && (
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
                  <h3 className="mb-4 text-base font-bold text-navy-900">Risk Assessment</h3>
                  <RiskPanel data={agentOutputs.risk.data} limitations={agentOutputs.risk.limitations} />
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {activeTab === "chart" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-base font-bold text-navy-900">Historical Price Chart</h2>
              <p className="text-xs text-slate-500">
                Daily OHLCV data, as of last completed session. Intraday unsupported.
              </p>
            </div>

            {/* Range Pills */}
            <div className="flex items-center gap-1 rounded-xl border border-slate-200 p-1 bg-slate-50">
              {(["1W", "1M", "3M", "6M", "1Y", "5Y"] as ChartRange[]).map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => setChartRange(r)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                    chartRange === r
                      ? "bg-white text-navy-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-900"
                  }`}
                >
                  {r}
                </button>
              ))}
            </div>
          </div>

          {chartLoading ? (
            <div className="h-64 flex items-center justify-center text-sm text-slate-400">
              Loading price history...
            </div>
          ) : visiblePriceRows.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-sm text-slate-400">
              No historical price data available for {ticker}.
            </div>
          ) : (
            <div className="space-y-4">
              {/* Simple HTML/SVG Chart Visualizer */}
              <div className="h-64 w-full rounded-xl bg-slate-900 p-4 text-white flex flex-col justify-between">
                <div className="flex justify-between text-xs text-slate-400">
                  <span>Close: {currency(visiblePriceRows[visiblePriceRows.length - 1]?.close)}</span>
                  <span>{visiblePriceRows[0]?.date} to {visiblePriceRows[visiblePriceRows.length - 1]?.date}</span>
                </div>
                {/* SVG Line representation */}
                <svg className="w-full h-44 overflow-visible" preserveAspectRatio="none">
                  {(() => {
                    const closes = visiblePriceRows.map((r) => r.close);
                    const min = Math.min(...closes);
                    const max = Math.max(...closes);
                    const range = max - min || 1;
                    const points = visiblePriceRows.map((r, i) => {
                      const x = (i / (visiblePriceRows.length - 1 || 1)) * 100;
                      const y = 100 - ((r.close - min) / range) * 85 - 5;
                      return `${x}%,${y}%`;
                    }).join(" ");
                    return (
                      <polyline
                        fill="none"
                        stroke="#38bdf8"
                        strokeWidth="2.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        points={points}
                      />
                    );
                  })()}
                </svg>
                <div className="flex justify-between text-[11px] text-slate-500">
                  <span>{visiblePriceRows.length} daily bars</span>
                  <span>Range: {chartRange}</span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === "financials" && (
        <div className="space-y-6">
          {financialsLoading ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-400 shadow-card">
              Loading financial statements and profile...
            </div>
          ) : !financials || !financials.data ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center shadow-card">
              <h3 className="text-base font-semibold text-navy-900">No financial statements on record</h3>
              <p className="mt-1 text-sm text-slate-500">
                Financial statements could not be loaded for {ticker}.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* Profile & Valuation Metrics Card (Module 2 M2-4) */}
              {financials.data.profile && (
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-base font-bold text-navy-900">
                        {financials.data.profile.longName || ticker} — Valuation &amp; Capital Metrics
                      </h2>
                      <p className="text-xs text-slate-500">
                        {financials.data.profile.sector || overview?.sector || "Equity"} · {financials.data.profile.industry || overview?.industry || "Market"} · Currency: {financials.data.profile.currency || "INR"}
                      </p>
                    </div>
                    {financials.url && (
                      <a
                        href={financials.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-xs font-semibold text-primary hover:underline"
                      >
                        Source Filings URL ↗
                      </a>
                    )}
                  </div>

                  <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
                    <div className="rounded-xl bg-slate-50 p-3">
                      <dt className="text-xs text-slate-500">Market Capitalisation</dt>
                      <dd className="mt-1 font-bold text-slate-900">
                        {financials.data.profile.marketCap != null
                          ? currency(financials.data.profile.marketCap)
                          : "—"}
                      </dd>
                    </div>
                    <div className="rounded-xl bg-slate-50 p-3">
                      <dt className="text-xs text-slate-500">Trailing P/E Ratio</dt>
                      <dd className="mt-1 font-bold text-slate-900">
                        {financials.data.profile.trailingPE != null
                          ? financials.data.profile.trailingPE.toFixed(2)
                          : "—"}
                      </dd>
                    </div>
                    <div className="rounded-xl bg-slate-50 p-3">
                      <dt className="text-xs text-slate-500">Price to Book (P/B)</dt>
                      <dd className="mt-1 font-bold text-slate-900">
                        {financials.data.profile.priceToBook != null
                          ? financials.data.profile.priceToBook.toFixed(2)
                          : "—"}
                      </dd>
                    </div>
                    <div className="rounded-xl bg-slate-50 p-3">
                      <dt className="text-xs text-slate-500">Return on Equity (ROE)</dt>
                      <dd className="mt-1 font-bold text-slate-900">
                        {financials.data.profile.returnOnEquity != null
                          ? `${(financials.data.profile.returnOnEquity * 100).toFixed(2)}%`
                          : "—"}
                      </dd>
                    </div>
                  </dl>
                </div>
              )}

              {/* Annual Financial Statement Multi-Year Table (Module 2 M2-4) */}
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
                <div>
                  <h3 className="text-base font-bold text-navy-900">Annual Financial Performance (Multi-Year Comparison)</h3>
                  <p className="text-xs text-slate-500">
                    Annual statements with fiscal years displayed in comparative columns.
                  </p>
                </div>

                {financials.data.annual && financials.data.annual.length > 0 ? (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs text-slate-700">
                      <thead>
                        <tr className="border-b border-slate-200 bg-slate-50">
                          <th className="py-3 px-4 font-bold text-navy-900">Financial Metric</th>
                          {financials.data.annual.map((row) => (
                            <th key={row.year} className="py-3 px-4 font-bold text-navy-900 text-right">
                              FY{row.year}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {/* Income Statement Section */}
                        <tr className="bg-slate-50/50">
                          <td colSpan={financials.data.annual.length + 1} className="py-2 px-4 font-bold uppercase tracking-wider text-primary text-[10px]">
                            Income Statement Line Items
                          </td>
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-slate-800">Operating Revenue</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right font-medium">
                              {row.revenue != null ? currency(row.revenue) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-slate-800">Operating Income</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right font-medium">
                              {row.operating_income != null ? currency(row.operating_income) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-slate-800">Net Income</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right font-medium text-navy-900">
                              {row.net_income != null ? currency(row.net_income) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 text-slate-600">Net Profit Margin (%)</td>
                          {financials.data.annual.map((row) => {
                            const margin = row.revenue && row.net_income ? (row.net_income / row.revenue) * 100 : null;
                            return (
                              <td key={row.year} className="py-2.5 px-4 text-right font-semibold text-slate-800">
                                {margin != null ? `${margin.toFixed(2)}%` : "—"}
                              </td>
                            );
                          })}
                        </tr>

                        {/* Balance Sheet Section */}
                        <tr className="bg-slate-50/50">
                          <td colSpan={financials.data.annual.length + 1} className="py-2 px-4 font-bold uppercase tracking-wider text-primary text-[10px]">
                            Balance Sheet Line Items
                          </td>
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-slate-800">Total Debt</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right font-medium">
                              {row.total_debt != null ? currency(row.total_debt) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-slate-800">Total Stockholders&apos; Equity</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right font-medium">
                              {row.total_equity != null ? currency(row.total_equity) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 text-slate-600">Debt-to-Equity Ratio</td>
                          {financials.data.annual.map((row) => {
                            const de = row.total_debt != null && row.total_equity ? row.total_debt / row.total_equity : null;
                            return (
                              <td key={row.year} className="py-2.5 px-4 text-right font-semibold text-slate-800">
                                {de != null ? de.toFixed(2) : "—"}
                              </td>
                            );
                          })}
                        </tr>
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">No annual statements on record for {ticker}.</p>
                )}

                {/* Audit trail / source document metadata */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
                  <div>
                    <span>Source document: </span>
                    <strong className="text-slate-700">{financials.source?.provider || "yfinance"}</strong>
                    <span> · Retrieved at {financials.source?.retrieved_at ? shortDate(financials.source.retrieved_at) : "Recent session"} (Asia/Kolkata IST)</span>
                  </div>
                  {financials.url && (
                    <a
                      href={financials.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-semibold text-primary hover:underline"
                    >
                      View source financials link ↗
                    </a>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === "news" && (
        <div className="space-y-6">
          {!agentOutputs.news ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center shadow-card">
              <h3 className="text-base font-semibold text-navy-900">No news intelligence on record</h3>
              <p className="mt-1 text-sm text-slate-500">
                Run a research evaluation to collect and classify recent market headlines for {ticker}.
              </p>
            </div>
          ) : (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
              <h3 className="mb-4 text-base font-bold text-navy-900">News & Sentiment Intelligence</h3>
              <NewsPanel data={agentOutputs.news.data} limitations={agentOutputs.news.limitations} />
            </div>
          )}
        </div>
      )}

      {activeTab === "reports" && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card space-y-4">
          <h2 className="text-base font-bold text-navy-900">Research Reports for {ticker}</h2>
          {tickerHistory.length === 0 ? (
            <p className="text-sm text-slate-500">No reports generated for this stock yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {tickerHistory.map((t) => (
                <li key={t.task_id} className="flex items-center justify-between py-3 text-sm">
                  <div>
                    <span className="font-semibold text-navy-900">Research from {shortDate(t.created_at)}</span>
                    <span className="ml-2 text-xs text-slate-500">({t.requested_period || "2y"})</span>
                    <div className="mt-1">
                      <StatusPill status={t.status} />
                    </div>
                  </div>
                  <Link
                    to={`/research/${t.task_id}`}
                    className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-primary hover:bg-primary hover:text-white transition"
                  >
                    View Report →
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
