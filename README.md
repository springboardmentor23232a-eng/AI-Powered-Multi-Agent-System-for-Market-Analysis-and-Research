# StockIT

_Multi-Agent Stock Research Analyst_

A stock research platform where a team of AI agents collects market data, analyses a company's
financials and technical trends, and explains the results. Built with React, FastAPI, PostgreSQL,
LangGraph and scikit-learn.

**Status: Modules 1-9 complete; Module 10 evaluation done, deployment next.**

| Module | What it does | Machine learning |
|---|---|---|
| **1. Authentication & workspace** | Register/login (bcrypt + JWT in HTTP-only cookie, CSRF protection), research history, recently viewed stocks, saved comparisons with one-click "Compare again", watchlist, preferences (market, period, new trader / professional) | - |
| **2. Stock search & market data** | Search by name or ticker, OHLCV history, company profiles, financial statements (Yahoo Finance via `yfinance`), NSE/BSE/NASDAQ/NYSE, data validation, sources with timestamps and hashes | Notebook 1 cleans the Kaggle NIFTY-50 dataset |
| **3. Fundamental Analysis Agent** | Revenue & earnings, profitability, debt & stability, P/E, P/B, ROE and more, history, peer comparison (e.g. Infosys vs TCS, Wipro), missing/inconsistent data flags | Notebook 2: financial-stability classifier, **96.0%** test accuracy |
| **4. Technical Analysis Agent** | SMA, EMA, RSI, MACD, volatility, trend, predefined conditions, indicator charts, **multi-stock comparison chart** and **similar-companies suggestions** | Notebook 3: Rising / Stable / Dropping classifier, **94.3%** test accuracy |
| **5. News & Sentiment Agent** | Yahoo Finance news and **official press releases** (no API key; company-name search fallback when a ticker has little news): relevance filter and de-duplication, **positive / negative / neutral** sentiment with negation handling, event tags (earnings, acquisition, regulatory, dividend, management, deal, guidance), key figures (money, %, EPS, quarters), per-event summaries with a fixed *why it may matter to investors* line and source links, announcement analysis, **unconfirmed-language flags and conflicting-report detection**. Every item keeps its link and date; no news means "unavailable", never invented items. The report labels each part as Fact / Calculated / Automated interpretation. New **Data sources** page lists every stored source | Notebook 4: news sentiment, TF-IDF + Linear SVM, **78.2%** test accuracy (lexicon fallback: 70.5%) |
| **6. Risk Analysis Agent** | Rule-based (no LLM, Yahoo Finance only): **historical volatility** (20 / 60 / 252 days, downside deviation, 1-day VaR 95%, beta and "x times as volatile" vs NIFTY 50 or S&P 500), **maximum drawdown** with peak, trough and recovery dates plus the top 3 drawdowns, **financial risk checks** (debt, interest cover, liquidity, margins, free cash flow, rising debt, stability model) and **sector risks** (labelled background knowledge) with peer-relative checks, **conflict detection** between the technical, fundamental and news findings (it highlights the disagreement instead of ignoring it), **missing or outdated data** checks, **scenarios** (bull / base / bear ranges and stress tests from the stock's own history: *historical ranges, not forecasts*) and an **overall risk level and research reliability** from a transparent points table, with the uncertainty and limitations spelled out. Shown on the research page, the stock page, the report and the PDF | Notebook 5 validates the calculations against independent pandas / numpy (largest difference 4e-15) and backtests the scenario ranges (80.3% inside the 10-90% band, ideal 80%) and VaR (5.46% of days beyond VaR 95%, ideal 5%) |
| Dashboard | "Welcome to StockIT", agent overview, black / orange / beige theme, simple vs detailed view | - |
| **7. Supervisor Agent (all 9 features)** | LangGraph, rule-based, no LLM: **understands** a free-text request ("Analyse Infosys vs TCS, focus on risk, last 1 year"; ambiguous companies return choices, never guessed), **plans** the steps with dependencies and **routes** the request to the agents it needs (focus, supporting steps for risk, comparison of up to 4 companies; steps that are not needed are shown as "Not needed for this request" and never run), **assigns** each step to its specialised agent, **tracks** every status and attempt in the database, **validates** every agent result (schema, required fields, finite numbers, dates, source links, same price date), **classifies failures** (temporary / permanent / incomplete), **retries** temporary failures within `MAX_STEP_RETRIES` with back-off, **identifies conflicting findings** (the Risk agent's plus the Supervisor's own checks), and **triggers the report only when the required analyses are finished**, labelled *Complete* or *Partial - unavailable: ...* (a missing section is never filled with invented content). Shown as a timeline of one track per agent (F finished, F* with gaps, N not available, E failed attempt, T retry), a manual **Retry** button, and a "Research process" section in the report and PDF | - |
| **Excel export** | `GET /api/research/{id}/report.xlsx` (11 sheets: summary, process, prices, technical, fundamentals, news, risk, scenarios, conflicts, data issues, sources; real numbers and dates), and a **Project coverage** page mapping every feature of Modules 1-7 to where it is in the app and the test or notebook that checks it. Notebooks 03, 04 and 05 also save their result tables to `data/processed/*.xlsx` | - |
| **8. Research report generation (Report Generation Agent)** | LangGraph, rule-based, no LLM (`app/agents/report_agent.py`): collect_outputs -> build_overview -> build_sections -> attach_citations -> label_content -> check_completeness -> render -> finalize; the Supervisor gives it the "report" step (timeline: "Report generation agent"). Every report has an **executive summary** (4-6 findings from the requested sections only, with the Complete / Partial status and the routing chip), a **company overview** that is always present (profile: name, exchange, sector, industry, country, website, employees, business description, currency, market cap, last close, period return, 52-week high / low; missing fields say "not provided by source"), **fundamental, technical, news and risk** sections with the same numbers as the UI, **conflicting findings** (Risk agent + Supervisor), the research process, **data limitations and uncertainty** (data issues, missing / outdated data, model accuracies read from the model files, sentiment model limits, the scenario disclaimer, not investment advice) and **numbered sources** [S1], [S2]... (type, title / publisher, link, published or "data as of" date, retrieved time, SHA-256). Every block is labelled **Fact / Calculated / Automated interpretation** and cites its sources; not-requested sections say "Not requested in this research", unavailable ones say why. Downloads: **PDF** (page header with ticker and date, page numbers, nothing dropped), **Markdown** (renders on GitHub) and **Excel** (Sources sheet with the same IDs), named `StockIT_TCS_2026-12-24_report.pdf` | - |
| **9. Dashboard and research history** | Stock search (name or ticker, market picker, arrow keys, recent searches, clear "not found", top bar and Ctrl+K), task status badges (Pending / Processing / Completed / Partial / Failed) with the live Supervisor timeline, price / volume / SMA / EMA / RSI / MACD charts, fundamental dashboard (ratios by year, growth, peers, stability model, data issues), news summary with events and links, risk section, the consolidated report in the browser (same sections, labels and citations as the downloads), watchlist (add / remove from the stock page, search results and the report page), **previous research reports** (search, filter by status and routing, sort by date, 20 at a time with "load more", open, re-run the same request, delete with confirmation, PDF / Markdown / Excel per row) | - |
| **10. Evaluation** (deployment next) | Evaluation page and API computed from your stored tasks: completion rate by routing, per-agent success and retries, response time per report and per agent (median, p90, trend), external data requests counted per task, API cost verified to be 0 (no LLM, no key, free provider), citation coverage / resolution / source completeness, a **correctness spot check** that re-derives the values shown in each report from the stored data, an optional live link check (cached 24 h), and a calculation-accuracy card from notebooks 03-05. Request logging with X-Request-ID, `/api/health`, access-control tests for every task-scoped route. Deployment is the next step | Notebook 6: end-to-end system evaluation on live data |

## Charts, Simple and Detailed views, and the PDFs

Every chart is drawn from data the app already has or fetches (agent outputs, Yahoo Finance prices); none uses sample data.
When the data is missing the chart shows **"Not available"** with the reason (for example "Needs at least two companies with both a
period return and volatility", or, for the VaR histogram of an older report, that it was made before the daily returns were stored).

**One look for every chart** (`frontend/src/components/chartTheme.js`): dark transparent background, beige text, a faint grid, lime
for the main series, green / red only for up / down, amber for warnings, grey for unavailable; a unified hover with a crosshair; a
"Download PNG" button; responsive; no animation when the system asks for reduced motion. Each chart carries its Fact / Calculated
label. In the Simple view it has a **"What this means"** line written from the real values; in the Detailed view it lists the exact
values and the method instead.

| Where | Charts |
|---|---|
| Stock page, Overview | Price (line in Simple, candlesticks + volume in Detailed), **data-quality scorecard** (rows in / out, removed rows, each validation check passed or flagged, coverage) |
| Technical | Linked **candlestick + volume + RSI (30 / 70 zones) + MACD histogram** (up / down colours) with SMA 20 / 50 / 200 and EMA 12 / 26 toggles and markers for golden / death crosses and RSI crossings (each says whether the agent's condition is active); **daily returns histogram** |
| Fundamental | **Revenue and net income bars** with the net margin on a second scale, **ratio trends** (ROE, net margin, debt / equity, current ratio), **peer bubble chart** (x = debt / equity, y = ROE, size = market cap, the company in lime), **DuPont breakdown** (net margin x asset turnover x equity multiplier = ROE) |
| News | **Sentiment timeline** (stacked positive / neutral / negative per day with the close on a second scale), **event timeline** (hover: headline and publisher; click opens the article), **sentiment by publisher** |
| Risk | **Risk radar** (0-100 per factor = points / max points from the agent's points table; the tooltip explains the scaling), **VaR histogram** with the worst 5% of days shaded, **scenario fan** (10-90% ranges at 1 and 3 months), **correlation heatmap** with same-sector peers, rolling volatility and drawdown |
| Research report | All of the above in their sections, **Supervisor Gantt** (one bar per attempt, retries as separate bars) |
| Compare | Performance **rebased to 100**, **risk vs return scatter**, correlation (Detailed) |
| Dashboard | **Watchlist sector heatmap** (tiles grouped by sector, coloured by the day's % change) |

**Simple and Detailed views.** One switch (top bar and page headers) changes the whole app and is remembered in the browser; the
starting view comes from your saved experience level (new trader -> Simple, professional -> Detailed), and "Set as my default"
saves the current view to your preferences. A short message confirms each switch, and the height change is animated unless
reduced motion is on.

- **Simple** explains: a 2-4 sentence plain summary and 3-5 big key numbers with "What this means", glossary tooltips, a line chart
  with at most one overlay, plain step labels ("Done", "Not needed", "Couldn't get data") without timings, and, for comparisons,
  verdict-free bullets and five measures with arrows (no winner, no advice). It hides the ratio-by-year and indicator tables, the
  points tables, VaR / beta / downside deviation, attempt logs, validation details, dependencies, timings, content hashes and inline
  citation ids (each section keeps a "sources" link). It never invents or rounds away a value: every number comes from the same
  agent output as the Detailed view.
- **Detailed** shows everything: method notes, attempt logs, validation, dependencies, timings, content hashes, the full comparison
  table, the correlation matrix and each company's data issues.
- Applied to the research report, the five stock tabs, Compare, the watchlist table (Simple hides the 1-month, trend and news
  columns), the Supervisor section, the Evaluation page and the Dashboard (Simple: fewer, larger tiles with explanations).

**Agents page** (`/agents`, sidebar): one card per agent with its role, its real success rate and median step time from the
evaluation service, and the live agent map of your latest research. The sidebar groups the pages under "Workspace", shows the
number of saved stocks on Watchlist, and keeps Preferences next to your name at the bottom.

**PDFs.** Downloads always contain the full detailed report. The PDF starts with a **cover page** (StockIT logo, company and ticker,
routing, report date, status, risk level, reliability and four key numbers from the executive summary) and has **4-6 charts** drawn
with matplotlib on a light background at the end of their sections (price with moving averages, news sentiment by day, drawdown,
risk radar, scenario ranges; for a comparison, performance rebased to 100). A chart that cannot be drawn becomes "Chart not
available: reason" and the PDF is still produced. The PDF button's menu also offers **PDF (simple summary)**
(`?variant=simple`): the cover, the plain summary, each section's key numbers, explanations and charts, the limitations and a
sources list without content hashes.

## Seeing the agents at work

Four touches make the multi-agent design visible. They use only real data from each research task; nothing on these screens is a sample.

- **Live agent map** (research page, `Agent map | Timeline` toggle above the Supervisor section). An SVG drawing of the Supervisor's
  LangGraph flow for *this* task, built from the real plan (`GET /api/research/{id}/steps`: steps, `depends_on`, role, status) and
  polled every 1.5 s while the task runs, sharing one request loop with the timeline. Left to right: your request -> Supervisor ->
  market data (one node per company in a comparison, feeding the comparison agent) -> the analyses in parallel -> risk -> report
  generation -> PDF / Markdown / Excel. A node is dim while waiting, glows and pulses while running, shows **F** (finished), **F\***
  (finished with gaps, amber), an amber ring with "retry n/2" while the Supervisor retries, a grey **N** (not available), red when
  failed, and very dim and dashed when it is not needed for the request. Links are the real dependencies: a moving lime dash while
  data flows into a running node, solid lime when done, dashed grey for a step that was not needed. Click a node for its details,
  "Show in timeline" and "Jump to its report section". The map scrolls sideways on narrow screens, respects reduced motion and has
  an aria-label per node ("News & sentiment agent: finished in 2.3 s").
- **"Written by" badges.** Every report section names the agent that prepared it, taken from the plan step whose output it is built
  from (`author_agent`, `author_name`, `authors` in the report payload): Market data agent for the company overview, the analysis
  agents for their sections, Risk analysis agent + Supervisor for conflicting findings, the Supervisor for the research process,
  the Report generation agent for the summary, limitations and sources. Sections that were not requested name the agent with "not
  run for this request". The web report shows a "by ..." pill (role name in the tooltip; a click highlights the node on the agent
  map); the Markdown and PDF have a plain "Prepared by: ..." line under every heading, and the Excel Summary sheet a "Sections and
  agents" table.
- **Citation preview.** Hovering or focusing a citation such as [S5] in the web report opens a small preview (ID, type, title,
  publisher, published or "data as of" date, retrieved time, the link's domain, "Open source" and "Go to Sources"), from data already
  in the report. A tap opens it on touch screens; Escape or a tap outside closes it; a click on the citation still jumps to Sources.
- **Meet the agents** (landing page, also at `/about`). One card per agent with its role: the Supervisor ("The manager"), Market data
  ("The data collector"), Fundamental ("The accountant"), Technical ("The chart reader"), News & sentiment ("The journalist"), Risk
  ("The risk officer"), Comparison ("The referee") and Report generation ("The writer"). "See it in action" opens the matching page
  in the app; signed out, it goes through sign-in first and then on to that page (`?next=`, internal paths only). The same names and
  role names are used on the map and the badges (`backend/app/agents/catalog.py`, mirrored in `frontend/src/agents.js`; a test keeps
  them in step).

## Screenshots

What each main screen shows (run "Full analysis of TCS" or "TCS news" to see them with live data):

- **Landing page - Meet the agents.** The flow strip (Your request -> Supervisor -> Agents -> Report) and the eight agent cards, with
  the Fundamental and Risk cards in lime.
- **Research page - Agent map while running.** The nodes light up one by one as each agent starts and finishes; the link into the
  running agent carries a moving dash.
- **Research page - Agent map for "TCS news".** Technical, Fundamental and Risk are dimmed and dashed ("not needed"), with dashed
  grey links.
- **Research page - demo faults** (`DEMO_FAULTS_ENABLED=true`). "Fail once" shows the amber retry ring before the node finishes;
  "always fail" ends in a grey **N** and a *Partial* report.
- **Report tab.** Each section title carries its "by ..." badge; hovering a citation opens the source preview.
- **Downloads.** The PDF and Markdown show "Prepared by: ..." under every heading; the Excel Summary sheet ends with the "Sections
  and agents" table.


## Quick start

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # set JWT_SECRET_KEY; DATABASE_URL=sqlite:///./dev.db for a quick start
uvicorn app.main:app --reload                          # http://localhost:8000/docs

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev                                            # http://localhost:5173

# 3. Tests
cd backend && pytest                                   # 434 tests
```

Live data comes from Yahoo Finance (`yfinance`, no API key). For an offline demo with the Kaggle
NIFTY-50 data, run notebook 1 once and set `MARKET_DATA_PROVIDER=dataset` in `backend/.env`.

**Deploying:** the whole app (frontend, FastAPI as a Python Function, Neon PostgreSQL) runs on Vercel; see
[DEPLOY_VERCEL.md](DEPLOY_VERCEL.md). There research runs inside a request (`RUN_MODE=request`): the browser calls
`POST /api/research/{id}/execute` after starting a task. Locally nothing changes (`RUN_MODE=background`, the default).

## Machine learning results

All numbers are on held-out test data the models never saw during training.

**Trend model (Module 4)** - NIFTY-50, trained 2000-2016, tested 2017-2021 (51,499 stock-days):

| KNN | Decision Tree | Random Forest | Gradient Boosting | Logistic Regression | Ensemble |
|---|---|---|---|---|---|
| 85.9% | 86.3% | 89.5% | 93.8% | **94.3%** (deployed) | 94.0% |

The model classifies the trend of the last 20 trading days. Using the same features to forecast the
next 20 days scores 38%, below the 40% from always guessing the most common class. So the
app presents the label as a description of the recent trend, never as a prediction.

**News sentiment model (Module 5)** - Financial PhraseBank, 4,836 sentences, stratified 80/20 split, 5-fold CV on the training set only; the model is chosen by CV accuracy, never by test accuracy:

| Majority class | Lexicon (app fallback) | Naive Bayes | Random Forest | Logistic Regression | Voting (hard) | Voting (soft) | Linear SVM |
|---|---|---|---|---|---|---|---|
| 59.4% | 70.5% | 73.8% | 74.2% | 77.7% | 77.0% | 78.1% | **78.2%** (deployed) |

Macro-F1 of the deployed model is 0.73. The training sentences are 2000s news about Finnish
companies, so expect lower accuracy on modern US and Indian headlines; the app shows the sentiment method
used and treats the result as an automated reading, not a fact. If the model file is missing the lexicon is used.

**Financial stability model (Module 3)** - 6,819 Taiwanese companies, 20% stratified test set:

| Features | KNN | Decision Tree | Random Forest | Gradient Boosting | Logistic Regression | Ensemble |
|---|---|---|---|---|---|---|
| 6 balance-sheet ratios (deployed) | 93.3% | 95.8% | 94.1% | 95.6% | 93.8% | **96.0%** |
| All 95 ratios (benchmark) | 96.5% | 95.0% | 96.2% | 96.1% | 94.9% | 95.5% |

Only 3.2% of companies went bankrupt, so always answering "stable" would already score 96.8%.
The notebook therefore also reports balanced accuracy, recall, F1 and ROC-AUC. The deployed model
has a ROC-AUC of 0.86, and the 95-ratio benchmark reaches 0.95 with 73% recall.

## Testing and evaluation

**Automated tests.** `cd backend && pytest --cov=app` runs **434 tests** (no network: a fake provider stands in for Yahoo)
with **94%** line coverage of `backend/app`. They cover the formulas against pandas, the agents and the Supervisor
(routing, retries, partial reports), the report and its citations, every endpoint, and access control: every `/api`
route except sign-up, sign-in, sign-out and `/api/health` answers 401 without a session (the test walks the whole
OpenAPI schema), and another user's task, steps, report files, retry, delete and evaluation answer 404. Further tests
cover the evaluation functions, a correctness check that catches a deliberately wrong cited value, the link checker
(mocked HTTP: reachable, redirect, 404, 403, 429, timeout, 24 h cache) and its 10-minute rate limit, the request log
(it never contains passwords, tokens, cookies, query strings or the JWT secret), the JWT secret rule and the cookie flags.
`tests/test_charts_pdf.py` checks the PDF cover page and charts, that the PDF is still produced (with "Chart not available") when
a chart fails, the comparison PDF, the simple-summary PDF (summary text, no content hashes, smaller than the full PDF), and the
correlation and watchlist-sector endpoints (sign-in required, per user).
`tests/test_vercel.py` covers the Vercel setup: with `RUN_MODE=request` starting a task runs nothing, `/execute` runs it, a
second call returns the finished status or 409 while it runs, a dead run (no heartbeat) is claimed again from a clean
state, the claim is atomic, other users get 404; the `DATABASE_URL` forms (postgres://, postgresql://, channel_binding,
POSTGRES_URL fallback); `api/index.py` imports the app with an unwritable home and every cache in the temp folder; the
`vercel.json` rewrites reach the FastAPI routes; the Evaluation files are in the bundle.

**Calculation validation** (notebook 05, `data/processed/risk_validation_results.xlsx`): the app's risk maths matches an
independent pandas / numpy version on all 49 NIFTY-50 stocks with a largest difference of **4.1e-15** over 9 measures
(volatility, downside deviation, VaR, beta, drawdowns). Historical scenario bands hold **80.3%** of the actual next-month
returns (ideal 80%; 3 months: 78.3%), and the one-day VaR 95% is breached on **5.46%** of days (ideal 5%).

**System evaluation** (notebook 06, the real app with a temporary database and live Yahoo Finance data, run on
28 Dec 2026; `data/processed/evaluation_results.xlsx` and `evaluation_summary.json`). Eleven typed requests: a full analysis of
TCS, INFY, RELIANCE, HDFCBANK (NSE), AAPL and MSFT (NASDAQ), "TCS vs INFY for 3 months", "INFY news", "AAPL risk", and two
demo-fault runs where the News Agent fails once and always:

| Measure | Result |
|---|---|
| Completion | 11 of 11 tasks produced a report: 10 complete, 1 partial (the run where the News Agent always fails; its news section says why) |
| Retries | 3 retries on 2 steps; the fail-once run recovered, the fail-always run gave up after 3 attempts as designed |
| Response time per report | median **7.1 s**, p90 14.8 s, max 24.1 s (first full analysis, cold cache) |
| Slowest agent | Fundamental Analysis Agent, median 5.2 s per step (it fetches the peers' statements too) |
| External data requests | median 9 per report, max 30 (Yahoo calls that missed the cache) |
| API cost | **Rs 0 / $0 per report, verified**: no LLM configured, no API key set, free provider, no stored output written by an LLM |
| Citation coverage | 293 of 293 fact and calculated blocks cite a source (100%) |
| Citation resolution | 1,211 of 1,211 citations point to a listed source (100%) |
| Source completeness | 205 of 205 external sources have a link and a retrieved time, news also a published date (100%) |
| Correctness | **252 of 252** shown values re-derived from the stored data match: 12 last closes and dates, 12 period returns, 112 ratios, 104 news dates; 0 mismatches |
| Link health | 50 source links checked: 28 reachable, 19 redirected, 0 broken; 3 sites refused automated checks (HTTP 403) |
| Sections | 11 of 11 reports have every section their routing requires, numbered sources, a summary, a PDF and an Excel file |

Plain "RELIANCE" matches several listings, so the app asks which one is meant instead of guessing (the notebook shows the
choices); the NSE requests therefore say "on NSE". Correctness shows that the reports reproduce the stored data exactly; it
does not show that Yahoo's data is right. The Evaluation page computes the same measures live from your own tasks.

## Limitations and future enhancements

- **Data coverage.** Yahoo Finance (through `yfinance`) is free and unofficial: some fields are missing, Indian financial
  statements are often thinner than US ones, news for Indian stocks is sparse, and heavy use can hit Yahoo's rate limits
  (the Supervisor retries temporary errors and marks a step unavailable instead of inventing data).
- **Currency mismatch.** For cross-listed companies (for example an Indian company's US ADR), the share price can be in USD
  while the statements are in INR. The app flags this and does not compute P/E and P/B rather than mix currencies.
- **Rule-based understanding.** The request parser and the Supervisor's planner are rules, not a language model: unusual
  wording can be misread, and ambiguous companies need a choice.
- **Sentiment model.** Trained on Financial PhraseBank, sentences about Finnish companies from the 2000s; accuracy on modern
  US and Indian headlines is likely below its 78.2% test score.
- **Scenarios are not forecasts.** Scenario bands and stress tests are historical ranges of the stock's own past returns.
- **Not deployed yet.** It runs locally; deployment is the next step.

Future enhancements: FinBERT for news sentiment, more data providers (exchange filings, paid feeds as an option), an LLM
planner for free-text requests (with the current rules as a fallback), price and news alerts, and scheduled research.

## Project structure

```
backend/app/
  routers/        auth, preferences, watchlist, market (search, prices, technicals, news, risk, compare, similar), research
  market_data/    provider interface, yfinance provider, NIFTY-50 dataset provider, markets, validation
  fundamentals/   ratio formulas, statement mapping, metrics, peer groups
  technicals/     indicators (SMA/EMA/RSI/MACD/volatility), analysis + conditions, multi-stock comparison
  ml/             shared feature code, model registry, trained models (models/*.joblib + *.json)
  agents/         Fundamental, Technical, News and Risk Analysis Agents (LangGraph), optional LLM wrapper, grounding check
  supervisor/     request parser, planner, agent registry, validation, error classes, conflicts, step store, LangGraph supervisor (Module 7)
  risk/           volatility, drawdown, financial and sector risk, conflicts, data quality, scenarios, assessment (Module 6)
  agents/report_agent.py  Report Generation Agent (Module 8): sections, labels, numbered citations, completeness, renders
  workflow/       research task runner, report section builders, PDF and Excel renderers
  evaluation/     Module 10: completion, timing, cost, citations (incl. correctness check), links, calculation results, service
backend/tests/    434 pytest tests (auth, access control, data checks, formulas vs pandas, models, endpoints, evaluation)
notebooks/        01 data cleaning, 02 financial stability model, 03 trend model, 04 news sentiment model, 05 risk calculation validation, 06 system evaluation
data/             README with dataset downloads; processed outputs from notebook 1
frontend/src/     React pages (dashboard, stock, compare, research) and components
```

## Report Generation Agent graph (Module 8)

```
collect_outputs -> build_overview -> build_sections -> attach_citations -> label_content -> check_completeness -> render -> finalize
 (plan roles,      (always: profile   (summary, 2-6,    ([S1], [S2]... one   (Fact / Calculated /   (Complete / Partial,    (Markdown,
  agent outputs,    + price data)      limitations;      numbering for MD,    Automated               uncited blocks,          PDF,
  stored sources)                      not requested /   PDF, Excel, web)     interpretation)         missing overview         Excel)
                                       unavailable)                                                   fields)
```

## Supervisor graph (Module 7)

```
understand_request -> plan -> dispatch -> run_step -> validate --ok-----------------> dispatch (next step)
                                 ^                        |--transient error--> backoff -> run_step   (retry, up to MAX_STEP_RETRIES)
                                 |                        |--permanent / retries used up--> mark_unavailable -> dispatch
                                 |                        '--market data failed--> abort_task -> finalize (task failed, no report)
                                 '-- queue empty --> collect_conflicts -> report_gate -> generate_report -> finalize
```

### Routing: the plan depends on the request

The Supervisor does not run every agent for every request. `supervisor/planner.py` routes the request to the agents it needs
(`market_data` and `report` are always part of the plan). A step that is not needed stays in the plan and the timeline as
**"Not needed for this request"** (dimmed, with the reason), is never run, and has no section in the report, PDF or Excel
(the report says `Not requested: technical, news.`). Every step that runs has a role: `always`, `requested` or `supporting`.

| Request | Steps that run |
|---|---|
| "Analyse TCS" (no focus) | market data, technical, fundamental, news, risk, report |
| "TCS technical" / "fundamental" / "news" | market data, that analysis, report |
| "TCS technical and news" | the union of the above |
| "TCS risk" | market data, **technical, fundamental, news as supporting steps**, risk, report |
| "TCS vs INFY", "compare TCS with INFY" | market data per company (up to 4 companies), **comparison**, report |
| "TCS vs INFY focus on risk" | as above; the comparison also runs the risk agent per company and the table leads with risk measures |

Why risk pulls in the other agents: the Risk agent (Module 6) does not only measure volatility and drawdown, it evaluates the
*combined findings* of the technical, fundamental and news agents (disagreements between them, missing or outdated inputs,
research reliability). Without them it would have nothing to cross-check, so they run as **supporting** steps. In the report they are
collapsed under "Supporting analyses (used by risk)" as headline results, and the report is *Complete* only when the requested and
the supporting steps finished.

The **comparison agent** (`agents/comparison_agent.py`) reuses the Module 4 multi-stock snapshot (`technicals/comparison.compare_stocks`),
the Module 6 volatility and drawdown functions and the Module 5 fundamental metrics to build a side-by-side table from real outputs
only: price change, 20-day trend, RSI and MACD, technical signal, volatility vs the index, maximum drawdown, ROE, net margin,
debt-to-equity, revenue growth and P/E, plus plain notes such as "TCS was less volatile than Infosys (18% vs 24% a year)". There is no
winner and no advice. A company whose data fails is shown as unavailable and the others are still compared. The report header carries
the scope: "Full analysis", "Focus: risk" or "Comparison: TCS vs INFY".

- **validate** (`supervisor/validation.py`): valid / valid_with_gaps / invalid. Invalid counts as a failed attempt, gaps finish the step as *completed with gaps*.
- **errors** (`supervisor/errors.py`): timeouts, connection errors and rate limits are *transient* (retried); ticker not found or a source without news is *permanent* (no retry, step is *not available*).
- **report_gate**: the report is built when every required step is finished or permanently unavailable. Status *Complete*, or *Partial - unavailable: News & sentiment*. Nothing is invented for a missing part.
- **manual retry**: `POST /api/research/{id}/steps/{step}/retry` runs one failed step once more (beyond the limit) and rebuilds the report.

Demo mode: set `DEMO_FAULTS_ENABLED=true` in `backend/.env` and a request may include `"simulate": {"news": "fail_once" | "fail_always" | "incomplete"}`
(also `technical` and `fundamental`) to show retries, "not available" and gaps live. It is ignored when the switch is off.
`MAX_STEP_RETRIES` (default 2) and `RETRY_BACKOFF_SECONDS` (default 1, doubling) set the retry limits.

## API overview

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | Account and session |
| GET | `/api/auth/me` | Current user |
| GET/PUT | `/api/preferences` | Market, analysis period, experience level |
| GET/POST/DELETE | `/api/watchlist` | Saved stocks |
| GET | `/api/watchlist/sectors` | Sector and day % change of each saved stock (dashboard heatmap; a stock without data carries the reason) |
| GET | `/api/market/search?q=&market=` | Company / ticker search |
| GET | `/api/market/{ticker}/prices`, `/profile`, `/financials` | Market data with validation and sources |
| GET | `/api/market/{ticker}/technicals?market=&period=` | Indicators, conditions, trend-model label |
| GET | `/api/market/{ticker}/news?market=&limit=` | News and sentiment (agent output, not stored) |
| GET | `/api/market/{ticker}/risk?market=&period=` | Risk analysis (runs technical, fundamental, news and risk agents; not stored) |
| GET | `/api/sources?type=prices\|index\|profile\|financials\|news` | Your stored sources with the research task that used them |
| GET | `/api/market/compare?tickers=INFY,TCS&market=NSE&period=1Y` | Several stocks on one chart, each Rising / Stable / Dropping |
| GET | `/api/market/{ticker}/similar?market=&period=` | Same-sector companies to suggest below an analysis |
| GET | `/api/market/correlation?tickers=TCS,INFY&market=NSE&period=1Y` | Correlation of daily returns (risk heatmap); `TICKER:MARKET` for another market, a stock without prices is listed as unavailable |
| POST/GET/DELETE | `/api/research`, `/api/research/{id}` | Research tasks and history (POST takes `request_text` or the structured fields) |
| POST | `/api/research/parse` | Understand a request and preview the plan without running it |
| GET | `/api/research/{id}/steps` | The plan, the live status of every step and the automatic retry limit (`max_retries`); the agent map and the timeline read it |
| GET | `/api/research/{id}/report.pdf?variant=full\|simple` | PDF report download: the full report with cover and charts (default), or the simple summary |
| GET | `/api/research/{id}/report.md` | Markdown report download |
| GET | `/api/research/{id}/report.xlsx` | Excel export (11 sheets) |
| POST | `/api/research/{id}/steps/{step}/retry` | Run one failed or unavailable step again and rebuild the report |
| POST | `/api/research/{id}/execute` | Run the task inside this request and return its final status (used with `RUN_MODE=request`; a second call returns the finished task, 409 while another call runs it) |
| GET | `/api/evaluation/summary` | Evaluation of your newest 100 tasks: completion, timing, cost, citations, mismatches, link health |
| GET | `/api/evaluation/tasks/{id}` | The same for one of your tasks, with every correctness check (another user's task is a 404) |
| GET | `/api/evaluation/calculations` | Calculation accuracy card (from the notebook 03-05 result files) |
| POST | `/api/evaluation/links/check` | Optional live check of up to 50 source links (once per 10 minutes per user; results cached 24 h) |
| GET | `/api/health` | No sign-in: status, version, database ok |
| GET/POST/DELETE | `/api/history/searches` | Recently viewed stocks |
| GET/POST | `/api/history/comparisons`, DELETE `/api/history/comparisons/{id}` | Saved comparisons ("Compare again") |

Not investment advice. Indicators and model labels describe past data.
