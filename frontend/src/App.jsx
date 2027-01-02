import { ResearchRisk, RiskAnalysisPage } from "./RiskAnalysis";
import { NewsSentimentPage, NewsSentimentResults } from "./NewsSentiment";
import { LandingPage } from "./LandingPage";
import { TechnicalAnalysis, TechnicalAnalysisPage } from "./TechnicalAnalysis";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { LiveMarketData } from "./LiveMarketData";
import { MarketDataView } from "./MarketDataView";
import { PaperTrading, RecordedSources, saveFile } from "./ResearchExtras";
import { FundamentalAnalysis } from "./FundamentalAnalysis";

const MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"];

const PERIODS = ["1 Month", "3 Months", "6 Months", "1 Year", "5 Years"];

function dateLabel(value) {
  if (!value) return "—";
  return new Date(value).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric"
  });
}

function App() {
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [showAuth, setShowAuth] = useState(false);
  const [authMode, setAuthMode] = useState("login");
  const [activePage, setActivePage] = useState("overview");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const [loginForm, setLoginForm] = useState({ email: "", password: "" });
  const [registerForm, setRegisterForm] = useState({
    full_name: "",
    email: "",
    password: "",
    confirm_password: ""
  });

  const [watchlist, setWatchlist] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [preferences, setPreferences] = useState({
    market: "NSE",
    analysis_period: "1 Year"
  });

  const [searchText, setSearchText] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searchBusy, setSearchBusy] = useState(false);
  const [taskTicker, setTaskTicker] = useState("");
  const [historyQuery, setHistoryQuery] = useState("");
  const [historyStatus, setHistoryStatus] = useState("All");
  const [report, setReport] = useState(null);
  const [researchRunning, setResearchRunning] = useState(false);
  const [workflowTask, setWorkflowTask] = useState(null);
  const [pendingReport, setPendingReport] = useState(null);
  const [marketTicker, setMarketTicker] = useState("AAPL");
  const [marketExchange, setMarketExchange] = useState("NASDAQ");
  const [fundamentalStock, setFundamentalStock] = useState({ ticker: "AAPL" });
  const [technicalStock, setTechnicalStock] = useState({ ticker: "AAPL", market: "NASDAQ" });

  const openFundamentals = (ticker, market) => {
    setFundamentalStock({ ticker, market });
    setActivePage("fundamentals");
    clearFeedback();
  };

  const openTechnical = (ticker, market) => {
    setTechnicalStock({ ticker, market });
    setActivePage("technical");
    clearFeedback();
  };

  const openMarketData = (stock) => {
    setMarketTicker(stock.ticker);
    setMarketExchange(stock.market);
    setActivePage("market");
    clearFeedback();
  };

  const clearFeedback = () => {
    setNotice("");
    setError("");
  };

  
