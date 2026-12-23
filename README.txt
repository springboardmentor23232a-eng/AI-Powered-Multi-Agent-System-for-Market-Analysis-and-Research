===============================================================================
 MULTI-AGENT STOCK RESEARCH ANALYST
 AI-powered stock research using specialized agents
===============================================================================

Current version : 0.8.0  (Modules 1-8 of 10 complete)
Status          : Module 1 - User Authentication and Research Workspace - DONE
                  Module 2 - Stock Search and Market Data Collection    - DONE
                  Module 3 - Fundamental Analysis Agent                 - DONE
                  Module 4 - Technical Analysis Agent                   - DONE
                  Module 5 - News and Sentiment Analysis Agent          - DONE
                  Module 6 - Risk Analysis Agent                        - DONE
                  Module 7 - Supervisor and Multi-Agent Orchestration   - DONE
                  Module 8 - Research Report Generation                 - DONE

-------------------------------------------------------------------------------
1. PROJECT OVERVIEW
-------------------------------------------------------------------------------
A full-stack web application (React + FastAPI + PostgreSQL) for researching
publicly traded stocks. When finished, several AI agents will each analyse
one aspect of a company:

  - fundamental analysis
  - technical analysis
  - news and sentiment
  - risk

A LangGraph Supervisor agent will coordinate them and combine their findings
into one report with sources and timestamps.

The project is built one module per week (10 modules). This README describes
only what is implemented so far.

Note: this software is for research and education. It does not give
investment advice.

-------------------------------------------------------------------------------
2. MODULE 1 - USER AUTHENTICATION AND RESEARCH WORKSPACE
-------------------------------------------------------------------------------
What works now:
  - Register with email and password. Passwords are hashed with Argon2id;
    the plain password is never stored.
  - Log in and receive a JWT access token (valid for 60 minutes).
  - Every workspace endpoint requires a valid token. Each user sees only
    their own data.
  - Preferences: default market (NSE, BSE, NYSE, NASDAQ) and analysis
    period (1M, 3M, 6M, 1Y, 2Y, 5Y).
  - Watchlist: add, list and remove saved stocks. Duplicates are prevented.
  - Research history: lists the user's research tasks, newest first, with
    pagination.
  - React web app with Register, Login and a protected Workspace page.
  - Complete database schema for the whole project (7 tables), created by an
    Alembic migration.

Limitations (planned for later modules):
  - (Resolved in Module 2) The watchlist now also checks that the company
    really exists on the chosen market.
  - (Resolved in Module 7) Research history fills up with every research run.

-------------------------------------------------------------------------------
2b. MODULE 2 - STOCK SEARCH AND MARKET DATA COLLECTION
-------------------------------------------------------------------------------
What works now:
  - Search companies by name or ticker on NSE, BSE, NYSE and Nasdaq
    (search box at the top of every page, optional market filter).
  - Stock page (/stocks/NSE/RELIANCE): candlestick + volume chart (Plotly),
    last close and change, period high/low, average volume.
  - Daily OHLCV data for 1M, 3M, 6M, 1Y, 2Y or 5Y. The default period is the
    one saved in the user's preferences.
  - Company profile and annual income statement, balance sheet and cash flow
    (up to 5 years).
  - Every response says where the data came from and when it was retrieved.
  - Price data is validated before use: missing values, duplicate dates,
    impossible prices (high below low, zero or negative), future dates, zero
    volume, long gaps, extreme one-day moves and incomplete history. Each
    finding is shown in the Data quality card.
  - The watchlist now checks that the stock really exists on the market.

Data source: Yahoo Finance through the yfinance library (no API key needed).
Details, design decisions and known issues: docs/sprints/module-02.md

-------------------------------------------------------------------------------
2c. MODULE 3 - FUNDAMENTAL ANALYSIS AGENT
-------------------------------------------------------------------------------
What works now (stock page -> Fundamentals tab, or the API below):
  - Growth: revenue and net income growth, revenue CAGR.
  - Profitability: gross, operating and net margin, ROE, ROA.
  - Financial health: debt to equity, current ratio, interest coverage,
    free cash flow margin.
  - Valuation: P/E, P/B and P/S at the latest share price.
  - Every number shows its formula, the exact inputs, the fiscal year, an
    assessment (strong / moderate / weak) and the provider's own figure.
  - Year-by-year history (up to 5 years) with a chart.
  - Peer comparison with ranks for about 50 large stocks in 11 groups.
  - Data checks: missing items, balance sheet gaps, negative equity, net
    income above revenue, outdated statements, unusual revenue changes and
    currency differences (the price is converted when statements use
    another currency, e.g. Infosys reports in USD).
  - Banks are recognised and ratios that do not apply to them are skipped.
  - A stock without statements returns status "unavailable", never
    invented numbers.
