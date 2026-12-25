# StockIT

_Multi-Agent Stock Research Analyst_

A stock research platform where a team of AI agents collects market data, analyses a company's
financials and technical trends, and explains the results. Built with React, FastAPI, PostgreSQL,
LangGraph and scikit-learn.

**Status: Modules 1-9 complete.**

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
| 10 | Deployment | coming |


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
cd backend && pytest                                   # 360 tests
```

Live data comes from Yahoo Finance (`yfinance`, no API key). For an offline demo with the Kaggle
NIFTY-50 data, run notebook 1 once and set `MARKET_DATA_PROVIDER=dataset` in `backend/.env`.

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
backend/tests/    360 pytest tests (auth, access control, data checks, formulas vs pandas, models, endpoints)
notebooks/        01 data cleaning, 02 financial stability model, 03 trend model, 04 news sentiment model, 05 risk calculation validation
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
| GET | `/api/market/search?q=&market=` | Company / ticker search |
| GET | `/api/market/{ticker}/prices`, `/profile`, `/financials` | Market data with validation and sources |
| GET | `/api/market/{ticker}/technicals?market=&period=` | Indicators, conditions, trend-model label |
| GET | `/api/market/{ticker}/news?market=&limit=` | News and sentiment (agent output, not stored) |
| GET | `/api/market/{ticker}/risk?market=&period=` | Risk analysis (runs technical, fundamental, news and risk agents; not stored) |
| GET | `/api/sources?type=prices\|index\|profile\|financials\|news` | Your stored sources with the research task that used them |
| GET | `/api/market/compare?tickers=INFY,TCS&market=NSE&period=1Y` | Several stocks on one chart, each Rising / Stable / Dropping |
| GET | `/api/market/{ticker}/similar?market=&period=` | Same-sector companies to suggest below an analysis |
| POST/GET/DELETE | `/api/research`, `/api/research/{id}` | Research tasks and history (POST takes `request_text` or the structured fields) |
| POST | `/api/research/parse` | Understand a request and preview the plan without running it |
| GET | `/api/research/{id}/steps` | The plan and the live status of every step |
| GET | `/api/research/{id}/report.pdf` | PDF report download |
| GET | `/api/research/{id}/report.md` | Markdown report download |
| GET | `/api/research/{id}/report.xlsx` | Excel export (11 sheets) |
| POST | `/api/research/{id}/steps/{step}/retry` | Run one failed or unavailable step again and rebuild the report |
| GET/POST/DELETE | `/api/history/searches` | Recently viewed stocks |
| GET/POST | `/api/history/comparisons`, DELETE `/api/history/comparisons/{id}` | Saved comparisons ("Compare again") |

Not investment advice. Indicators and model labels describe past data.
