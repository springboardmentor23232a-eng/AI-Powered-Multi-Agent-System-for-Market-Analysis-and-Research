# Multi-Agent Stock Research Analyst

A web platform for researching listed companies (NSE, BSE, NASDAQ, NYSE). Four analysis agents (fundamental, technical, news and risk) are coordinated by a LangGraph supervisor, and the results are combined into a sourced research report. Built as an internship project with **FastAPI**, **React**, **PostgreSQL / SQLite** and **Docker**.

> **Scope, stated plainly:** the analysis is rule-based and statistical (financial ratios, technical indicators, a finance word-list sentiment engine, historical risk measures). A language model (Gemini, set by `GEMINI_API_KEY`) only writes wording: the plan's focus notes and the report's summary and interpretations. Its text is labelled "AI-generated", checked against the stored data, and replaced by rule-based text if it fails or no key is set. Nothing here is investment advice, and no value is estimated or invented: unavailable data is shown as unavailable.

| Module | What it does |
|---|---|
| 1 | Accounts (JWT), stock search, validated price history, watchlist, research history |
| 2 | Dashboard, preferences, Docker Compose setup |
| 3 | Fundamental analysis: ratios, trends, peers, data-quality report (Yahoo Finance or Kaggle statements) |
| 4 | Technical analysis: indicators, trend summary and a walk-forward tested ML estimate |
| 5 | News and sentiment: SEC filings, Yahoo and Google News, event tagging, conflicting reports |
| 6 | Risk analysis: volatility, drawdown, value at risk, cross-agent conflicts, data gaps |
| 7 | Supervisor (LangGraph): AI-assisted plan notes, runs and validates the agents, bounded retries, never invents data |
| 8 | Report generation: sourced report with PDF and Markdown download; AI-written wording that is checked against the stored data |
| 9 | Research workspace: one page per task with charts, fundamentals, news, risk, report and export; dashboard, watchlist and report history |
| 10 | Testing and evaluation page, automated tests, CI, logging, deployment files (Vercel and Render) |

Documentation: [project explanation](docs/Project_explanation.md) · [deployment](docs/DEPLOYMENT.md) · [testing and evaluation](docs/TESTING_AND_EVALUATION.md) · [limitations and future work](docs/LIMITATIONS_AND_FUTURE_WORK.md) · [database schema](docs/database_schema.sql) · [Postman collection](docs/postman).

Google Colab demo: open `Stock_Research_Dashboard_Colab.ipynb`, then run the cells from the top. The notebook rebuilds the project, restores your login and data from Google Drive, and serves the site through ngrok. Type your own email into `SEC_CONTACT_EMAIL` in the notebook **only in your Colab copy** and never commit it.

---

Stack: **FastAPI** (JWT auth) · **PostgreSQL** (SQLite fallback) · **Yahoo Finance** via `yfinance` · **Kaggle** dataset loader · **React + Tailwind + Recharts + Lucide + Axios + React Router** · **Docker Compose**.

## Run with Docker
```bash
cp .env.example .env        # then set SECRET_KEY (and optionally Kaggle credentials)
docker compose up --build
```
- Dashboard: http://localhost:3000   (register an account first)
- API docs:  http://localhost:8000/docs

## Load the Kaggle dataset (optional)
Needs `KAGGLE_USERNAME` / `KAGGLE_KEY` in `.env`.
```bash
docker compose exec backend python -m app.kaggle_loader --limit 5   # quick test
docker compose exec backend python -m app.kaggle_loader             # full NIFTY-50 dataset
```
Kaggle rows are stored in `price_bars` with `source='kaggle'`. They are only shown when Yahoo Finance
is unreachable, and the dashboard labels them as stored data. Yahoo rows are stored with `source='yahoo'` on every fetch.

## Local development (no Docker)
```bash
cd backend && pip install -r requirements.txt
SECRET_KEY=dev uvicorn app.main:app --reload        # uses SQLite ./stock_research.db
cd frontend && npm install && npm run dev            # http://localhost:5173 (proxies /api to :8000)
```
Backend tests: `cd backend && pytest`

## API
| Method | Path | Auth |
|---|---|---|
| POST | /api/auth/register, /api/auth/login | no |
| GET | /api/auth/me | JWT |
| GET/PUT | /api/preferences | JWT |
| GET/POST | /api/watchlist · DELETE /api/watchlist/{stock_id} | JWT |
| GET/POST | /api/research/history · /api/research · GET /api/research/{id}/report | JWT |
| GET | /api/stocks/search, /api/stocks/{symbol}/history, /profile, /financials | JWT |
| GET | /api/market-data/audit | JWT |

