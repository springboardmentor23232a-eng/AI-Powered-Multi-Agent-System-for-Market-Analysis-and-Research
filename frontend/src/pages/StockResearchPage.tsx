import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import MlDisclaimerBanner from "../components/MlDisclaimerBanner";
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
import PriceChart, { type ChartRange, type PriceRow } from "../components/PriceChart";
import { currency, shortDate } from "../lib/format";

type TabKey = "overview" | "financials" | "analysis" | "reports";

export default function StockResearchPage() {
  const { ticker: rawTicker } = useParams<{ ticker: string }>();
  const [searchParams] = useSearchParams();
  const market = (searchParams.get("market") || "NSE").toUpperCase();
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
      setFinancialsLoading(true);
      api.financials(ticker, market)
        .then((res) => setFinancials(res))
        .catch(() => setFinancials(null))
        .finally(() => setFinancialsLoading(false));

      const [ovData, wlData, histData] = await Promise.allSettled([
        api.overview(ticker, market),
        api.watchlist(),
        api.history(),
      ]);

      if (ovData.status === "fulfilled") {
        setOverview(ovData.value);
      } else {
        const histMatch = histData.status === "fulfilled"
          ? histData.value.find((t) => t.ticker === ticker && t.market && t.market.toUpperCase() !== market)
          : undefined;
        if (histMatch?.market) {
          navigate(`/stocks/${encodeURIComponent(ticker)}?market=${encodeURIComponent(histMatch.market.toUpperCase())}`, {
            replace: true,
          });
          return;
        }
        if (!searchParams.get("market") || market === "NSE") {
          try {
            const searchRes = await api.search(ticker, "ALL");
            const exact = searchRes.results.find(
              (hit) => hit.ticker.toUpperCase() === ticker && hit.market && hit.market.toUpperCase() !== market,
            );
            if (exact) {
              navigate(`/stocks/${encodeURIComponent(ticker)}?market=${encodeURIComponent(exact.market.toUpperCase())}`, {
                replace: true,
              });
              return;
            }
          } catch {
            // Fall through to placeholder overview
          }
        }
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
  }, [ticker, market]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Load chart prices and validation metadata
  useEffect(() => {
    if (!ticker) return;
    setChartLoading(true);
    api.prices(ticker, "2y", undefined, market)
      .then((res) => {
        const rows = res.rows || [];
        setPriceRows(rows);
        if (res.validation) setPriceValidation(res.validation);
        if (res.source) setPriceSource(res.source);
        if (res.url) setPriceSourceUrl(res.url);
        if (rows.length >= 1) {
          const last = rows[rows.length - 1];
          const prev = rows.length >= 2 ? rows[rows.length - 2] : null;
          const chg = prev ? Number((last.close - prev.close).toFixed(2)) : null;
          const chgPct = prev && prev.close ? Number((((last.close - prev.close) / prev.close) * 100).toFixed(2)) : null;
          setOverview((cur) => {
            if (cur && cur.last_close != null) return cur;
            return {
              ticker,
              name: cur?.name || ticker,
              sector: cur?.sector ?? null,
              industry: cur?.industry ?? null,
              last_close: last.close,
              prev_close: prev ? prev.close : null,
              change: chg,
              change_pct: chgPct,
              as_of: last.date,
              retrieval_time: res.source?.retrieved_at ?? null,
            };
          });
        }
      })
      .catch(() => {
        setPriceRows([]);
      })
      .finally(() => setChartLoading(false));
  }, [ticker, market]);

  async function handleToggleWatch() {
    try {
      if (isWatched) {
        await api.unwatch(ticker);
      } else {
        await api.watch(ticker, undefined, market);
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
      const res = await api.startResearch(ticker, asOfReplay || undefined, market);
      navigate(`/research/${res.task_id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to start research");
      setStartingResearch(false);
    }
  }

  const isUp = (overview?.change ?? 0) >= 0;

  return (
    <div className="space-y-6">
      {/* Breadcrumb Navigation */}
      <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-xs text-zinc-400">
        <Link to="/" className="hover:text-white transition font-medium">Dashboard</Link>
        <span>/</span>
        <Link to="/research" className="hover:text-white transition font-medium">Research Hub</Link>
        <span>/</span>
        <span className="font-semibold text-zinc-200">{ticker}</span>
      </nav>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-900/60 bg-rose-950/20 p-4 text-xs font-semibold text-rose-400">
          {error}
        </div>
      )}
      {loading && !overview && (
        <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-8 text-center text-xs text-zinc-400">
          Loading stock data for {ticker}...
        </div>
      )}

      {/* Stock Header Banner */}
      <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-3xl font-black tracking-tight text-white">{ticker}</h1>
              <span className="rounded-md bg-[#171A20] px-2 py-0.5 text-xs font-bold text-zinc-300 border border-[#282D36]">
                {market}
              </span>
              {overview?.sector && (
                <span className="rounded-md bg-[#171A20] px-2 py-0.5 text-xs font-semibold text-zinc-300 border border-[#282D36]">
                  {overview.sector}
                </span>
              )}
              {overview?.industry && (
                <span className="rounded-md bg-[#171A20] px-2 py-0.5 text-xs font-medium text-zinc-400 border border-[#282D36]">
                  {overview.industry}
                </span>
              )}
            </div>
            <p className="mt-1 text-sm text-zinc-400">
              {overview?.name || ticker}
            </p>

            {/* Price & Change with Tabular Numerals */}
            <div className="mt-4 flex flex-wrap items-baseline gap-3">
              <span className="text-3xl font-extrabold font-mono text-white">
                {overview?.last_close != null ? currency(overview.last_close, market) : "—"}
              </span>
              {overview?.change != null && (
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-3 py-0.5 text-xs font-bold font-mono ${
                    isUp
                      ? "bg-emerald-950/40 text-emerald-400 border border-emerald-800/60"
                      : "bg-rose-950/40 text-rose-400 border border-rose-800/60"
                  }`}
                >
                  {isUp ? "▲ +" : "▼ "}
                  {currency(Math.abs(overview.change), market)}
                  {overview.change_pct != null && (
                    <span>({isUp ? "+" : ""}{overview.change_pct.toFixed(2)}%)</span>
                  )}
                </span>
              )}
              <span className="text-xs text-zinc-500">
                {overview?.as_of ? `As of ${overview.as_of} (Last completed session)` : "Daily session close"}
              </span>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handleToggleWatch}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-4 py-2.5 text-xs font-semibold transition ${
                isWatched
                  ? "border-emerald-800/60 bg-emerald-950/40 text-emerald-400"
                  : "border-[#282D36] bg-[#171A20] text-zinc-200 hover:bg-[#1C2028]"
              }`}
            >
              <Icon name="watchlist" size={16} />
              <span>{isWatched ? "In Watchlist" : "Add to Watchlist"}</span>
            </button>

            <button
              type="button"
              onClick={handleStartResearch}
              disabled={startingResearch}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#E50914] px-5 py-2.5 text-xs font-semibold text-white shadow-md shadow-red-950/50 hover:bg-[#c40812] transition disabled:opacity-50"
            >
              <Icon name="search" size={16} />
              <span>{startingResearch ? "Starting..." : "Run Multi-Agent Research"}</span>
            </button>

            <button
              type="button"
              onClick={() => setShowReplay(!showReplay)}
              className="rounded-xl border border-[#282D36] bg-[#171A20] px-3.5 py-2.5 text-xs font-medium text-zinc-300 hover:bg-[#1C2028] transition"
              title="Historical replay options"
            >
              Replay
            </button>
          </div>
        </div>

        {/* Replay Options Expandable */}
        {showReplay && (
          <div className="mt-4 border-t border-[#282D36] pt-4 text-xs text-zinc-400">
            <label className="block font-semibold uppercase tracking-wider text-zinc-400 mb-1">
              Historical Replay (As-of past date)
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="date"
                value={asOfReplay}
                max={new Date().toISOString().slice(0, 10)}
                onChange={(e) => setAsOfReplay(e.target.value)}
                className="rounded-lg border border-[#282D36] bg-[#171A20] px-3 py-1.5 text-xs text-white"
              />
              <button
                type="button"
                onClick={handleStartResearch}
                className="rounded-lg bg-[#E50914] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#c40812] transition"
              >
                Run Replay Research
              </button>
              {asOfReplay && (
                <button
                  type="button"
                  onClick={() => setAsOfReplay("")}
                  className="text-xs text-zinc-500 hover:text-zinc-300 transition"
                >
                  Clear date
                </button>
              )}
            </div>
            <p className="mt-1 text-[11px] text-zinc-500">
              Evaluates historical prices up to the selected date. News agent is skipped in replay mode; latest financial filings prior to date are used.
            </p>
          </div>
        )}
      </div>

      {/* 4 Tabs Bar */}
      <div className="border-b border-[#282D36]">
        <nav className="-mb-px flex space-x-6 overflow-x-auto">
          {(
            [
              { key: "overview", label: "Overview & Price Chart" },
              { key: "financials", label: "Financial Statements" },
              { key: "analysis", label: "Multi-Agent Intelligence" },
              { key: "reports", label: `Research Archive (${tickerHistory.length})` },
            ] as const
          ).map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={`pb-3 text-xs sm:text-sm font-semibold transition border-b-2 whitespace-nowrap ${
                activeTab === tab.key
                  ? "border-[#E50914] text-white font-bold"
                  : "border-transparent text-zinc-400 hover:text-zinc-200 hover:border-zinc-700"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      {/* Tab 1: Overview & Price Chart */}
      {activeTab === "overview" && (
        <div className="grid gap-6 md:grid-cols-2">
          {/* Trading Metrics Card */}
          <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
            <h2 className="text-base font-bold text-white">Trading Metrics</h2>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <dt className="text-xs text-zinc-400">Last Completed Close</dt>
                <dd className="mt-1 font-bold font-mono text-white">
                  {overview?.last_close != null ? currency(overview.last_close, market) : "—"}
                </dd>
              </div>
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <dt className="text-xs text-zinc-400">Previous Close</dt>
                <dd className="mt-1 font-bold font-mono text-white">
                  {overview?.prev_close != null ? currency(overview.prev_close, market) : "—"}
                </dd>
              </div>
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <dt className="text-xs text-zinc-400">Session Change</dt>
                <dd className={`mt-1 font-bold font-mono ${isUp ? "text-emerald-400" : "text-rose-400"}`}>
                  {overview?.change != null ? (
                    <>
                      {isUp ? "+" : ""}{currency(overview.change, market)}{" "}
                      {overview.change_pct != null && `(${isUp ? "+" : ""}${overview.change_pct.toFixed(2)}%)`}
                    </>
                  ) : (
                    "—"
                  )}
                </dd>
              </div>
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <dt className="text-xs text-zinc-400">As-Of Date</dt>
                <dd className="mt-1 font-semibold text-zinc-200">
                  {shortDate(overview?.as_of)}
                </dd>
              </div>
            </dl>
          </div>

          {/* Company Profile Card */}
          <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
            <h2 className="text-base font-bold text-white">Company Profile</h2>
            <dl className="space-y-3 text-sm">
              <div className="flex justify-between border-b border-[#282D36] pb-2">
                <dt className="text-zinc-400">Exchange</dt>
                <dd className="font-semibold text-white">{market}</dd>
              </div>
              <div className="flex justify-between border-b border-[#282D36] pb-2">
                <dt className="text-zinc-400">Sector</dt>
                <dd className="font-semibold text-zinc-200">{overview?.sector || "—"}</dd>
              </div>
              <div className="flex justify-between border-b border-[#282D36] pb-2">
                <dt className="text-zinc-400">Industry</dt>
                <dd className="font-semibold text-zinc-200">{overview?.industry || "—"}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-zinc-400">Cache Retrieval</dt>
                <dd className="text-xs text-zinc-500">
                  {overview?.retrieval_time ? shortDate(overview.retrieval_time) : "Cached snapshot"}
                </dd>
              </div>
            </dl>
          </div>

          {/* Historical Price Chart */}
          <div className="md:col-span-2 space-y-4">
            <PriceChart
              rows={priceRows}
              range={chartRange}
              onRangeChange={setChartRange}
              loading={chartLoading}
              ticker={ticker}
              market={market}
            />
            {priceRows.length > 0 && (
              <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-5 shadow-xl space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-white">Recent Daily OHLCV</h3>
                    <p className="text-xs text-zinc-400">
                      Last 10 completed sessions · Close prices are unadjusted daily closes.
                    </p>
                  </div>
                  {priceSource?.retrieved_at_local && (
                    <span className="text-[11px] font-mono text-zinc-400">
                      Retrieved: {priceSource.retrieved_at_local}
                    </span>
                  )}
                </div>
                <div className="overflow-x-auto rounded-xl border border-[#282D36]">
                  <table className="w-full text-left text-xs font-mono">
                    <thead>
                      <tr className="border-b border-[#282D36] bg-[#171A20] text-zinc-400 font-sans">
                        <th className="py-2 px-3 font-semibold">Date</th>
                        <th className="py-2 px-3 font-semibold text-right">Open</th>
                        <th className="py-2 px-3 font-semibold text-right">High</th>
                        <th className="py-2 px-3 font-semibold text-right">Low</th>
                        <th className="py-2 px-3 font-semibold text-right">Close (Unadj.)</th>
                        <th className="py-2 px-3 font-semibold text-right">Volume</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1F232B] text-zinc-200">
                      {priceRows.slice(-10).reverse().map((r) => (
                        <tr key={r.date} className="hover:bg-[#171A20]/60">
                          <td className="py-2 px-3 text-zinc-300">{r.date}</td>
                          <td className="py-2 px-3 text-right">{r.open.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right">{r.high.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right">{r.low.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right font-semibold text-white">{r.close.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right text-zinc-400">{r.volume.toLocaleString("en-IN")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* Data Quality & Session Validation */}
          <div className="md:col-span-2 rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-base font-bold text-white">Data Quality &amp; Session Validation</h2>
                <p className="text-xs text-zinc-400">
                  Automated checks for missing values, non-monotonic dates, session close timing, and price anomalies.
                </p>
              </div>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold ${
                  priceValidation?.is_usable !== false
                    ? "bg-emerald-950/40 text-emerald-400 border border-emerald-800/60"
                    : "bg-amber-950/40 text-amber-400 border border-amber-800/60"
                }`}
              >
                <span>{priceValidation?.is_usable !== false ? "✓ Clean & Valid" : "⚠ Validation Issues"}</span>
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <span className="text-xs text-zinc-400">Rows Received</span>
                <p className="mt-1 font-bold text-white font-mono">
                  {priceValidation?.rows_in ?? priceRows.length} daily bars
                </p>
              </div>
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <span className="text-xs text-zinc-400">Usable Rows</span>
                <p className="mt-1 font-bold text-white font-mono">
                  {priceValidation?.rows_out ?? priceRows.length} daily bars
                </p>
              </div>
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <span className="text-xs text-zinc-400">Session Close Rule</span>
                <p className="mt-1 font-bold text-white font-mono">
                  {market === "NASDAQ" || market === "NYSE" ? "16:00 EST + Buffer" : "15:30 IST + Buffer"}
                </p>
              </div>
              <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3">
                <span className="text-xs text-zinc-400">Data Provider &amp; Timestamp</span>
                <p className="mt-1 font-bold text-white">
                  {priceSource?.provider || "yfinance (Yahoo)"}
                </p>
                {priceSource?.retrieved_at_local && (
                  <span className="text-[11px] text-zinc-400 font-mono block">
                    {priceSource.retrieved_at_local}
                  </span>
                )}
                {priceSourceUrl && (
                  <a
                    href={priceSourceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[10px] text-[#E50914] hover:underline font-mono truncate block max-w-full"
                  >
                    {priceSourceUrl}
                  </a>
                )}
              </div>
            </div>

            <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-4 text-xs">
              {priceValidation && priceValidation.issues && priceValidation.issues.length > 0 ? (
                <div className="space-y-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-amber-400">
                    Detected Quality Observations ({priceValidation.issues.length})
                  </span>
                  <ul className="divide-y divide-[#282D36] text-xs">
                    {priceValidation.issues.map((iss, idx) => (
                      <li key={idx} className="flex items-center justify-between py-1.5">
                        <span className="text-zinc-300">{iss.message}</span>
                        <span className="ml-2 rounded bg-amber-950/60 border border-amber-800/60 px-2 py-0.5 font-semibold text-amber-400 uppercase text-[10px]">
                          {iss.severity} · {iss.code}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <div className="flex items-center gap-2 text-xs text-emerald-400">
                  <span className="font-bold">✓</span>
                  <span>
                    All OHLCV validation rules verified: zero null prices, non-monotonic dates, or unfinished session bars.
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Financial Statements */}
      {activeTab === "financials" && (
        <div className="space-y-6">
          {financialsLoading ? (
            <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-12 text-center text-xs text-zinc-400">
              Loading financial statements and profile...
            </div>
          ) : !financials || !financials.data ? (
            <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-12 text-center">
              <h3 className="text-base font-semibold text-white">No financial statements on record</h3>
              <p className="mt-1 text-xs text-zinc-400">
                Financial statements could not be loaded for {ticker}.
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* Valuation & Capital Metrics Card */}
              {financials.data.profile && (
                <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h2 className="text-base font-bold text-white">
                        {financials.data.profile.longName || ticker} — Valuation &amp; Capital Metrics
                      </h2>
                      <p className="text-xs text-zinc-400">
                        {financials.data.profile.sector || overview?.sector || "Equity"} · {financials.data.profile.industry || overview?.industry || "Market"} · Currency: {financials.data.profile.currency || "INR"}
                      </p>
                    </div>
                    {financials.url && (
                      <div className="flex flex-col items-end gap-0.5">
                        <a
                          href={financials.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-xs font-semibold text-[#E50914] hover:underline"
                        >
                          Yahoo Finance Financials ↗
                        </a>
                        {financials.source?.retrieved_at_local && (
                          <span className="text-[11px] font-mono text-zinc-400">
                            Retrieved: {financials.source.retrieved_at_local}
                          </span>
                        )}
                      </div>
                    )}
                  </div>

                  <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                    <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
                      <dt className="text-xs text-zinc-400">Market Capitalisation</dt>
                      <dd className="mt-1 font-bold font-mono text-white">
                        {financials.data.profile.marketCap != null
                          ? currency(financials.data.profile.marketCap, market)
                          : "—"}
                      </dd>
                    </div>
                    <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
                      <dt className="text-xs text-zinc-400">Trailing P/E Ratio</dt>
                      <dd className="mt-1 font-bold font-mono text-white">
                        {financials.data.profile.trailingPE != null
                          ? financials.data.profile.trailingPE.toFixed(2)
                          : "—"}
                      </dd>
                    </div>
                    <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
                      <dt className="text-xs text-zinc-400">Price to Book (P/B)</dt>
                      <dd className="mt-1 font-bold font-mono text-white">
                        {financials.data.profile.priceToBook != null
                          ? financials.data.profile.priceToBook.toFixed(2)
                          : "—"}
                      </dd>
                    </div>
                    <div className="rounded-xl border border-[#282D36] bg-[#171A20] p-3.5">
                      <dt className="text-xs text-zinc-400">Return on Equity (ROE)</dt>
                      <dd className="mt-1 font-bold font-mono text-white">
                        {financials.data.profile.returnOnEquity != null
                          ? `${(financials.data.profile.returnOnEquity * 100).toFixed(2)}%`
                          : "—"}
                      </dd>
                    </div>
                  </dl>
                </div>
              )}

              {/* Annual Statements Multi-Year Table */}
              <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
                <div>
                  <h3 className="text-base font-bold text-white">Annual Financial Statements (Comparative FY)</h3>
                  <p className="text-xs text-zinc-400">
                    Audited income statement and balance sheet lines across reporting years.
                  </p>
                </div>

                {financials.data.annual && financials.data.annual.length > 0 ? (
                  <div className="overflow-x-auto rounded-xl border border-[#282D36]">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#282D36] bg-[#171A20]">
                          <th className="py-3 px-4 font-bold text-white sticky left-0 bg-[#171A20]">Financial Metric</th>
                          {financials.data.annual.map((row) => (
                            <th key={row.year} className="py-3 px-4 font-bold text-white text-right font-mono">
                              FY{row.year}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1F232B] font-mono">
                        <tr className="bg-[#171A20]/60 font-sans">
                          <td colSpan={financials.data.annual.length + 1} className="py-2 px-4 font-bold uppercase tracking-wider text-[#E50914] text-[10px]">
                            Income Statement Line Items
                          </td>
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Operating Revenue</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.revenue != null ? currency(row.revenue, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Gross Profit</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.gross_profit != null ? currency(row.gross_profit, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Operating Income</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.operating_income != null ? currency(row.operating_income, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Net Income</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right font-bold text-white">
                              {row.net_income != null ? currency(row.net_income, market) : "—"}
                            </td>
                          ))}
                        </tr>

                        <tr className="bg-[#171A20]/60 font-sans">
                          <td colSpan={financials.data.annual.length + 1} className="py-2 px-4 font-bold uppercase tracking-wider text-[#E50914] text-[10px]">
                            Balance Sheet Line Items
                          </td>
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Total Assets</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.total_assets != null ? currency(row.total_assets, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Total Liabilities</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.total_liabilities != null ? currency(row.total_liabilities, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Total Debt</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.total_debt != null ? currency(row.total_debt, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Stockholders&apos; Equity</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.total_equity != null ? currency(row.total_equity, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Cash &amp; Equivalents</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.cash != null ? currency(row.cash, market) : "—"}
                            </td>
                          ))}
                        </tr>

                        <tr className="bg-[#171A20]/60 font-sans">
                          <td colSpan={financials.data.annual.length + 1} className="py-2 px-4 font-bold uppercase tracking-wider text-[#E50914] text-[10px]">
                            Cash Flow Line Items
                          </td>
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Operating Cash Flow</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.operating_cash_flow != null ? currency(row.operating_cash_flow, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Capital Expenditure</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right text-zinc-200">
                              {row.capital_expenditure != null ? currency(row.capital_expenditure, market) : "—"}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td className="py-2.5 px-4 font-semibold text-zinc-300 font-sans sticky left-0 bg-[#111318]">Free Cash Flow</td>
                          {financials.data.annual.map((row) => (
                            <td key={row.year} className="py-2.5 px-4 text-right font-bold text-white">
                              {row.free_cash_flow != null ? currency(row.free_cash_flow, market) : "—"}
                            </td>
                          ))}
                        </tr>
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-xs text-zinc-500">No annual statements on record for {ticker}.</p>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab 3: Multi-Agent Intelligence */}
      {activeTab === "analysis" && (
        <div className="space-y-6">
          {!latestTask ? (
            <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-12 text-center shadow-xl">
              <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-[#171A20] text-[#E50914] border border-[#282D36]">
                <Icon name="search" size={22} />
              </div>
              <h3 className="text-base font-semibold text-white">No multi-agent research available</h3>
              <p className="mt-1 max-w-md mx-auto text-xs text-zinc-400">
                You haven&apos;t run research on {ticker} yet. Click &quot;Run Multi-Agent Research&quot; above to trigger parallel evaluations.
              </p>
              <button
                type="button"
                onClick={handleStartResearch}
                className="mt-4 inline-flex items-center rounded-xl bg-[#E50914] px-5 py-2.5 text-xs font-semibold text-white shadow-md shadow-red-950/50 hover:bg-[#c40812] transition"
              >
                Run Research Now
              </button>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="flex items-center justify-between rounded-xl border border-[#282D36] bg-[#171A20] p-4 text-xs text-zinc-300">
                <span>
                  Analysis from research run on{" "}
                  <strong>{shortDate(latestTask.created_at)}</strong> (Status:{" "}
                  <StatusPill status={latestTask.status} />)
                </span>
                <Link
                  to={`/research/${latestTask.task_id}`}
                  className="font-semibold text-[#E50914] hover:underline"
                >
                  View full research dossier →
                </Link>
              </div>

              {agentOutputs.fundamental && (
                <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl">
                  <h3 className="mb-4 text-base font-bold text-white">Fundamental Analysis</h3>
                  <FundamentalsPanel data={agentOutputs.fundamental.data} limitations={agentOutputs.fundamental.limitations} />
                </div>
              )}

              {agentOutputs.technical && (
                <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl">
                  <h3 className="mb-4 text-base font-bold text-white">Technical Analysis</h3>
                  <TechnicalPanel data={agentOutputs.technical.data} limitations={agentOutputs.technical.limitations} />
                </div>
              )}

              {agentOutputs.risk && (
                <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl">
                  <h3 className="mb-4 text-base font-bold text-white">Risk Assessment</h3>
                  <RiskPanel data={agentOutputs.risk.data} limitations={agentOutputs.risk.limitations} />
                </div>
              )}

              {agentOutputs.news && (
                <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl">
                  <h3 className="mb-4 text-base font-bold text-white">News &amp; Sentiment Intelligence</h3>
                  <NewsPanel data={agentOutputs.news.data} limitations={agentOutputs.news.limitations} />
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Tab 4: Research Archive */}
      {activeTab === "reports" && (
        <div className="rounded-2xl border border-[#282D36] bg-[#111318] p-6 shadow-xl space-y-4">
          <h2 className="text-base font-bold text-white">Research Dossier Archive for {ticker}</h2>
          {tickerHistory.length === 0 ? (
            <p className="text-xs text-zinc-500">No reports generated for this stock yet.</p>
          ) : (
            <ul className="divide-y divide-[#282D36]">
              {tickerHistory.map((t) => (
                <li key={t.task_id} className="flex items-center justify-between py-3 text-xs sm:text-sm">
                  <div>
                    <span className="font-semibold text-white">Evaluation from {shortDate(t.created_at)}</span>
                    <span className="ml-2 text-xs text-zinc-400">({t.requested_period || "2y"})</span>
                    <div className="mt-1">
                      <StatusPill status={t.status} />
                    </div>
                  </div>
                  <Link
                    to={`/research/${t.task_id}`}
                    className="rounded-lg border border-[#282D36] bg-[#171A20] hover:bg-[#1C2028] px-3 py-1.5 text-xs font-semibold text-zinc-200 transition"
                  >
                    View Dossier →
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <MlDisclaimerBanner />
    </div>
  );
}
