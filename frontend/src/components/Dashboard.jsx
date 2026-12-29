import { useEffect, useRef, useState } from "react";
import Plot from "react-plotly.js";
import api from "../api/client";

const MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"];
const PERIODS = ["1M", "3M", "6M", "1Y", "5Y"];
const POPULAR_TICKERS = {
  NSE: ["TCS", "RELIANCE", "INFY", "HDFCBANK", "WIPRO"],
  BSE: ["TCS", "RELIANCE", "INFY", "TATAMOTORS"],
  NASDAQ: ["AAPL", "MSFT", "NVDA", "TSLA", "GOOGL"],
  NYSE: ["JPM", "V", "KO", "DIS", "WMT"],
};
const AGENTS = [
  { id: "fundamental", name: "Fundamental Analysis Agent", desc: "Analyzes revenue growth, profitability, debt & financial stability, and valuation ratios (P/E, P/B, ROE)." },
  { id: "technical", name: "Technical Analysis Agent", desc: "Analyzes historical price trends, Simple Moving Average (SMA), Exponential Moving Average (EMA), Relative Strength Index (RSI), MACD, historical volatility, and predefined technical conditions." },
  { id: "sentiment", name: "News and Sentiment Analysis Agent", desc: "Retrieves recent financial news from permitted sources, analyzes official announcements (earnings, acquisitions, regulatory), classifies sentiment, and flags conflicting or uncertain reports." },
  { id: "risk", name: "Risk Analysis Agent", desc: "Analyzes historical volatility, maximum drawdown, financial and sector risks, cross-agent conflicts, missing or outdated data, alternative scenarios, and limitations." },
];
const TABS = [
  { id: "search", label: "Search & Market Data" },
  { id: "watchlist", label: "Watchlist" },
  { id: "agents", label: "Research Agents" },
  { id: "reports", label: "Reports & History" },
];
const REPORT_FEATURE_OPTIONS = [
  { key: "company_overview", label: "Company overview" },
  { key: "fundamental_analysis", label: "Fundamental analysis" },
  { key: "technical_analysis", label: "Technical analysis" },
  { key: "news_and_sentiment", label: "News and sentiment summary" },
  { key: "risk_assessment", label: "Risk assessment" },
  { key: "conflicting_findings", label: "Conflicting findings" },
];

function formatLocalTime(isoStr) {
  if (!isoStr) return "—";
  const hasTz = isoStr.endsWith("Z") || /[+-]\d{2}:\d{2}$/.test(isoStr);
  return new Date(hasTz ? isoStr : `${isoStr}Z`).toLocaleString();
}

