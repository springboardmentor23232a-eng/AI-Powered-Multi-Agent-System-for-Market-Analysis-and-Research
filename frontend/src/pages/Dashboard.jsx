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

function Dashboard() {
  const [user, setUser] = useState(null);

  const [darkMode, setDarkMode] = useState(
    () => localStorage.getItem("marketmind-theme") === "dark",
  );

  const [marketOverview, setMarketOverview] = useState({
    nifty: null,
    sensex: null,
    loading: true,
    error: "",
  });

  const [researchCount, setResearchCount] = useState(0);

  const navigate = useNavigate();

  function toggleTheme() {
    setDarkMode((previous) => {
      const newTheme = !previous;

      localStorage.setItem("marketmind-theme", newTheme ? "dark" : "light");

      return newTheme;
    });
  }

  function handleLogout() {
    sessionStorage.removeItem("access_token");

    navigate("/login", { replace: true });
  }

  function handleViewAgentResults() {
    document.getElementById("research-history")?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  }

  useEffect(() => {
    async function fetchUser() {
      try {
        const response = await API.get("/auth/me");

        setUser(response.data);
      } catch (err) {
        console.error("Failed to fetch user:", err);

        sessionStorage.removeItem("access_token");

        navigate("/login", { replace: true });
      }
    }

    fetchUser();
  }, [navigate]);

  useEffect(() => {
    async function fetchMarketOverview() {
      try {
        const [niftyResponse, sensexResponse] = await Promise.all([
          API.get("/market-data/^NSEI"),
          API.get("/market-data/^BSESN"),
        ]);

        setMarketOverview({
          nifty: niftyResponse.data,
          sensex: sensexResponse.data,
          loading: false,
          error: "",
        });
      } catch (err) {
        console.error("Failed to fetch market overview:", err);

        setMarketOverview((previous) => ({
          ...previous,
          loading: false,
          error: "Unable to load market overview.",
        }));
      }
    }

    fetchMarketOverview();
  }, []);

  useEffect(() => {
    async function fetchResearchCount() {
      try {
        const response = await API.get("/research/tasks");

        setResearchCount(response.data.length);
      } catch (err) {
        console.error("Failed to fetch research count:", err);
      }
    }

    fetchResearchCount();

    window.addEventListener("researchHistoryUpdated", fetchResearchCount);

    return () => {
      window.removeEventListener("researchHistoryUpdated", fetchResearchCount);
    };
  }, []);

  if (!user) {
    return <p>Loading dashboard...</p>;
  }

  return (
    <div className={`dashboard-container ${darkMode ? "dark-mode" : ""}`}>
      {/* Sidebar */}
      <aside className="dashboard-sidebar">
        <div className="dashboard-logo">Stock Analyst</div>

        <nav className="dashboard-nav">
          <a href="#overview">Overview</a>

          <a href="#market-analysis">Market Analysis</a>

          <a href="#stock-prediction">Stock Prediction</a>

          <a href="#ai-research-agents">AI Research Agents</a>

          <a href="#watchlist">Watchlist</a>

          <a href="#watchlist">Portfolio</a>
        </nav>

        <button className="logout-button" onClick={handleLogout}>
          Logout
        </button>
      </aside>

      {/* Main Dashboard */}
      <main className="dashboard-main">
        {/* Dashboard Header */}
        <header className="dashboard-header">
          <div>
            <h1>Dashboard Overview</h1>

            <p>Welcome to your Stock Research Analyst workspace.</p>
          </div>

          <div className="dashboard-header-actions">
            <button className="theme-toggle-button" onClick={toggleTheme}>
              {darkMode ? "☀️ Light Mode" : "🌙 Dark Mode"}
            </button>

            <div className="dashboard-user">{user.full_name}</div>
          </div>
        </header>

        {/* Account Summary */}
        <section className="dashboard-content account-summary">
          <div className="account-summary-header">
            <div>
              <span className="account-label">ACCOUNT OVERVIEW</span>

              <h2>Welcome back, {user.full_name}!</h2>

              <p>
                Manage your account information and monitor your profile status.
              </p>
            </div>

            <span
              className={`account-status ${
                user.is_active ? "active" : "inactive"
              }`}
            >
              {user.is_active ? "● Active" : "● Inactive"}
            </span>
          </div>

          <div className="account-details">
            <div className="account-detail-card">
              <span>EMAIL ADDRESS</span>

              <h3>{user.email}</h3>
            </div>

            <div className="account-detail-card">
              <span>ACCOUNT STATUS</span>

              <h3>{user.is_active ? "Verified Active" : "Inactive"}</h3>
            </div>
          </div>
        </section>

        {/* Overview Cards */}
        <section className="overview-cards" id="overview">
          <div className="overview-card">
            <h3>NIFTY 50</h3>

            <h2>
              {marketOverview.loading
                ? "Loading..."
                : marketOverview.nifty
                  ? `₹${marketOverview.nifty.current_price.toLocaleString("en-IN")}`
                  : "N/A"}
            </h2>

            <p
              className={
                marketOverview.nifty?.percentage_change >= 0
                  ? "positive-value"
                  : "negative-value"
              }
            >
              {marketOverview.nifty?.percentage_change != null
                ? `${
                    marketOverview.nifty.percentage_change >= 0 ? "+" : ""
                  }${marketOverview.nifty.percentage_change.toFixed(2)}%`
                : "Change unavailable"}
            </p>

            <p className="card-description">Indian Stock Market Index</p>
          </div>

          <div className="overview-card">
            <h3>SENSEX</h3>

            <h2>
              {marketOverview.loading
                ? "Loading..."
                : marketOverview.sensex
                  ? `₹${marketOverview.sensex.current_price.toLocaleString("en-IN")}`
                  : "N/A"}
            </h2>

            <p
              className={
                marketOverview.sensex?.percentage_change >= 0
                  ? "positive-value"
                  : "negative-value"
              }
            >
              {marketOverview.sensex?.percentage_change != null
                ? `${
                    marketOverview.sensex.percentage_change >= 0 ? "+" : ""
                  }${marketOverview.sensex.percentage_change.toFixed(2)}%`
                : "Change unavailable"}
            </p>

            <p className="card-description">BSE Stock Market Index</p>
          </div>

          <div className="overview-card">
            <h3>MARKET DATA</h3>

            <h2>
              {marketOverview.loading
                ? "Loading..."
                : marketOverview.error
                  ? "Unavailable"
                  : "Connected"}
            </h2>

            <p className="card-description">
              Live index data via Yahoo Finance
            </p>
          </div>

          <div className="overview-card">
            <h3>AI RESEARCH TASKS</h3>

            <h2>{researchCount}</h2>

            <p className="card-description">Total research tasks created</p>
          </div>
        </section>

        {/* Market Analysis */}
        <div className="dashboard-content" id="market-analysis">
          <StockSearch />
        </div>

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

        {/* Experimental Stock Prediction */}
        <section className="dashboard-content" id="stock-prediction">
          <StockPrediction />
        </section>

        {/* Watchlist */}
        <section className="dashboard-content" id="watchlist">
          <Watchlist />
        </section>

        {/* AI Research Agents */}
        <section
          className="dashboard-content ai-research-agents"
          id="ai-research-agents"
        >
          <div className="ai-agents-header">
            <h2>AI Research Agents</h2>

            <p>
              MarketMind AI uses specialized research agents to analyze stocks
              from different perspectives and generate detailed research
              reports.
            </p>
          </div>

          <div className="ai-agents-grid">
            {/* Technical Analysis Agent */}
            <div className="ai-agent-card">
              <div className="ai-agent-icon">📈</div>

              <h3>Technical Analysis Agent</h3>

              <span className="ai-agent-status">Implemented</span>

              <p>
                Analyzes historical stock prices and market trends using
                technical indicators to identify bullish, bearish and mixed
                market conditions.
              </p>

              <ul>
                <li>Historical Price Trend Analysis</li>
                <li>Simple Moving Average (SMA)</li>
                <li>Exponential Moving Average (EMA)</li>
                <li>Relative Strength Index (RSI)</li>
                <li>Moving Average Convergence Divergence (MACD)</li>
                <li>Historical Volatility</li>
                <li>Technical Indicator Charts</li>
              </ul>

              <button
                className="ai-agent-button"
                onClick={handleViewAgentResults}
              >
                View Agent Results
              </button>
            </div>

            {/* Fundamental Analysis Agent */}
            <div className="ai-agent-card">
              <div className="ai-agent-icon">📊</div>

              <h3>Fundamental Analysis Agent</h3>

              <span className="ai-agent-status">Implemented</span>

              <p>
                Evaluates a company's financial performance, profitability,
                financial stability and valuation to understand its underlying
                business fundamentals.
              </p>

              <ul>
                <li>Revenue and Revenue Growth</li>
                <li>Profitability Analysis</li>
                <li>Profit and Operating Margins</li>
                <li>Financial Stability</li>
                <li>Cash Flow Analysis</li>
                <li>Company Valuation</li>
                <li>Historical Financial Performance</li>
              </ul>

              <button
                className="ai-agent-button"
                onClick={handleViewAgentResults}
              >
                View Agent Results
              </button>
            </div>

            {/* News and Sentiment Analysis Agent */}
            <div className="ai-agent-card">
              <div className="ai-agent-icon">📰</div>

              <h3>News &amp; Sentiment Analysis Agent</h3>

              <span className="ai-agent-status">Implemented</span>

              <p>
                Collects and analyzes financial news to understand
                company-related developments, evaluate news sentiment and
                identify important corporate events.
              </p>

              <ul>
                <li>Financial News Collection</li>
                <li>Company Relevance Classification</li>
                <li>FinBERT-Based Sentiment Analysis</li>
                <li>Positive, Negative and Neutral Sentiment</li>
                <li>Corporate Event Detection</li>
                <li>News Article Summarization</li>
                <li>News Source Validation</li>
              </ul>

              <button
                className="ai-agent-button"
                onClick={handleViewAgentResults}
              >
                View Agent Results
              </button>
            </div>
          </div>

          <p className="ai-agents-note">
            To view the actual analysis generated by these agents, start a stock
            research task and open its completed report in Research History.
          </p>
        </section>

        {/* Research History */}
        <section className="dashboard-content" id="research-history">
          <ResearchHistory />
        </section>

        {/* Preferences */}
        <section className="dashboard-content">
          <Preferences />
        </section>
      </main>
    </div>
  );
}

export default Dashboard;