## Data integrity rules
- No prices, statements or reports are generated. Everything shown comes from Yahoo Finance or rows stored from Yahoo/Kaggle.
- Every retrieval is validated (missing values, duplicate dates, inconsistent OHLC) and logged in `market_data_audit`.
- Watchlist, preferences and research history are filtered by the JWT user id in every query.
- A report exists only when the Supervisor produced one: the "Open report" button appears only when a row exists in `research_reports`. Reports are built from stored results and never from invented content.

## Notes
- New tables: `user_preferences`, `price_bars`, `market_data_audit`; `users` gains `full_name`; watchlist/research rows gain company name and market. With an existing Milestone 1 SQLite file, delete it so tables are recreated.
- The 2-year period from Milestone 1 was replaced by 5 years to match the requested periods.

---

## Module 3 — Fundamental Analysis (added)
New page **Fundamental Analysis** (sidebar). Search a company (reuses Module 1 search), then view: overview cards, rule-based summary,
interactive charts (revenue/earnings, margins, debt/cash, growth), valuation and return ratios (P/E, P/B, ROE), profitability/debt/liquidity
ratios, annual and quarterly historical comparison, peer comparison, and a data-quality report (missing, incomplete, inconsistent data).

| Method | Path | Notes |
|---|---|---|
| GET | /api/fundamentals/{symbol}?market=NSE | Full analysis; stores a snapshot in `fundamental_snapshots` |
| GET | /api/fundamentals/{symbol}/peers?market=NSE&peers=A,B | Peer table + medians (auto-suggested if `peers` omitted) |
| GET | /api/fundamentals/recent | The caller's recent analyses |

New files only: `backend/app/fundamental_{analysis,data,models,schemas}.py`, `backend/app/routers/fundamentals.py`,
`frontend/src/pages/FundamentalAnalysis.jsx`, `frontend/src/components/fundamental/*`, `frontend/src/services/fundamentalService.js`.
Existing files changed by one line each: `main.py` (router registered), `App.jsx` (route), `Sidebar.jsx` (menu item).

How values are produced
- Statements and quote data come from Yahoo Finance. Ratios are **computed** from them when the inputs exist and are consistent; otherwise Yahoo's reported value is shown and labelled "Reported"; otherwise "N/A" with the reason.
- P/E, P/B are not computed when price currency and statement currency differ. Growth is not computed from a zero/negative base.
- If Yahoo returns nothing, the last stored snapshot is shown and labelled. Nothing is estimated or generated.
- The written explanations are rule-based templates filled with the real numbers. No AI model is used (that belongs to the later agent module).
- Peer metrics are Yahoo-reported trailing values; peer suggestions depend on Yahoo industry data and may be empty (enter tickers manually).

---

## Kaggle financial-statements dataset (Module 3 source)
Dataset: `rish59/financial-statements-of-major-companies2009-2023` (annual company financials, 2009-2023).

```bash
# 1) load it into the database (SQLite or PostgreSQL, whatever DATABASE_URL points to)
python -m app.kaggle_fin_loader                      # downloads with the Kaggle API (needs KAGGLE_USERNAME / KAGGLE_KEY)
python -m app.kaggle_fin_loader --path ./csv_folder  # or load CSV files you downloaded yourself
python -m app.kaggle_fin_loader --multiplier 1000000 # if the dataset states amounts in millions
# Docker:  docker compose exec backend python -m app.kaggle_fin_loader
```
The loader matches columns by name and prints which ones were matched and which were not. Unmatched columns stay in the `raw` JSON column and are not used.
Units are not stated by the file, so amounts are used as stored x `--multiplier` (default 1).

In the app: **Fundamental Analysis -> search in "Kaggle dataset"** to analyse any company in the dataset (annual data only, no price, so no P/E or P/B).
If Yahoo Finance returns no statements for a ticker, the Kaggle dataset is used automatically when the company name/ticker matches exactly. Every report states its source.

## Running locally with your own PostgreSQL
```bash
createdb stock_research            # or create it in pgAdmin
cd backend && pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@localhost:5432/stock_research
export SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))")   # keep this value; changing it logs everyone out
uvicorn app.main:app --reload
cd ../frontend && npm install && npm run dev
```
Tables are created automatically on first start. Note: a PostgreSQL installed on your PC cannot be reached from Google Colab.