const loadWorkspace = useCallback(async () => {
  const results = await Promise.allSettled([
    api.getWatchlist(),
    api.getTasks(),
    api.getPreferences()
  ]);

  const errors = [];

  if (results[0].status === "fulfilled") {
    setWatchlist(results[0].value);
  } else {
    errors.push("Watchlist could not be loaded.");
  }

  if (results[1].status === "fulfilled") {
    setTasks(results[1].value);
  } else {
    errors.push("Research tasks could not be loaded.");
  }

  if (results[2].status === "fulfilled") {
    const savedPreferences = results[2].value;

    setPreferences({
      market: savedPreferences.market,
      analysis_period: savedPreferences.analysis_period
    });
  } else {
    errors.push("Preferences could not be loaded.");
  }

  if (errors.length > 0) {
    setError(errors.join(" "));
  }
}, []);


  useEffect(() => {
    const callback = new URL(window.location.href);
    const googleError = callback.searchParams.get("auth_error");
    const googleMessages = {
      google_not_configured: "Google sign-in is not configured on the backend.",
      google_unavailable: "The backend could not start Google sign-in. Try again shortly.",
      google_database_unavailable: "Google sign-in could not finish because the account database is unavailable.",
      google_cancelled: "Google sign-in was cancelled.",
      google_session_expired: "This Google sign-in attempt expired. Start again from http://localhost:5173.",
      google_signin_failed: "Google sign-in could not be completed. Try again or use email sign-in.",
    };
    if (googleError && Object.hasOwn(googleMessages, googleError)) {
      setShowAuth(true);
      setError(googleMessages[googleError]);
      callback.searchParams.delete("auth_error");
      window.history.replaceState(null, "", callback);
    }
    api.me({ notifySessionExpired: false })
      .then(async (profile) => {
        setUser(profile);
        await loadWorkspace();
      })
      .catch((error) => {
        setUser(null);
        if (error.status === 503) {
          setShowAuth(true);
          setError(error.message);
        }
      })
      .finally(() => setCheckingSession(false));

    const handleExpired = () => {
      setShowAuth(true);
      setUser(null);
      setError("Your session has expired. Please sign in again.");
    };

    window.addEventListener("session-expired", handleExpired);
    return () => window.removeEventListener("session-expired", handleExpired);
  }, [loadWorkspace]);

  async function handleRegister(event) {
    event.preventDefault();
    clearFeedback();

    if (registerForm.password !== registerForm.confirm_password) {
      setError("The passwords do not match.");
      return;
    }

    setBusy(true);
    try {
      const result = await api.register(registerForm);
      setNotice(result.message);
      setLoginForm({ email: registerForm.email, password: "" });
      setRegisterForm({
        full_name: "",
        email: "",
        password: "",
        confirm_password: ""
      });
      setAuthMode("login");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  
async function handleLogin(event) {
  event.preventDefault();
  clearFeedback();
  setBusy(true);

  try {
    const profile = await api.login(loginForm);

    setUser(profile);
    setActivePage("overview");

    await loadWorkspace();

  } catch (err) {
    setError(err.message);
  } finally {
    setBusy(false);
  }
}


  async function handleLogout() {
    clearFeedback();
    setBusy(true);
    try {
      await api.logout();
      setShowAuth(true);
      setAuthMode("login");
      setUser(null);
      setWatchlist([]);
      setTasks([]);
      setActivePage("overview");
      setNotice("You have been signed out.");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function runStockSearch(event, live = false) {
    event.preventDefault();
    clearFeedback();

    if (!searchText.trim()) {
      setError("Enter a company name or ticker first.");
      return;
    }

    setSearchBusy(true);
    try {
      const results = live ? await api.searchMarket(searchText.trim(), "ALL") : await api.searchStocks(searchText.trim(), "ALL");
      setSearchResults(results);
      if (results.length === 0) {
        setNotice("No matching companies were found.");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSearchBusy(false);
    }
  }

  async function addStock(stock) {
    clearFeedback();
    try {
      await api.addStock(stock);
      await loadWorkspace();
      setNotice(`${stock.ticker} has been added to your watchlist.`);
    } catch (err) {
      setError(err.message);
    }
  }

  async function removeStock(id) {
    clearFeedback();
    try {
      await api.removeStock(id);
      await loadWorkspace();
      setNotice("Stock removed from your watchlist.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function savePreferences(event) {
    event.preventDefault();
    clearFeedback();
    setBusy(true);
    try {
      const saved = await api.savePreferences(preferences);
      setPreferences({
        market: saved.market,
        analysis_period: saved.analysis_period
      });
      setNotice("Your research preferences have been saved.");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!researchRunning) return;
    let active = true;
    const timer = window.setInterval(() => api.getTasks().then((rows) => {
      if (active) setTasks(rows);
    }).catch(() => {}), 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [researchRunning]);

  async function startResearch(stock, section = "history") {
    if (researchRunning) return;
    clearFeedback();
    setResearchRunning(true);
    if (section === "supervisor") setWorkflowTask(null);
    try {
      const created = await api.createTask({
        ticker: stock.ticker,
        company_name: stock.company_name,
        market: stock.market,
        source: stock.source,
        fiscal_year: stock.fiscal_year
      });
      await loadWorkspace();
      setTaskTicker("");
      setActivePage(section);
      setNotice(`Research report for ${created.ticker} was saved.`);
      if (section === "supervisor") setWorkflowTask(created);
      else await openReport(created, section);
    } catch (err) {
      await loadWorkspace();
      setError(err.message);
    } finally {
      setResearchRunning(false);
    }
  }

  async function openReport(task, section = "history") {
    if (pendingReport) return;
    clearFeedback();
    setReport(null);
    setActivePage(section);
    setPendingReport(task.task_id);
    try {
      if (task.status === "Completed") {
        try {
          setReport(await api.getReport(task.task_id));
          return;
        } catch (error) {
          if (error.status !== 404) throw error;
        }
      }
      setReport(await api.generateReport(task.task_id));
      await loadWorkspace();
    } catch (error) {
      setError(error.message);
    } finally {
      setPendingReport(null);
    }
  }

  const completedCount = useMemo(
    () => tasks.filter((task) => task.status === "Completed").length,
    [tasks]
  );

  if (checkingSession) {
    return <div className="loading-screen"><span className="spinner" />Checking your session…</div>;
  }

  if (!user && !showAuth) {
    const openAuth = (mode) => {
      clearFeedback();
      setAuthMode(mode);
      setShowAuth(true);
    };
    return <LandingPage onSignIn={() => openAuth("login")} onRegister={() => openAuth("register")} />;
  }

  if (!user) {
    return (
      <div className="auth-layout">
        <section className="auth-story">
          <div className="brand"><span className="brand-icon">S</span> Stock Research Analyst</div>
          <div className="story-copy">
            <span className="kicker">YOUR MARKET RESEARCH WORKSPACE</span>
            <h1>Make room for<br /><span>better questions.</span></h1>
            <p>Keep the companies you follow, your research activity and your preferred markets together in one workspace.</p>
            <div className="auth-highlights">
              <span>NSE · BSE · NASDAQ · NYSE</span>
              <span>LangGraph Multi-Agent</span>
              <span>Interactive Plotly Charts</span>
            </div>
          </div>
          <div className="story-bottom"><span>Multi-Agent Stock Research Analyst</span><span>SECURE WORKSPACE</span></div>
        </section>

        <section className="auth-main">
          <div className="auth-card">
            <div className="auth-card-top">
              <button className="text-button landing-back" type="button" onClick={() => {
                clearFeedback();
                setShowAuth(false);
              }}>← Back to home</button>
              <span className="kicker">{authMode === "login" ? "WELCOME BACK" : "GET STARTED"}</span>
            </div>
            <h2>{authMode === "login" ? "Sign in to your account" : "Create your account"}</h2>
            <p className="muted">{authMode === "login" ? "Pick up where your research left off." : "A few details are all you need to get started."}</p>

            {notice && <div className="feedback success">{notice}</div>}
            {error && <div className="feedback error">{error}</div>}

            {authMode === "login" ? (
              <form className="form-stack" onSubmit={handleLogin}>
                <label>Email address<input type="email" autoComplete="email" required value={loginForm.email} onChange={(e) => setLoginForm({ ...loginForm, email: e.target.value })} placeholder="name@example.com" /></label>
                <label>Password<input type="password" autoComplete="current-password" required value={loginForm.password} onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })} placeholder="Your password" /></label>
                <button className="btn primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"} <span>→</span></button>
              </form>
            ) : (
              <form className="form-stack" onSubmit={handleRegister}>
                <label>Full name<input type="text" autoComplete="name" minLength="2" maxLength="120" required value={registerForm.full_name} onChange={(e) => setRegisterForm({ ...registerForm, full_name: e.target.value })} placeholder="Your full name" /></label>
                <label>Email address<input type="email" autoComplete="email" required value={registerForm.email} onChange={(e) => setRegisterForm({ ...registerForm, email: e.target.value })} placeholder="name@example.com" /></label>
                <label>Password<input type="password" autoComplete="new-password" minLength="8" required value={registerForm.password} onChange={(e) => setRegisterForm({ ...registerForm, password: e.target.value })} placeholder="At least 8 characters" /></label>
                <label>Confirm password<input type="password" autoComplete="new-password" minLength="8" required value={registerForm.confirm_password} onChange={(e) => setRegisterForm({ ...registerForm, confirm_password: e.target.value })} placeholder="Enter the password again" /></label>
                <button className="btn primary" disabled={busy}>{busy ? "Creating account…" : "Create account"} <span>→</span></button>
              </form>
            )}

            <div className="or-divider"><span>OR</span></div>
            <button className="btn google" onClick={() => { window.location.href = api.googleLoginUrl; }}>
              <b className="google-mark">G</b> Continue with Google
            </button>
            <p className="auth-switch">
              {authMode === "login" ? "New to the workspace?" : "Already have an account?"}
              <button onClick={() => { clearFeedback(); setAuthMode(authMode === "login" ? "register" : "login"); }}>
                {authMode === "login" ? "Create an account" : "Sign in"}
              </button>
            </p>
            <p className="small-print">Your password is stored as a secure hash. Your session is protected by a signed token.</p>
          </div>
        </section>
      </div>
    );
  }

  const navItems = [
    ["overview", "Overview", "⌂"],
    ["watchlist", "Watchlist", "☆"],
    ["market", "Market Data", "📈"],
    ["fundamentals", "Fundamental Analysis", "▥"],
    ["technical", "Technical Analysis", "∿"],
    ["news", "News and Sentiment Analysis", "▤"],
    ["risk", "Risk Analysis", "◇"],
    ["supervisor", "Research Supervisor", "⇄"],
    ["reports", "Research Reports", "▤"],
    ["history", "Research history", "◷"],
    ["sources", "Data sources", "▤"],
    ["paper", "Paper trading", "⇄"],
    ["preferences", "Preferences", "⚙"]
  ];

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="brand"><span className="brand-icon">S</span><span>Stock Research<br />Analyst</span></div>
        <div className="side-caption">WORKSPACE</div>
        <nav>
          {navItems.map(([key, label, icon]) => (
            <button key={key} className={`nav-item ${activePage === key ? "selected" : ""}`} onClick={() => { setActivePage(key); clearFeedback(); setReport(null); setWorkflowTask(null); }}>
              <span>{icon}</span>{label}
              {key === "watchlist" && <small>{watchlist.length}</small>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="user-mini"><div className="avatar">{user.full_name.charAt(0).toUpperCase()}</div><div><strong>{user.full_name}</strong><span>{user.email}</span></div></div>
          <button className="signout" onClick={handleLogout} disabled={busy}>↗ Sign out</button>
        </div>
      </aside>

      <main className="main-area">
        <header className="page-header">
          <div><span className="kicker">STOCK RESEARCH WORKSPACE</span><h1>{navItems.find((item) => item[0] === activePage)?.[1]}</h1></div>
          <div className="header-user"><span className="online-dot" /> Signed in as {user.full_name.split(" ")[0]}</div>
        </header>

        {(notice || error) && (
          <div className={`global-feedback ${error ? "error" : "success"}`}>
            {error || notice}
            <button onClick={clearFeedback}>×</button>
          </div>
        )}

        {researchRunning && <p className="muted" role="status">Research agents are gathering and checking results…</p>}

        {activePage === "overview" && (
          <section className="content">
            <div className="welcome-row">
              <div><span className="kicker">YOUR PERSONAL RESEARCH SPACE</span><h2>Good to have you here, {user.full_name.split(" ")[0]}.</h2><p className="muted">Your watchlist and recent research activity are ready when you are.</p></div>
              <div className="welcome-actions">
                <button className="btn outline compact" onClick={() => setActivePage("market")}>Market data</button>
                <button className="btn primary compact" onClick={() => setActivePage("watchlist")}>Explore stocks →</button>
              </div>
            </div>
            <div className="stat-grid">
              <div className="stat-card"><span>Saved stocks</span><strong>{watchlist.length}</strong><small>Companies in your watchlist</small></div>
              <div className="stat-card"><span>Research requests</span><strong>{tasks.length}</strong><small>Requests saved to your history</small></div>
              <div className="stat-card"><span>Completed reports</span><strong>{completedCount}</strong><small>Reports ready to view</small></div>
            </div>
            <section className="analysis-panel report-search overview-section">
              <h3>Research a company</h3>
              <form className="search-panel" onSubmit={(event) => runStockSearch(event, true)}>
                <div className="search-input-wrap"><span>⌕</span><input aria-label="Company name or ticker" value={searchText} onChange={(e) => setSearchText(e.target.value)} placeholder="Company name or ticker" /></div>
                <button className="btn primary" disabled={searchBusy}>{searchBusy ? "Searching…" : "Search stocks"}</button>
              </form>
              {searchResults.map((stock) => <div key={`${stock.ticker}-${stock.market}`} className="result-row">
                <div><strong>{stock.company_name}</strong><span>{stock.ticker} · {stock.market}</span></div>
                <div className="report-actions"><button className="btn outline compact" onClick={() => openMarketData(stock)}>Market data</button>
                  <button className="btn primary compact" disabled={researchRunning} onClick={() => startResearch({ ...stock, source: "live" }, "reports")}>Run research</button></div>
              </div>)}
            </section>
            <div className="analysis-panel report-dashboard-links overview-section">
              <h3>Research tools</h3>
              <div className="tool-grid">
                {[
                  ["fundamentals", "Fundamental analysis", "Financial statements, ratios & peers"],
                  ["technical", "Technical charts", "SMA, EMA, RSI, MACD & volatility"],
                  ["news", "News and sentiment", "Headlines, disclosures & events"],
                  ["risk", "Risk assessment", "Drawdown, flags & conflict checks"],
                  ["supervisor", "Research supervisor", "LangGraph multi-agent workflow"],
                  ["reports", "Consolidated reports", "Executive brief & PDF/MD export"],
                ].map(([page, label, desc]) => (
                  <button key={page} type="button" className="tool-tile" onClick={() => { setReport(null); setActivePage(page); }}>
                    <strong>{label} <span>→</span></strong>
                    <small>{desc}</small>
                  </button>
                ))}
              </div>
            </div>
            <div className="section-heading"><div><span className="kicker">RECENT ACTIVITY</span><h3>Your latest research</h3></div><button className="text-button" onClick={() => setActivePage("history")}>View history →</button></div>
            {tasks.length ? <TaskTable tasks={tasks.slice(0, 5)} onOpen={openReport} pendingReport={pendingReport} /> : <EmptyState title="No research activity yet" text="When you start researching a company, your requests will appear here." action="Browse your watchlist" onClick={() => setActivePage("watchlist")} />}
            <div className="tip-card"><div className="tip-icon">✦</div><div><strong>A small tip</strong><p>Your preferred analysis period sets the default daily price window.</p></div><button className="text-button" onClick={() => setActivePage("preferences")}>Set preferences →</button></div>
          </section>
        )}

        {activePage === "watchlist" && (
          <section className="content">
            <div className="intro-block"><span className="kicker">KEEP AN EYE ON WHAT MATTERS</span><h2>Your watchlist</h2><p className="muted">Search for a company or ticker, then save it here so it is easy to find next time.</p></div>
            <form className="search-panel" onSubmit={runStockSearch}>
              <div className="search-input-wrap"><span>⌕</span><input value={searchText} onChange={(e) => setSearchText(e.target.value)} placeholder="Search by company name or ticker (e.g. AAPL)" /></div>
              <button className="btn primary" disabled={searchBusy}>{searchBusy ? "Searching…" : "Search stocks"}</button>
            </form>
            {searchResults.length > 0 && <div className="results-panel"><div className="section-heading"><h3>Search results</h3><span className="muted">{searchResults.length} matches</span></div>{searchResults.map((stock) => <div className="result-row" key={`${stock.ticker}-${stock.market}`}><div><strong>{stock.company_name}</strong><span>{stock.ticker} · {stock.exchange}</span></div><div style={{ display: "flex", gap: 8 }}><button className="btn outline compact" onClick={() => openMarketData(stock)}>Market Data 📈</button><button className="btn outline compact" onClick={() => addStock(stock)}>＋ Add</button></div></div>)}</div>}
            <div className="section-heading"><div><span className="kicker">YOUR SAVED COMPANIES</span><h3>Saved stocks <span className="count-pill">{watchlist.length}</span></h3></div></div>
            {watchlist.length ? <div className="stock-grid">{watchlist.map((stock) => <article className="stock-card" key={stock.saved_stock_id}><div className="stock-symbol">{stock.ticker.slice(0, 2)}</div><div className="stock-details"><strong>{stock.company_name}</strong><span>{stock.ticker} · {stock.market}</span></div><div className="stock-actions"><button className="text-button" onClick={() => openMarketData(stock)}>Market Data →</button><button className="text-button" onClick={() => startResearch(stock)}>Research →</button><button className="icon-button" title="Remove stock" onClick={() => removeStock(stock.saved_stock_id)}>×</button></div></article>)}</div> : <EmptyState title="Your watchlist is empty" text="Use the search above to find a company and add it to your list." />}
          </section>
        )}

        {activePage === "market" && (
          <LiveMarketData
            key={`${marketTicker}-${marketExchange}`}
            initialTicker={marketTicker}
            initialMarket={marketExchange}
            defaultPeriod={preferences.analysis_period}
            onAddToWatchlist={addStock}
            onOpenFundamentals={openFundamentals}
            onOpenTechnical={openTechnical}
            onError={(message) => { clearFeedback(); setError(message); }}
            onNotice={(message) => { clearFeedback(); setNotice(message); }}
          />
        )}

        {activePage === "fundamentals" && (
          <MarketDataView
            key={`${fundamentalStock.ticker}-${fundamentalStock.market}`}
            initialTicker={fundamentalStock.ticker}
            initialMarket={fundamentalStock.market}
            onAddToWatchlist={addStock}
            onStartResearch={startResearch}
          />
        )}

        {activePage === "news" && <NewsSentimentPage onStartResearch={startResearch} />}

        {activePage === "technical" && (
          <TechnicalAnalysisPage
            key={`${technicalStock.ticker}-${technicalStock.market}`}
            initialTicker={technicalStock.ticker}
            initialMarket={technicalStock.market}
            defaultPeriod={preferences.analysis_period}
            onAddToWatchlist={addStock}
          />
        )}

        {activePage === "sources" && <RecordedSources />}
        {activePage === "paper" && <PaperTrading />}

        {activePage === "risk" && <RiskAnalysisPage />}

        {activePage === "reports" && <section className="content">
          <div className="intro-block"><span className="kicker">MODULE 8</span><h2>Consolidated research reports</h2><p className="muted">Review the saved evidence, calculations, agent interpretations and limitations for a company.</p></div>
          <div className="create-task-panel">
            <div><strong>Generate a new consolidated report</strong><p className="muted">Select a saved company to run all research agents.</p></div>
            <select aria-label="Choose a saved company" value={taskTicker} onChange={(e) => setTaskTicker(e.target.value)}><option value="">Choose a saved stock</option>{watchlist.map((stock) => <option key={stock.saved_stock_id} value={stock.saved_stock_id}>{stock.ticker} — {stock.company_name}</option>)}</select>
            <button className="btn primary" disabled={!taskTicker || researchRunning} onClick={() => { const stock = watchlist.find((item) => String(item.saved_stock_id) === taskTicker); if (stock) startResearch(stock, "reports"); }}>{researchRunning ? "Generating…" : "Generate report"}</button>
          </div>
          {!report && <div className="analysis-panel"><h3>Choose a completed research report</h3>
            <TaskTable tasks={tasks.filter((task) => task.status === "Completed")} onOpen={(task) => openReport(task, "reports")} pendingReport={pendingReport} />
            {!tasks.some((task) => task.status === "Completed") && <EmptyState title="No completed reports" text="Search for a company on the dashboard to start a new research task." action="Open dashboard" onClick={() => setActivePage("overview")} />}
          </div>}
          {report && <SavedResearchReport key={report.report_id} report={report} section="reports" onClose={() => setReport(null)} />}
        </section>}

        {["history", "supervisor"].includes(activePage) && (
          <section className="content">
            <div className="intro-block">
              <p className="muted">{activePage === "supervisor"
                  ? "Review the LangGraph plan, agent outcomes, and retrieval attempts for each research request."
                  : "Review research requests and saved reports for your account."}</p>
            </div>
            <div className="create-task-panel">
              <div><strong>Start a research request</strong><p className="muted">Choose a stock from your watchlist to add it to your history.</p></div>
              <select value={taskTicker} onChange={(e) => setTaskTicker(e.target.value)}><option value="">Choose a saved stock</option>{watchlist.map((stock) => <option key={stock.saved_stock_id} value={stock.saved_stock_id}>{stock.ticker} — {stock.company_name}</option>)}</select>
              <button className="btn primary" disabled={!taskTicker || researchRunning} onClick={() => { const stock = watchlist.find((item) => String(item.saved_stock_id) === taskTicker); if (stock) startResearch(stock, activePage); }}>{activePage === "supervisor" ? (researchRunning ? "Running LangGraph…" : "Run LangGraph supervisor") : "Create request"}</button>
            </div>
            {activePage === "history" && <div className="analysis-panel history-filters">
              <label>Search research history<input value={historyQuery} onChange={(e) => setHistoryQuery(e.target.value)} placeholder="Company, ticker or market" /></label>
              <label>Task status<select value={historyStatus} onChange={(e) => setHistoryStatus(e.target.value)}>
                {["All", "Completed", "Processing", "Pending", "Failed"].map((status) => <option key={status}>{status}</option>)}
              </select></label>
              <button className="btn outline compact" onClick={loadWorkspace}>Refresh</button>
            </div>}
            {activePage === "supervisor" && <LiveResearchWorkflow
              key={workflowTask?.task_id ?? "latest"} task={workflowTask}
              followingRun={researchRunning} onClose={() => setWorkflowTask(null)} />}
            {activePage === "supervisor" ? tasks.length > 0 && <details className="analysis-panel supervisor-archive">
              <summary>Past research requests</summary>
              <TaskTable tasks={tasks} onOpen={setWorkflowTask} pendingReport={pendingReport}
                workflowMode actionLabel="View workflow" />
            </details> : tasks.length ? <TaskTable tasks={tasks.filter((task) => (historyStatus === "All" || task.status === historyStatus) && [task.company_name, task.ticker, task.market].some((value) => String(value || "").toLowerCase().includes(historyQuery.trim().toLowerCase())))} onOpen={openReport} pendingReport={pendingReport} />
              : <EmptyState title="Nothing here yet" text="Create a research request from one of your saved stocks to begin your history."
                action="Go to watchlist" onClick={() => setActivePage("watchlist")} />}
            {report && <SavedResearchReport key={report.report_id} report={report} section={activePage} onClose={() => setReport(null)} />}
          </section>
        )}

        {activePage === "preferences" && (
          <section className="content narrow-content">
            <div className="intro-block"><span className="kicker">MAKE THE WORKSPACE YOURS</span><h2>Research preferences</h2><p className="muted">Choose a default market and analysis period. You can change these whenever you need to.</p></div>
            <form className="preferences-card" onSubmit={savePreferences}>
              <label>Preferred stock market<span>Choose the exchange you usually follow.</span><select value={preferences.market} onChange={(e) => setPreferences({ ...preferences, market: e.target.value })}>{MARKETS.map((market) => <option key={market}>{market}</option>)}</select></label>
              <label>Default analysis period<span>Workspace preference. Dataset reports use the selected fiscal year.</span><select value={preferences.analysis_period} onChange={(e) => setPreferences({ ...preferences, analysis_period: e.target.value })}>{PERIODS.map((period) => <option key={period}>{period}</option>)}</select></label>
              <button className="btn primary" disabled={busy}>{busy ? "Saving…" : "Save preferences"}</button>
            </form>
            <div className="notice-card"><strong>About your preferences</strong><p>These settings are saved to your account in PostgreSQL. When a research request is created without a specific market or period, the backend uses these defaults.</p></div>
          </section>
        )}
      </main>
    </div>
  );
}

function TaskTable({ tasks, onOpen, pendingReport, actionLabel = "Open report", workflowMode = false }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Company</th><th>Market</th><th>Period</th><th>Research date</th><th>Status</th><th>Report</th></tr></thead>
        <tbody>{tasks.length === 0 && <tr><td colSpan={6}>No matching research requests.</td></tr>}{tasks.map((task) => <tr key={task.task_id}><td><strong>{task.company_name}</strong><span className="table-sub">{task.ticker}</span></td><td>{task.market}</td><td>{task.analysis_period}</td><td>{dateLabel(task.created_at)}</td><td><span className={`status status-${task.status.toLowerCase()}`}>{task.status}</span></td><td><button className="text-button" disabled={Boolean(pendingReport) || (!workflowMode && task.status === "Processing")} onClick={() => onOpen(task)}>
          {workflowMode ? actionLabel : task.status === "Processing" ? "Research running…" : pendingReport === task.task_id ? "Loading report…" : task.status === "Completed" ? `${actionLabel} →` : "Generate report"}
        </button></td></tr>)}</tbody>
      </table>
    </div>
  );
}

function EmptyState({ title, text, action, onClick }) {
  return <div className="empty-state"><div className="empty-symbol">⌁</div><strong>{title}</strong><p>{text}</p>{action && <button className="text-button" onClick={onClick}>{action} →</button>}</div>;
}

export default App;


function ConsolidatedBrief({ brief }) {
  const blocks = [
    ["Reported factual data", brief.facts],
    ["Calculated metrics", brief.calculated_metrics],
    ["Agent interpretations", brief.interpretations],
    ["Conflicting findings", brief.conflicts, brief.conflict_check_available ? "No conflicts flagged in the available assessment." : "Conflict assessment unavailable."],
    ["Data limitations and uncertainty", brief.limitations],
  ];
  return <div className="report-brief">
    <div className="report-brief-grid">{blocks.map(([title, items, empty]) => <section className="analysis-panel" key={title}>
      <h3>{title}</h3>{items?.length ? <ul className="analysis-evidence">{items.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p className="muted">{empty || "Unavailable in this saved report."}</p>}
    </section>)}</div>
    <section className="analysis-panel"><h3>Supporting sources and timestamps</h3>
      {brief.sources?.length ? <div className="table-wrap"><table><thead><tr><th>Analysis</th><th>Source</th><th>Retrieved</th><th>Published</th></tr></thead><tbody>
        {brief.sources.map((source, index) => <tr key={index}><td>{source.section}</td><td>{source.url ? <a href={source.url} target="_blank" rel="noopener noreferrer">{source.name} ↗</a> : <>{source.name}<small className="table-sub">Link unavailable</small></>}</td>
          <td>{source.retrieved_at ? new Date(source.retrieved_at).toLocaleString() : "Unavailable"}</td><td>{source.published_at ? dateLabel(source.published_at) : "Unavailable"}</td></tr>)}
      </tbody></table></div> : <p className="muted">Source metadata is unavailable.</p>}
    </section>
  </div>;
}

const reportReviewSections = [
  ["fundamental", "Fundamental analysis"], ["technical", "Technical analysis"],
  ["news", "News and sentiment analysis"], ["risk", "Risk analysis"],
  ["supervisor", "LangGraph supervisor"], ["charts", "Embedded agent charts"],
  ["sources", "Supporting sources and timestamps"], ["limitations", "Data limitations and uncertainty"],
];

const mandatoryReportSections = new Set(["charts", "sources", "limitations"]);

function ReportDownloadChecklist({ items, selected, onToggle, onSelectAll }) {
  const analysisItems = items.filter((item) => !mandatoryReportSections.has(item.key));
  const requiredItems = items.filter((item) => mandatoryReportSections.has(item.key));
  const total = analysisItems.length;
  const checked = analysisItems.filter((item) => selected[item.key]).length;
  return <section className="analysis-panel report-download-checklist" aria-label="Report download checklist">
    <div className="analysis-panel-heading"><h3>Choose analyses to download</h3><strong>{checked} / {total} selected</strong></div>
    <p className="muted">Select the analyses to include in your downloaded report. Charts, source links, timestamps, and limitations for the selected analyses are always included.</p>
    <button type="button" className="btn outline compact" disabled={checked === total} onClick={onSelectAll}>{checked === total ? "All analyses selected" : "Select all analyses"}</button>
    <progress value={checked} max={total} aria-label="Selected analyses" />
    <div className="report-checklist-rows">
      {analysisItems.map((item) => <label className="report-checklist-row" key={item.key}>
        <input type="checkbox" checked={Boolean(selected[item.key])} onChange={() => onToggle(item.key)} />
        <span><strong>{item.title}</strong><small>{item.detail}</small></span>
        <span className={`report-review-status ${item.status.toLowerCase()}`}>{item.status}</span>
      </label>)}
    </div>
    <h4 className="mandatory-report-heading">Always included in every export</h4>
    <div className="report-checklist-rows">
      {requiredItems.map((item) => <div className="report-checklist-row report-required-row" key={item.key}>
        <span className="report-required-icon" aria-hidden="true">✓</span>
        <span><strong>{item.title}</strong><small>{item.key === "charts" ? "Includes available charts for your selected analyses." : item.key === "sources" ? "Includes source links and timestamps for selected evidence." : "Includes limitations and uncertainty for selected results."}</small></span>
        <span className="report-required-badge">Required</span>
      </div>)}
    </div>
  </section>;
}

function SavedResearchReport({ report, onClose, section = "history" }) {
  const [error, setError] = useState("");
  const [selected, setSelected] = useState({});
  const [downloading, setDownloading] = useState(false);
  let analysis;
  try { analysis = JSON.parse(report.report_content); } catch { /* Legacy report text. */ }

  const checklist = analysis?.report_brief?.checklist || reportReviewSections.map(([key, title]) => ({
    key, title, status: "Unavailable", detail: "No readiness metadata in this older report. Available saved results and gaps are included in the export.",
  }));
  const analysisItems = checklist.filter((item) => !mandatoryReportSections.has(item.key));
  const selectedSections = analysisItems.filter((item) => selected[item.key]).map((item) => item.key);

  function selectAll() {
    setSelected(Object.fromEntries(analysisItems.map((item) => [item.key, true])));
  }

  async function download(format) {
    if (downloading || selectedSections.length === 0) return;
    setError("");
    setDownloading(true);
    try {
      const file = format === "pdf" ? await api.downloadReport(report.task_id, selectedSections)
        : format === "md" ? await api.downloadMarkdown(report.task_id, selectedSections)
        : await api.downloadReportJson(report.task_id, selectedSections);
      saveFile(`research-${report.task_id}.${format}`, file);
    } catch (err) { setError(err.message); }
    finally { setDownloading(false); }
  }
  const inline = section === "reports";
  return <div className={inline ? "report-page" : "report-modal-backdrop"} onClick={inline ? undefined : onClose}>
    <article className={inline ? "report-page-body" : "report-modal dataset-report-modal"} role={inline ? undefined : "dialog"} aria-modal={inline ? undefined : true} aria-label="Research report" onClick={(event) => event.stopPropagation()}>
      <button className={inline ? "text-button" : "modal-close"} aria-label="Close report" onClick={onClose}>{inline ? "← All reports" : "×"}</button>
      {analysis?.company && <div className="report-cover"><span className="kicker">STOCK RESEARCH REPORT</span><h2>{analysis.company.company_name}</h2><p>{analysis.company.ticker} · {analysis.company.market} · FY{analysis.year}</p></div>}
      <p className="muted">Saved {dateLabel(report.created_at)}</p>
      <ReportDownloadChecklist items={checklist} selected={selected}
        onToggle={(key) => setSelected((current) => ({ ...current, [key]: !current[key] }))}
        onSelectAll={selectAll} />
      <div className="research-tabs">
        <button className="btn outline" disabled={downloading || !selectedSections.length} onClick={() => download("pdf")}>Download PDF</button>
        <button className="btn outline" disabled={downloading || !selectedSections.length} onClick={() => download("md")}>Download Markdown</button>
        <button className="btn outline" disabled={downloading || !selectedSections.length} onClick={() => download("json")}>Download JSON</button>
      </div>
      {!selectedSections.length && <p className="muted">Select at least one analysis to enable download.</p>}
      {downloading && <p role="status">Preparing your report with embedded charts…</p>}
      {error && <p role="alert">{error}</p>}
      {section === "supervisor" && (analysis?.supervisor
        ? <ResearchWorkflow data={analysis.supervisor} />
        : <p>This report predates workflow tracking. Create a new request to see the LangGraph run.</p>)}
      {section !== "supervisor" && analysis?.report_brief && <ConsolidatedBrief brief={analysis.report_brief} />}
      {section !== "supervisor" && Array.isArray(analysis?.summary) && <section className="dataset-section">
        <h3>Research brief</h3>
        {analysis.summary.map((item) => <p key={item}>{item}</p>)}
        {!analysis.risk_analysis && <h4>Risk assessment</h4>}
        {!analysis.risk_analysis && (analysis.risk?.length ? <ul>{analysis.risk.map((item) => <li key={item}>{item}</li>)}</ul>
          : <p>No flags triggered by the available metrics.</p>)}
      </section>}
      {section !== "supervisor" && (analysis?.company && Array.isArray(analysis.history) && analysis.history.length > 0 ? <>
        <section className="dataset-section report-module-block" aria-label="Saved Fundamental Analysis">
          <div className="report-module-header">
            <span className="kicker">MODULE 3</span>
            <h2>Fundamental Analysis</h2>
          </div>
          <FundamentalAnalysis data={analysis} showFindings={true} />
        </section>
        <section className="dataset-section report-module-block" aria-label="Saved Technical Analysis">
          <div className="report-module-header">
            <span className="kicker">MODULE 4</span>
            <h2>Technical Analysis</h2>
          </div>
          <TechnicalAnalysis
            ticker={analysis.company.ticker}
            market={analysis.company.market}
            snapshot={analysis.technical}
            loadOnOpen={false}
            reportCreatedAt={report.created_at}
          />
        </section>
        <section className="dataset-section report-module-block" aria-label="Saved News and Sentiment Analysis">
          <div className="report-module-header">
            <span className="kicker">MODULE 5</span>
            <h2>News and Sentiment Analysis</h2>
          </div>
          <NewsSentimentResults data={analysis.news_sentiment} />
        </section>
        {analysis.risk_analysis && <ResearchRisk data={analysis.risk_analysis} />}
        {analysis.supervisor && <ResearchWorkflow data={analysis.supervisor} />}
      </> : (
        <p className="report-body">{report.report_content || "No report content available."}</p>
      ))}

    </article>
  </div>;
}


const stageTitles = {
  "Fundamental Analysis": "Fundamental", "Technical Analysis": "Technical",
  "News and Sentiment Analysis": "News", "Risk Analysis": "Risk", "Report synthesis": "Report",
};

function durationLabel(value) {
  if (!Number.isFinite(value)) return "Unavailable";
  return value >= 1000 ? `${(value / 1000).toFixed(2)} s` : `${value} ms`;
}

function WorkflowStatus({ status }) {
  return <span className={`analysis-state analysis-state-${status}`}>{status}</span>;
}

function ResearchWorkflow({ data }) {
  const progress = data.progress ?? [];
  const agents = progress.filter((step) => step.agent !== "Report synthesis");
  const available = agents.filter((step) => ["ready", "completed", "empty", "partial"].includes(step.status)).length;
  const timed = agents.filter((step) => Number.isFinite(step.duration_ms));
  const max = Math.max(1, ...timed.map((step) => step.duration_ms));
  const trace = [
    ...(data.started_at ? [{ agent: "Plan initialized", status: "completed", finished_at: data.started_at }] : []),
    ...progress.filter((step) => step.finished_at),
  ].sort((left, right) => left.finished_at.localeCompare(right.finished_at));
  const stages = [
    ["Plan"],
    ["Fundamental Analysis"],
    ["Technical Analysis", "News and Sentiment Analysis"],
    ["Risk Analysis"],
    ["Report synthesis"],
  ];

  return <div className="analysis-dashboard supervisor-dashboard">
    <section className="analysis-panel supervisor-execution">
      <div className="analysis-panel-heading">
        <h2>LangGraph execution</h2><WorkflowStatus status={data.coverage || "pending"} />
      </div>
      {data.request && <p className="muted">{data.request.ticker} · {data.request.market || "All markets"} · {data.request.period}
        {data.request.year && ` · FY${data.request.year}`}</p>}
      <ol className="supervisor-pipeline" aria-label="Execution stages">
        {stages.map((stage) => <li key={stage[0]}>{stage.map((name) => {
          const current = progress.find((step) => step.agent === name);
          const status = current?.status || (name === "Plan" && data.request ? "completed" : "pending");
          return <div key={name}><strong>{stageTitles[name] ?? name}</strong><WorkflowStatus status={status} /></div>;
        })}</li>)}
      </ol>
      <dl className="analysis-metrics">
        <div><dt>Elapsed time</dt><dd>{durationLabel(data.duration_ms)}</dd></div>
        <div><dt>Agent outputs returned</dt><dd>{available} / {agents.length}</dd></div>
        <div><dt>Attempts per retrieval</dt><dd>{data.max_attempts_per_retrieval ?? "Unavailable"}</dd></div>
        <div><dt>Conflicts flagged</dt><dd>{data.conflicts?.length ?? "Pending"}</dd></div>
      </dl>
    </section>
    <div className="supervisor-agents" aria-label="Agent results">
      {agents.map((step) => <section className="analysis-panel" key={step.agent}>
        <div className="analysis-panel-heading"><h3>{step.agent}</h3><WorkflowStatus status={step.status} /></div>
        <dl><div><dt>Attempts</dt><dd>{step.attempts || "—"}</dd></div>
          <div><dt>Duration</dt><dd>{durationLabel(step.duration_ms)}</dd></div></dl>
      </section>)}
    </div>
    <div className="analysis-grid">
      <section className="analysis-panel"><h3>Agent execution time</h3>
        {timed.length ? <ul className="supervisor-latency">{timed.map((step) => <li key={step.agent}>
          <strong>{durationLabel(step.duration_ms)}</strong>
          <div className="supervisor-bar" aria-hidden="true"><span style={{ height: `${100 * step.duration_ms / max}%` }} /></div>
          <span>{stageTitles[step.agent]}</span>
        </li>)}</ul> : <p className="muted">No agent timings have been recorded for this run.</p>}
      </section>
      <section className="analysis-panel"><h3>Execution plan</h3>
        <ol className="analysis-evidence">
          <li>Resolve the selected company and fiscal scope.</li>
          <li>Retrieve and validate fundamental statements.</li>
          <li>Run technical and news analysis in parallel.</li>
          <li>Assess risk and check for conflicting findings.</li>
          <li>Save the report and available agent results.</li>
        </ol>
      </section>
    </div>
    <section className="analysis-panel"><h3>Conflicting findings</h3>
      {data.conflicts?.length ? <ul className="analysis-evidence">{data.conflicts.map((item) => <li key={item}>{item}</li>)}</ul>
        : <p className="muted">{data.conflicts ? "No disagreements were flagged." : "Conflict checks have not been recorded for this run."}</p>}
    </section>
    <section className="analysis-panel"><h3>Execution trace</h3>
      {trace.length ? <ol className="supervisor-trace">{trace.map((step) => <li key={step.agent}>
        <strong>{step.agent}</strong><WorkflowStatus status={step.status} />
        <time dateTime={step.finished_at}>{new Date(step.finished_at).toLocaleTimeString()}</time>
      </li>)}</ol> : <p className="muted">Waiting for the first completed step.</p>}
    </section>
  </div>;
}

function LiveResearchWorkflow({ task, followingRun, onClose }) {
  const [state, setState] = useState({ loading: true });
  const taskId = task?.task_id;
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const data = taskId
          ? await api.getResearchWorkflow(taskId, controller.signal)
          : await api.getLatestResearchWorkflow(controller.signal);
        if (controller.signal.aborted) return;
        setState({ data });
        if (followingRun || data?.status === "Processing") timer = window.setTimeout(load, 2000);
      } catch (error) {
        if (controller.signal.aborted) return;
        setState({ error: error.message });
        if (followingRun) timer = window.setTimeout(load, 2000);
      }
    }
    load();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [taskId, followingRun]);

  const data = state.data;
  const selected = data || task;
  const displayStatus = data?.status ?? (state.error ? "Unavailable" : state.loading ? "Loading" : "Pending");
  return <section className="supervisor-run" aria-label="Research Supervisor results">
    <header className="analysis-panel supervisor-run-header">
      <div>
        <p className="supervisor-run-label">{taskId ? "Selected research run" : "Latest research run"}</p>
        <h2>{selected?.company_name || "LangGraph Supervisor"}</h2>
        {selected?.ticker && <p className="muted">{[selected.ticker, selected.market, selected.period].filter(Boolean).join(" · ")}</p>}
      </div>
      <div className="supervisor-run-actions">
        {selected && <WorkflowStatus status={displayStatus.toLowerCase()} />}
        {taskId && <button className="text-button" type="button" onClick={onClose}>Show latest run</button>}
      </div>
    </header>
    {state.error && <p role="alert">{state.error}</p>}
    {state.loading && <p role="status">Loading workflow results…</p>}
    {data?.workflow?.progress ? <ResearchWorkflow data={data.workflow} />
      : !state.loading && !state.error && <p className="muted" role="status">
          {followingRun || data?.status === "Processing" ? "Waiting for the research plan…"
            : data ? "No workflow record is available for this request."
              : "Choose a saved stock and run the supervisor to see the results here."}
        </p>}
    {data?.status === "Failed" && <p role="status">Research stopped before a report could be saved.</p>}
  </section>;
}
