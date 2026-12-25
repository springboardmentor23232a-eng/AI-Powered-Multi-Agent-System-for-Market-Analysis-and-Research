/**
 * Full Multi-Agent Stock Research Platform (Features 8 & 9):
 * - JWT Authentication & User Workspace Preferences
 * - Stock Search across NSE/BSE & NYSE/Nasdaq
 * - Validated OHLCV Charts & Financial Statements
 * - Fundamental, Technical, News & Sentiment, Risk Agents
 * - Live SSE LangGraph Supervisor Orchestration & 10-Section Classified Reports (PDF + MD)
 * - Multiple Named Watchlists & Searchable/Comparable Research History
 */
import { useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  Bookmark,
  BookmarkPlus,
  Bot,
  Check,
  FileSpreadsheet,
  History,
  LogOut,
  Newspaper,
  Search,
  ShieldAlert,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  agentsApi,
  authApi,
  researchApi,
  stocksApi,
  watchlistApi,
  watchlistsApi,
} from "./api/client";
import AuthForm from "./components/AuthForm";
import FinancialsTable from "./components/FinancialsTable";
import FundamentalAnalysisView from "./components/FundamentalAnalysisView";
import NewsSentimentView from "./components/NewsSentimentView";
import ResearchHistoryView from "./components/ResearchHistoryView";
import ResearchReportView from "./components/ResearchReportView";
import RiskAnalysisView from "./components/RiskAnalysisView";
import StockChart from "./components/StockChart";
import TechnicalAnalysisView from "./components/TechnicalAnalysisView";
import WatchlistManager from "./components/WatchlistManager";
import WatchlistPanel from "./components/WatchlistPanel";