## Why logins disappeared in Colab (and the fix)
Accounts lived in a temporary SQLite file and the JWT secret key was regenerated on every run. The notebook now keeps a fixed secret key and the database on Google Drive,
and tokens last 24 hours. The browser keeps the login per web address, so use a fixed ngrok domain to avoid logging in again after each restart.

---

## Module 4 — Technical Analysis (added)
New page **Technical Analysis** (sidebar): search a company (Module 1 search), choose a chart period, and get:
- Price chart with SMA 20/50/200 and EMA 12/26 overlays, RSI (14), MACD (12, 26, 9), 20-day historical volatility and volume charts (hovering is synced across charts).
- Trend statistics (period return, straight-line trend strength, max drawdown) and **predefined technical conditions** (price vs SMA 50/200, golden/death cross, EMA 12/26, MACD vs signal and zero line, RSI zones, volatility regime, 52-week range).
- A rule-based summary: **Upward trend / Downward trend / Mixed signals** = (bullish - bearish) / conditions evaluated (>= +0.5, <= -0.5, otherwise mixed).
- **AI models tab:** Logistic Regression and Random Forest estimate the probability that the close is higher in 5 trading days.

| Method | Path |
|---|---|
| GET | /api/technical/{symbol}?market=NSE&period=1y |
| GET | /api/technical/{symbol}/ml?market=NSE |
| GET | /api/technical/recent |

How the AI models are kept honest
- Features come only from the stock's own past prices (returns, distance from SMAs, EMA gap, RSI, MACD, volatility, volume ratio).
- Walk-forward testing: train on the past, test on later unseen data, with a 5-day gap so labels never overlap. Compared with a no-skill baseline (always guess the more common outcome).
- An "edge" is declared only if the gain is statistically meaningful (z >= 2 on the effective sample, AUC >= 0.55, better than baseline in most test periods). On random data this fires about 3% of the time (tested). Most real stocks will show "no edge", and the page says so.
- Probabilities are estimates, not predictions. Needs about 250+ usable trading days; otherwise the models are marked unavailable.
- Prices come from Module 1 (Yahoo Finance, validated and stored in `price_bars`; stored rows are used and labelled if Yahoo is unreachable). Up to 5 years are fetched; indicators are computed on the full history and the chart shows the selected period.

New files only: `backend/app/technical_{indicators,ml,schemas,models}.py`, `backend/app/routers/technical.py`, `frontend/src/pages/TechnicalAnalysis.jsx`, `frontend/src/components/technical/*`, `frontend/src/services/technicalService.js`.
Existing files changed by one line each: `main.py`, `App.jsx`, `Sidebar.jsx`; `requirements.txt` gains `scikit-learn`.

---

## Module 5 — News & Sentiment Analysis (added)
New page **News & Sentiment** (sidebar). Search a company (Module 1 search) or pick one from your watchlist, choose a news window (7-90 days) and get:
- **Retrieved news & releases**, **official announcements**, **corporate event categories** and a **report conflict level** (Low / Medium / High).
- **Market sentiment gauge**: Positive / Neutral / Negative counts and a 0-100 score = 50 + 50 x (positive - negative) / company-specific items. Click a bar to filter the feed.
- **Corporate events detected**: Earnings & Guidance, Acquisition / M&A, Regulatory / Legal, Management & Governance, Dividends & Buybacks, Financing & Restructuring, Products & Partnerships, Analyst Ratings, General Market News. Click a bar to filter.
- **Important corporate events**: the latest items in those categories with source, date, link and a "why it may matter" sentence.
- **Conflicting reports & uncertainty audit**: opposite sentiment (for example 16 positive vs 8 negative), opposite reports on one event within 7 days, hedged wording ("reportedly", "in talks", "could"), single-source reports from the last 24 hours, and media reports of earnings / M&A / management events with no matching SEC filing.
- **News feed** with sentiment, category, source type (official announcement / financial media), publisher, publication date and a "Read source" link on every item; near-duplicate headlines are merged ("also reported by").

| Method | Path |
|---|---|
| GET | /api/news/{symbol}?market=NASDAQ&days=30 |
| GET | /api/news/recent |

**Sources (all public, each optional and reported separately):** SEC EDGAR filings (8-K, 10-Q, 10-K, ... US-listed companies only), Yahoo Finance news (yfinance) and Google News RSS. If a source fails, the page says which one and why. If every source is unreachable, your own last stored analysis is shown and labelled as stored; otherwise an error is returned. Nothing is invented or filled in.
- NSE / BSE companies have no official-announcement feed connected, so the page states that official announcements are unavailable for those markets.
- SEC asks clients to identify themselves: set `SEC_USER_AGENT` to your name and email (`.env`, or the `SEC_CONTACT_EMAIL` variable in notebook Cell 6).