function downloadBlob(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

const TICKER_DOMAINS = {
  TCS: "tcs.com",
  INFY: "infosys.com",
  RELIANCE: "ril.com",
  HDFCBANK: "hdfcbank.com",
  WIPRO: "wipro.com",
  HCLTECH: "hcltech.com",
  ICICIBANK: "icicibank.com",
  SBIN: "sbi.co.in",
  TATAMOTORS: "tatamotors.com",
  ITC: "itcportal.com",
  BHARTIARTL: "airtel.in",
  AAPL: "apple.com",
  MSFT: "microsoft.com",
  NVDA: "nvidia.com",
  TSLA: "tesla.com",
  GOOGL: "google.com",
  GOOG: "google.com",
  AMZN: "amazon.com",
  META: "meta.com",
  JPM: "jpmorganchase.com",
  V: "visa.com",
  KO: "coca-colacompany.com",
  DIS: "thewaltdisneycompany.com",
  WMT: "walmart.com",
};

function getDomainFromWebsite(website, ticker) {
  if (website) {
    try {
      const normalized = website.startsWith("http") ? website : `https://${website}`;
      return new URL(normalized).hostname.replace(/^www\./, "");
    } catch {
      // ignore invalid URL
    }
  }
  const base = String(ticker || "").split(".")[0].toUpperCase();
  return TICKER_DOMAINS[base] || "";
}

function CompanyLogo({ ticker, name, website, size = "md" }) {
  const [srcIdx, setSrcIdx] = useState(0);
  const rawTicker = String(ticker || "").trim().toUpperCase();
  const baseTicker = rawTicker.split(".")[0];
  const domain = getDomainFromWebsite(website, ticker);
  const sizeClass = size === "lg" ? "w-9 h-9 text-sm" : size === "sm" ? "w-5 h-5 text-[10px]" : "w-7 h-7 text-xs";
  const initials = String(baseTicker || name || "?").replace(/[^A-Za-z0-9]/g, "").slice(0, 2).toUpperCase() || "?";

  // Reset image fallback chain whenever the ticker changes
  useEffect(() => {
    setSrcIdx(0);
  }, [rawTicker, domain]);

  const candidates = [];
  if (rawTicker) {
    candidates.push(`https://assets.parqet.com/logos/symbol/${encodeURIComponent(rawTicker)}?format=png`);
  }
  if (baseTicker && baseTicker !== rawTicker) {
    candidates.push(`https://financialmodelingprep.com/image-stock/${encodeURIComponent(baseTicker)}.png`);
  } else if (baseTicker) {
    candidates.push(`https://financialmodelingprep.com/image-stock/${encodeURIComponent(baseTicker)}.png`);
  }
  if (domain) {
    candidates.push(`https://icons.duckduckgo.com/ip3/${encodeURIComponent(domain)}.ico`);
  }

  if (srcIdx >= candidates.length) {
    return (
      <span
        className={`${sizeClass} inline-flex shrink-0 items-center justify-center rounded-lg bg-indigo-600 font-bold text-white shadow-sm`}
        style={{ background: "linear-gradient(135deg, #4f46e5, #2563eb)", color: "#ffffff" }}
        aria-hidden="true"
      >
        {initials}
      </span>
    );
  }
  return (
    <img
      src={candidates[srcIdx]}
      alt={`${name || ticker} logo`}
      onError={() => setSrcIdx((i) => i + 1)}
      className={`${sizeClass} inline-block shrink-0 rounded-lg bg-white p-0.5 object-contain border border-slate-300 shadow-sm`}
    />
  );
}

export default function Dashboard({ user, onLogout }) {
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem("app_theme") || "dark";
    } catch {
      return "dark";
    }
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("app_theme", theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);
  const [activeTab, setActiveTab] = useState("search");
  const [market, setMarket] = useState("NSE");
  const [period, setPeriod] = useState("1Y");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searchMeta, setSearchMeta] = useState(null);
  const [searching, setSearching] = useState(false);
  const searchCacheRef = useRef({});
  const actionCacheRef = useRef({});
  const ACTION_CACHE_TTL_MS = 15 * 60 * 1000;

  const getActionCache = (key) => {
    const mem = actionCacheRef.current[key];
    if (mem && Date.now() - mem.ts < ACTION_CACHE_TTL_MS) return mem.data;
    try {
      const raw = sessionStorage.getItem(`srp_cache:${key}`);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (parsed && Date.now() - parsed.ts < ACTION_CACHE_TTL_MS) {
        actionCacheRef.current[key] = parsed;
        return parsed.data;
      }
      sessionStorage.removeItem(`srp_cache:${key}`);
    } catch {
      // ignore storage errors
    }
    return null;
  };
  const setActionCache = (key, data) => {
    const entry = { ts: Date.now(), data };
    actionCacheRef.current[key] = entry;
    try {
      sessionStorage.setItem(`srp_cache:${key}`, JSON.stringify(entry));
    } catch {
      // ignore quota errors
    }
  };
  const [watchlist, setWatchlist] = useState([]);
  const [history, setHistory] = useState([]);
  const [selectedTask, setSelectedTask] = useState(null);
  const [activeSection, setActiveSection] = useState("prices");
  const [statementTab, setStatementTab] = useState("income_statement");
  const [activeAgent, setActiveAgent] = useState(null);
  const [fundamentalResult, setFundamentalResult] = useState(null);
  const [loadingFundamental, setLoadingFundamental] = useState(false);
  const [technicalResult, setTechnicalResult] = useState(null);
  const [loadingTechnical, setLoadingTechnical] = useState(false);
  const [showTechnicalPage, setShowTechnicalPage] = useState(false);
  const [sentimentResult, setSentimentResult] = useState(null);
  const [loadingSentiment, setLoadingSentiment] = useState(false);
  const [showSentimentPage, setShowSentimentPage] = useState(false);
  const [riskResult, setRiskResult] = useState(null);
  const [loadingRisk, setLoadingRisk] = useState(false);
  const [showRiskPage, setShowRiskPage] = useState(false);
  const [supervisorQuery, setSupervisorQuery] = useState("");
  const [supervisorResult, setSupervisorResult] = useState(null);
  const [loadingSupervisor, setLoadingSupervisor] = useState(false);
  const [supervisorProgressPct, setSupervisorProgressPct] = useState(0);
  const [aiReport, setAiReport] = useState(null);
  const [loadingAiReport, setLoadingAiReport] = useState(false);
  const [selectedReportFeatures, setSelectedReportFeatures] = useState(REPORT_FEATURE_OPTIONS.map((f) => f.key));
  const [showSupervisorPage, setShowSupervisorPage] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [runningResearch, setRunningResearch] = useState(false);

  const loadWorkspace = async () => {
    try {
      const [prefRes, watchRes, histRes] = await Promise.all([
        api.get("/api/workspace/preferences"),
        api.get("/api/workspace/watchlist"),
        api.get("/api/workspace/research"),
      ]);
      setMarket(prefRes.data.market);
      setPeriod(prefRes.data.analysis_period);
      setWatchlist(watchRes.data);
      setHistory(histRes.data);
      if (histRes.data.length > 0 && !selectedTask) {
        setSelectedTask(histRes.data[0]);
      }
    } catch {
      setErrorMsg("Failed to load workspace data.");
    }
  };

  useEffect(() => {
    loadWorkspace();
  }, []);

  useEffect(() => {
    const trimmed = searchQuery.trim();
    if (trimmed.length < 2) {
      setSearchResults([]);
      setSearchMeta(null);
      setSearching(false);
      return;
    }

    const cacheKey = `${market}|${trimmed.toLowerCase()}`;
    const cached = searchCacheRef.current[cacheKey];
    if (cached) {
      setSearchResults(cached.results);
      setSearchMeta(cached.meta);
      setSearching(false);
      return;
    }

    let active = true;
    const timer = setTimeout(async () => {
      setSearching(true);
      setErrorMsg("");
      try {
        const res = await api.get("/api/workspace/stocks/search", {
          params: { query: trimmed, market },
        });
        if (!active) return;
        const results = res.data.results || [];
        const meta = {
          data_source: res.data.data_source,
          retrieved_at: res.data.retrieved_at,
        };
        searchCacheRef.current[cacheKey] = { results, meta };
        setSearchResults(results);
        setSearchMeta(meta);
      } catch {
        if (!active) return;
        setSearchResults([]);
        setSearchMeta(null);
      } finally {
        if (active) setSearching(false);
      }
    }, 150);

    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [searchQuery, market]);

  const savePreferences = async (newMarket, newPeriod) => {
    setMarket(newMarket);
    setPeriod(newPeriod);
    try {
      await api.put("/api/workspace/preferences", {
        market: newMarket,
        analysis_period: newPeriod,
      });
      setStatusMsg(`Preferences saved (${newMarket}, ${newPeriod}).`);
    } catch {
      setErrorMsg("Could not save preferences.");
    }
  };

  const addToWatchlist = async (item) => {
    setErrorMsg("");
    try {
      const res = await api.post("/api/workspace/watchlist", {
        ticker: item.ticker,
        company_name: item.company_name,
        market: item.market || market,
      });
      setWatchlist((prev) => [res.data, ...prev]);
      setStatusMsg(`Added ${res.data.ticker} to watchlist.`);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Could not add stock to watchlist.");
    }
  };

  const removeFromWatchlist = async (savedStockId) => {
    try {
      await api.delete(`/api/workspace/watchlist/${savedStockId}`);
      setWatchlist((prev) => prev.filter((s) => s.saved_stock_id !== savedStockId));
    } catch {
      setErrorMsg("Could not remove stock.");
    }
  };

  const launchResearch = async (ticker, tickerMarket = market, targetTab = "search") => {
    const key = `research|${String(ticker).toUpperCase()}|${String(tickerMarket).toUpperCase()}|${period}`;
    const cached = getActionCache(key);
    if (cached && cached.status === "Completed") {
      setSelectedTask(cached);
      setSearchResults([]);
      setErrorMsg("");
      setActiveTab(targetTab);
      setStatusMsg(`Loaded cached market data & report for ${cached.ticker}.`);
      return;
    }
    setRunningResearch(true);
    setErrorMsg("");
    setStatusMsg(`Collecting Yahoo Finance data & generating report for ${ticker} (${tickerMarket}, ${period})...`);
    try {
      const res = await api.post("/api/workspace/research", {
        ticker,
        market: tickerMarket,
        analysis_period: period,
      });
      setHistory((prev) => [res.data, ...prev]);
      setSelectedTask(res.data);
      setFundamentalResult(null);
      setSearchResults([]);
      if (res.data.status === "Completed") {
        setActionCache(key, res.data);
        setStatusMsg(`Market data & report ready for ${res.data.ticker}.`);
        setActiveTab(targetTab);
      } else {
        setStatusMsg(`Research failed for ${res.data.ticker}: ${res.data.error_message || "Unknown error"}`);
      }
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Research workflow failed.");
    } finally {
      setRunningResearch(false);
    }
  };

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (!searchQuery.trim() || runningResearch) return;
    const targetTicker = searchResults[0]?.ticker || searchQuery.trim().toUpperCase();
    const targetMarket = searchResults[0]?.market || market;
    launchResearch(targetTicker, targetMarket, "search");
  };

  const runFundamentalAgent = async (agent) => {
    setActiveAgent(agent);
    const target = selectedTask?.ticker || searchQuery.trim().toUpperCase();
    if (agent.id === "technical") {
      if (!target) {
        setErrorMsg("Enter or select a stock ticker first (e.g., RELIANCE, TCS, AAPL).");
        return;
      }
      const techMarket = selectedTask?.market || market;
      const techKey = `tech|${target}|${techMarket}|${period}`;
      const cachedTech = getActionCache(techKey);
      if (cachedTech) {
        setTechnicalResult(cachedTech);
        setShowTechnicalPage(true);
        setErrorMsg("");
        setStatusMsg(`Technical Analysis loaded immediately for ${cachedTech.yf_symbol} (${cachedTech.overall_trend}).`);
        return;
      }
      setLoadingTechnical(true);
      setErrorMsg("");
      try {
        const res = await api.post("/api/workspace/agents/technical", {
          ticker: target,
          market: techMarket,
          analysis_period: period,
        });
        setActionCache(techKey, res.data);
        setTechnicalResult(res.data);
        setShowTechnicalPage(true);
        setStatusMsg(`Technical Analysis completed for ${res.data.yf_symbol} (${res.data.overall_trend}).`);
      } catch (err) {
        setErrorMsg(err.response?.data?.detail || "Technical analysis failed.");
      } finally {
        setLoadingTechnical(false);
      }
      return;
    }
    if (agent.id === "sentiment") {
      if (!target) {
        setErrorMsg("Enter or select a stock ticker first (e.g., RELIANCE, TCS, AAPL).");
        return;
      }
      const sentMarket = selectedTask?.market || market;
      const sentKey = `sent|${target}|${sentMarket}`;
      const cachedSent = getActionCache(sentKey);
      if (cachedSent) {
        setSentimentResult(cachedSent);
        setShowSentimentPage(true);
        setErrorMsg("");
        setStatusMsg(`News & Sentiment Analysis loaded immediately for ${cachedSent.yf_symbol} (${cachedSent.overall_sentiment}).`);
        return;
      }
      setLoadingSentiment(true);
      setErrorMsg("");
      try {
        const res = await api.post("/api/workspace/agents/sentiment", {
          ticker: target,
          market: sentMarket,
        });
        setActionCache(sentKey, res.data);
        setSentimentResult(res.data);
        setShowSentimentPage(true);
        setStatusMsg(`News & Sentiment Analysis completed for ${res.data.yf_symbol} (${res.data.overall_sentiment}).`);
      } catch (err) {
        setErrorMsg(err.response?.data?.detail || "News and sentiment analysis failed.");
      } finally {
        setLoadingSentiment(false);
      }
      return;
    }
    if (agent.id === "risk") {
      if (!target) {
        setErrorMsg("Enter or select a stock ticker first (e.g., RELIANCE, TCS, AAPL).");
        return;
      }
      const riskMarket = selectedTask?.market || market;
      const riskKey = `risk|${target}|${riskMarket}|${period}`;
      const cachedRisk = getActionCache(riskKey);
      if (cachedRisk) {
        setRiskResult(cachedRisk);
        setShowRiskPage(true);
        setErrorMsg("");
        setStatusMsg(`Risk Analysis loaded immediately for ${cachedRisk.yf_symbol} (${cachedRisk.overall_risk_rating}).`);
        return;
      }
      setLoadingRisk(true);
      setErrorMsg("");
      try {
        const res = await api.post(
          "/api/workspace/agents/risk",
          {
            ticker: target,
            market: riskMarket,
            analysis_period: period,
          },
          { timeout: 25000 }
        );
        setActionCache(riskKey, res.data);
        setRiskResult(res.data);
        setShowRiskPage(true);
        setStatusMsg(`Risk Analysis completed for ${res.data.yf_symbol} (${res.data.overall_risk_rating}).`);
      } catch (err) {
        setErrorMsg(err.response?.data?.detail || "Risk analysis failed.");
      } finally {
        setLoadingRisk(false);
      }
      return;
    }
    if (agent.id !== "fundamental") {
      setStatusMsg(`${agent.name} selected for ${target || "selected stock"}.`);
      return;
    }
    if (!target) {
      setErrorMsg("Enter or select a stock ticker first (e.g., AAPL, MSFT, NVDA).");
      return;
    }
    const fundMarket = selectedTask?.market || market;
    const fundKey = `fund|${target}|${fundMarket}`;
    const cachedFund = getActionCache(fundKey);
    if (cachedFund) {
      setFundamentalResult(cachedFund);
      setCustomPeers([]);
      setShowFundamentalPage(true);
      setErrorMsg("");
      setStatusMsg(`Fundamental Analysis loaded immediately for ${cachedFund.ticker} (${cachedFund.data_source}).`);
      return;
    }
    setLoadingFundamental(true);
    setErrorMsg("");
    try {
      const res = await api.post("/api/workspace/agents/fundamental", {
        ticker: target,
        market: fundMarket,
      });
      setActionCache(fundKey, res.data);
      setFundamentalResult(res.data);
      setCustomPeers([]);
      setShowFundamentalPage(true);
      setStatusMsg(`Fundamental Analysis completed for ${res.data.ticker} (${res.data.data_source}).`);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Fundamental analysis failed.");
    } finally {
      setLoadingFundamental(false);
    }
  };


  const downloadSupervisorPdf = async (supData) => {
    if (!supData) return;
    try {
      const res = await api.post(
        "/api/workspace/agents/supervisor/pdf",
        {
          ticker: supData.ticker,
          market: supData.market,
          analysis_period: supData.analysis_period,
          research_query: supData.research_query || "",
          final_report: supData.final_report || "",
          conflicts: supData.conflicts || [],
        },
        { responseType: "blob" }
      );
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${supData.ticker}_${supData.market}_${supData.analysis_period}_supervisor_report.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch {
      setErrorMsg("Could not download Supervisor PDF report.");
    }
  };

  const toggleReportFeature = (key) => {
    setSelectedReportFeatures((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  };

  const getFilteredAiReport = (rep) => {
    if (!rep) return null;
    const active = new Set(selectedReportFeatures);
    const filteredSections = (rep.sections || []).filter((s) => active.has(s.key));
    const filteredSources = (rep.supporting_sources || []).filter((src) => {
      if (src.agent === "Fundamental Analysis Agent") return active.has("fundamental_analysis");
      if (src.agent === "Technical Analysis Agent") return active.has("technical_analysis");
      if (src.agent === "News and Sentiment Analysis Agent" || src.agent === "News Article") return active.has("news_and_sentiment");
      if (src.agent === "Risk Analysis Agent") return active.has("risk_assessment") || active.has("conflicting_findings");
      return true;
    });
    return {
      ...rep,
      sections: filteredSections,
      supporting_sources: filteredSources,
      markdown: null, // force backend to re-render markdown strictly from checked sections
    };
  };

  const generateAiReport = async () => {
    const target = selectedTask?.ticker || searchQuery.trim().toUpperCase();
    if (!target) {
      setErrorMsg("Enter or select a stock ticker first (e.g., RELIANCE, TCS, AAPL).");
      return;
    }
    if (selectedReportFeatures.length === 0) {
      setErrorMsg("Select at least one report feature checkbox before generating the report.");
      return;
    }
    const repMarket = selectedTask?.market || market;
    const sortedKey = [...selectedReportFeatures].sort().join(",");
    const repKey = `report|${target}|${repMarket}|${period}|${sortedKey}`;
    const cachedRep = getActionCache(repKey);
    if (cachedRep) {
      setAiReport(cachedRep);
      setErrorMsg("");
      setStatusMsg(`AI-Powered Research Report loaded immediately for ${cachedRep.ticker}.`);
      return;
    }
    setLoadingAiReport(true);
    setErrorMsg("");
    setStatusMsg(`Generating AI-Powered Research Report for ${target}...`);
    try {
      const res = await api.post(
        "/api/workspace/agents/report",
        {
          ticker: target,
          market: repMarket,
          analysis_period: period,
          selected_sections: selectedReportFeatures,
        },
        { timeout: 180000 }
      );
      setActionCache(repKey, res.data);
      setAiReport(res.data);
      setStatusMsg(`AI-Powered Research Report generated for ${res.data.ticker}.`);
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || "Could not generate AI research report.");
    } finally {
      setLoadingAiReport(false);
    }
  };

  const downloadAiReportPdf = async () => {
    const filtered = getFilteredAiReport(aiReport);
    if (!filtered) return;
    if (filtered.sections.length === 0) {
      setErrorMsg("Check at least one feature to include in the PDF report.");
      return;
    }
    try {
      const res = await api.post(
        "/api/workspace/agents/report/pdf",
        { report: filtered },
        { responseType: "blob" }
      );
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${aiReport.ticker}_${aiReport.market}_${aiReport.analysis_period}_ai_research_report.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch {
      setErrorMsg("Could not download AI research report PDF.");
    }
  };

  const downloadAiReportMarkdown = async () => {
    const filtered = getFilteredAiReport(aiReport);
    if (!filtered) return;
    if (filtered.sections.length === 0) {
      setErrorMsg("Check at least one feature to include in the Markdown report.");
      return;
    }
    try {
      const res = await api.post(
        "/api/workspace/agents/report/markdown",
        { report: filtered },
        { responseType: "blob" }
      );
      const blob = new Blob([res.data], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${aiReport.ticker}_${aiReport.market}_${aiReport.analysis_period}_ai_research_report.md`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch {
      setErrorMsg("Could not download AI research report Markdown.");
    }
  };

  const runSupervisorAgent = async () => {
    const target = selectedTask?.ticker || searchQuery.trim().toUpperCase();
    if (!target) {
      setErrorMsg("Enter or select a stock ticker first (e.g., RELIANCE, TCS, AAPL).");
      return;
    }
    const supMarket = selectedTask?.market || market;
    const supQuery = supervisorQuery.trim();
    const supKey = `sup|${target}|${supMarket}|${period}|${supQuery.toLowerCase()}`;
    const cachedSup = getActionCache(supKey);
    if (cachedSup) {
      setSupervisorProgressPct(cachedSup.progress_pct ?? 100);
      setSupervisorResult(cachedSup);
      setShowSupervisorPage(true);
      setErrorMsg("");
      setStatusMsg(`Supervisor Agent report loaded immediately for ${cachedSup.ticker} (100%).`);
      return;
    }
    setLoadingSupervisor(true);
    setSupervisorResult(null);
    setErrorMsg("");
    // Continue from last loaded percentage if retrying, otherwise start at 10%
    setSupervisorProgressPct((prev) => (prev > 0 && prev < 100 ? prev : 10));
    const timer = setInterval(() => {
      setSupervisorProgressPct((prev) => (prev < 92 ? Math.min(92, prev + 7) : prev));
    }, 800);
    try {
      const res = await api.post(
        "/api/workspace/agents/supervisor",
        {
          ticker: target,
          market: supMarket,
          analysis_period: period,
          research_query: supQuery,
        },
        { timeout: 180000 }
      );
      clearInterval(timer);
      setActionCache(supKey, res.data);
      setSupervisorProgressPct(res.data.progress_pct ?? 100);
      setSupervisorResult(res.data);
      setShowSupervisorPage(true);
      setStatusMsg(`Supervisor Agent completed orchestration for ${res.data.ticker} (100%).`);
    } catch (err) {
      clearInterval(timer);
      setErrorMsg(err.response?.data?.detail || "Supervisor orchestration failed.");
    } finally {
      setLoadingSupervisor(false);
    }
  };

  const compareCustomPeer = async (e) => {
    e.preventDefault();
    const sym = customPeerTicker.trim().toUpperCase();
    if (!sym || comparingPeer) return;
    setComparingPeer(true);
    setErrorMsg("");
    try {
      const res = await api.post("/api/workspace/agents/fundamental", {
        ticker: sym,
        market: selectedTask?.market || market,
      });
      const d = res.data;
      const rev = d.revenue_and_earnings?.latest_revenue;
      const peerRow = {
        ticker: d.ticker,
        category: d.data_source === "Financial Statements.csv" ? "CSV Peer" : (selectedTask?.market || market),
        year: d.revenue_and_earnings?.latest_year || "Live",
        revenue: rev !== null && rev !== undefined ? (d.currency === "USD (M)" ? rev : Number((rev / 1e6).toFixed(2))) : null,
        net_margin_pct: d.profitability?.net_profit_margin_pct ?? null,
        roe_pct: d.valuation_ratios?.roe_pct ?? d.profitability?.roe_pct ?? null,
        debt_to_equity: d.debt_and_stability?.debt_to_equity_ratio ?? null,
        pe_ratio: d.valuation_ratios?.pe_ratio ?? null,
      };
      setCustomPeers((prev) => [peerRow, ...prev.filter((x) => x.ticker !== peerRow.ticker)]);
      setCustomPeerTicker("");
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || `Could not compare with ${sym}.`);
    } finally {
      setComparingPeer(false);
    }
  };

  const [showFundamentalPage, setShowFundamentalPage] = useState(false);
  const [customPeerTicker, setCustomPeerTicker] = useState("");
  const [customPeers, setCustomPeers] = useState([]);
  const [comparingPeer, setComparingPeer] = useState(false);

  const downloadReportPdf = async (task) => {
    if (!task) return;
    try {
      const res = await api.get(`/api/workspace/research/${task.task_id}/pdf`, {
        responseType: "blob",
      });
      downloadBlob(
        `${task.ticker}_${task.market}_${task.analysis_period}_report.pdf`,
        res.data,
        "application/pdf"
      );
    } catch {
      setErrorMsg("Failed to download PDF report.");
    }
  };

  const downloadReportMarkdown = async (task) => {
    if (!task) return;
    try {
      const res = await api.get(`/api/workspace/research/${task.task_id}/markdown`, {
        responseType: "blob",
      });
      downloadBlob(
        `${task.ticker}_${task.market}_${task.analysis_period}_report.md`,
        res.data,
        "text/markdown;charset=utf-8"
      );
    } catch {
      setErrorMsg("Failed to download Markdown report.");
    }
  };

  const reportData = selectedTask?.report_data;
  const chartSeries = reportData?.series;
  const activeStatements = reportData?.financial_statements?.[statementTab] || [];

  const ohlcvRows = chartSeries
    ? chartSeries.dates
        .map((date, idx) => ({
          date,
          open: chartSeries.open?.[idx],
          high: chartSeries.high?.[idx],
          low: chartSeries.low?.[idx],
          close: chartSeries.close?.[idx],
          volume: chartSeries.volume?.[idx],
        }))
        .slice(-15)
        .reverse()
    : [];

  return (
    <div data-theme={theme} className="dashboard-root min-h-screen bg-slate-950 text-slate-100 transition-colors duration-200">
      <style>{`
        .dashboard-root[data-theme="light"] {
          background-color: #f1f5f9 !important;
          color: #0f172a !important;
        }
        .dashboard-root[data-theme="light"] header,
        .dashboard-root[data-theme="light"] nav {
          background-color: #ffffff !important;
          border-color: #e2e8f0 !important;
        }
        .dashboard-root[data-theme="light"] [class~="bg-slate-950"],
        .dashboard-root[data-theme="light"] [class*="bg-slate-950/"] {
          background-color: #f8fafc !important;
        }
        .dashboard-root[data-theme="light"] [class~="bg-slate-900"],
        .dashboard-root[data-theme="light"] [class*="bg-slate-900/"] {
          background-color: #ffffff !important;
        }
        .dashboard-root[data-theme="light"] [class~="bg-slate-800"],
        .dashboard-root[data-theme="light"] [class*="bg-slate-800/"] {
          background-color: #e2e8f0 !important;
          color: #0f172a !important;
        }
        .dashboard-root[data-theme="light"] [class~="bg-slate-700"],
        .dashboard-root[data-theme="light"] [class~="bg-slate-600"] {
          background-color: #cbd5e1 !important;
          color: #0f172a !important;
        }
        .dashboard-root[data-theme="light"] button[class*="bg-slate-800"],
        .dashboard-root[data-theme="light"] button[class*="bg-slate-900"] {
          background-color: #f1f5f9 !important;
          color: #0f172a !important;
          border-color: #94a3b8 !important;
        }
        .dashboard-root[data-theme="light"] button[class*="bg-slate-800"] *,
        .dashboard-root[data-theme="light"] button[class*="bg-slate-900"] * {
          color: #0f172a !important;
        }
        .dashboard-root[data-theme="light"] button[class*="bg-slate-800"]:hover,
        .dashboard-root[data-theme="light"] button[class*="bg-slate-900"]:hover {
          background-color: #e2e8f0 !important;
        }
        .dashboard-root[data-theme="light"] [class*="border-slate-700"],
        .dashboard-root[data-theme="light"] [class*="border-slate-800"],
        .dashboard-root[data-theme="light"] [class*="border-slate-900"] {
          border-color: #cbd5e1 !important;
        }
        .dashboard-root[data-theme="light"] [class*="divide-slate-"] > * {
          border-color: #e2e8f0 !important;
        }
        .dashboard-root[data-theme="light"] [class~="text-white"],
        .dashboard-root[data-theme="light"] [class~="text-slate-100"],
        .dashboard-root[data-theme="light"] [class~="text-slate-200"] {
          color: #0f172a !important;
        }
        .dashboard-root[data-theme="light"] [class~="text-slate-300"] {
          color: #1e293b !important;
        }
        .dashboard-root[data-theme="light"] [class~="text-slate-400"],
        .dashboard-root[data-theme="light"] [class~="text-slate-500"],
        .dashboard-root[data-theme="light"] [class~="text-slate-600"] {
          color: #334155 !important;
        }
        .dashboard-root[data-theme="light"] input,
        .dashboard-root[data-theme="light"] select,
        .dashboard-root[data-theme="light"] textarea {
          background-color: #ffffff !important;
          color: #0f172a !important;
          border-color: #64748b !important;
        }
        .dashboard-root[data-theme="light"] input::placeholder,
        .dashboard-root[data-theme="light"] textarea::placeholder {
          color: #64748b !important;
        }
        .dashboard-root[data-theme="light"] button[class~="bg-indigo-600"],
        .dashboard-root[data-theme="light"] button[class~="bg-emerald-600"],
        .dashboard-root[data-theme="light"] button[class~="bg-rose-600"],
        .dashboard-root[data-theme="light"] button[class~="bg-amber-600"],
        .dashboard-root[data-theme="light"] button[class~="bg-blue-600"],
        .dashboard-root[data-theme="light"] button[class~="bg-indigo-500"],
        .dashboard-root[data-theme="light"] button[class~="bg-indigo-600"] *,
        .dashboard-root[data-theme="light"] button[class~="bg-emerald-600"] *,
        .dashboard-root[data-theme="light"] button[class~="bg-rose-600"] *,
        .dashboard-root[data-theme="light"] button[class~="bg-amber-600"] *,
        .dashboard-root[data-theme="light"] button[class~="bg-blue-600"] * {
          color: #ffffff !important;
        }
        .dashboard-root[data-theme="light"] button[class*="hover:bg-indigo-600"]:hover {
          background-color: #4f46e5 !important;
          color: #ffffff !important;
          border-color: #4338ca !important;
        }
        .dashboard-root[data-theme="light"] button[class*="hover:bg-indigo-600"]:hover * {
          color: #ffffff !important;
        }
        .dashboard-root[data-theme="light"] [class*="bg-emerald-950"],
        .dashboard-root[data-theme="light"] [class*="bg-emerald-900"] {
          background-color: #d1fae5 !important;
          border-color: #6ee7b7 !important;
        }
        .dashboard-root[data-theme="light"] [class*="text-emerald-200"],
        .dashboard-root[data-theme="light"] [class*="text-emerald-300"],
        .dashboard-root[data-theme="light"] [class*="text-emerald-400"] {
          color: #065f46 !important;
        }
        .dashboard-root[data-theme="light"] [class*="bg-rose-950"],
        .dashboard-root[data-theme="light"] [class*="bg-rose-900"] {
          background-color: #ffe4e6 !important;
          border-color: #fda4af !important;
        }
        .dashboard-root[data-theme="light"] [class*="text-rose-200"],
        .dashboard-root[data-theme="light"] [class*="text-rose-300"],
        .dashboard-root[data-theme="light"] [class*="text-rose-400"] {
          color: #9f1239 !important;
        }
        .dashboard-root[data-theme="light"] [class*="bg-amber-950"],
        .dashboard-root[data-theme="light"] [class*="bg-amber-900"] {
          background-color: #fef3c7 !important;
          border-color: #fcd34d !important;
        }
        .dashboard-root[data-theme="light"] [class*="text-amber-200"],
        .dashboard-root[data-theme="light"] [class*="text-amber-300"],
        .dashboard-root[data-theme="light"] [class*="text-amber-400"] {
          color: #92400e !important;
        }
        .dashboard-root[data-theme="light"] [class*="bg-indigo-950"],
        .dashboard-root[data-theme="light"] [class*="bg-indigo-900"] {
          background-color: #e0e7ff !important;
          border-color: #a5b4fc !important;
        }
        .dashboard-root[data-theme="light"] [class*="text-indigo-200"],
        .dashboard-root[data-theme="light"] [class*="text-indigo-300"],
        .dashboard-root[data-theme="light"] [class*="text-indigo-400"] {
          color: #1e1b4b !important;
        }
        .dashboard-root[data-theme="light"] .js-plotly-plot text,
        .dashboard-root[data-theme="light"] .js-plotly-plot .annotation-text {
          fill: #0f172a !important;
        }
        .dashboard-root[data-theme="light"] .js-plotly-plot .gridlayer path {
          stroke: #cbd5e1 !important;
        }
        .dashboard-root[data-theme="light"] .js-plotly-plot .zerolinelayer path {
          stroke: #94a3b8 !important;
        }
        .dashboard-root[data-theme="light"] .js-plotly-plot .legend .bg {
          fill: rgba(255, 255, 255, 0.9) !important;
          stroke: #cbd5e1 !important;
        }
      `}</style>
      <header className="border-b border-slate-800 bg-slate-900/70 backdrop-blur px-6 py-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">Multi-Agent Stock Research Platform</h1>
          <p className="text-xs text-slate-400">Welcome back, {user.full_name} ({user.email})</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
            title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
            aria-label={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
            className="rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3 py-1.5 text-sm text-slate-200 flex items-center gap-1.5"
          >
            <span>{theme === "dark" ? "☀️" : "🌙"}</span>
            <span>{theme === "dark" ? "Light Mode" : "Dark Mode"}</span>
          </button>
          <button
            onClick={onLogout}
            className="rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3 py-1.5 text-sm text-slate-200"
          >
            Sign Out
          </button>
        </div>
      </header>

      {/* Dedicated Full-Page Fundamental Analysis View */}
      {showFundamentalPage && fundamentalResult ? (
        <main className="max-w-7xl mx-auto p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setShowFundamentalPage(false)}
              className="rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-4 py-2 text-sm font-medium text-white"
            >
              ← Back to Dashboard
            </button>
            <span className="text-xs text-slate-400">Source: {fundamentalResult.data_source}</span>
          </div>

          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-4">
              <div>
                <h2 className="text-2xl font-bold text-white flex items-center gap-3">
                  <CompanyLogo
                    ticker={fundamentalResult.yf_symbol || fundamentalResult.ticker}
                    name={fundamentalResult.company_name}
                    website={selectedTask?.raw_data?.company_profile?.website}
                    size="lg"
                  />
                  <span>{fundamentalResult.company_name}</span>
                </h2>
                <p className="text-xs text-slate-400">
                  Ticker: {fundamentalResult.yf_symbol} · Overall Financial Condition:{" "}
                  <span className="text-emerald-400 font-semibold">{fundamentalResult.condition_rating}</span>
                </p>
              </div>
            </div>

            {/* 1. Separate Revenue & Earnings Analysis */}
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 space-y-3">
              <h3 className="text-sm font-semibold text-indigo-300 uppercase tracking-wide">
                Revenue &amp; Earnings Analysis
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Latest Revenue</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.revenue_and_earnings?.latest_revenue?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Revenue Year-over-Year (YoY) Growth</div>
                  <div className="text-sm font-bold text-emerald-400">
                    {fundamentalResult.revenue_and_earnings?.revenue_yoy_growth_pct ?? "—"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Compound Annual Growth Rate (CAGR)</div>
                  <div className="text-sm font-bold text-indigo-300">
                    {fundamentalResult.revenue_and_earnings?.revenue_cagr_pct ?? "—"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Net Income</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.revenue_and_earnings?.latest_net_income?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Net Income Year-over-Year (YoY)</div>
                  <div className="text-sm font-bold text-emerald-400">
                    {fundamentalResult.revenue_and_earnings?.net_income_yoy_growth_pct ?? "—"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Earnings Per Share (EPS) / EBITDA</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.revenue_and_earnings?.latest_eps ?? "N/A"} /{" "}
                    {fundamentalResult.revenue_and_earnings?.ebitda?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
              </div>
            </div>

            {/* 2. Separate Profitability Analysis */}
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 space-y-3">
              <h3 className="text-sm font-semibold text-indigo-300 uppercase tracking-wide">
                Profitability Analysis
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Gross Profit Margin</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.profitability?.gross_margin_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Net Profit Margin</div>
                  <div className="text-sm font-bold text-emerald-400">
                    {fundamentalResult.profitability?.net_profit_margin_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Return on Equity (ROE)</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.profitability?.roe_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Return on Assets (ROA)</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.profitability?.roa_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Return on Investment (ROI) / Free Cash Flow (FCF) per Share</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.profitability?.roi_pct ?? "—"}% /{" "}
                    {fundamentalResult.profitability?.free_cash_flow_per_share ?? "—"}
                  </div>
                </div>
              </div>
            </div>

            {/* 3. Separate Debt & Financial Stability Analysis */}
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 space-y-3">
              <h3 className="text-sm font-semibold text-indigo-300 uppercase tracking-wide">
                Debt &amp; Financial Stability Analysis
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Debt-to-Equity (D/E) Ratio</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.debt_and_stability?.debt_to_equity_ratio ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Current Ratio</div>
                  <div className="text-sm font-bold text-white">
                    {fundamentalResult.debt_and_stability?.current_ratio ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Financial Stability Rating</div>
                  <div className="text-sm font-bold text-emerald-400">
                    {fundamentalResult.debt_and_stability?.stability_rating ?? "N/A"}
                  </div>
                </div>
              </div>
            </div>

            {/* 4. Separate Financial Ratios (P/E, P/B, ROE) */}
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 space-y-3">
              <h3 className="text-sm font-semibold text-indigo-300 uppercase tracking-wide">
                Financial Ratios (Price-to-Earnings, Price-to-Book, Return on Equity)
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Price-to-Earnings (P/E) Ratio</div>
                  <div className="text-lg font-bold text-white">
                    {fundamentalResult.valuation_ratios?.pe_ratio ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Price-to-Book (P/B) Ratio</div>
                  <div className="text-lg font-bold text-white">
                    {fundamentalResult.valuation_ratios?.pb_ratio ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Return on Equity (ROE)</div>
                  <div className="text-lg font-bold text-emerald-400">
                    {fundamentalResult.valuation_ratios?.roe_pct ?? "N/A"}%
                  </div>
                </div>
              </div>
            </div>

            {fundamentalResult.historical_comparison?.length > 0 && (
              <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 overflow-x-auto text-xs">
                <div className="font-semibold text-indigo-300 mb-2">Historical Financial Performance Comparison</div>
                <table className="w-full text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-1.5 pr-3">Period</th>
                      <th className="py-1.5 pr-3 text-right">Revenue</th>
                      <th className="py-1.5 pr-3 text-right">Net Income</th>
                      <th className="py-1.5 pr-3 text-right">Net Profit Margin (%)</th>
                      <th className="py-1.5 pr-3 text-right">Return on Equity (ROE %)</th>
                      <th className="py-1.5 text-right">Debt-to-Equity (D/E)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {fundamentalResult.historical_comparison.map((h) => (
                      <tr key={h.period}>
                        <td className="py-1.5 pr-3 text-white">{h.period}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{h.revenue?.toLocaleString() ?? "N/A"}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{h.net_income?.toLocaleString() ?? "N/A"}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{h.net_margin_pct ?? "—"}%</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{h.roe_pct ?? "—"}%</td>
                        <td className="py-1.5 text-right text-slate-300">{h.debt_to_equity ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="rounded-xl bg-slate-950 border border-slate-800 p-4 space-y-3 overflow-x-auto text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-indigo-300 uppercase tracking-wide">
                  Peer Comparison (Comparable Companies)
                </h3>
                <form onSubmit={compareCustomPeer} className="flex items-center gap-2">
                  <input
                    type="text"
                    value={customPeerTicker}
                    onChange={(e) => setCustomPeerTicker(e.target.value.toUpperCase())}
                    placeholder="Compare ticker (e.g. MSFT, INFY)"
                    className="w-48 rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-1 text-xs text-white"
                  />
                  <button
                    type="submit"
                    disabled={comparingPeer || !customPeerTicker.trim()}
                    className="rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3 py-1 text-xs font-medium text-white"
                  >
                    {comparingPeer ? "Comparing..." : "Compare Company"}
                  </button>
                </form>
              </div>

              {[...customPeers, ...(fundamentalResult.peer_comparison || [])].length === 0 ? (
                <p className="text-slate-400">No automatic peers found. Enter any ticker above to compare.</p>
              ) : (
                <table className="w-full text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-1.5 pr-3">Company</th>
                      <th className="py-1.5 pr-3">Category / Market</th>
                      <th className="py-1.5 pr-3 text-right">Revenue (Millions)</th>
                      <th className="py-1.5 pr-3 text-right">Net Profit Margin (%)</th>
                      <th className="py-1.5 pr-3 text-right">Return on Equity (ROE %)</th>
                      <th className="py-1.5 pr-3 text-right">Debt-to-Equity (D/E)</th>
                      <th className="py-1.5 text-right">Price-to-Earnings (P/E)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {[...customPeers, ...(fundamentalResult.peer_comparison || [])].map((peer) => (
                      <tr key={`${peer.ticker}-${peer.year}`}>
                        <td className="py-1.5 pr-3 font-medium text-white">{peer.ticker} ({peer.year})</td>
                        <td className="py-1.5 pr-3 text-slate-400">{peer.category}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{peer.revenue?.toLocaleString() ?? "N/A"}</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{peer.net_margin_pct ?? "—"}%</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{peer.roe_pct ?? "—"}%</td>
                        <td className="py-1.5 pr-3 text-right text-slate-300">{peer.debt_to_equity ?? "—"}</td>
                        <td className="py-1.5 text-right text-slate-300">{peer.pe_ratio ?? "N/A"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            {fundamentalResult.data_quality_issues?.length > 0 && (
              <div className="rounded-xl bg-amber-950/30 border border-amber-800/60 p-4 text-xs text-amber-200 space-y-1">
                <div className="font-semibold">Missing / Inconsistent Data Check:</div>
                <ul className="list-disc list-inside space-y-0.5">
                  {fundamentalResult.data_quality_issues.map((issue, idx) => (
                    <li key={idx}>{issue}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="text-sm leading-relaxed text-slate-200 bg-slate-950 border border-slate-800 rounded-xl p-4">
              {fundamentalResult.summary_markdown}
            </div>
          </section>
        </main>
      ) : showTechnicalPage && technicalResult ? (
        <main className="max-w-7xl mx-auto p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setShowTechnicalPage(false)}
              className="rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-4 py-2 text-sm font-medium text-white"
            >
              ← Back to Dashboard
            </button>
            <span className="text-xs text-slate-400">
              Source: {technicalResult.data_source} · Period: {technicalResult.analysis_period}
            </span>
          </div>

          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-2xl font-bold text-white flex items-center gap-3">
                  <CompanyLogo
                    ticker={technicalResult.yf_symbol || technicalResult.ticker}
                    name={technicalResult.company_name}
                    website={selectedTask?.raw_data?.company_profile?.website}
                    size="lg"
                  />
                  <span>{technicalResult.company_name}</span>
                </h2>
                <p className="text-sm text-slate-400">
                  Ticker: {technicalResult.yf_symbol} · Overall Technical Signal:{" "}
                  <span
                    className={`font-semibold ${
                      technicalResult.overall_trend === "Upward Trend"
                        ? "text-emerald-400"
                        : technicalResult.overall_trend === "Downward Trend"
                        ? "text-rose-400"
                        : "text-amber-300"
                    }`}
                  >
                    {technicalResult.overall_trend}
                  </span>
                </p>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-400">Latest Close ({technicalResult.currency})</div>
                <div className="text-xl font-bold text-white">
                  {technicalResult.trend_analysis?.latest_close?.toLocaleString() ?? "N/A"}
                </div>
              </div>
            </div>

            {/* Historical Price Trend Analysis */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Historical Price Trend Analysis
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Period Return</div>
                  <div
                    className={`text-base font-bold ${
                      (technicalResult.trend_analysis?.period_return_pct ?? 0) >= 0
                        ? "text-emerald-400"
                        : "text-rose-400"
                    }`}
                  >
                    {technicalResult.trend_analysis?.period_return_pct ?? "—"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Period High / Low</div>
                  <div className="text-base font-bold text-white">
                    {technicalResult.trend_analysis?.period_high?.toLocaleString() ?? "—"} /{" "}
                    {technicalResult.trend_analysis?.period_low?.toLocaleString() ?? "—"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">20-Day Support / Resistance</div>
                  <div className="text-base font-bold text-white">
                    {technicalResult.trend_analysis?.support_20d?.toLocaleString() ?? "—"} /{" "}
                    {technicalResult.trend_analysis?.resistance_20d?.toLocaleString() ?? "—"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Trading Days Analyzed</div>
                  <div className="text-base font-bold text-white">
                    {technicalResult.trend_analysis?.trading_days ?? "—"}
                  </div>
                </div>
              </div>
            </div>

            {/* Moving Averages (SMA & EMA) */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Simple Moving Average (SMA) &amp; Exponential Moving Average (EMA)
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">SMA-20</div>
                  <div className="text-sm font-bold text-white">
                    {technicalResult.moving_averages?.sma_20?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">SMA-50</div>
                  <div className="text-sm font-bold text-white">
                    {technicalResult.moving_averages?.sma_50?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">SMA-200</div>
                  <div className="text-sm font-bold text-white">
                    {technicalResult.moving_averages?.sma_200?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">EMA-12</div>
                  <div className="text-sm font-bold text-white">
                    {technicalResult.moving_averages?.ema_12?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">EMA-20</div>
                  <div className="text-sm font-bold text-white">
                    {technicalResult.moving_averages?.ema_20?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">EMA-26</div>
                  <div className="text-sm font-bold text-white">
                    {technicalResult.moving_averages?.ema_26?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">EMA-50</div>
                  <div className="text-sm font-bold text-white">
                    {technicalResult.moving_averages?.ema_50?.toLocaleString() ?? "N/A"}
                  </div>
                </div>
              </div>
            </div>

            {/* Momentum (RSI & MACD) & Historical Volatility */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Momentum Indicators (RSI &amp; MACD) &amp; Historical Volatility
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Relative Strength Index (RSI-14)</div>
                  <div className="text-base font-bold text-white">
                    {technicalResult.momentum_indicators?.rsi_14 ?? "N/A"}{" "}
                    <span className="text-xs font-normal text-indigo-300">
                      ({technicalResult.momentum_indicators?.rsi_zone})
                    </span>
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">MACD (12, 26, 9)</div>
                  <div className="text-sm font-bold text-white">
                    MACD: {technicalResult.momentum_indicators?.macd_line ?? "N/A"} · Signal:{" "}
                    {technicalResult.momentum_indicators?.macd_signal ?? "N/A"}
                  </div>
                  <div className="text-slate-400 mt-0.5">
                    Histogram: {technicalResult.momentum_indicators?.macd_histogram ?? "N/A"} (
                    {technicalResult.momentum_indicators?.macd_state})
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Historical Volatility</div>
                  <div className="text-base font-bold text-white">
                    {technicalResult.volatility?.annualized_volatility_pct ?? "N/A"}% Annualized
                  </div>
                  <div className="text-slate-400 mt-0.5">
                    Daily Std Dev: {technicalResult.volatility?.daily_volatility_pct ?? "N/A"}% (
                    {technicalResult.volatility?.volatility_regime})
                  </div>
                </div>
              </div>
            </div>

            {/* Price and Indicator Charts */}
            {technicalResult.charts && (
              <div className="space-y-4">
                <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                  Price and Indicator Charts
                </div>
                <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                      Historical &amp; Next 1-Month ML Predicted Chart (All Watchlisted Companies)
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-[11px]">
                      <span className="inline-flex items-center gap-1.5 text-sky-300">
                        <span className="inline-block w-3 h-0.5 bg-sky-400"></span> Historical Data
                      </span>
                      <span className="inline-flex items-center gap-1.5 text-rose-400 font-semibold">
                        <span className="inline-block w-0.5 h-3.5 bg-rose-500"></span> Today (Forecast Boundary)
                      </span>
                      <span className="inline-flex items-center gap-1.5 text-amber-300">
                        <span className="inline-block w-3 h-0.5 bg-amber-400"></span> Next 1-Month ML Predicted
                      </span>
                    </div>
                  </div>
                  <Plot
                    data={[
                      ...((technicalResult.charts.watchlist_series && technicalResult.charts.watchlist_series.length > 0
                        ? technicalResult.charts.watchlist_series
                        : [
                            {
                              yf_symbol: technicalResult.yf_symbol,
                              is_primary: true,
                              historical_dates: technicalResult.charts.dates,
                              historical_close: technicalResult.charts.close,
                              predicted_dates: technicalResult.charts.predicted_dates || [],
                              predicted_close: technicalResult.charts.predicted_close || [],
                            },
                          ]
                      ).flatMap((s, idx) => {
                        const histPalette = ["#38bdf8", "#818cf8", "#2dd4bf", "#a78bfa", "#60a5fa", "#c084fc"];
                        const histColor = histPalette[idx % histPalette.length];
                        const traces = [
                          {
                            x: s.historical_dates,
                            y: s.historical_close,
                            type: "scatter",
                            mode: "lines",
                            name: `${s.yf_symbol} (Historical)`,
                            line: { color: histColor, width: s.is_primary ? 2.5 : 1.8 },
                          },
                        ];
                        if (s.predicted_dates && s.predicted_dates.length > 1) {
                          traces.push({
                            x: s.predicted_dates,
                            y: s.predicted_close,
                            type: "scatter",
                            mode: "lines",
                            name: `${s.yf_symbol} (1M ML Predicted)`,
                            line: { color: "#f59e0b", width: s.is_primary ? 2.5 : 1.8, dash: "dash" },
                          });
                        }
                        return traces;
                      })),
                      {
                        x: technicalResult.charts.dates,
                        y: technicalResult.charts.sma_20,
                        type: "scatter",
                        mode: "lines",
                        name: `${technicalResult.yf_symbol} SMA-20`,
                        line: { color: "#10b981", width: 1.2, dash: "dot" },
                      },
                      {
                        x: technicalResult.charts.dates,
                        y: technicalResult.charts.sma_50,
                        type: "scatter",
                        mode: "lines",
                        name: `${technicalResult.yf_symbol} SMA-50`,
                        line: { color: "#ec4899", width: 1.2, dash: "dot" },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      height: 390,
                      paper_bgcolor: "rgba(0,0,0,0)",
                      plot_bgcolor: "rgba(0,0,0,0)",
                      font: { color: "#cbd5e1", size: 11 },
                      margin: { l: 55, r: 20, t: 35, b: 45 },
                      xaxis: { gridcolor: "#1e293b", title: "Date (Historical → Next 1 Month)" },
                      yaxis: { gridcolor: "#1e293b", title: "Price" },
                      legend: { orientation: "h", y: 1.15 },
                      shapes: technicalResult.charts.split_date
                        ? [
                            {
                              type: "line",
                              xref: "x",
                              yref: "paper",
                              x0: technicalResult.charts.split_date,
                              x1: technicalResult.charts.split_date,
                              y0: 0,
                              y1: 1,
                              line: { color: "#ef4444", width: 4 },
                            },
                          ]
                        : [],
                      annotations: technicalResult.charts.split_date
                        ? [
                            {
                              x: technicalResult.charts.split_date,
                              y: 1.0,
                              xref: "x",
                              yref: "paper",
                              text: "Today | 1M Forecast →",
                              showarrow: false,
                              xanchor: "left",
                              yanchor: "top",
                              font: { color: "#ef4444", size: 11 },
                              bgcolor: "rgba(15,23,42,0.85)",
                            },
                          ]
                        : [],
                    }}
                    useResizeHandler
                    style={{ width: "100%" }}
                  />
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4">
                    <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300 mb-2">
                      Relative Strength Index (RSI-14)
                    </div>
                    <Plot
                      data={[
                        {
                          x: technicalResult.charts.dates,
                          y: technicalResult.charts.rsi_14,
                          type: "scatter",
                          mode: "lines",
                          name: "RSI-14",
                          line: { color: "#38bdf8", width: 2 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        height: 240,
                        paper_bgcolor: "rgba(0,0,0,0)",
                        plot_bgcolor: "rgba(0,0,0,0)",
                        font: { color: "#cbd5e1", size: 11 },
                        margin: { l: 45, r: 20, t: 20, b: 35 },
                        xaxis: { gridcolor: "#1e293b" },
                        yaxis: { range: [0, 100], gridcolor: "#1e293b" },
                        shapes: [
                          { type: "line", xref: "paper", x0: 0, x1: 1, y0: 70, y1: 70, line: { color: "#ef4444", width: 1, dash: "dash" } },
                          { type: "line", xref: "paper", x0: 0, x1: 1, y0: 30, y1: 30, line: { color: "#10b981", width: 1, dash: "dash" } },
                        ],
                      }}
                      useResizeHandler
                      style={{ width: "100%" }}
                    />
                  </div>

                  <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4">
                    <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300 mb-2">
                      Moving Average Convergence Divergence (MACD)
                    </div>
                    <Plot
                      data={[
                        {
                          x: technicalResult.charts.dates,
                          y: technicalResult.charts.macd_hist,
                          type: "bar",
                          name: "Histogram",
                          marker: { color: "#64748b" },
                        },
                        {
                          x: technicalResult.charts.dates,
                          y: technicalResult.charts.macd,
                          type: "scatter",
                          mode: "lines",
                          name: "MACD",
                          line: { color: "#60a5fa", width: 2 },
                        },
                        {
                          x: technicalResult.charts.dates,
                          y: technicalResult.charts.macd_signal,
                          type: "scatter",
                          mode: "lines",
                          name: "Signal",
                          line: { color: "#f59e0b", width: 1.5 },
                        },
                      ]}
                      layout={{
                        autosize: true,
                        height: 240,
                        paper_bgcolor: "rgba(0,0,0,0)",
                        plot_bgcolor: "rgba(0,0,0,0)",
                        font: { color: "#cbd5e1", size: 11 },
                        margin: { l: 45, r: 20, t: 20, b: 35 },
                        xaxis: { gridcolor: "#1e293b" },
                        yaxis: { gridcolor: "#1e293b" },
                        legend: { orientation: "h", y: 1.15 },
                      }}
                      useResizeHandler
                      style={{ width: "100%" }}
                    />
                  </div>
                </div>
              </div>
            )}

            {/* Identification of Predefined Technical Conditions */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                  Identification of Predefined Technical Conditions
                </div>
                <span
                  className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${
                    technicalResult.overall_trend === "Upward Trend"
                      ? "bg-emerald-950 text-emerald-300 border border-emerald-700"
                      : technicalResult.overall_trend === "Downward Trend"
                      ? "bg-rose-950 text-rose-300 border border-rose-700"
                      : "bg-amber-950 text-amber-300 border border-amber-700"
                  }`}
                >
                  Overall Signal: {technicalResult.overall_trend}
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Condition</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2">Observation</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="border-b border-slate-800 bg-slate-900/50">
                      <td className="py-2 pr-3 font-semibold text-indigo-300">Overall Technical Trend Signal</td>
                      <td className="py-2 pr-3">
                        <span
                          className={`inline-block rounded-full px-2.5 py-0.5 font-semibold ${
                            technicalResult.overall_trend === "Upward Trend"
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                              : technicalResult.overall_trend === "Downward Trend"
                              ? "bg-rose-950 text-rose-300 border border-rose-800"
                              : "bg-amber-950 text-amber-300 border border-amber-800"
                          }`}
                        >
                          {technicalResult.overall_trend}
                        </span>
                      </td>
                      <td className="py-2 text-slate-200">
                        Combined SMA, EMA, RSI-14, and MACD indicators show {technicalResult.overall_trend}.
                      </td>
                    </tr>
                    {(technicalResult.predefined_conditions || []).map((c, idx) => (
                      <tr key={idx} className="border-b border-slate-900">
                        <td className="py-2 pr-3 font-semibold text-white">{c.condition}</td>
                        <td className="py-2 pr-3">
                          <span
                            className={`inline-block rounded-full px-2.5 py-0.5 font-medium ${
                              c.status === "Upward" || c.status === "Low Volatility"
                                ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                                : c.status === "Downward" || c.status === "Overbought" || c.status === "High Volatility"
                                ? "bg-rose-950 text-rose-300 border border-rose-800"
                                : "bg-amber-950 text-amber-300 border border-amber-800"
                            }`}
                          >
                            {c.status}
                          </span>
                        </td>
                        <td className="py-2 text-slate-300">{c.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="text-sm leading-relaxed text-slate-200 bg-slate-950 border border-slate-800 rounded-xl p-4">
              {technicalResult.summary_text}
            </div>
          </section>
        </main>
      ) : showSentimentPage && sentimentResult ? (
        <main className="max-w-7xl mx-auto p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setShowSentimentPage(false)}
              className="rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-4 py-2 text-sm font-medium text-white"
            >
              ← Back to Dashboard
            </button>
            <span className="text-xs text-slate-400">
              Permitted Sources: {sentimentResult.data_source}
            </span>
          </div>

          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-2xl font-bold text-white flex items-center gap-3">
                  <CompanyLogo
                    ticker={sentimentResult.yf_symbol || sentimentResult.ticker}
                    name={sentimentResult.company_name}
                    website={selectedTask?.raw_data?.company_profile?.website}
                    size="lg"
                  />
                  <span>{sentimentResult.company_name}</span>
                </h2>
                <p className="text-sm text-slate-400">
                  Ticker: {sentimentResult.yf_symbol} · Overall News Sentiment:{" "}
                  <span
                    className={`font-semibold ${
                      sentimentResult.overall_sentiment === "Positive"
                        ? "text-emerald-400"
                        : sentimentResult.overall_sentiment === "Negative"
                        ? "text-rose-400"
                        : "text-amber-300"
                    }`}
                  >
                    {sentimentResult.overall_sentiment}
                  </span>
                </p>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-400">Average Sentiment Score</div>
                <div className="text-xl font-bold text-white">
                  {sentimentResult.sentiment_metrics?.average_score ?? 0}
                </div>
              </div>
            </div>

            {/* Sentiment Breakdown */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
                <div className="text-slate-400">Total Articles Reviewed</div>
                <div className="text-lg font-bold text-white">
                  {sentimentResult.sentiment_metrics?.total_articles ?? 0}
                </div>
              </div>
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
                <div className="text-slate-400">Positive Headlines</div>
                <div className="text-lg font-bold text-emerald-400">
                  {sentimentResult.sentiment_metrics?.positive_count ?? 0}
                </div>
              </div>
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
                <div className="text-slate-400">Neutral Headlines</div>
                <div className="text-lg font-bold text-amber-300">
                  {sentimentResult.sentiment_metrics?.neutral_count ?? 0}
                </div>
              </div>
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3">
                <div className="text-slate-400">Negative Headlines</div>
                <div className="text-lg font-bold text-rose-400">
                  {sentimentResult.sentiment_metrics?.negative_count ?? 0}
                </div>
              </div>
            </div>

            {/* Earnings Announcements, Acquisitions & Regulatory Developments */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Earnings Announcements, Acquisitions &amp; Regulatory Developments
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1.5">
                  <div className="font-semibold text-emerald-300">
                    Earnings Announcements ({(sentimentResult.key_developments?.earnings_announcements || []).length})
                  </div>
                  {(sentimentResult.key_developments?.earnings_announcements || []).length > 0 ? (
                    sentimentResult.key_developments.earnings_announcements.slice(0, 3).map((e, i) => (
                      <div key={i} className="text-slate-300">
                        •{" "}
                        <a href={e.link} target="_blank" rel="noreferrer" className="hover:text-indigo-300 hover:underline">
                          {e.title}
                        </a>{" "}
                        <span className="text-slate-500">({e.date})</span>
                      </div>
                    ))
                  ) : (
                    <div className="text-slate-500">No recent earnings releases flagged.</div>
                  )}
                </div>

                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1.5">
                  <div className="font-semibold text-indigo-300">
                    Acquisitions &amp; M&amp;A ({(sentimentResult.key_developments?.acquisitions || []).length})
                  </div>
                  {(sentimentResult.key_developments?.acquisitions || []).length > 0 ? (
                    sentimentResult.key_developments.acquisitions.slice(0, 3).map((a, i) => (
                      <div key={i} className="text-slate-300">
                        •{" "}
                        <a href={a.link} target="_blank" rel="noreferrer" className="hover:text-indigo-300 hover:underline">
                          {a.title}
                        </a>{" "}
                        <span className="text-slate-500">({a.date})</span>
                      </div>
                    ))
                  ) : (
                    <div className="text-slate-500">No recent acquisitions or M&amp;A deals flagged.</div>
                  )}
                </div>

                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1.5">
                  <div className="font-semibold text-amber-300">
                    Regulatory Developments ({(sentimentResult.key_developments?.regulatory_developments || []).length})
                  </div>
                  {(sentimentResult.key_developments?.regulatory_developments || []).length > 0 ? (
                    sentimentResult.key_developments.regulatory_developments.slice(0, 3).map((r, i) => (
                      <div key={i} className="text-slate-300">
                        •{" "}
                        <a href={r.link} target="_blank" rel="noreferrer" className="hover:text-indigo-300 hover:underline">
                          {r.title}
                        </a>{" "}
                        <span className="text-slate-500">({r.date})</span>
                      </div>
                    ))
                  ) : (
                    <div className="text-slate-500">No recent regulatory developments flagged.</div>
                  )}
                </div>
              </div>
            </div>

            {/* Recent Financial News from Permitted Sources */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Recent Financial News (Permitted Sources)
              </div>
              {(sentimentResult.recent_news || []).length > 0 ? (
                <div className="space-y-2">
                  {sentimentResult.recent_news.map((item, idx) => (
                    <div
                      key={idx}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-900 border border-slate-800 px-3 py-2.5 text-xs"
                    >
                      <div className="space-y-0.5 max-w-3xl">
                        <a
                          href={item.link}
                          target="_blank"
                          rel="noreferrer"
                          className="font-semibold text-white hover:text-indigo-300 underline-offset-2 hover:underline"
                        >
                          {item.title}
                        </a>
                        <div className="text-slate-400">
                          Source: {item.publisher} · Published: {item.published_at}
                          {item.is_uncertain && (
                            <span className="ml-2 text-amber-300 font-medium">· Uncertain / Unconfirmed cues</span>
                          )}
                        </div>
                      </div>
                      <span
                        className={`rounded-full px-2.5 py-0.5 font-medium ${
                          item.sentiment === "Positive"
                            ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                            : item.sentiment === "Negative"
                            ? "bg-rose-950 text-rose-300 border border-rose-800"
                            : "bg-amber-950 text-amber-300 border border-amber-800"
                        }`}
                      >
                        {item.sentiment} ({item.sentiment_score >= 0 ? `+${item.sentiment_score}` : item.sentiment_score})
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-slate-400">No recent news articles returned for this ticker.</div>
              )}
            </div>

            {/* Official Company Announcements Analysis */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Official Company Announcements Analysis &amp; Investor Relevance
              </div>
              {(sentimentResult.official_announcements || []).length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="text-slate-400 border-b border-slate-800">
                      <tr>
                        <th className="py-2 pr-3">Announcement Type</th>
                        <th className="py-2 pr-3">Headline &amp; Investor Relevance</th>
                        <th className="py-2 pr-3">Source &amp; Date</th>
                        <th className="py-2">Sentiment</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sentimentResult.official_announcements.map((ann, idx) => (
                        <tr key={idx} className="border-b border-slate-900">
                          <td className="py-2 pr-3 font-semibold text-indigo-300 align-top">{ann.type}</td>
                          <td className="py-2 pr-3 text-white align-top space-y-1">
                            <a href={ann.link} target="_blank" rel="noreferrer" className="font-medium hover:text-indigo-300 hover:underline block">
                              {ann.title}
                            </a>
                            <div className="text-slate-400">{ann.investor_relevance}</div>
                          </td>
                          <td className="py-2 pr-3 text-slate-300 align-top">
                            <div>{ann.source}</div>
                            <div className="text-slate-500">{ann.date}</div>
                          </td>
                          <td className="py-2 align-top">
                            <span
                              className={`inline-block rounded-full px-2.5 py-0.5 font-medium ${
                                ann.impact === "Positive"
                                  ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                                  : ann.impact === "Negative"
                                  ? "bg-rose-950 text-rose-300 border border-rose-800"
                                  : "bg-amber-950 text-amber-300 border border-amber-800"
                              }`}
                            >
                              {ann.impact}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="text-xs text-slate-400">
                  No material earnings, acquisition, dividend, or regulatory announcements flagged in recent headlines.
                </div>
              )}
            </div>

            {/* Important Corporate Events Summary */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Important Corporate Events Summary
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                {(sentimentResult.corporate_events || []).map((ev, idx) => (
                  <div key={idx} className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-indigo-300">{ev.event_type}</span>
                      <span className="text-slate-400">{ev.date}</span>
                    </div>
                    <div className="text-white">{ev.details}</div>
                    {ev.investor_relevance && (
                      <div className="text-slate-400">Why it matters: {ev.investor_relevance}</div>
                    )}
                    <div className="text-slate-500">
                      Source:{" "}
                      {ev.link ? (
                        <a href={ev.link} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline">
                          {ev.source}
                        </a>
                      ) : (
                        ev.source
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Conflicting Reports & Uncertain Information */}
            <div className="rounded-xl bg-slate-950/70 border border-amber-800/50 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-amber-300">
                Conflicting Reports &amp; Uncertain Information Check
              </div>
              <div className="text-xs text-slate-200">
                {sentimentResult.conflicting_and_uncertain?.conflict_summary}
              </div>
              {(sentimentResult.conflicting_and_uncertain?.conflicting_pairs || []).map((pair, idx) => (
                <div key={idx} className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-emerald-950/30 border border-emerald-800/50 p-3 space-y-1">
                    <div className="font-semibold text-emerald-300">Positive Perspective</div>
                    <a href={pair.positive_link} target="_blank" rel="noreferrer" className="text-white hover:underline block">
                      {pair.positive_headline}
                    </a>
                    <div className="text-slate-400">{pair.positive_source}</div>
                  </div>
                  <div className="rounded-lg bg-rose-950/30 border border-rose-800/50 p-3 space-y-1">
                    <div className="font-semibold text-rose-300">Negative Perspective</div>
                    <a href={pair.negative_link} target="_blank" rel="noreferrer" className="text-white hover:underline block">
                      {pair.negative_headline}
                    </a>
                    <div className="text-slate-400">{pair.negative_source}</div>
                  </div>
                </div>
              ))}
              {(sentimentResult.conflicting_and_uncertain?.uncertain_reports || []).length > 0 ? (
                <div className="space-y-1.5 text-xs">
                  <div className="font-semibold text-amber-300">Reports with Uncertain / Speculative Language:</div>
                  {sentimentResult.conflicting_and_uncertain.uncertain_reports.map((u, idx) => (
                    <div key={idx} className="rounded-lg bg-slate-900 border border-slate-800 p-2.5 text-slate-300">
                      <a href={u.link} target="_blank" rel="noreferrer" className="font-medium text-white hover:underline">
                        {u.title}
                      </a>{" "}
                      <span className="text-slate-500">({u.source} · {u.date})</span>
                      <div className="text-amber-300/90 mt-0.5">{u.reason}</div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-slate-400">
                  No speculative or unconfirmed reports flagged in the retrieved articles.
                </div>
              )}
            </div>

            <div className="text-sm leading-relaxed text-slate-200 bg-slate-950 border border-slate-800 rounded-xl p-4">
              {sentimentResult.summary_text}
            </div>
          </section>
        </main>
      ) : showRiskPage && riskResult ? (
        <main className="max-w-7xl mx-auto p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setShowRiskPage(false)}
              className="rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-4 py-2 text-sm font-medium text-white"
            >
              ← Back to Dashboard
            </button>
            <span className="text-xs text-slate-400">
              {riskResult.data_source} · Period: {riskResult.analysis_period}
            </span>
          </div>

          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-2xl font-bold text-white flex items-center gap-3">
                  <CompanyLogo
                    ticker={riskResult.yf_symbol || riskResult.ticker}
                    name={riskResult.company_name}
                    website={selectedTask?.raw_data?.company_profile?.website}
                    size="lg"
                  />
                  <span>{riskResult.company_name}</span>
                </h2>
                <p className="text-sm text-slate-400">
                  Ticker: {riskResult.yf_symbol} · Overall Risk Profile:{" "}
                  <span
                    className={`font-semibold ${
                      riskResult.overall_risk_rating === "High Risk"
                        ? "text-rose-400"
                        : riskResult.overall_risk_rating === "Moderate Risk"
                        ? "text-amber-300"
                        : "text-emerald-400"
                    }`}
                  >
                    {riskResult.overall_risk_rating}
                  </span>
                </p>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-400">Latest Close ({riskResult.currency})</div>
                <div className="text-xl font-bold text-white">
                  {riskResult.drawdown_analysis?.latest_price?.toLocaleString() ?? "N/A"}
                </div>
              </div>
            </div>

            {/* Historical Volatility Analysis */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Historical Volatility Analysis
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Annualized Volatility</div>
                  <div className="text-base font-bold text-white">
                    {riskResult.volatility_analysis?.annualized_volatility_pct ?? "N/A"}%
                  </div>
                  <div className="text-indigo-300">{riskResult.volatility_analysis?.volatility_regime}</div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Daily Volatility (Std Dev)</div>
                  <div className="text-base font-bold text-white">
                    {riskResult.volatility_analysis?.daily_volatility_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Downside Volatility (Annualized)</div>
                  <div className="text-base font-bold text-amber-300">
                    {riskResult.volatility_analysis?.downside_volatility_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Daily 95% Value-at-Risk (VaR)</div>
                  <div className="text-base font-bold text-rose-400">
                    {riskResult.volatility_analysis?.daily_var_95_pct ?? "N/A"}%
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs pt-1">
                <div className="rounded-lg bg-rose-950/30 border border-rose-800/60 p-3">
                  <div className="text-rose-300 font-semibold">Predicted High Volatility</div>
                  <div className="text-base font-bold text-rose-400">
                    {riskResult.volatility_analysis?.predicted_high_volatility_pct ?? "N/A"}%
                  </div>
                  <div className="text-slate-400">Stressed / Upper Volatility Regime</div>
                </div>
                <div className="rounded-lg bg-amber-950/30 border border-amber-800/60 p-3">
                  <div className="text-amber-300 font-semibold">Predicted Medium Volatility</div>
                  <div className="text-base font-bold text-amber-300">
                    {riskResult.volatility_analysis?.predicted_medium_volatility_pct ?? "N/A"}%
                  </div>
                  <div className="text-slate-400">Baseline Volatility Regime</div>
                </div>
                <div className="rounded-lg bg-emerald-950/30 border border-emerald-800/60 p-3">
                  <div className="text-emerald-300 font-semibold">Predicted Low Volatility</div>
                  <div className="text-base font-bold text-emerald-400">
                    {riskResult.volatility_analysis?.predicted_low_volatility_pct ?? "N/A"}%
                  </div>
                  <div className="text-slate-400">Calm / Lower Volatility Regime</div>
                </div>
              </div>

              {riskResult.volatility_analysis?.volatility_chart && (
                <div className="pt-2">
                  <div className="text-xs font-medium text-slate-300 mb-1">
                    Historical Volatility &amp; Predicted High / Medium / Low Volatility Graph
                  </div>
                  <Plot
                    data={[
                      {
                        x: riskResult.volatility_analysis.volatility_chart.hist_dates,
                        y: riskResult.volatility_analysis.volatility_chart.hist_vol,
                        type: "scatter",
                        mode: "lines",
                        name: "Historical Volatility (%)",
                        line: { color: "#38bdf8", width: 2.2 },
                      },
                      {
                        x: riskResult.volatility_analysis.volatility_chart.pred_dates,
                        y: riskResult.volatility_analysis.volatility_chart.pred_high,
                        type: "scatter",
                        mode: "lines",
                        name: "Predicted High (%)",
                        line: { color: "#f43f5e", width: 2.2, dash: "dash" },
                      },
                      {
                        x: riskResult.volatility_analysis.volatility_chart.pred_dates,
                        y: riskResult.volatility_analysis.volatility_chart.pred_medium,
                        type: "scatter",
                        mode: "lines",
                        name: "Predicted Medium (%)",
                        line: { color: "#f59e0b", width: 2.2, dash: "dash" },
                      },
                      {
                        x: riskResult.volatility_analysis.volatility_chart.pred_dates,
                        y: riskResult.volatility_analysis.volatility_chart.pred_low,
                        type: "scatter",
                        mode: "lines",
                        name: "Predicted Low (%)",
                        line: { color: "#10b981", width: 2.2, dash: "dash" },
                      },
                    ]}
                    layout={{
                      autosize: true,
                      height: 250,
                      paper_bgcolor: "rgba(0,0,0,0)",
                      plot_bgcolor: "rgba(0,0,0,0)",
                      font: { color: "#cbd5e1", size: 11 },
                      margin: { l: 50, r: 20, t: 25, b: 35 },
                      xaxis: { gridcolor: "#1e293b" },
                      yaxis: { title: "Volatility (%)", gridcolor: "#1e293b" },
                      legend: { orientation: "h", y: 1.15 },
                      shapes: riskResult.volatility_analysis.volatility_chart.split_date
                        ? [
                            {
                              type: "line",
                              xref: "x",
                              yref: "paper",
                              x0: riskResult.volatility_analysis.volatility_chart.split_date,
                              x1: riskResult.volatility_analysis.volatility_chart.split_date,
                              y0: 0,
                              y1: 1,
                              line: { color: "#ef4444", width: 3 },
                            },
                          ]
                        : [],
                    }}
                    useResizeHandler
                    style={{ width: "100%" }}
                  />
                </div>
              )}
            </div>

            {/* Maximum Drawdown Calculation & Chart */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-4">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Maximum Drawdown Calculation
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Maximum Drawdown</div>
                  <div className="text-base font-bold text-rose-400">
                    {riskResult.drawdown_analysis?.max_drawdown_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Current Drawdown</div>
                  <div className="text-base font-bold text-white">
                    {riskResult.drawdown_analysis?.current_drawdown_pct ?? "N/A"}%
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Peak Before Trough</div>
                  <div className="text-sm font-bold text-white">
                    {riskResult.drawdown_analysis?.peak_price?.toLocaleString() ?? "—"} ({riskResult.drawdown_analysis?.peak_date})
                  </div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                  <div className="text-slate-400">Lowest Trough</div>
                  <div className="text-sm font-bold text-rose-300">
                    {riskResult.drawdown_analysis?.trough_price?.toLocaleString() ?? "—"} ({riskResult.drawdown_analysis?.trough_date})
                  </div>
                </div>
              </div>

              {riskResult.drawdown_chart && (
                <Plot
                  data={[
                    {
                      x: riskResult.drawdown_chart.dates,
                      y: riskResult.drawdown_chart.drawdown_pct,
                      type: "scatter",
                      mode: "lines",
                      fill: "tozeroy",
                      name: "Drawdown %",
                      line: { color: "#f43f5e", width: 2 },
                    },
                  ]}
                  layout={{
                    autosize: true,
                    height: 230,
                    paper_bgcolor: "rgba(0,0,0,0)",
                    plot_bgcolor: "rgba(0,0,0,0)",
                    font: { color: "#cbd5e1", size: 11 },
                    margin: { l: 45, r: 20, t: 15, b: 35 },
                    xaxis: { gridcolor: "#1e293b" },
                    yaxis: { title: "Drawdown (%)", gridcolor: "#1e293b" },
                  }}
                  useResizeHandler
                  style={{ width: "100%" }}
                />
              )}
            </div>

            {/* Identification of Financial and Sector-Related Risks */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                Identification of Financial &amp; Sector-Related Risks
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Risk Category</th>
                      <th className="py-2 pr-3">Severity</th>
                      <th className="py-2">Risk Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(riskResult.financial_and_sector_risks || []).map((r, idx) => (
                      <tr key={idx} className="border-b border-slate-900">
                        <td className="py-2 pr-3 font-semibold text-white">{r.category}</td>
                        <td className="py-2 pr-3">
                          <span
                            className={`inline-block rounded-full px-2.5 py-0.5 font-medium ${
                              r.severity === "High"
                                ? "bg-rose-950 text-rose-300 border border-rose-800"
                                : "bg-amber-950 text-amber-300 border border-amber-800"
                            }`}
                          >
                            {r.severity}
                          </span>
                        </td>
                        <td className="py-2 text-slate-300">{r.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Detection of Conflicting Findings Across Agents */}
            <div className="rounded-xl bg-slate-950/70 border border-amber-800/50 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-amber-300">
                Detection of Conflicting Findings Across Agents
              </div>
              <div className="space-y-2 text-xs">
                {(riskResult.conflicting_findings || []).map((c, idx) => (
                  <div key={idx} className="rounded-lg bg-slate-900 border border-slate-800 p-3 flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1 max-w-3xl">
                      <div className="font-semibold text-white">{c.agents}</div>
                      <div className="text-slate-300">{c.detail}</div>
                    </div>
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-medium ${
                        c.severity === "High"
                          ? "bg-rose-950 text-rose-300 border border-rose-800"
                          : c.severity === "Moderate"
                          ? "bg-amber-950 text-amber-300 border border-amber-800"
                          : "bg-emerald-950 text-emerald-300 border border-emerald-800"
                      }`}
                    >
                      {c.severity} Conflict
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Missing or Outdated Information + Alternative Scenarios */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
                <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                  Missing or Outdated Information Check
                </div>
                <ul className="space-y-1.5 text-xs text-slate-300 list-disc pl-4">
                  {(riskResult.missing_or_outdated_info || []).map((item, idx) => (
                    <li key={idx}>{item}</li>
                  ))}
                </ul>
              </div>

              <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
                <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                  Analysis of Alternative Scenarios
                </div>
                <div className="space-y-2 text-xs">
                  {(riskResult.alternative_scenarios || []).map((sc, idx) => (
                    <div key={idx} className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                      <div className="font-semibold text-indigo-300">{sc.scenario}</div>
                      <div className="text-slate-300">Condition: {sc.condition}</div>
                      <div className="text-slate-400">Risk Impact: {sc.risk_impact}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Uncertainty & Limitations */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-300">
                Uncertainty &amp; Limitations
              </div>
              <ul className="space-y-1 text-xs text-slate-400 list-disc pl-4">
                {(riskResult.uncertainty_and_limitations || []).map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>

            <div className="text-sm leading-relaxed text-slate-200 bg-slate-950 border border-slate-800 rounded-xl p-4">
              {riskResult.summary_text}
            </div>
          </section>
        </main>
      ) : showSupervisorPage && supervisorResult ? (
        <main className="max-w-7xl mx-auto p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => setShowSupervisorPage(false)}
              className="rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-4 py-2 text-sm font-medium text-white"
            >
              ← Back to Dashboard
            </button>
            <span className="text-xs text-slate-400">
              LangGraph Orchestration · Completed in {supervisorResult.execution_time_sec}s · Retry Limit: {supervisorResult.max_retries}
            </span>
          </div>

          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-6 space-y-6">
            <div>
              <h2 className="text-2xl font-bold text-white">
                Supervisor Agent — {supervisorResult.ticker} ({supervisorResult.market} · {supervisorResult.analysis_period})
              </h2>
              <p className="text-sm text-indigo-300 mt-1">
                Research Request: {supervisorResult.research_query}
              </p>
            </div>

            {/* Execution Plan */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                1. Plan the Required Research Steps (Risk Analysis Agent Not Attached)
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
                {(supervisorResult.plan || []).map((step, idx) => (
                  <div key={idx} className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                    <div className="font-semibold text-white">
                      Step {step.step}: {step.agent}
                    </div>
                    <div className="text-slate-400">{step.objective}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* Task Progress, Validation & Retry Handling */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                  2. Track Task Progress &amp; Agent Outputs ({supervisorResult.progress_pct ?? 100}% Loaded)
                </div>
                <span className="text-xs font-semibold text-emerald-400">
                  Loaded: {supervisorResult.progress_pct ?? 100}%
                </span>
              </div>
              <div className="w-full h-2.5 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-indigo-500 transition-all duration-300"
                  style={{ width: `${supervisorResult.progress_pct ?? 100}%` }}
                />
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-3">Specialized Agent</th>
                      <th className="py-2 pr-3">Attempt</th>
                      <th className="py-2 pr-3">Loaded %</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 pr-3">Validation</th>
                      <th className="py-2">Supervisor Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(supervisorResult.task_progress || []).map((t, idx) => (
                      <tr key={idx} className="border-b border-slate-900">
                        <td className="py-2 pr-3 font-semibold text-white">{t.agent}</td>
                        <td className="py-2 pr-3 text-slate-300">#{t.attempt}</td>
                        <td className="py-2 pr-3 font-semibold text-indigo-300">{t.progress_pct ?? 100}%</td>
                        <td className="py-2 pr-3">
                          <span
                            className={`inline-block rounded-full px-2.5 py-0.5 font-medium ${
                              t.status === "Completed"
                                ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                                : t.status === "Retrying"
                                ? "bg-amber-950 text-amber-300 border border-amber-800"
                                : "bg-rose-950 text-rose-300 border border-rose-800"
                            }`}
                          >
                            {t.status}
                          </span>
                        </td>
                        <td className="py-2 pr-3 text-slate-300">{t.validation}</td>
                        <td className="py-2 text-slate-400">{t.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {(supervisorResult.unavailable_agents || []).length > 0 && (
                <div className="rounded-lg bg-rose-950/30 border border-rose-800/60 p-3 text-xs text-rose-200">
                  Unavailable after retry limit: {supervisorResult.unavailable_agents.join(", ")} (Supervisor marked these as unavailable without inventing data).
                </div>
              )}
            </div>

            {/* Agent Outputs Summary */}
            <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                3. Specialized Agent Outputs
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                  <div className="font-semibold text-white">
                    Fundamental Agent — {supervisorResult.agent_summaries?.fundamental?.condition_rating}
                  </div>
                  <div className="text-slate-300">{supervisorResult.agent_summaries?.fundamental?.summary}</div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                  <div className="font-semibold text-white">
                    Technical Agent — {supervisorResult.agent_summaries?.technical?.overall_trend}
                  </div>
                  <div className="text-slate-300">{supervisorResult.agent_summaries?.technical?.summary}</div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                  <div className="font-semibold text-white">
                    News &amp; Sentiment Agent — {supervisorResult.agent_summaries?.sentiment?.overall_sentiment}
                  </div>
                  <div className="text-slate-300">{supervisorResult.agent_summaries?.sentiment?.summary}</div>
                </div>
                <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                  <div className="font-semibold text-white">
                    Risk Agent — {supervisorResult.agent_summaries?.risk?.overall_risk_rating}
                  </div>
                  <div className="text-slate-300">{supervisorResult.agent_summaries?.risk?.summary}</div>
                </div>
              </div>
            </div>

            {/* Conflicting Findings (Attached Risk Analysis Agent) */}
            <div className="rounded-xl bg-slate-950/70 border border-amber-800/50 p-4 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-amber-300">
                  4. Identify Conflicting Findings (Risk Analysis Agent)
                </div>
                <span className="text-[11px] text-amber-200 bg-amber-950/60 border border-amber-800/60 rounded-full px-2.5 py-0.5">
                  Attached: Risk Analysis Agent
                </span>
              </div>
              {(supervisorResult.conflicts || []).map((c, idx) => (
                <div key={idx} className="rounded-lg bg-slate-900 border border-slate-800 p-3 text-xs flex flex-wrap justify-between gap-2">
                  <div>
                    <span className="font-semibold text-white">{c.agents}: </span>
                    <span className="text-slate-300">{c.detail}</span>
                  </div>
                  <span className="rounded-full bg-amber-950 border border-amber-800 px-2.5 py-0.5 text-amber-300">
                    {c.severity}
                  </span>
                </div>
              ))}
            </div>

            {/* Final Report (PDF Download) */}
            <div className="rounded-xl bg-slate-950 border border-indigo-800/60 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                  5. Final Report Generation (PDF Ready)
                </div>
                <button
                  type="button"
                  onClick={() => downloadSupervisorPdf(supervisorResult)}
                  className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white"
                >
                  Download Report (PDF)
                </button>
              </div>
              <div className="space-y-3 text-xs leading-relaxed">
                {String(supervisorResult.final_report || "")
                  .split(/\n\s*\n/)
                  .map((block) => block.trim())
                  .filter(Boolean)
                  .map((block, idx) => {
                    const colonIdx = block.indexOf(":");
                    const isHeading = idx === 0 && !block.includes(":");
                    const isSection = colonIdx > 0 && colonIdx < 65 && !block.startsWith("http");
                    if (isHeading) {
                      return (
                        <div key={idx} className="border-b border-slate-800 pb-2">
                          <h3 className="text-sm font-bold text-white">{block}</h3>
                        </div>
                      );
                    }
                    if (isSection) {
                      const title = block.slice(0, colonIdx).trim();
                      const body = block.slice(colonIdx + 1).trim();
                      return (
                        <div key={idx} className="rounded-lg bg-slate-900 border border-slate-800 p-3 space-y-1">
                          <div className="font-semibold text-indigo-300 uppercase tracking-wide text-[11px]">
                            {title}
                          </div>
                          <p className="text-slate-200 leading-relaxed">{body}</p>
                        </div>
                      );
                    }
                    return (
                      <div key={idx} className="rounded-lg bg-slate-900/60 border border-slate-800 p-3 text-slate-200">
                        {block}
                      </div>
                    );
                  })}
              </div>
            </div>
          </section>
        </main>
      ) : (
      <>
      {/* Clean Tab Navigation (No Module 1/2/3/4/5 prefixes) */}
      <nav className="border-b border-slate-800 bg-slate-900/40 px-6 py-3">
        <div className="max-w-7xl mx-auto flex flex-wrap gap-2">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`rounded-xl px-4 py-2 text-xs sm:text-sm font-medium transition ${
                activeTab === tab.id
                  ? "bg-indigo-600 text-white shadow-lg shadow-indigo-950/50"
                  : "bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </nav>

      <main className="max-w-7xl mx-auto p-6 space-y-6">
        {statusMsg && (
          <div className="rounded-lg bg-indigo-950/70 border border-indigo-700 px-4 py-2 text-sm text-indigo-200">
            {statusMsg}
          </div>
        )}
        {errorMsg && (
          <div className="rounded-lg bg-rose-950/70 border border-rose-700 px-4 py-2 text-sm text-rose-200">
            {errorMsg}
          </div>
        )}

        {/* TAB 1: Search & Market Data (Search + Market/Period Selectors + OHLCV + Profile + Financials) */}
        {activeTab === "search" && (
          <div className="space-y-6">
            <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5">
              <h2 className="text-lg font-semibold text-white mb-3">Company & Ticker Search</h2>
              <form onSubmit={handleSearchSubmit} className="flex flex-wrap gap-3">
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder={`Type company name or ticker on ${market} (e.g., ${market === "NSE" ? "Tata Consultancy or TCS" : "Apple or AAPL"})`}
                  className="flex-1 min-w-[220px] rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-white focus:outline-none focus:border-indigo-500"
                />
                <select
                  value={market}
                  onChange={(e) => savePreferences(e.target.value, period)}
                  className="rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  {MARKETS.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
                <select
                  value={period}
                  onChange={(e) => savePreferences(market, e.target.value)}
                  className="rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  {PERIODS.map((p) => (
                    <option key={p} value={p}>{p}</option>
                  ))}
                </select>
                <button
                  type="submit"
                  disabled={!searchQuery.trim() || runningResearch}
                  className="rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-5 py-2 text-sm font-medium text-white"
                >
                  {runningResearch ? "Loading..." : "Search & Analyze"}
                </button>
              </form>

              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                <span className="text-slate-400">Popular on {market}:</span>
                {(POPULAR_TICKERS[market] || []).map((sym) => (
                  <button
                    key={sym}
                    type="button"
                    disabled={runningResearch}
                    onClick={() => {
                      setSearchQuery(sym);
                      launchResearch(sym, market, "search");
                    }}
                    className="rounded-full bg-slate-800 hover:bg-indigo-600 border border-slate-700 px-3 py-1 text-slate-200 transition"
                  >
                    {sym}
                  </button>
                ))}
              </div>

              {searching && (
                <div className="mt-3 text-xs text-slate-400">Searching Yahoo Finance ({market})...</div>
              )}

              {searchResults.length > 0 && (
                <div className="mt-4 space-y-2">
                  {searchMeta && (
                    <div className="text-xs text-slate-400">
                      Source: {searchMeta.data_source} · Retrieved: {formatLocalTime(searchMeta.retrieved_at)}
                    </div>
                  )}
                  {searchResults.map((item) => (
                    <div
                      key={item.yf_symbol}
                      className="flex flex-wrap items-center justify-between gap-4 rounded-xl bg-slate-800/70 border border-slate-700 p-3"
                    >
                      <div>
                        <div className="font-semibold text-white">
                          {item.company_name} ({item.yf_symbol})
                        </div>
                        <div className="text-xs text-slate-400">
                          Market: {item.market} · Exchange: {item.exchange}
                          {item.latest_price ? ` · Last Close: ${item.latest_price} ${item.currency}` : ""}
                        </div>
                      </div>
                      <div className="flex gap-2">
                        <button
                          onClick={() => addToWatchlist(item)}
                          className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-medium text-white"
                        >
                          + Add to Watchlist
                        </button>
                        <button
                          disabled={runningResearch}
                          onClick={() => launchResearch(item.ticker, item.market, "search")}
                          className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-medium text-white"
                        >
                          Load Market Data
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Market Data & OHLCV inside Search & Market Data */}
            <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-lg font-semibold text-white flex items-center gap-2.5">
                  {selectedTask && (
                    <CompanyLogo
                      ticker={selectedTask.ticker}
                      name={selectedTask.company_name}
                      website={selectedTask.raw_data?.company_profile?.website}
                      size="md"
                    />
                  )}
                  <span>
                    {selectedTask
                      ? `${selectedTask.company_name || selectedTask.ticker} (${selectedTask.market} · ${selectedTask.analysis_period})`
                      : "Market Data & OHLCV"}
                  </span>
                </h2>
                {selectedTask?.status === "Completed" && (
                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => setActiveTab("agents")}
                      className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      Run Fundamental Agent
                    </button>
                    <button
                      onClick={() => downloadReportPdf(selectedTask)}
                      className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-medium text-white"
                    >
                      Download Report (.pdf)
                    </button>
                  </div>
                )}
              </div>

              {!selectedTask ? (
                <p className="text-sm text-slate-400">Search or pick a popular stock above to view historical prices, OHLCV data, profile, and financial statements.</p>
              ) : selectedTask.status === "Failed" ? (
                <div className="rounded-lg bg-rose-950/70 border border-rose-700 p-4 text-sm text-rose-200 flex flex-wrap items-center justify-between gap-3">
                  <span>Task Failed: {selectedTask.error_message}</span>
                  <button
                    disabled={runningResearch}
                    onClick={() => launchResearch(selectedTask.ticker, selectedTask.market, "search")}
                    className="rounded-lg bg-rose-700 hover:bg-rose-600 px-3 py-1.5 text-xs font-medium text-white"
                  >
                    Retry
                  </button>
                </div>
              ) : (
                <div className="space-y-4">
                  {reportData?.data_source && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-950/70 border border-slate-800 px-3 py-2 text-xs text-slate-400">
                      <span>
                        Source:{" "}
                        <a href={reportData.source_url} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline">
                          {reportData.data_source}
                        </a>
                      </span>
                      <span>Retrieved: {formatLocalTime(reportData.retrieved_at)}</span>
                    </div>
                  )}

                  {reportData?.data_quality && (
                    <div className="flex flex-wrap items-center gap-3 rounded-lg bg-emerald-950/40 border border-emerald-800/70 px-3 py-2 text-xs text-emerald-200">
                      <span className="font-semibold">Validation: {reportData.data_quality.validation_status}</span>
                      <span>Valid Rows: {reportData.data_quality.total_valid_rows}</span>
                      <span>Duplicates Removed: {reportData.data_quality.duplicate_dates_removed}</span>
                      <span>Missing Handled: {reportData.data_quality.missing_values_handled}</span>
                      <span>Inconsistent Fixed: {reportData.data_quality.inconsistent_rows_fixed}</span>
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2 text-xs font-medium">
                    {[
                      ["prices", "Historical Stock Prices"],
                      ["ohlcv", "Open, High, Low, Close, Volume (OHLCV) Data"],
                      ["profile", "Company Profile"],
                      ["financials", "Financial Statements"],
                    ].map(([key, label]) => (
                      <button
                        key={key}
                        onClick={() => setActiveSection(key)}
                        className={`px-3 py-1.5 rounded-lg transition ${
                          activeSection === key ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>

                  {activeSection === "prices" && chartSeries && (
                    <div className="rounded-xl overflow-hidden border border-slate-800 bg-slate-950">
                      <Plot
                        data={[
                          { x: chartSeries.dates, y: chartSeries.close, type: "scatter", mode: "lines", name: "Close Price", line: { color: "#6366f1", width: 2 } },
                          { x: chartSeries.dates, y: chartSeries.sma_20, type: "scatter", mode: "lines", name: "SMA 20", line: { color: "#10b981", width: 1.5, dash: "dot" } },
                          { x: chartSeries.dates, y: chartSeries.sma_50, type: "scatter", mode: "lines", name: "SMA 50", line: { color: "#f59e0b", width: 1.5, dash: "dash" } },
                        ]}
                        layout={{
                          autosize: true,
                          height: 340,
                          margin: { t: 24, r: 20, b: 40, l: 50 },
                          paper_bgcolor: theme === "light" ? "#f8fafc" : "#020617",
                          plot_bgcolor: theme === "light" ? "#f8fafc" : "#020617",
                          font: { color: "#cbd5e1" },
                          legend: { orientation: "h", y: 1.12 },
                        }}
                        useResizeHandler
                        style={{ width: "100%" }}
                      />
                    </div>
                  )}

                  {activeSection === "ohlcv" && chartSeries && (
                    <div className="space-y-4">
                      <div className="rounded-xl overflow-hidden border border-slate-800 bg-slate-950">
                        <Plot
                          data={[
                            {
                              x: chartSeries.dates,
                              open: chartSeries.open,
                              high: chartSeries.high,
                              low: chartSeries.low,
                              close: chartSeries.close,
                              type: "candlestick",
                              name: "OHLC",
                            },
                          ]}
                          layout={{
                            autosize: true,
                            height: 320,
                            margin: { t: 24, r: 20, b: 40, l: 50 },
                            paper_bgcolor: theme === "light" ? "#f8fafc" : "#020617",
                            plot_bgcolor: theme === "light" ? "#f8fafc" : "#020617",
                            font: { color: "#cbd5e1" },
                            xaxis: { rangeslider: { visible: false } },
                          }}
                          useResizeHandler
                          style={{ width: "100%" }}
                        />
                      </div>
                      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 overflow-x-auto">
                        <div className="text-xs font-semibold uppercase text-slate-400 mb-2">
                          OHLCV Table (Open, High, Low, Close, Volume — Latest 15 Trading Days)
                        </div>
                        <table className="w-full text-xs text-left">
                          <thead className="text-slate-400 border-b border-slate-800">
                            <tr>
                              <th className="py-1 pr-3">Date</th>
                              <th className="py-1 pr-3 text-right">Open</th>
                              <th className="py-1 pr-3 text-right">High</th>
                              <th className="py-1 pr-3 text-right">Low</th>
                              <th className="py-1 pr-3 text-right">Close</th>
                              <th className="py-1 text-right">Volume</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {ohlcvRows.map((row) => (
                              <tr key={row.date}>
                                <td className="py-1 pr-3 text-slate-200">{row.date}</td>
                                <td className="py-1 pr-3 text-right text-slate-300">{row.open}</td>
                                <td className="py-1 pr-3 text-right text-slate-300">{row.high}</td>
                                <td className="py-1 pr-3 text-right text-slate-300">{row.low}</td>
                                <td className="py-1 pr-3 text-right font-medium text-white">{row.close}</td>
                                <td className="py-1 text-right text-slate-300">{Number(row.volume).toLocaleString()}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {activeSection === "profile" && reportData && (
                    <div className="space-y-3">
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                        <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-2.5">
                          <div className="text-slate-400">Sector</div>
                          <div className="font-medium text-white truncate">{reportData.sector || "N/A"}</div>
                        </div>
                        <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-2.5">
                          <div className="text-slate-400">Industry</div>
                          <div className="font-medium text-white truncate">{reportData.industry || "N/A"}</div>
                        </div>
                        <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-2.5">
                          <div className="text-slate-400">Market Cap</div>
                          <div className="font-medium text-white">
                            {reportData.market_cap ? Number(reportData.market_cap).toLocaleString() : "N/A"}
                          </div>
                        </div>
                        <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-2.5">
                          <div className="text-slate-400">P/E Ratio</div>
                          <div className="font-medium text-white">
                            {reportData.pe_ratio ? Number(reportData.pe_ratio).toFixed(2) : "N/A"}
                          </div>
                        </div>
                      </div>
                      {reportData.website && (
                        <div className="text-xs text-slate-400">
                          Website:{" "}
                          <a href={reportData.website} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline">
                            {reportData.website}
                          </a>
                        </div>
                      )}
                      <p className="text-xs text-slate-300 bg-slate-950/50 border border-slate-800 rounded-lg p-3 leading-relaxed">
                        {reportData.business_summary || "Company business summary unavailable."}
                      </p>
                    </div>
                  )}

                  {activeSection === "financials" && reportData?.financial_statements && (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 overflow-x-auto">
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                        <span className="text-xs font-semibold uppercase text-slate-400">Financial Statements</span>
                        <div className="flex gap-1.5 text-xs">
                          {[
                            ["income_statement", "Income"],
                            ["balance_sheet", "Balance Sheet"],
                            ["cash_flow", "Cash Flow"],
                          ].map(([key, label]) => (
                            <button
                              key={key}
                              onClick={() => setStatementTab(key)}
                              className={`px-2 py-0.5 rounded ${
                                statementTab === key ? "bg-indigo-600 text-white" : "bg-slate-800 text-slate-300"
                              }`}
                            >
                              {label}
                            </button>
                          ))}
                        </div>
                      </div>
                      {activeStatements.length === 0 ? (
                        <div className="text-xs text-slate-500">No statement data available.</div>
                      ) : (
                        <table className="w-full text-xs text-left">
                          <thead className="text-slate-400 border-b border-slate-800">
                            <tr>
                              <th className="py-1 pr-3">Metric</th>
                              {Object.keys(activeStatements[0].values).map((d) => (
                                <th key={d} className="py-1 pr-3 text-right">{d}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {activeStatements.slice(0, 8).map((row) => (
                              <tr key={row.metric}>
                                <td className="py-1 pr-3 text-slate-200">{row.metric}</td>
                                {Object.values(row.values).map((v, idx) => (
                                  <td key={idx} className="py-1 pr-3 text-right text-slate-300">
                                    {v === null ? "—" : Number(v).toLocaleString()}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      )}
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>
        )}

        {/* TAB 2: Watchlist (Separate Module) */}
        {activeTab === "watchlist" && (
          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5">
            <h2 className="text-lg font-semibold text-white mb-3">Saved Watchlist</h2>
            {watchlist.length === 0 ? (
              <p className="text-sm text-slate-400">No stocks saved yet. Search a company in Search & Market Data to add it.</p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {watchlist.map((item) => (
                  <div
                    key={item.saved_stock_id}
                    className="flex items-center justify-between gap-2 rounded-xl bg-slate-800/60 border border-slate-700/70 px-4 py-3"
                  >
                    <div>
                      <div className="font-medium text-white">{item.ticker}</div>
                      <div className="text-xs text-slate-400">
                        <span className="inline-flex items-center gap-2">
                          <CompanyLogo ticker={item.ticker} name={item.company_name} size="sm" />
                          <span>{item.company_name} · {item.market}</span>
                        </span>
                      </div>
                    </div>
                    <div className="flex gap-2">
                      <button
                        disabled={runningResearch}
                        onClick={() => launchResearch(item.ticker, item.market, "search")}
                        className="text-xs rounded bg-indigo-600 hover:bg-indigo-500 px-2.5 py-1 text-white"
                      >
                        Analyze
                      </button>
                      <button
                        onClick={() => removeFromWatchlist(item.saved_stock_id)}
                        className="text-xs rounded bg-slate-700 hover:bg-rose-600 px-2.5 py-1 text-slate-200"
                      >
                        Remove
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {/* TAB 3: Research Agents */}
        {activeTab === "agents" && (
          <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-semibold text-white">Specialized Research Agents</h2>
              <span className="text-xs text-slate-400">
                Active Ticker: {selectedTask?.ticker || searchQuery.trim().toUpperCase() || "None selected"}
              </span>
            </div>

            {/* Supervisor Agent (LangGraph Multi-Agent Orchestrator) */}
            <div className="rounded-xl bg-indigo-950/30 border border-indigo-700/60 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-sm font-semibold text-white">
                    Supervisor Agent &amp; Multi-Agent Orchestration (LangGraph)
                  </div>
                  <div className="text-xs text-slate-300">
                    Plans research steps, assigns all 4 specialized agents, validates outputs, retries failed steps, detects conflicts, and generates the final report.
                  </div>
                </div>
                <button
                  type="button"
                  disabled={loadingSupervisor}
                  onClick={runSupervisorAgent}
                  className="rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-2 text-xs font-semibold text-white"
                >
                  {loadingSupervisor ? "Orchestrating Agents..." : "Run Supervisor Agent"}
                </button>
              </div>
              <input
                type="text"
                value={supervisorQuery}
                onChange={(e) => setSupervisorQuery(e.target.value)}
                placeholder="Optional research request (e.g., Evaluate RELIANCE growth, news sentiment, and downside risk)"
                className="w-full rounded-lg bg-slate-950 border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-400"
              />
              {(loadingSupervisor || (supervisorProgressPct > 0 && supervisorProgressPct < 100)) && (
                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-indigo-300">
                    <span>{loadingSupervisor ? "Orchestrating specialized agents..." : "Paused / Retry will continue from last loaded percentage"}</span>
                    <span>{supervisorProgressPct}%</span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className="h-full bg-indigo-500 transition-all duration-300"
                      style={{ width: `${supervisorProgressPct}%` }}
                    />
                  </div>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {AGENTS.map((agent) => (
                <button
                  key={agent.id}
                  type="button"
                  onClick={() => runFundamentalAgent(agent)}
                  className={`text-left rounded-xl border px-4 py-3 text-sm font-medium transition ${
                    activeAgent?.id === agent.id
                      ? "bg-indigo-600/20 border-indigo-500 text-white"
                      : "bg-slate-800/70 hover:bg-slate-800 border-slate-700 text-slate-200"
                  }`}
                >
                  {agent.name}
                </button>
              ))}
            </div>

            {activeAgent && (
              <div className="rounded-lg bg-slate-950/70 border border-slate-800 px-4 py-3 text-xs text-slate-300">
                <span className="font-semibold text-indigo-400">{activeAgent.name}:</span> {activeAgent.desc}
              </div>
            )}

            {loadingFundamental && (
              <div className="text-sm text-indigo-300">Running Fundamental Analysis Agent...</div>
            )}
            {loadingTechnical && (
              <div className="text-sm text-indigo-300">Running Technical Analysis Agent...</div>
            )}
            {loadingSentiment && (
              <div className="text-sm text-indigo-300">Running News and Sentiment Analysis Agent...</div>
            )}
            {loadingRisk && (
              <div className="text-sm text-indigo-300">Running Risk Analysis Agent...</div>
            )}

            {fundamentalResult && activeAgent?.id === "fundamental" && (
              <div className="rounded-xl bg-slate-950/80 border border-indigo-800/60 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-base font-semibold text-white">
                    {fundamentalResult.company_name} — Financial Condition:{" "}
                    <span className="text-emerald-400">{fundamentalResult.condition_rating}</span>
                  </div>
                  <div className="text-xs text-slate-400">Source: {fundamentalResult.data_source}</div>
                </div>

                {/* Revenue & Earnings + Profitability + Debt & Stability + Valuation Ratios */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                    <div className="text-slate-400">Revenue & Growth</div>
                    <div className="text-sm font-semibold text-white">
                      {fundamentalResult.revenue_and_earnings?.latest_revenue?.toLocaleString() ?? "N/A"}
                    </div>
                    <div className="text-emerald-400">
                      YoY: {fundamentalResult.revenue_and_earnings?.revenue_yoy_growth_pct ?? "—"}%
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                    <div className="text-slate-400">Net Income & Margins</div>
                    <div className="text-sm font-semibold text-white">
                      {fundamentalResult.revenue_and_earnings?.latest_net_income?.toLocaleString() ?? "N/A"}
                    </div>
                    <div className="text-slate-300">
                      Gross: {fundamentalResult.profitability?.gross_margin_pct ?? "—"}% · Net: {fundamentalResult.profitability?.net_profit_margin_pct ?? "—"}%
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                    <div className="text-slate-400">Debt & Stability ({fundamentalResult.debt_and_stability?.stability_rating ?? "—"})</div>
                    <div className="text-sm font-semibold text-white">
                      D/E: {fundamentalResult.debt_and_stability?.debt_to_equity_ratio ?? "N/A"}
                    </div>
                    <div className="text-slate-300">
                      Current Ratio: {fundamentalResult.debt_and_stability?.current_ratio ?? "N/A"}
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3">
                    <div className="text-slate-400">Valuation & ROE</div>
                    <div className="text-sm font-semibold text-white">
                      P/E: {fundamentalResult.valuation_ratios?.pe_ratio ?? "N/A"} · P/B: {fundamentalResult.valuation_ratios?.pb_ratio ?? "N/A"}
                    </div>
                    <div className="text-emerald-400">
                      ROE: {fundamentalResult.valuation_ratios?.roe_pct ?? "—"}%
                    </div>
                  </div>
                </div>

                {fundamentalResult.historical_comparison?.length > 0 && (
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 overflow-x-auto text-xs">
                    <div className="font-semibold text-indigo-300 mb-2">Historical Financial Performance Comparison</div>
                    <table className="w-full text-left">
                      <thead className="text-slate-400 border-b border-slate-800">
                        <tr>
                          <th className="py-1 pr-3">Period</th>
                          <th className="py-1 pr-3 text-right">Revenue</th>
                          <th className="py-1 pr-3 text-right">Net Income</th>
                          <th className="py-1 pr-3 text-right">Net Margin %</th>
                          <th className="py-1 pr-3 text-right">ROE %</th>
                          <th className="py-1 text-right">D/E</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {fundamentalResult.historical_comparison.map((h) => (
                          <tr key={h.period}>
                            <td className="py-1 pr-3 text-white">{h.period}</td>
                            <td className="py-1 pr-3 text-right text-slate-300">{h.revenue?.toLocaleString() ?? "N/A"}</td>
                            <td className="py-1 pr-3 text-right text-slate-300">{h.net_income?.toLocaleString() ?? "N/A"}</td>
                            <td className="py-1 pr-3 text-right text-slate-300">{h.net_margin_pct ?? "—"}%</td>
                            <td className="py-1 pr-3 text-right text-slate-300">{h.roe_pct ?? "—"}%</td>
                            <td className="py-1 text-right text-slate-300">{h.debt_to_equity ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {fundamentalResult.peer_comparison?.length > 0 && (
                  <div className="rounded-lg bg-slate-900 border border-slate-800 p-3 overflow-x-auto text-xs">
                    <div className="font-semibold text-indigo-300 mb-2">Peer Comparison (Comparable Companies)</div>
                    <table className="w-full text-left">
                      <thead className="text-slate-400 border-b border-slate-800">
                        <tr>
                          <th className="py-1 pr-3">Peer</th>
                          <th className="py-1 pr-3">Category</th>
                          <th className="py-1 pr-3 text-right">Revenue (M)</th>
                          <th className="py-1 pr-3 text-right">Net Margin %</th>
                          <th className="py-1 pr-3 text-right">ROE %</th>
                          <th className="py-1 text-right">P/E</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {fundamentalResult.peer_comparison.map((peer) => (
                          <tr key={peer.ticker}>
                            <td className="py-1 pr-3 font-medium text-white">{peer.ticker} ({peer.year})</td>
                            <td className="py-1 pr-3 text-slate-400">{peer.category}</td>
                            <td className="py-1 pr-3 text-right text-slate-300">{peer.revenue?.toLocaleString() ?? "N/A"}</td>
                            <td className="py-1 pr-3 text-right text-slate-300">{peer.net_margin_pct ?? "—"}%</td>
                            <td className="py-1 pr-3 text-right text-slate-300">{peer.roe_pct ?? "—"}%</td>
                            <td className="py-1 text-right text-slate-300">{peer.pe_ratio ?? "N/A"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {fundamentalResult.data_quality_issues?.length > 0 && (
                  <div className="rounded-lg bg-amber-950/30 border border-amber-800/60 p-3 text-xs text-amber-200 space-y-1">
                    <div className="font-semibold">Missing / Inconsistent Data Check:</div>
                    <ul className="list-disc list-inside space-y-0.5">
                      {fundamentalResult.data_quality_issues.map((issue, idx) => (
                        <li key={idx}>{issue}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="text-sm leading-relaxed text-slate-200 bg-slate-900 border border-slate-800 rounded-lg p-4">
                  {fundamentalResult.summary_markdown}
                </div>
              </div>
            )}
          </section>
        )}

        {activeTab === "reports" && (
          <div className="space-y-6">
            {/* AI-Powered Research Report Generation (Combines All Agents) */}
            <section className="rounded-2xl bg-slate-900 border border-indigo-700/60 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold text-white">AI-Powered Research Report Generation</h2>
                  <p className="text-xs text-slate-400">
                    Combines Fundamental, Technical, News &amp; Sentiment, and Risk Analysis into one structured report separating Factual Data, Calculated Metrics, and AI-Generated Interpretations.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={loadingAiReport}
                    onClick={generateAiReport}
                    className="rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-4 py-1.5 text-xs font-semibold text-white"
                  >
                    {loadingAiReport ? "Generating Report..." : "Generate Full AI Report"}
                  </button>
                  {aiReport && (
                    <>
                      <button
                        type="button"
                        onClick={downloadAiReportPdf}
                        className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Download PDF (.pdf)
                      </button>
                      <button
                        type="button"
                        onClick={downloadAiReportMarkdown}
                        className="rounded-lg bg-slate-700 hover:bg-slate-600 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Download Markdown (.md)
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* Feature Selection Checkboxes */}
              <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold uppercase tracking-wide text-indigo-300">
                    Select Report Features ({selectedReportFeatures.length}/{REPORT_FEATURE_OPTIONS.length})
                  </span>
                  <div className="flex gap-2 text-xs">
                    <button
                      type="button"
                      onClick={() => setSelectedReportFeatures(REPORT_FEATURE_OPTIONS.map((f) => f.key))}
                      className="text-indigo-400 hover:underline"
                    >
                      Select All
                    </button>
                    <span className="text-slate-600">|</span>
                    <button
                      type="button"
                      onClick={() => setSelectedReportFeatures([])}
                      className="text-slate-400 hover:underline"
                    >
                      Clear All
                    </button>
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
                  {REPORT_FEATURE_OPTIONS.map((opt) => (
                    <label
                      key={opt.key}
                      className={`flex items-center gap-2 rounded-lg border px-3 py-2 cursor-pointer transition ${
                        selectedReportFeatures.includes(opt.key)
                          ? "bg-indigo-950/40 border-indigo-600/70 text-white"
                          : "bg-slate-900/60 border-slate-800 text-slate-400"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={selectedReportFeatures.includes(opt.key)}
                        onChange={() => toggleReportFeature(opt.key)}
                        className="accent-indigo-500 h-3.5 w-3.5"
                      />
                      <span>{opt.label}</span>
                    </label>
                  ))}
                </div>
              </div>

              {aiReport && (
                <div className="space-y-4 pt-2 border-t border-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-white">{aiReport.report_title}</span>
                    <span className="text-slate-400">
                      Generated: {aiReport.generated_at} · {aiReport.execution_time_sec}s
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-2 text-[11px]">
                    <span className="rounded-full bg-sky-950 border border-sky-700 px-2.5 py-0.5 text-sky-300 font-medium">
                      Factual Data — Retrieved records
                    </span>
                    <span className="rounded-full bg-amber-950 border border-amber-700 px-2.5 py-0.5 text-amber-300 font-medium">
                      Calculated Metrics — Computed formulas
                    </span>
                    <span className="rounded-full bg-violet-950 border border-violet-700 px-2.5 py-0.5 text-violet-300 font-medium">
                      AI-Generated Interpretation — Synthesized commentary
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-4">
                    {(aiReport.sections || []).filter((s) => selectedReportFeatures.includes(s.key)).map((sec) => (
                      <div key={sec.key} className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-3 text-xs">
                        <div className="font-semibold text-sm text-indigo-300">{sec.title}</div>
                        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
                          <div className="rounded-lg bg-sky-950/20 border border-sky-900/60 p-3 space-y-1">
                            <div className="text-[11px] font-semibold uppercase tracking-wide text-sky-300">Factual Data</div>
                            <ul className="list-disc list-inside space-y-1 text-slate-300">
                              {(sec.factual_data || []).map((it, i) => <li key={i}>{it}</li>)}
                            </ul>
                          </div>
                          <div className="rounded-lg bg-amber-950/20 border border-amber-900/60 p-3 space-y-1">
                            <div className="text-[11px] font-semibold uppercase tracking-wide text-amber-300">Calculated Metrics</div>
                            <ul className="list-disc list-inside space-y-1 text-slate-300">
                              {(sec.calculated_metrics || []).map((it, i) => <li key={i}>{it}</li>)}
                            </ul>
                          </div>
                          <div className="rounded-lg bg-violet-950/20 border border-violet-900/60 p-3 space-y-1">
                            <div className="text-[11px] font-semibold uppercase tracking-wide text-violet-300">AI-Generated Interpretation</div>
                            <ul className="list-disc list-inside space-y-1 text-slate-300">
                              {(sec.ai_interpretations || []).map((it, i) => <li key={i}>{it}</li>)}
                            </ul>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Supporting Sources */}
                  <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-4 space-y-2 text-xs">
                    <div className="font-semibold text-sm text-indigo-300">Supporting Source Links &amp; Timestamps</div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left">
                        <thead className="text-slate-400 border-b border-slate-800">
                          <tr>
                            <th className="py-1.5 pr-3">Agent</th>
                            <th className="py-1.5 pr-3">Source</th>
                            <th className="py-1.5 pr-3">Link</th>
                            <th className="py-1.5">Timestamp</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(getFilteredAiReport(aiReport)?.supporting_sources || []).map((s, i) => (
                            <tr key={i} className="border-b border-slate-900">
                              <td className="py-1.5 pr-3 text-white font-medium">{s.agent}</td>
                              <td className="py-1.5 pr-3 text-slate-300">{s.source_name}</td>
                              <td className="py-1.5 pr-3">
                                <a href={s.url} target="_blank" rel="noreferrer" className="text-indigo-400 hover:underline break-all">
                                  Open Source
                                </a>
                              </td>
                              <td className="py-1.5 text-slate-400 whitespace-nowrap">{s.timestamp}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Limitations & Disclaimer */}
                  <div className="rounded-xl bg-slate-950/70 border border-amber-900/60 p-4 space-y-2 text-xs">
                    <div className="font-semibold text-sm text-amber-300">Data Limitations &amp; Uncertainty</div>
                    <ul className="list-disc list-inside space-y-1 text-slate-300">
                      {(aiReport.data_limitations_and_uncertainty || []).map((lim, i) => <li key={i}>{lim}</li>)}
                    </ul>
                    <p className="pt-2 text-[11px] italic text-slate-400 border-t border-slate-800">
                      {aiReport.disclaimer}
                    </p>
                  </div>
                </div>
              )}
            </section>

            <section className="rounded-2xl bg-slate-900 border border-slate-800 p-5 overflow-x-auto">
              <h2 className="text-lg font-semibold text-white mb-3">Research History</h2>
              {history.length === 0 ? (
                <p className="text-sm text-slate-400">No research tasks yet.</p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead className="text-xs uppercase text-slate-400 border-b border-slate-800">
                    <tr>
                      <th className="py-2 pr-4">Company / Ticker</th>
                      <th className="py-2 pr-4">Market</th>
                      <th className="py-2 pr-4">Period</th>
                      <th className="py-2 pr-4">Date</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {history.map((task) => (
                      <tr key={task.task_id}>
                        <td className="py-2.5 pr-4 font-medium text-white">
                          <span className="inline-flex items-center gap-2">
                            <CompanyLogo
                              ticker={task.ticker}
                              name={task.company_name}
                              website={task.raw_data?.company_profile?.website}
                              size="sm"
                            />
                            <span>{task.company_name || task.ticker} ({task.ticker})</span>
                          </span>
                        </td>
                        <td className="py-2.5 pr-4">{task.market}</td>
                        <td className="py-2.5 pr-4">{task.analysis_period}</td>
                        <td className="py-2.5 pr-4 text-slate-400">{formatLocalTime(task.created_at)}</td>
                        <td className="py-2.5 pr-4">
                          <span
                            className={`px-2 py-0.5 rounded-full text-xs ${
                              task.status === "Completed"
                                ? "bg-emerald-950 text-emerald-300 border border-emerald-700"
                                : task.status === "Failed"
                                ? "bg-rose-950 text-rose-300 border border-rose-700"
                                : "bg-amber-950 text-amber-300 border border-amber-700"
                            }`}
                          >
                            {task.status}
                          </span>
                        </td>
                        <td className="py-2.5 flex flex-wrap gap-3">
                          <button
                            onClick={() => {
                              setSelectedTask(task);
                              setFundamentalResult(null);
                            }}
                            className="text-indigo-400 hover:underline"
                          >
                            Analyze
                          </button>
                          {task.status === "Completed" && (
                            <>
                              <button
                                onClick={() => downloadReportPdf(task)}
                                className="text-emerald-400 hover:underline"
                              >
                                Download PDF
                              </button>
                              <button
                                onClick={() => downloadReportMarkdown(task)}
                                className="text-sky-400 hover:underline"
                              >
                                Download MD
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          </div>
        )}
      </main>
      </>
      )}
    </div>
  );
}