Formulas are tested by hand and against an independent dataset (Kaggle
"Financial Statements of Major Companies 2009-2023", backend/tests/data).
Details: docs/sprints/module-03.md

-------------------------------------------------------------------------------
2d. MODULE 4 - TECHNICAL ANALYSIS AGENT
-------------------------------------------------------------------------------
What works now (stock page -> Technical tab, or the API below):
  - Indicators: SMA 20/50/200, EMA 20/50, RSI 14 (Wilder), MACD 12/26/9,
    historical volatility (whole period and rolling 20 days).
  - Trend: period return and a straight-line fit through log prices
    (slope per year and R squared).
  - 10 predefined technical conditions (price vs averages, golden / death
    cross, short-term trend, RSI overbought / oversold, MACD crossovers,
    52-week range, volatility regime), each with its rule and values.
  - Verdict: upward trend, downward trend or mixed signals, by counting
    bullish and bearish conditions.
  - Charts: close price with switchable moving averages, RSI with the 30/70
    lines, MACD with signal line and histogram.
  - Indicators are computed with 300 extra days of history, so the 200-day
    average is available from the first day of every chart.
  - As the PDF requires, the agent states that indicators describe past
    prices and are not predictions.
Indicators are checked by hand, against a second implementation and against
the open-source "ta" library. Details: docs/sprints/module-04.md

-------------------------------------------------------------------------------
2e. MODULE 5 - NEWS AND SENTIMENT ANALYSIS AGENT
-------------------------------------------------------------------------------
What works now (stock page -> News tab, or the API below):
  - Recent stories from the Yahoo Finance news feed (last 30 days), each
    with publisher, publication time and a link to the original article.
  - Only stories that actually name the company are used; the same story
    from several outlets is merged.
  - Sentiment per story (positive / neutral / negative, score -1..+1) with
    the words that decided it. Measured accuracy on the Financial
    PhraseBank: 82.1% (always-neutral 61.4%, VADER 63.2%).
  - Event detection: earnings, mergers and acquisitions, legal and
    regulatory news, guidance, analyst ratings, management changes,
    dividends / buybacks, contracts.
  - Unconfirmed wording ("reportedly", "in talks") and conflicting reports
    on the same topic are flagged.
  - Official filings for US companies from SEC EDGAR (10-K, 10-Q, 8-K with
    its item numbers). NSE/BSE have no permitted free API for
    announcements, so Indian stocks use news only (stated in the result).
  - Recency-weighted overall sentiment and a sentiment-by-day chart.
  - No relevant news -> status "unavailable"; nothing is invented.
Optional setting in backend/.env: SEC_USER_AGENT (the SEC asks automated
clients to identify themselves). Details: docs/sprints/module-05.md