**How sentiment is decided (be clear about this when presenting):**
- Default engine: a finance word list with negation handling ("fails to beat" is negative). Its "strength" shows how much word evidence was found; it is not a probability.
- Optional: `SENTIMENT_ENGINE=finbert` uses the pre-trained **ProsusAI/finbert** model (needs `pip install transformers torch`, ~440 MB download). Its confidence is the model's probability. If FinBERT cannot be loaded the word list is used and the page says so.
- SEC filings: the filing text is not read; their sentiment is Neutral unless the filing type signals trouble (e.g. delisting notice, non-reliance on financial statements).
- Event categories use keyword rules and SEC item codes; "why it may matter" sentences are fixed templates per category. They are not generated analysis.
- Market-wide stories that do not name the company are listed but not counted in the score.
- Sentiment describes what reports say; it is not a price prediction or investment advice.

**Testing the sentiment engine on a labelled dataset** (for example the Kaggle "Sentiment Analysis for Financial News" file):
`python -m app.sentiment_eval path/to/all-data.csv --limit 500 [--engine finbert]` prints accuracy against an "always guess the most common label" baseline, per-label precision/recall and a confusion matrix.

New files only: `backend/app/news_{rules,sources,sentiment,models,schemas}.py`, `backend/app/sentiment_eval.py`, `backend/app/routers/news.py`, `frontend/src/pages/NewsSentiment.jsx`, `frontend/src/components/news/*`, `frontend/src/services/newsService.js`, `frontend/src/utils/news.js`.
Existing files changed by one line each: `main.py`, `App.jsx`, `Sidebar.jsx`, `docker-compose.yml` and `.env.example` (new settings only).