export default function App() {
  const [user, setUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(true);

  // Search state
  const [searchQuery, setSearchQuery] = useState("");
  const [marketFilter, setMarketFilter] = useState("ALL");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);

  // Selected stock & data
  const [selectedTicker, setSelectedTicker] = useState("");
  const [activeView, setActiveView] = useState("overview");
  const [period, setPeriod] = useState("1y");
  const [quote, setQuote] = useState(null);
  const [historyData, setHistoryData] = useState(null);
  const [financialsData, setFinancialsData] = useState(null);
  const [loadingStock, setLoadingStock] = useState(false);
  const [stockError, setStockError] = useState("");

  // Agent / Supervisor outputs + Live SSE state
  const [fundamentalData, setFundamentalData] = useState(null);
  const [loadingFundamental, setLoadingFundamental] = useState(false);
  const [technicalData, setTechnicalData] = useState(null);
  const [loadingTechnical, setLoadingTechnical] = useState(false);
  const [newsData, setNewsData] = useState(null);
  const [loadingNews, setLoadingNews] = useState(false);
  const [riskData, setRiskData] = useState(null);
  const [loadingRisk, setLoadingRisk] = useState(false);
  const [researchData, setResearchData] = useState(null);
  const [loadingResearch, setLoadingResearch] = useState(false);
  const [liveTaskStream, setLiveTaskStream] = useState(null);
  const eventSourceRef = useRef(null);

  // Watchlists & Research History + Comparison
  const [watchlist, setWatchlist] = useState([]);
  const [namedWatchlists, setNamedWatchlists] = useState([]);
  const [researchHistory, setResearchHistory] = useState([]);
  const [comparisonData, setComparisonData] = useState(null);
  const [comparing, setComparing] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem("auth_token");
    if (!token) {
      setAuthChecking(false);
      return;
    }

    authApi
      .me()
      .then((res) => {
        setUser(res.data);
        setMarketFilter(res.data.preferences?.preferred_market || "ALL");
        setPeriod(res.data.preferences?.default_period || "1y");
      })
      .catch(() => {
        localStorage.removeItem("auth_token");
      })
      .finally(() => setAuthChecking(false));
  }, []);

  useEffect(() => {
    if (!user) return;
    watchlistApi
      .list()
      .then((res) => setWatchlist(res.data.items || []))
      .catch(() => {});
    watchlistsApi
      .list()
      .then((res) => setNamedWatchlists(res.data.items || []))
      .catch(() => {});
    researchApi
      .history()
      .then((res) => setResearchHistory(res.data.items || []))
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
    };
  }, []);

  function handleAuthSuccess(loggedInUser) {
    setUser(loggedInUser);
    setMarketFilter(loggedInUser.preferences?.preferred_market || "ALL");
    setPeriod(loggedInUser.preferences?.default_period || "1y");
  }

  function handleLogout() {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
    localStorage.removeItem("auth_token");
    setUser(null);
    setWatchlist([]);
    setNamedWatchlists([]);
    setResearchHistory([]);
    setSelectedTicker("");
    setQuote(null);
    setHistoryData(null);
    setFinancialsData(null);
    setFundamentalData(null);
    setTechnicalData(null);
    setNewsData(null);
    setRiskData(null);
    setResearchData(null);
    setComparisonData(null);
  }

  function hydrateAgentsFromResearch(fullResearch) {
    const byName = {};
    (fullResearch.agent_results || []).forEach((item) => {
      if (item.status === "unavailable" || item.output_payload?.unavailable) {
        return;
      }
      byName[item.agent_name] = {
        agent_name: item.agent_name,
        input: item.input_payload,
        processing_steps: [],
        output: item.output_payload,
        sources: item.source_links || [],
        timestamp: item.created_at,
      };
    });
    if (byName.fundamental_agent) setFundamentalData(byName.fundamental_agent);
    if (byName.technical_agent) setTechnicalData(byName.technical_agent);
    if (byName.news_sentiment_agent) setNewsData(byName.news_sentiment_agent);
    if (byName.risk_agent) setRiskData(byName.risk_agent);
  }

  async function handleSearch(e) {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    setHasSearched(true);
    setStockError("");

    try {
      const res = await stocksApi.search(searchQuery.trim(), marketFilter, 10);
      const results = res.data.results || [];
      setSearchResults(results);
      if (results.length === 1) {
        loadStockDetails(results[0].symbol);
      }
    } catch (err) {
      setStockError(err.response?.data?.detail || "Stock search failed.");
    } finally {
      setSearching(false);
    }
  }

  async function loadStockDetails(ticker, chosenPeriod = period) {
    setSelectedTicker(ticker);
    if (activeView === "watchlists" || activeView === "history") {
      setActiveView("overview");
    }
    setLoadingStock(true);
    setStockError("");
    setFundamentalData(null);
    setTechnicalData(null);
    setNewsData(null);
    setRiskData(null);
    setResearchData(null);

    if (activeView === "fundamental") runFundamental(ticker);
    if (activeView === "technical") runTechnical(ticker, chosenPeriod);
    if (activeView === "news") runNews(ticker);
    if (activeView === "risk") runRisk(ticker, chosenPeriod);
    if (activeView === "report") runFullResearch(ticker, chosenPeriod);

    try {
      const [quoteRes, historyRes, financialsRes] = await Promise.allSettled([
        stocksApi.quote(ticker),
        stocksApi.history(ticker, chosenPeriod, "1d"),
        stocksApi.financials(ticker),
      ]);

      setQuote(quoteRes.status === "fulfilled" ? quoteRes.value.data : null);
      setHistoryData(
        historyRes.status === "fulfilled" ? historyRes.value.data : null
      );
      setFinancialsData(
        financialsRes.status === "fulfilled" ? financialsRes.value.data : null
      );

      if (
        quoteRes.status === "rejected" &&
        historyRes.status === "rejected" &&
        financialsRes.status === "rejected"
      ) {
        setStockError(
          quoteRes.reason?.response?.data?.detail ||
            `Failed to load data for ${ticker}.`
        );
      }
    } catch (err) {
      setStockError(
        err.response?.data?.detail || `Failed to load data for ${ticker}.`
      );
    } finally {
      setLoadingStock(false);
    }
  }

  async function runFundamental(ticker = selectedTicker) {
    if (!ticker) return;
    setLoadingFundamental(true);
    setStockError("");
    try {
      const res = await agentsApi.runFundamental(ticker);
      setFundamentalData(res.data);
    } catch (err) {
      setStockError(
        err.response?.data?.detail || "Fundamental Agent execution failed."
      );
    } finally {
      setLoadingFundamental(false);
    }
  }

  async function runTechnical(ticker = selectedTicker, chosenPeriod = period) {
    if (!ticker) return;
    setLoadingTechnical(true);
    setStockError("");
    const safePeriod = chosenPeriod === "1mo" ? "3mo" : chosenPeriod;
    try {
      const res = await agentsApi.runTechnical(ticker, safePeriod, "1d");
      setTechnicalData(res.data);
    } catch (err) {
      setStockError(
        err.response?.data?.detail || "Technical Agent execution failed."
      );
    } finally {
      setLoadingTechnical(false);
    }
  }

  async function runNews(ticker = selectedTicker) {
    if (!ticker) return;
    setLoadingNews(true);
    setStockError("");
    try {
      const res = await agentsApi.runNewsSentiment(ticker, 10);
      setNewsData(res.data);
    } catch (err) {
      setStockError(
        err.response?.data?.detail || "News & Sentiment Agent execution failed."
      );
    } finally {
      setLoadingNews(false);
    }
  }

  async function runRisk(ticker = selectedTicker, chosenPeriod = period) {
    if (!ticker) return;
    setLoadingRisk(true);
    setStockError("");
    const safePeriod = chosenPeriod === "1mo" ? "3mo" : chosenPeriod;
    try {
      const res = await agentsApi.runRisk(ticker, safePeriod);
      setRiskData(res.data);
    } catch (err) {
      setStockError(
        err.response?.data?.detail || "Risk Agent execution failed."
      );
    } finally {
      setLoadingRisk(false);
    }
  }

  async function runFullResearch(
    ticker = selectedTicker,
    chosenPeriod = period,
    options = {}
  ) {
    if (!ticker) return;
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }

    setActiveView("report");
    setLoadingResearch(true);
    setStockError("");
    const safePeriod = chosenPeriod === "1mo" ? "3mo" : chosenPeriod;

    try {
      const startRes = await researchApi.start(ticker, safePeriod, [], options);
      const taskId = startRes.data.task_id;
      setLiveTaskStream({
        task_id: taskId,
        status: "Pending",
        agent_statuses: {},
        messages: [`Started background task ${taskId} for ${ticker}...`],
      });

      const es = new EventSource(researchApi.streamUrl(taskId));
      eventSourceRef.current = es;

      es.onmessage = async (event) => {
        try {
          const payload = JSON.parse(event.data);
          setLiveTaskStream(payload);
          if (payload.done) {
            es.close();
            eventSourceRef.current = null;
            if (payload.status === "Failed") {
              setStockError(payload.error || "LangGraph workflow failed.");
              setLoadingResearch(false);
              return;
            }
            const detailRes = await researchApi.detail(taskId);
            setResearchData(detailRes.data);
            hydrateAgentsFromResearch(detailRes.data);
            const histRes = await researchApi.history();
            setResearchHistory(histRes.data.items || []);
            setLoadingResearch(false);
          }
        } catch (_err) {
          // Ignore malformed keepalive chunk
        }
      };

      es.onerror = async () => {
        es.close();
        eventSourceRef.current = null;
        try {
          const detailRes = await researchApi.detail(taskId);
          setResearchData(detailRes.data);
          hydrateAgentsFromResearch(detailRes.data);
          const histRes = await researchApi.history();
          setResearchHistory(histRes.data.items || []);
        } catch (_e) {
          setStockError("Lost live status stream connection.");
        } finally {
          setLoadingResearch(false);
        }
      };
    } catch (err) {
      setStockError(
        err.response?.data?.detail || "Failed to start LangGraph workflow."
      );
      setLoadingResearch(false);
    }
  }

  async function handleSelectHistory(taskId) {
    setLoadingResearch(true);
    setActiveView("report");
    setStockError("");
    try {
      const res = await researchApi.detail(taskId);
      const ticker = res.data.task.ticker;
      const savedPeriod = res.data.task.analysis_period || "1y";
      setSelectedTicker(ticker);
      setPeriod(savedPeriod);
      setResearchData(res.data);
      hydrateAgentsFromResearch(res.data);

      const [quoteRes, historyRes, financialsRes] = await Promise.allSettled([
        stocksApi.quote(ticker),
        stocksApi.history(ticker, savedPeriod, "1d"),
        stocksApi.financials(ticker),
      ]);
      setQuote(quoteRes.status === "fulfilled" ? quoteRes.value.data : null);
      setHistoryData(
        historyRes.status === "fulfilled" ? historyRes.value.data : null
      );
      setFinancialsData(
        financialsRes.status === "fulfilled" ? financialsRes.value.data : null
      );
    } catch (err) {
      setStockError("Failed to load saved research report.");
    } finally {
      setLoadingResearch(false);
    }
  }

  async function handleDeleteHistory(taskId) {
    try {
      await researchApi.remove(taskId);
      setResearchHistory((prev) => prev.filter((h) => h.task_id !== taskId));
      if (researchData?.task?.id === taskId) {
        setResearchData(null);
      }
    } catch (_err) {
      // Ignore
    }
  }

  async function handleFilterHistory(params) {
    try {
      const res = await researchApi.history(params);
      setResearchHistory(res.data.items || []);
    } catch (_err) {
      // Ignore
    }
  }

  async function handleCompareReports(taskA, taskB) {
    setComparing(true);
    try {
      const res = await researchApi.compare(taskA, taskB);
      setComparisonData(res.data);
    } catch (err) {
      setStockError(err.response?.data?.detail || "Report comparison failed.");
    } finally {
      setComparing(false);
    }
  }

  function handleTabSwitch(tab) {
    setActiveView(tab);
    if (tab === "fundamental" && !fundamentalData && selectedTicker) {
      runFundamental(selectedTicker);
    }
    if (tab === "technical" && !technicalData && selectedTicker) {
      runTechnical(selectedTicker, period);
    }
    if (tab === "news" && !newsData && selectedTicker) {
      runNews(selectedTicker);
    }
    if (tab === "risk" && !riskData && selectedTicker) {
      runRisk(selectedTicker, period);
    }
  }

  async function handlePeriodChange(newPeriod) {
    setPeriod(newPeriod);
    if (!selectedTicker) return;
    setLoadingStock(true);
    try {
      const historyRes = await stocksApi.history(selectedTicker, newPeriod, "1d");
      setHistoryData(historyRes.data);
      if (activeView === "technical" || technicalData) {
        runTechnical(selectedTicker, newPeriod);
      }
      if (activeView === "risk" || riskData) {
        runRisk(selectedTicker, newPeriod);
      }
    } catch (_err) {
      setStockError("Failed to refresh historical chart.");
    } finally {
      setLoadingStock(false);
    }
  }

  async function handleSaveToWatchlist() {
    if (!quote) return;
    try {
      const res = await watchlistApi.add({
        ticker: quote.symbol,
        exchange: quote.exchange,
        company_name: quote.company_name,
        is_saved: true,
      });
      setWatchlist((prev) => [res.data, ...prev]);
    } catch (_err) {
      // Ignore 409 if already in watchlist
    }
  }

  async function handleRemoveFromWatchlist(ticker) {
    try {
      await watchlistApi.remove(ticker);
      setWatchlist((prev) => prev.filter((item) => item.ticker !== ticker));
    } catch (_err) {
      // Ignore
    }
  }

  async function handleCreateWatchlist(payload) {
    const res = await watchlistsApi.create(payload);
    setNamedWatchlists((prev) => [res.data, ...prev]);
    return res.data;
  }

  async function handleDeleteWatchlist(id) {
    await watchlistsApi.remove(id);
    setNamedWatchlists((prev) => prev.filter((w) => w.id !== id));
  }

  async function handleAddStockToWatchlist(id, payload) {
    const res = await watchlistsApi.addStock(id, payload);
    setNamedWatchlists((prev) => prev.map((w) => (w.id === id ? res.data : w)));
  }

  async function handleRemoveStockFromWatchlist(id, symbol) {
    const res = await watchlistsApi.removeStock(id, symbol);
    setNamedWatchlists((prev) => prev.map((w) => (w.id === id ? res.data : w)));
  }

  async function handleUpdatePreferences(updates) {
    try {
      const res = await authApi.updatePreferences(updates);
      setUser((prev) => ({ ...prev, preferences: res.data }));
      if (updates.preferred_market) setMarketFilter(updates.preferred_market);
      if (updates.default_period) handlePeriodChange(updates.default_period);
    } catch (_err) {
      // Ignore
    }
  }

  if (authChecking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-400 text-sm">
        Restoring session...
      </div>
    );
  }

  if (!user) {
    return <AuthForm onAuthSuccess={handleAuthSuccess} />;
  }

  const isInWatchlist = watchlist.some((w) => w.ticker === quote?.symbol);

  const navTabs = [
    { id: "overview", label: "Overview & Financials", icon: FileSpreadsheet, requiresStock: true },
    { id: "fundamental", label: "Fundamental Agent", icon: BarChart3, requiresStock: true },
    { id: "technical", label: "Technical Agent", icon: Activity, requiresStock: true },
    { id: "news", label: "News & Sentiment", icon: Newspaper, requiresStock: true },
    { id: "risk", label: "Risk Agent", icon: ShieldAlert, requiresStock: true },
    { id: "report", label: "AI Research Report", icon: Bot, requiresStock: true },
    { id: "watchlists", label: "My Watchlists", icon: Bookmark, requiresStock: false },
    { id: "history", label: "History & Compare", icon: History, requiresStock: false },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Top Navbar */}
      <header className="border-b border-slate-800 bg-slate-900/70 backdrop-blur">
        <div className="mx-auto max-w-7xl px-4 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
              <TrendingUp className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-white">
                AI Multi-Agent Stock Research Platform
              </h1>
              <p className="text-[11px] text-slate-400">
                LangGraph Orchestration • SSE Live Status • PDF/MD Export • MongoDB
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="text-xs text-slate-300">
              Signed in as <strong className="text-white">{user.full_name}</strong>
            </span>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
            >
              <LogOut className="h-3.5 w-3.5" />
              Logout
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-4 py-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Sidebar */}
        <aside className="lg:col-span-3 space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-3 space-y-1">
            <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              Dashboard Navigation
            </div>
            {navTabs
              .filter((t) => !t.requiresStock || selectedTicker)
              .map((tab) => {
                const Icon = tab.icon;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => handleTabSwitch(tab.id)}
                    className={`w-full flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-semibold transition ${
                      activeView === tab.id
                        ? "bg-emerald-500 text-slate-950"
                        : "text-slate-300 hover:bg-slate-800/70"
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{tab.label}</span>
                  </button>
                );
              })}
          </div>

          <WatchlistPanel
            items={watchlist}
            selectedTicker={selectedTicker}
            onSelectTicker={(ticker) => loadStockDetails(ticker)}
            onRemoveTicker={handleRemoveFromWatchlist}
            preferences={user.preferences}
            onUpdatePreferences={handleUpdatePreferences}
            historyItems={researchHistory}
            activeTaskId={researchData?.task?.id}
            onSelectHistory={handleSelectHistory}
            onDeleteHistory={handleDeleteHistory}
          />
        </aside>

        {/* Right Main Workspace */}
        <section className="lg:col-span-9 space-y-5">
          {/* Stock Search Bar */}
          <form
            onSubmit={handleSearch}
            className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 flex flex-wrap gap-3"
          >
            <div className="relative flex-1 min-w-[220px]">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setHasSearched(false);
                }}
                placeholder="Search company or ticker (e.g. RELIANCE.NS, TCS, AAPL, MSFT)"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <select
              value={marketFilter}
              onChange={(e) => setMarketFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-emerald-500 focus:outline-none"
            >
              <option value="ALL">All Markets</option>
              <option value="INDIA">India (NSE/BSE)</option>
              <option value="US">US (NYSE/Nasdaq)</option>
            </select>

            <button
              type="submit"
              disabled={searching}
              className="rounded-lg bg-emerald-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60 transition"
            >
              {searching ? "Searching..." : "Search"}
            </button>
          </form>

          {/* Search Results Pills */}
          {searchResults.length > 0 ? (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4">
              <div className="text-xs font-medium text-slate-400 mb-2.5">
                Search Results ({searchResults.length})
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {searchResults.map((item) => (
                  <button
                    key={item.symbol}
                    type="button"
                    onClick={() => loadStockDetails(item.symbol)}
                    className={`flex items-center justify-between rounded-xl border p-3 text-left transition ${
                      selectedTicker === item.symbol
                        ? "border-emerald-500 bg-emerald-500/10"
                        : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-white">
                        {item.symbol}
                      </div>
                      <div className="text-xs text-slate-400 truncate">
                        {item.company_name}
                      </div>
                    </div>
                    <span className="ml-2 shrink-0 rounded-full border border-slate-700 bg-slate-900 px-2.5 py-0.5 text-[10px] font-medium text-slate-300">
                      {item.market} • {item.exchange || "EQ"}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            hasSearched &&
            !searching && (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4 text-xs text-slate-400">
                No matching stocks found for &ldquo;{searchQuery.trim()}&rdquo; under{" "}
                <span className="text-slate-200 font-medium">{marketFilter}</span>{" "}
                market. Try switching to All Markets or searching by company name/ticker.
              </div>
            )
          )}

          {stockError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
              {stockError}
            </div>
          )}

          {/* Selected Stock Quote Summary */}
          {quote && activeView !== "watchlists" && activeView !== "history" && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-xl font-bold text-white">
                    {quote.company_name || quote.symbol}
                  </h2>
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs font-mono text-slate-300">
                    {quote.symbol}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {quote.exchange || "Exchange N/A"} • {quote.sector || "Sector N/A"}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <div className="text-right mr-2">
                  <div className="text-2xl font-bold text-emerald-400">
                    {quote.currency || ""} {quote.current_price ?? "N/A"}
                  </div>
                  <div className="text-xs text-slate-400">
                    Prev Close: {quote.previous_close ?? "N/A"}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => runFullResearch(quote.symbol, period)}
                  disabled={loadingResearch}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-60 transition"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {loadingResearch ? "Running Live SSE..." : "Run Full AI Report"}
                </button>

                <button
                  type="button"
                  disabled={isInWatchlist}
                  onClick={handleSaveToWatchlist}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                    isInWatchlist
                      ? "bg-slate-800 text-emerald-400 cursor-default"
                      : "bg-sky-500 text-slate-950 hover:bg-sky-400"
                  }`}
                >
                  {isInWatchlist ? (
                    <>
                      <Check className="h-3.5 w-3.5" /> Saved
                    </>
                  ) : (
                    <>
                      <BookmarkPlus className="h-3.5 w-3.5" /> Watchlist
                    </>
                  )}
                </button>
              </div>
            </div>
          )}

          {/* Global Watchlists or History Views */}
          {activeView === "watchlists" ? (
            <WatchlistManager
              watchlists={namedWatchlists}
              selectedTicker={selectedTicker}
              quote={quote}
              onCreateWatchlist={handleCreateWatchlist}
              onDeleteWatchlist={handleDeleteWatchlist}
              onAddStockToWatchlist={handleAddStockToWatchlist}
              onRemoveStockFromWatchlist={handleRemoveStockFromWatchlist}
              onSelectStock={(ticker) => loadStockDetails(ticker)}
            />
          ) : activeView === "history" ? (
            <ResearchHistoryView
              items={researchHistory}
              activeTaskId={researchData?.task?.id}
              onFilter={handleFilterHistory}
              onOpenReport={handleSelectHistory}
              onDownloadPdf={(tid, tkr) => researchApi.downloadPdf(tid, tkr)}
              onDownloadMarkdown={(tid, tkr) => researchApi.downloadMarkdown(tid, tkr)}
              onDelete={handleDeleteHistory}
              onCompare={handleCompareReports}
              comparisonData={comparisonData}
              comparing={comparing}
            />
          ) : selectedTicker ? (
            <>
              <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-3">
                {navTabs
                  .filter((t) => t.requiresStock)
                  .map((tab) => {
                    const Icon = tab.icon;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => handleTabSwitch(tab.id)}
                        className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                          activeView === tab.id
                            ? "bg-emerald-500 text-slate-950"
                            : "border border-slate-800 bg-slate-900 text-slate-300 hover:bg-slate-800"
                        }`}
                      >
                        <Icon className="h-4 w-4" />
                        {tab.label}
                      </button>
                    );
                  })}
              </div>

              {activeView === "overview" && (
                <div className="space-y-5">
                  <StockChart
                    historyData={historyData}
                    period={period}
                    onPeriodChange={handlePeriodChange}
                    loading={loadingStock}
                  />
                  <FinancialsTable
                    financialsData={financialsData}
                    loading={loadingStock}
                  />
                </div>
              )}

              {activeView === "fundamental" && (
                <FundamentalAnalysisView
                  data={fundamentalData}
                  loading={loadingFundamental}
                  onRun={() => runFundamental(selectedTicker)}
                />
              )}

              {activeView === "technical" && (
                <TechnicalAnalysisView
                  data={technicalData}
                  loading={loadingTechnical}
                  onRun={() => runTechnical(selectedTicker, period)}
                />
              )}

              {activeView === "news" && (
                <NewsSentimentView
                  data={newsData}
                  loading={loadingNews}
                  onRun={() => runNews(selectedTicker)}
                />
              )}

              {activeView === "risk" && (
                <RiskAnalysisView
                  data={riskData}
                  loading={loadingRisk}
                  onRun={() => runRisk(selectedTicker, period)}
                />
              )}

              {activeView === "report" && (
                <ResearchReportView
                  data={researchData}
                  loading={loadingResearch}
                  liveStream={liveTaskStream}
                  onRun={(options) =>
                    runFullResearch(selectedTicker, period, options)
                  }
                />
              )}
            </>
          ) : (
            <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/30 p-10 text-center">
              <p className="text-sm text-slate-400">
                Search for any NSE/BSE (e.g.{" "}
                <button
                  type="button"
                  onClick={() => loadStockDetails("RELIANCE.NS")}
                  className="text-emerald-400 hover:underline font-medium"
                >
                  RELIANCE.NS
                </button>
                ,{" "}
                <button
                  type="button"
                  onClick={() => loadStockDetails("TCS.NS")}
                  className="text-emerald-400 hover:underline font-medium"
                >
                  TCS.NS
                </button>
                ) or US stock (
                <button
                  type="button"
                  onClick={() => loadStockDetails("AAPL")}
                  className="text-emerald-400 hover:underline font-medium"
                >
                  AAPL
                </button>
                ) to run the complete LangGraph Multi-Agent Research Workflow.
              </p>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
