import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import API from "../services/api";
import "./Dashboard.css";

import MarketChart from "../components/MarketChart";
import Watchlist from "../components/Watchlist";
import StockComparisonChart from "../components/StockComparisonChart";
import MarketMovers from "../components/MarketMovers";
import StockSearch from "../components/StockSearch";
import StockHistoryChart from "../components/StockHistoryChart";
import StockOHLCV from "../components/StockOHLCV";
import CompanyProfile from "../components/CompanyProfile";
import FinancialStatements from "../components/FinancialStatements";
import ResearchHistory from "../components/ResearchHistory";
import Preferences from "../components/Preferences";
import StockPrediction from "../components/StockPrediction";

const navigation = [
  { label: "Overview", href: "#overview", icon: "◈" },
  { label: "Market Analysis", href: "#market-analysis", icon: "▥" },
  { label: "Stock Prediction", href: "#stock-prediction", icon: "↗" },
  { label: "AI Research Agents", href: "#ai-research-agents", icon: "✧" },
  { label: "Watchlist", href: "#watchlist", icon: "☆" },
  { label: "Research History", href: "#research-history", icon: "◷" },
  { label: "Preferences", href: "#preferences", icon: "⚙" },
];

function Dashboard() {
  const navigate = useNavigate();
  const [activeSection, setActiveSection] = useState("overview");

  const [user, setUser] = useState(null);
  const [userLoading, setUserLoading] = useState(true);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const [marketOverview, setMarketOverview] = useState({
    nifty: null,
    sensex: null,
    loading: true,
    error: "",
  });

  const [researchCount, setResearchCount] = useState(0);

  function handleLogout() {
    sessionStorage.removeItem("access_token");
    navigate("/login", { replace: true });
  }

  function scrollToSection(href) {
    setMobileNavOpen(false);
    document.querySelector(href)?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  }

  useEffect(() => {
    let active = true;

    async function fetchUser() {
      try {
        const response = await API.get("/auth/me");
        if (active) setUser(response.data);
      } catch (error) {
        console.error("Failed to fetch user:", error);
        if (active) {
          sessionStorage.removeItem("access_token");
          navigate("/login", { replace: true });
        }
      } finally {
        if (active) setUserLoading(false);
      }
    }

    fetchUser();

    return () => {
      active = false;
    };
  }, [navigate]);

  useEffect(() => {
    let active = true;

    async function fetchMarketOverview() {
      const results = await Promise.allSettled([
        API.get("/market-data/^NSEI"),
        API.get("/market-data/^BSESN"),
      ]);

      if (!active) return;

      const niftyResult = results[0];
      const sensexResult = results[1];

      const nifty =
        niftyResult.status === "fulfilled" ? niftyResult.value.data : null;

      const sensex =
        sensexResult.status === "fulfilled" ? sensexResult.value.data : null;

      if (niftyResult.status === "rejected") {
        console.error("Failed to fetch NIFTY data:", niftyResult.reason);
      }

      if (sensexResult.status === "rejected") {
        console.error("Failed to fetch SENSEX data:", sensexResult.reason);
      }

      const bothFailed = !nifty && !sensex;

      setMarketOverview({
        nifty,
        sensex,
        loading: false,
        error: bothFailed ? "Unable to load market overview." : "",
      });
    }

    fetchMarketOverview();

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    async function fetchResearchCount() {
      try {
        const response = await API.get("/research/tasks");
        const tasks = Array.isArray(response.data)
          ? response.data
          : response.data?.tasks;

        if (active && Array.isArray(tasks)) {
          setResearchCount(tasks.length);
        }
      } catch (error) {
        console.error("Failed to fetch research count:", error);
      }
    }

    fetchResearchCount();

    window.addEventListener("researchHistoryUpdated", fetchResearchCount);

    return () => {
      active = false;
      window.removeEventListener("researchHistoryUpdated", fetchResearchCount);
    };
  }, []);

  useEffect(() => {
    const sections = navigation
      .map((item) => document.querySelector(item.href))
      .filter(Boolean);

    const observer = new IntersectionObserver(
      (entries) => {
        const visibleSections = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);

        if (visibleSections.length > 0) {
          setActiveSection(visibleSections[0].target.id);
        }
      },
      {
        root: null,
        rootMargin: "-100px 0px -55% 0px",
        threshold: [0, 0.1, 0.25, 0.5, 0.75, 1],
      },
    );

    sections.forEach((section) => observer.observe(section));

    return () => observer.disconnect();
  }, []);
  if (userLoading) {
    return (
      <div className="dashboard-loading">
        <div className="dashboard-loading-spinner" />
        <p>Preparing your MarketMind workspace...</p>
      </div>
    );
  }

  if (!user) return null;

  const formatIndexValue = (index) => {
    if (index?.current_price == null) return "—";

    return `₹${Number(index.current_price).toLocaleString("en-IN", {
      maximumFractionDigits: 2,
    })}`;
  };

  const formatPercentage = (index) => {
    if (index?.percentage_change == null) return "Change unavailable";

    const change = Number(index.percentage_change);
    if (!Number.isFinite(change)) return "Change unavailable";

    return `${change >= 0 ? "+" : ""}${change.toFixed(2)}%`;
  };

  const percentageClass = (index) => {
    if (index?.percentage_change == null) return "market-change-neutral";
    return Number(index.percentage_change) >= 0
      ? "market-change-positive"
      : "market-change-negative";
  };

  return (
    <div className="dashboard-container">
      <aside
        className={`dashboard-sidebar ${mobileNavOpen ? "sidebar-open" : ""}`}
      >
        <div className="dashboard-brand">
          <div className="dashboard-brand-mark">M</div>
          <div className="dashboard-brand-name">
            MarketMind<span> AI</span>
            <small>INTELLIGENCE PLATFORM</small>
          </div>
        </div>

        <div className="sidebar-section-label">WORKSPACE</div>

        <nav className="dashboard-nav">
          {navigation.map((item) => {
            const sectionId = item.href.replace("#", "");

            return (
              <a
                href={item.href}
                key={item.href}
                className={
                  activeSection === sectionId
                    ? "dashboard-nav-link active"
                    : "dashboard-nav-link"
                }
                onClick={(event) => {
                  event.preventDefault();
                  scrollToSection(item.href);
                }}
              >
                <span className="nav-icon">{item.icon}</span>
                <span>{item.label}</span>
              </a>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-plan-card">
            <span className="plan-sparkle">✦</span>
            <strong>Market intelligence</strong>
            <p>Your research workspace, all in one place.</p>
          </div>

          <div className="sidebar-user">
            <div className="sidebar-avatar">
              {(user.full_name || "U").charAt(0).toUpperCase()}
            </div>
            <div className="sidebar-user-info">
              <strong>{user.full_name}</strong>
              <span>{user.email}</span>
            </div>
          </div>

          <button className="logout-button" onClick={handleLogout}>
            <span>↪</span> Sign out
          </button>
        </div>
      </aside>

      <main className="dashboard-main">
        <header className="dashboard-header">
          <div className="header-title-group">
            <button
              className="mobile-menu-button"
              onClick={() => setMobileNavOpen((open) => !open)}
              aria-label="Toggle navigation"
              aria-expanded={mobileNavOpen}
            >
              ☰
            </button>
            <div>
              <div className="header-eyebrow">MARKETMIND AI / WORKSPACE</div>
              <h1>Market Overview</h1>
              <p>Your intelligent stock research command center.</p>
            </div>
          </div>

          <div className="dashboard-header-actions">
            <div className="market-status">
              <span className="status-dot" />
              Market data
              <strong>
                {marketOverview.loading
                  ? "Loading"
                  : marketOverview.error
                    ? "Unavailable"
                    : "Connected"}
              </strong>
            </div>

            <div className="header-profile">
              <div className="header-avatar">
                {(user.full_name || "U").charAt(0).toUpperCase()}
              </div>
              <div>
                <strong>{user.full_name}</strong>
                <span>Research workspace</span>
              </div>
            </div>
          </div>
        </header>

        <section className="dashboard-welcome">
          <div>
            <span className="welcome-eyebrow">
              YOUR MARKET, YOUR INTELLIGENCE
            </span>
            <h2>
              Welcome back, <span>{user.full_name?.split(" ")[0]}</span>
            </h2>
            <p>
              Explore market movements and discover your next research
              opportunity.
            </p>
          </div>
          <div className="welcome-decoration" aria-hidden="true">
            ✦
          </div>
        </section>

        <section className="dashboard-account-strip">
          <div className="account-strip-item">
            <span className="account-strip-label">ACCOUNT STATUS</span>
            <strong
              className={user.is_active ? "account-active" : "account-inactive"}
            >
              <span /> {user.is_active ? "Active" : "Inactive"}
            </strong>
          </div>
          <div className="account-strip-divider" />
          <div className="account-strip-item account-email">
            <span className="account-strip-label">REGISTERED EMAIL</span>
            <strong>{user.email}</strong>
          </div>
          <div className="account-strip-divider" />
          <div className="account-strip-item">
            <span className="account-strip-label">RESEARCH TASKS</span>
            <strong>{researchCount} created</strong>
          </div>
        </section>

        <section className="overview-cards" id="overview">
          <article className="overview-card featured-index-card">
            <div className="overview-card-top">
              <span className="overview-card-label">NIFTY 50</span>
              <span className="overview-card-symbol">NSE</span>
            </div>
            <h2>
              {marketOverview.loading
                ? "Loading..."
                : formatIndexValue(marketOverview.nifty)}
            </h2>
            <p className={percentageClass(marketOverview.nifty)}>
              {formatPercentage(marketOverview.nifty)}
              <span> today</span>
            </p>
            <div className="overview-card-footer">
              National Stock Exchange of India
            </div>
          </article>

          <article className="overview-card">
            <div className="overview-card-top">
              <span className="overview-card-label">SENSEX</span>
              <span className="overview-card-symbol">BSE</span>
            </div>
            <h2>
              {marketOverview.loading
                ? "Loading..."
                : formatIndexValue(marketOverview.sensex)}
            </h2>
            <p className={percentageClass(marketOverview.sensex)}>
              {formatPercentage(marketOverview.sensex)}
              <span> today</span>
            </p>
            <div className="overview-card-footer">BSE Stock Exchange Index</div>
          </article>

          <article className="overview-card">
            <div className="overview-card-top">
              <span className="overview-card-label">MARKET DATA</span>
              <span className="overview-card-icon">◉</span>
            </div>
            <h2 className="overview-card-text-value">
              {marketOverview.loading
                ? "Loading"
                : marketOverview.error
                  ? "Unavailable"
                  : "Connected"}
            </h2>
            <p className="overview-card-subtext">
              {marketOverview.error || "Market data service status"}
            </p>
            <div className="overview-card-footer">
              Yahoo Finance integration
            </div>
          </article>

          <article className="overview-card">
            <div className="overview-card-top">
              <span className="overview-card-label">AI RESEARCH TASKS</span>
              <span className="overview-card-icon">✧</span>
            </div>
            <h2>{researchCount}</h2>
            <p className="overview-card-subtext">Research tasks created</p>
            <div className="overview-card-footer">Your research activity</div>
          </article>
        </section>

        <section className="dashboard-section-heading" id="market-analysis">
          <div>
            <span className="section-eyebrow">EXPLORE THE MARKET</span>
            <h2>Market Analysis</h2>
            <p>
              Search stocks, review price history and examine company
              fundamentals.
            </p>
          </div>
        </section>

        <section className="dashboard-content">
          <StockSearch />
        </section>
        <section className="dashboard-content">
          <MarketChart />
        </section>
        <section className="dashboard-content">
          <StockHistoryChart />
        </section>
        <section className="dashboard-content">
          <StockOHLCV />
        </section>
        <section className="dashboard-content">
          <CompanyProfile />
        </section>
        <section className="dashboard-content">
          <FinancialStatements />
        </section>
        <section className="dashboard-content">
          <StockComparisonChart />
        </section>
        <section className="dashboard-content">
          <MarketMovers />
        </section>

        <section className="dashboard-section-heading" id="stock-prediction">
          <div>
            <span className="section-eyebrow">FORWARD-LOOKING ANALYSIS</span>
            <h2>Stock Prediction</h2>
            <p>
              Explore model-generated forecasts and their evaluation metrics.
            </p>
          </div>
        </section>
        <section className="dashboard-content">
          <StockPrediction />
        </section>

        <section className="dashboard-section-heading" id="watchlist">
          <div>
            <span className="section-eyebrow">YOUR TRACKED STOCKS</span>
            <h2>Watchlist</h2>
            <p>Keep the companies you follow close at hand.</p>
          </div>
        </section>
        <section className="dashboard-content">
          <Watchlist />
        </section>

        <section className="dashboard-section-heading" id="ai-research-agents">
          <div>
            <span className="section-eyebrow">MULTI-AGENT INTELLIGENCE</span>
            <h2>AI Research Agents</h2>
            <p>
              An intelligent Supervisor coordinates specialized agents to
              deliver comprehensive stock research across technical,
              fundamental, news and risk analysis.
            </p>
          </div>
        </section>

        <section className="dashboard-content ai-research-agents">
          <div className="ai-agents-grid">
            <article className="ai-agent-card">
              <div className="ai-agent-icon">⌁</div>
              <span className="ai-agent-status">IMPLEMENTED</span>
              <h3>Technical Analysis</h3>
              <p>
                Examines historical prices and technical indicators to assess
                market trends.
              </p>
              <ul>
                <li>Historical price trends</li>
                <li>SMA and EMA indicators</li>
                <li>RSI and MACD</li>
                <li>Historical volatility</li>
              </ul>
              <button
                className="ai-agent-button"
                onClick={() => scrollToSection("#research-history")}
              >
                View research results <span>→</span>
              </button>
            </article>

            <article className="ai-agent-card">
              <div className="ai-agent-icon">▤</div>
              <span className="ai-agent-status">IMPLEMENTED</span>
              <h3>Fundamental Analysis</h3>
              <p>
                Evaluates company performance, financial stability and
                valuation.
              </p>
              <ul>
                <li>Revenue and growth</li>
                <li>Profitability and margins</li>
                <li>Cash flow analysis</li>
                <li>Company valuation</li>
              </ul>
              <button
                className="ai-agent-button"
                onClick={() => scrollToSection("#research-history")}
              >
                View research results <span>→</span>
              </button>
            </article>

            <article className="ai-agent-card">
              <div className="ai-agent-icon">◉</div>
              <span className="ai-agent-status">IMPLEMENTED</span>
              <h3>News &amp; Sentiment</h3>
              <p>
                Analyzes company-related news, sentiment and important corporate
                events.
              </p>
              <ul>
                <li>Financial news collection</li>
                <li>Company relevance detection</li>
                <li>FinBERT sentiment analysis</li>
                <li>Corporate event detection</li>
              </ul>
              <button
                className="ai-agent-button"
                onClick={() => scrollToSection("#research-history")}
              >
                View research results <span>→</span>
              </button>
            </article>

            <article className="ai-agent-card">
              <div className="ai-agent-icon">⚖</div>
              <span className="ai-agent-status">IMPLEMENTED</span>
              <h3>Risk Analysis</h3>
              <p>
                Evaluates potential risks and the reliability of findings from
                the research agents.
              </p>
              <ul>
                <li>Historical volatility and maximum drawdown</li>
                <li>Financial and sector-related risks</li>
                <li>Conflicting findings across agents</li>
                <li>Data quality and reliability assessment</li>
                <li>Alternative market scenarios</li>
                <li>Machine learning risk prediction</li>
              </ul>
              <button
                className="ai-agent-button"
                onClick={() => scrollToSection("#research-history")}
              >
                View research results <span>→</span>
              </button>
            </article>
          </div>

          <p className="ai-agents-note">
            Start a stock research task to generate reports, then view completed
            results in Research History.
          </p>
        </section>

        <section className="dashboard-section-heading" id="research-history">
          <div>
            <span className="section-eyebrow">YOUR ANALYTICAL RECORD</span>
            <h2>Research History</h2>
            <p>Review completed research tasks and their reports.</p>
          </div>
        </section>
        <section className="dashboard-content">
          <ResearchHistory />
        </section>

        <section className="dashboard-section-heading" id="preferences">
          <div>
            <span className="section-eyebrow">PERSONALIZE YOUR WORKSPACE</span>
            <h2>Preferences</h2>
            <p>Manage your MarketMind AI settings.</p>
          </div>
        </section>
        <section className="dashboard-content">
          <Preferences />
        </section>

        <footer className="dashboard-footer">
          <span>© {new Date().getFullYear()} MarketMind AI</span>
          <span>Intelligence for informed research</span>
        </footer>
      </main>
    </div>
  );
}

export default Dashboard;