## Module 6 — Risk Analysis Agent (added)
New page **Risk Analysis** (sidebar). It needs no dataset and no model training: everything is calculated from data the site already holds.
- **Price risk** from Module 1 prices (up to 5 years): annualised volatility (20/60/252 sessions) with a Low/Moderate/High/Very high tier and a "calmer or more volatile than usual" comparison with the stock's own history; **maximum drawdown** with peak, trough and recovery dates and the current drawdown; historical 1-day value at risk (95%) and expected shortfall.
- **Financial risks** read from the latest Module 3 statements: high debt/equity, thin interest cover, large net debt, tight liquidity, net loss, falling margin, shrinking revenue, negative cash flow, high P/E. Leverage ratios are not assessed for banks and insurers (not comparable).
- **Sector considerations**: general notes per Yahoo sector, labelled as not company-specific.
- **Conflicts between agents** (rules compare each agent's headline result): technical up but profitability declining (the example in the project manual), technical up but fundamentals weak, technical down but fundamentals strong, news positive/negative against price trend or profitability, and disagreement inside the news itself. Conflicts are shown, never hidden.
- **Missing or outdated information**: unavailable agents, prices older than 7 days, financial statements older than about 15 months, stored (cached) data, low statement completeness, news older than 14 days, failed news sources, stored agent results older than 7 days.
- **Alternative scenarios**: historical what-ifs from the stock's own 20-session moves (5th, 25th, 50th, 75th, 95th percentile) and a "repeat of the worst past fall" stress case. They are not forecasts.
- **Reliability score** = 100 minus itemised deductions (unavailable agent 25, conflicts 2-10 each, data warnings), and an **overall risk level** from itemised points. Thresholds are rule-of-thumb conventions and the page says so.

| Method | Path |
|---|---|
| GET | /api/risk/{symbol}?market=NASDAQ |

The standalone page uses the latest Fundamental, Technical and News results *you* already produced for that stock. Any not yet run show as "not run yet" and lower the reliability score. The Multi-Agent Research page runs them all for you.

## Module 7 — Supervisor Agent and multi-agent orchestration (added)
New page **Multi-Agent Research** (sidebar). One request plans and runs the Fundamental, Technical, News and Risk agents with **LangGraph**.
- **Flow**: understand the request, plan, run each agent, validate its structured result, retry if it failed in a way a retry could fix (network/server errors or an incomplete result, up to `AGENT_MAX_RETRIES`, default 2, with a growing pause `AGENT_RETRY_DELAY`), mark the agent **unavailable** if it still fails, run the Risk agent, detect conflicts, then record whether report generation can be triggered and exactly which analyses are missing. Bad requests and unknown tickers are not retried.
- **Never invents data**: an unavailable agent has no output, the Risk agent treats it as a gap, and the page shows the reason.
- **Progress**: the task runs in a background thread; the page polls every 2 seconds and shows each agent's status, attempts, duration, failure reason, headline results and the supervisor's activity log.
- **Storage (existing tables, nothing new)**: `research_tasks` (the task), `agent_results` (one row per agent plus a `supervisor` row with plan, events, conflicts, report trigger; output and attempts/duration inside `output_json`), `source_documents` (price data, financial statements, every news item and SEC filing with link, date and content hash for citations).
- **Rule-based, not an LLM**: planning, validation and retry decisions are fixed rules. The result states which orchestrator ran (`LangGraph`, or a built-in runner with the same logic if LangGraph cannot be imported).
- When the analyses finish, the supervisor triggers Module 8, which builds the report automatically (see below). The task is marked finished only after the report exists.

| Method | Path |
|---|---|
| POST | /api/supervisor/tasks  (body: ticker, market, period, news_days) |
| GET | /api/supervisor/tasks, /api/supervisor/tasks/{id}, /api/supervisor/tasks/{id}/agents/{agent}, /api/supervisor/tasks/{id}/sources |

One task can run per user at a time. A task left "processing" by a server restart is reported as failed (interrupted).

New files only: `backend/app/risk_{analysis,schemas}.py`, `backend/app/supervisor_core.py`, `backend/app/routers/{risk,supervisor}.py`, `frontend/src/pages/{RiskAnalysis,MultiAgentResearch}.jsx`, `frontend/src/components/{risk,agents}/*`, `frontend/src/components/StockPicker.jsx`, `frontend/src/services/{riskService,supervisorService}.js`, `frontend/src/utils/risk.js`, tests `test_risk_analysis.py`, `test_supervisor_core.py`, `test_supervisor_api.py`.
Existing files changed by one line each: `main.py`, `App.jsx`, `Sidebar.jsx`, `requirements.txt` (`langgraph`), `docker-compose.yml` and `.env.example` (new settings only).

## Module 8 — Report Generation Agent (added)
New page **Research Reports** (sidebar). A report is built automatically when a Multi-Agent Research task finishes, from that task's stored results. It never re-runs the agents and never writes content for an analysis that was unavailable.
- **Contents**: executive summary, company overview, fundamental analysis (latest vs previous period), technical analysis, news and sentiment (key events with links), risk analysis (volatility, drawdown, financial flags, scenarios), **conflicting findings** (reported, not resolved), missing or outdated information, limitations and uncertainty, and a numbered **source list** with link, publication date, retrieval date and content hash. Statements cite their sources as [1], [2]...
- **Three labels on every statement** (the project manual asks for this): *Factual* (a value exactly as retrieved), *Calculated* (computed by the platform from factual data) and *Rule-based* (produced by fixed rules or templates, **not written by an AI model**).
- **Completeness**: the report states how many of the four analyses were available. An unavailable analysis gets a section saying so and why, and its gap is listed again under limitations.
- **Downloads**: PDF (needs `reportlab`, installed by Cell 1 and `requirements.txt`) and Markdown. Both are produced from the same stored report, so they match the page. The Module 1 report page (Research History) also shows the Markdown copy.
- **Storage (existing tables)**: the structured report is an `agent_results` row named `report`; the Markdown copy, summary and limitations are in `research_reports`.

| Method | Path |
|---|---|
| GET | /api/reports  (your reports) |
| GET | /api/reports/tasks/{task_id} |
| POST | /api/reports/tasks/{task_id}  (rebuild from the stored results) |
| GET | /api/reports/tasks/{task_id}/download?format=pdf or md |

Only a task run by the Supervisor can have a report. Reports are private to the user who ran the task.

New files only: `backend/app/report_builder.py`, `backend/app/routers/reports.py`, `frontend/src/pages/Reports.jsx`, `frontend/src/components/reports/ReportDocument.jsx`, `frontend/src/services/reportService.js`, `frontend/src/utils/report.js`, tests `test_report_builder.py` (and report cases in `test_supervisor_api.py`).
Existing files changed: `main.py`, `App.jsx`, `Sidebar.jsx` (one line each), `routers/supervisor.py` and `supervisor_core.py` (trigger the report and close the task after it), `MultiAgentResearch.jsx` (report card), `requirements.txt` (`reportlab`).