-------------------------------------------------------------------------------
2f. MODULE 6 - RISK ANALYSIS AGENT
-------------------------------------------------------------------------------
What works now (stock page -> Risk tab, or the API below):
  - Market risk from prices: volatility, downside deviation, maximum
    drawdown (with peak, trough and recovery dates), Value at Risk 95%
    (historical and normal model), expected shortfall, Sharpe, Sortino.
  - Beta and correlation against NIFTY 50 (Indian stocks) or the S&P 500
    (US stocks).
  - Scenarios for the next three months (bear / base / bull) plus the
    worst and best real three months and a repeat of the maximum drawdown.
  - Reads the fundamental, technical and news agents' results (it runs
    them in parallel): financial red flags, sector notes, negative or
    legal news, and missing or outdated information.
  - Conflicts between the agents are highlighted, e.g. an upward price
    trend while profits are falling (the PDF's example).
  - A 0-100 risk score (low / moderate / high) built from six weighted
    parts; every part, its points, its weight and its rule are shown.
Details: docs/sprints/module-06.md

-------------------------------------------------------------------------------
2g. MODULE 7 - SUPERVISOR AGENT AND MULTI-AGENT ORCHESTRATION
-------------------------------------------------------------------------------
What works now (workspace -> New research, or "Run full research" on a
stock page):
  - Ask in your own words ("Analyse Infosys over 6 months") or with an exact
    ticker. The Supervisor finds the company, market, period and topics and
    notes how it understood the request.
  - The workflow is a LangGraph graph: plan, then the fundamental, technical
    and news agents in parallel, then risk with their results.
  - Every output is checked (schema, right stock, content, sources).
  - Failed agents are tried again, at most SUPERVISOR_MAX_ATTEMPTS times
    (3 by default). After that the run continues without them and says so.
  - Tasks run in the background and are saved after every step in
    research_tasks, agent_results and source_documents. The research page
    shows live progress, conflicts between agents and the Supervisor's log.
  - Research history opens every past run; runs can be repeated or deleted.
Details: docs/sprints/module-07.md

-------------------------------------------------------------------------------
2h. MODULE 8 - RESEARCH REPORT GENERATION
-------------------------------------------------------------------------------
What works now (every finished research run has a report):
  - One report with an executive summary, company overview, fundamental,
    technical, news and risk sections, conflicting findings, gaps,
    limitations and numbered sources.
  - Every statement is labelled FACT, CALCULATED or INTERPRETATION. Facts and
    calculations cite their sources; citation coverage is measured.
  - Download as PDF (with a price chart) or Markdown.
  - A missing analysis is a section that says so, never a silent gap.
  - The summary is written by fixed rules. Optional: set LLM_BASE_URL,
    LLM_MODEL and LLM_API_KEY in backend/.env (any service with a "chat
    completions" API) to let a language model phrase it. Its text is only
    used if every number in it is in the findings and it gives no advice;
    otherwise the rule-based summary stays.
Details: docs/sprints/module-08.md

-------------------------------------------------------------------------------
3. OBJECTIVES OF MODULE 1
-------------------------------------------------------------------------------
  - Secure user accounts with JWT authentication.
  - A personal workspace (preferences, watchlist, history) for every user.
  - A backend, frontend and database foundation that all later modules
    build on.
  - The database schema finalized, as required by Milestone 1.

-------------------------------------------------------------------------------
4. TECHNOLOGIES USED
-------------------------------------------------------------------------------
Backend  : Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, Alembic,
           PyJWT, pwdlib (Argon2id), Uvicorn
Data     : yfinance (Yahoo Finance), pandas, NumPy
Database : PostgreSQL 16 (main), SQLite (optional for quick local runs and
           for tests)
Frontend : React 19, Vite, JavaScript, Tailwind CSS, React Router,
           Plotly (plotly.js-finance-dist-min) for charts
Testing  : pytest + FastAPI TestClient; Vitest + React Testing Library;
           "ta" library as an outside reference for the indicator tests
Tooling  : Docker Compose (database), GitHub Actions (CI), ESLint

-------------------------------------------------------------------------------
5. FOLDER STRUCTURE
-------------------------------------------------------------------------------
stock-research-analyst/
  backend/
    app/
      main.py              FastAPI app: CORS, routes, /health
      core/                config.py, database.py, security.py
      models/              database tables (__init__.py) and allowed values (enums.py)
      schemas/             request/response shapes and validation
      services/            business logic (users, watchlist, research history)
        market_data/       Module 2: provider, symbols, validation, statements, service
    app/agents/
      fundamental/         Module 3: ratios.py, peers.py, agent.py
      technical/           Module 4: indicators.py, conditions.py, agent.py
      news/                Module 5: sentiment.py, events.py, agent.py
      risk/                Module 6: metrics.py, crosscheck.py, agent.py
      supervisor/          Module 7: request.py, checks.py, graph.py (LangGraph)
      report/              Module 8: builder.py, summary.py, markdown.py, pdf.py
    app/services/llm.py    Module 8: optional language model for the summary
    app/services/filings.py  Module 5: SEC EDGAR official filings
      api/deps.py          "who is the logged-in user?" dependency
      api/routes/          auth.py, users.py, watchlist.py, research.py, stocks.py, agents.py
    alembic/               database migrations (versions/0001_initial_schema.py)
    tests/                 348 automated backend tests (fake_market.py = offline data,
                           data/ = reference dataset for the ratio checks)
    alembic.ini
    pytest.ini
    requirements.txt       runtime packages
    requirements-dev.txt   runtime + test packages
    .env.example           template for your local .env file
  frontend/
    src/
      api/client.js        all calls to the backend
      auth/                login state, protected routes
      components/          Watchlist, Preferences, Research history, StockSearch,
                           AppHeader, charts/ (Plotly), stock/ (stock page cards),
                           analysis/ (Fundamentals, Technical, News and Risk tabs)
      hooks/               useApiData (loading data for a page)
      pages/               AuthPage (login/register), WorkspacePage, StockPage
      test/                36 automated frontend tests
    public/favicon.svg
    index.html, package.json, package-lock.json, vite.config.js, eslint.config.js
    .env.example
  docs/
    architecture.md        how the system fits together
    database-schema.md     all tables and columns
    sprints/module-0N.md   backlog, task status, review, known issues per module
    test-reports/          test report per module
  .github/workflows/ci.yml automatic tests on every push
  docker-compose.yml       local PostgreSQL database
  .gitignore
  README.txt

-------------------------------------------------------------------------------
6. PREREQUISITES
-------------------------------------------------------------------------------
  - Python 3.11 or newer      check with:  python --version
  - Node.js 20.19 or newer    check with:  node --version
  - Git                       check with:  git --version
  - Docker Desktop (recommended, for PostgreSQL)
    No Docker? You can use SQLite instead (see step 7.2, Option B).

-------------------------------------------------------------------------------
7. INSTALLATION AND SETUP
-------------------------------------------------------------------------------
7.1 Start the database (Option A - PostgreSQL with Docker, recommended)
    From the project folder:
        docker compose up -d
    Check it is running:
        docker compose ps         (STATUS should say "healthy")

7.2 Backend
    cd backend

    Create and activate a virtual environment:
      Windows (PowerShell):  python -m venv .venv
                             .venv\Scripts\Activate.ps1
      macOS / Linux:         python3 -m venv .venv
                             source .venv/bin/activate

    Install packages:
        pip install -r requirements-dev.txt

    Create your environment file:
      Windows:      copy .env.example .env
      macOS/Linux:  cp .env.example .env

    Open .env and set JWT_SECRET_KEY to a long random value. Generate one with:
        python -c "import secrets; print(secrets.token_urlsafe(48))"

    Option B (no Docker): in .env, change DATABASE_URL to
        DATABASE_URL=sqlite:///./stock_research.db

    Create the database tables:
        alembic upgrade head

7.3 Frontend (in a second terminal)
    cd frontend
    npm install

    Only if your backend is NOT on http://localhost:8000, copy .env.example
    to .env and edit VITE_API_BASE_URL.

-------------------------------------------------------------------------------
8. HOW TO RUN
-------------------------------------------------------------------------------
Terminal 1 (backend, virtual environment active):
    cd backend
    uvicorn app.main:app --reload
  -> API:               http://localhost:8000
  -> Interactive docs:  http://localhost:8000/docs
  -> Health check:      http://localhost:8000/health

Terminal 2 (frontend):
    cd frontend
    npm run dev
  -> Open http://localhost:5173 in your browser.

Try it: create an account, change your preferences, add RELIANCE (NSE) to
the watchlist, sign out and sign back in. Then type "infosys" in the search
box, open INFY (NSE), switch between 1M and 5Y and look at the Data quality
and Financial statements cards. Open RELIANCE on BSE to see a data quality
warning for incomplete provider history. Finally open the Fundamentals tab
of INFY and expand "How it is calculated" on any metric, and the Technical
tab of AAPL (try 6M and 2Y, and switch the moving averages on and off), and
the News tab of AAPL (filter to "Official filings") and of RELIANCE, and
the Risk tab of JPM (see "How the score is built" and "Conflicting
findings").

API endpoints (all under /api/v1):
  POST   /auth/register           create account
  POST   /auth/login              form fields: username (= email), password
  GET    /auth/me                 current user                 [token needed]
  GET    /users/me/preferences    read preferences             [token needed]
  PUT    /users/me/preferences    update preferences           [token needed]
  GET    /watchlist               list saved stocks            [token needed]
  POST   /watchlist               {"ticker": "TCS", "market": "NSE"}
                                                               [token needed]
  DELETE /watchlist/{id}          remove a saved stock         [token needed]
  GET    /research/history        ?limit=20&offset=0           [token needed]
  GET    /stocks/search           ?q=infosys&market=NSE        [token needed]
  GET    /stocks/{market}/{ticker}/history  ?period=1Y         [token needed]
  GET    /stocks/{market}/{ticker}/profile                     [token needed]
  GET    /stocks/{market}/{ticker}/financials                  [token needed]
  GET    /agents/fundamental/{market}/{ticker}                 [token needed]
  GET    /agents/technical/{market}/{ticker}   ?period=1Y      [token needed]
  GET    /agents/news/{market}/{ticker}                        [token needed]
  GET    /agents/risk/{market}/{ticker}        ?period=1Y      [token needed]
  POST   /research                {"query": "Analyse Infosys over 6 months"}
                                  or {"ticker": "INFY", "market": "NSE"}
                                                               [token needed]
  GET    /research/{id}           status, progress, plan, log  [token needed]
  GET    /research/{id}/agents/{agent}   saved agent output    [token needed]
  DELETE /research/{id}                                        [token needed]
  GET    /research/{id}/report    also report.md, report.pdf   [token needed]

Tip: in http://localhost:8000/docs, click "Authorize". Enter your email in the
"username" box and your password, and you can try every endpoint in the
browser.

-------------------------------------------------------------------------------
9. HOW TO RUN THE TESTS
-------------------------------------------------------------------------------
Backend (from backend/, virtual environment active):
    pytest
  -> uses a temporary in-memory SQLite database; nothing to set up.
  Against PostgreSQL instead (create an empty database first):
    Windows (PowerShell):
      $env:TEST_DATABASE_URL="postgresql+psycopg://stockapp:stockapp@localhost:5432/stock_research_test"; pytest
    macOS / Linux:
      TEST_DATABASE_URL=postgresql+psycopg://stockapp:stockapp@localhost:5432/stock_research_test pytest
  Warning: the test database's tables are dropped and recreated. Never point
  TEST_DATABASE_URL at your real database.

Frontend (from frontend/):
    npm test          automated tests
    npm run lint      code style checks
    npm run build     production build

On GitHub, all of the above runs automatically on every push (Actions tab).

-------------------------------------------------------------------------------
10. EXPECTED OUTPUT
-------------------------------------------------------------------------------
  pytest         ->  348 passed
  npm test       ->  Tests  36 passed (36)
  /health        ->  {"status":"ok","database":"ok"}
  Browser        ->  Sign-in page; after registering, a workspace with
                     Watchlist, Preferences and Research history cards.
                     Research history shows "No research yet" until you
                     start your first research run.

-------------------------------------------------------------------------------
11. CURRENT DEVELOPMENT STATUS
-------------------------------------------------------------------------------
  [x] Module 1  User Authentication and Research Workspace
  [x] Module 2  Stock Search and Market Data Collection
  [x] Module 3  Fundamental Analysis Agent
  [x] Module 4  Technical Analysis Agent
  [x] Module 5  News and Sentiment Analysis Agent
  [x] Module 6  Risk Analysis Agent
  [x] Module 7  Supervisor Agent and Multi-Agent Orchestration
  [x] Module 8  AI-Powered Research Report Generation
  [ ] Module 9  Dashboard and Research History
  [ ] Module 10 Testing, Integration and Deployment

Known issues: see docs/sprints/module-01.md to module-08.md

-------------------------------------------------------------------------------
12. FUTURE MODULE INTEGRATION
-------------------------------------------------------------------------------
  - Module 2 (done) added stock search, price history, profiles and
    statements. Agents read all market data through MarketDataService.
  - Modules 3-6 add the analysis agents. Their structured results are stored
    in the existing agent_results table.
  - Module 7 creates research_tasks. The history endpoint and the History card
    built in Module 1 will display them without changes.
  - Module 8 fills research_reports and source_documents.
  - Module 9 extends the React app; Module 10 adds evaluation and deployment
    to the existing CI pipeline.
  - The user's preferences (market, analysis period) become the default
    values for every new research request.

-------------------------------------------------------------------------------
SECURITY NOTES
-------------------------------------------------------------------------------
  - Never commit .env files. .gitignore already excludes them.
  - The database credentials in docker-compose.yml are for your own computer
    only.
  - The app refuses to start with ENVIRONMENT=production unless
    JWT_SECRET_KEY has been changed from the placeholder.
===============================================================================
