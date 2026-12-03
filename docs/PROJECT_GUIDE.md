# Project Guide - Multi-Agent Stock Research Analyst (Modules 1-4)

This guide has three parts:

1. **Getting it running** - step by step, from a fresh computer.
2. **Working on it** - daily workflow, Git branches, tests, notebooks, and how to add the next modules.
3. **How it was built** - the approach, key decisions and evidence for each module, plus questions you are likely to be asked in a review.

---

## Part 1 - Getting it running

### 1.1 Install the tools (once)

| Tool | Version | Check with |
|---|---|---|
| Python | 3.11 or newer | `python --version` |
| Node.js | 20 or newer | `node --version` |
| Git | any recent | `git --version` |
| PostgreSQL *(optional)* | 14+ | or use Docker, or SQLite for local work |
| VS Code | - | recommended editor |

### 1.2 Get the code onto GitHub

The project is a Git repository with the branch **`modules-1-4`** containing all the work.

1. On GitHub (account BHAVNAJAY), create a new **empty** repository called `multi-agent-stock-research-analyst` (no README, no .gitignore).
2. Unzip the project and open a terminal inside the folder, then:

```bash
git remote add origin https://github.com/BHAVNAJAY/multi-agent-stock-research-analyst.git
git push -u origin main
git push -u origin modules-1-4
```

3. On GitHub, open a **Pull Request** from `modules-1-4` into `main` when you want to merge.

### 1.3 Backend

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate        Mac/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env                       # Mac/Linux: cp .env.example .env
```

Edit `backend/.env`:

- `JWT_SECRET_KEY` - generate one: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
- `DATABASE_URL` - for a quick start use `sqlite:///./dev.db`. For PostgreSQL run `docker compose up -d db` from the project root and keep the default.
- `MARKET_DATA_PROVIDER` - `yfinance` for live Yahoo Finance data (no key needed), or `dataset` for the offline NIFTY-50 data (see 1.5).

Start it:

```bash
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs - you should see all API endpoints.

### 1.4 Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, register, sign in. The frontend forwards `/api` to the backend automatically.

### 1.5 Datasets and notebooks (machine learning)

1. Download from Kaggle and unzip into `data/raw/` exactly as described in [`data/README.md`](../data/README.md):
   - NIFTY-50 Stock Market Data -> `data/raw/nifty50/`
   - Company Bankruptcy Prediction -> `data/raw/bankruptcy/data.csv`
2. Install notebook tools: `pip install -r notebooks/requirements.txt`
3. Start Jupyter from the project root: `jupyter notebook` and run, in order:
   - `notebooks/01_data_cleaning.ipynb` (about 1 minute)
   - `notebooks/02_financial_stability_model.ipynb` (about 3 minutes)
   - `notebooks/03_trend_model.ipynb` (about 3 minutes)

The trained models are **already included** in `backend/app/ml/models/`, so the app works without re-running the notebooks. Re-run them to reproduce the results or after changing features.

### 1.6 Check it works with real data

```bash
cd backend
python -m scripts.check_provider INFY NSE --agent
```

This fetches Infosys from Yahoo Finance, validates it and runs the Fundamental Analysis Agent. If Yahoo blocks or rate-limits you, wait a few minutes; the app caches results for 15 minutes.

---

## Part 2 - Working on it

### 2.1 Git workflow

| Branch | Purpose |
|---|---|
| `main` | Stable, reviewed code |
| `modules-1-4` | Modules 1-4 (this delivery) |
| `module-5-news` etc. | One branch per new module |

Typical cycle:

```bash
git checkout modules-1-4
git checkout -b module-5-news          # new branch for new work
# ... edit code ...
cd backend && pytest                   # all tests must pass
git add -A
git commit -m "Module 5: news retrieval and sentiment"
git push -u origin module-5-news       # then open a Pull Request on GitHub
```

Never commit `backend/.env` (it holds your secret key) or the Kaggle data - both are in `.gitignore`.

### 2.2 Running the tests

```bash
cd backend
pytest              # 101 tests, about 15 seconds, no internet or API keys needed
pytest -k ml        # only tests whose name contains "ml"
pytest -x -q        # stop at first failure, quiet output
```

The tests use a fake data provider (`tests/fakes.py`), so they never call Yahoo Finance.

| Test file | What it proves |
|---|---|
| `test_auth.py` | Hashing, login, cookie flags, JWT expiry/tampering, CSRF |
| `test_workspace.py` | Preferences, watchlist, research history, users can't see each other's data |
| `test_market_data.py` | Ticker formats per market, data validation, endpoints |
| `test_fundamentals.py` | Every ratio formula vs hand calculation, peer comparison, agent with/without LLM |
| `test_indicators.py` | SMA, EMA, RSI, MACD, volatility vs independent pandas/numpy calculations |
| `test_technical_agent.py` | Warm-up, conditions, overall signal rules, agent behaviour |
| `test_ml.py` | Both models meet the accuracy targets and give sensible answers |
| `test_comparison.py` | Multi-stock chart, similar companies, offline dataset provider, experience level |
| `test_history.py` | Recently viewed stocks and saved comparisons: de-duplication, ordering, privacy, UTC timestamps |

### 2.3 Where things live

```
backend/app/
  main.py                  app start-up, routers
  config.py                settings from .env
  models.py                database tables
  routers/                 API endpoints (one file per area)
  market_data/             data providers + validation          (Module 2)
  fundamentals/            ratio formulas + metrics             (Module 3)
  technicals/              indicators + conditions + comparison (Module 4)
  ml/                      features.py, registry.py, models/    (notebooks' output)
  agents/                  LangGraph agents                     (Modules 3, 4; later 5-7)
  workflow/                research runner + report builder     (later Module 7-8)
frontend/src/
  pages/                   Dashboard, StockPage, ComparePage, ResearchPage, AuthPages
  components/              charts, badges, similar companies, glossary, UI pieces
```

### 2.4 Rules the code follows (keep them when extending)

1. **Numbers come from tested Python functions, never from an LLM.** An LLM (optional) may only explain numbers it is given, and a grounding check flags any number it invents.
2. **Every data point records its source and retrieval time** (`SourceInfo`, stored in `source_documents` with a SHA-256 hash).
3. **Missing or inconsistent data is reported, not guessed.** Each agent returns a list of data issues that ends up in the report's "limitations" section.
4. **The user is always identified from the JWT**, never from an ID sent by the browser.
5. **The same feature code is used for training and for the live app** (`app/ml/features.py`).

### 2.5 Adding the next module (example: Module 5, News & Sentiment Agent)

1. `backend/app/agents/news_agent.py` - a LangGraph agent like `technical_agent.py`: fetch -> analyse -> interpret -> finalize, returning a Pydantic output with `sources`.
2. Add a step in `backend/app/workflow/research_runner.py` (copy the technical-analysis step) and a section in `workflow/report.py`.
3. Tests in `backend/tests/test_news_agent.py` with fake news data.
4. A section in `frontend/src/pages/ResearchPage.jsx` and switch the "News & Sentiment" card on the dashboard to active (`AGENTS` list in `Dashboard.jsx`).
5. Run `pytest`, commit on a new branch, push, open a Pull Request.

### 2.6 Changing the look

Theme colours are defined once in `frontend/src/index.css` (`ink` = blacks, `beige` = text, Tailwind `orange` = accent) and chart colours in `frontend/src/components/plotly.js`.

---

## Part 3 - How it was built

### Architecture

```
React (Vite, Tailwind, Plotly)  --/api-->  FastAPI
                                             |-- Auth & workspace (JWT cookie, CSRF)
                                             |-- Market data providers: yfinance (live) | NIFTY-50 dataset (offline)
                                             |-- Research runner
                                             |     |-- market data + validation
                                             |     |-- Technical Analysis Agent (LangGraph) -- trend model
                                             |     |-- Fundamental Analysis Agent (LangGraph) -- stability model
                                             |     '-- Markdown report (sources, limitations)
                                             '-- PostgreSQL (users, preferences, saved_stocks, research_tasks,
                                                            agent_results, source_documents, research_reports)
Jupyter notebooks -> trained models (joblib) -> loaded by app/ml/registry.py
```

### Module 1 - Authentication and research workspace

**Approach**
- Passwords are hashed with **bcrypt** (salted, slow by design). Registration rejects duplicate emails, weak passwords and mismatched confirmation.
- Login issues a **JWT containing only the user ID and expiry**, stored in an **HTTP-only cookie** so JavaScript (and therefore an XSS attack) can't read it. Because browsers send cookies automatically, data-changing requests must also send a **CSRF token** (double-submit pattern).
- Every protected endpoint gets the user from the verified token. Requests for another user's records return **404**, so record IDs can't even be probed.
- Research tasks move through **Pending -> Processing -> Completed / Failed** and are listed per user. Opened stocks (**Recently viewed**) and comparisons (**Recent comparisons**, with a *Compare again* button) are saved per user too; reopening the same stocks updates the existing entry instead of duplicating it.
- All timestamps are stored and returned in UTC, so each browser shows them in its own local time. Watchlist entries are unique per user, ticker and market. Preferences hold market, analysis period and **experience level** (new trader / professional), which switches the UI between plain-language and detailed views.

**Evidence:** `test_auth.py` and `test_workspace.py` (expired and forged tokens rejected, CSRF enforced, cross-user access blocked).

### Module 2 - Stock search and market data collection

**Approach**
- A **provider interface** hides where data comes from. Two implementations:
  - `yfinance` (Yahoo Finance) for live data - no API key; NSE symbols get `.NS`, BSE `.BO`.
  - the cleaned **Kaggle NIFTY-50 dataset** for offline demos and model training.
- Every response carries a **source record** (provider, URL, retrieval time, content hash), saved with each research task.
- `validate_price_history` checks **missing values, duplicate dates, out-of-order dates, high < low, open/close outside the day's range, non-positive prices, negative volume, gaps, and coverage** of the requested period. Bad rows are removed and every finding is reported.

**Notebook 1 - cleaning the Kaggle data** (`01_data_cleaning.ipynb`)

| Problem found | What was done |
|---|---|
| `Trades` (49% missing), `Deliverable Volume` (7% missing) | Dropped - not part of OHLCV |
| 15 companies changed ticker (e.g. INFOSYSTCH -> INFY) | Merged into one history under the latest symbol |
| 468-day hole in 4 stocks (2000-2001) | Kept only data after the gap (216 rows removed) |
| **89 stock splits / bonus issues** looked like 50-95% crashes | Detected from the opening-price ratio and back-adjusted |
| 5 remaining one-day moves over 25% | Listed for manual review (e.g. COVID crash 23 Mar 2020 is real) |
| Validation with the app's own Module 2 checks | 0 rows rejected |

Result: 49 stocks, 234,976 clean daily rows, 2000-2021, plus a quality report and source record.

### Module 3 - Fundamental Analysis Agent

**Approach**
- Provider line items (which differ between companies) are mapped to standard fields, one row per fiscal year.
- Ratios are **pure, unit-tested Python functions**: gross/operating/net margin, ROE, ROA, debt-to-equity, current ratio, interest coverage, free cash flow, EPS, book value per share, P/E, P/B, growth and CAGR. They return "not available" instead of misleading numbers (e.g. no P/E for negative earnings).
- **Peer comparison**: same-sector companies (e.g. Infosys -> TCS, Wipro, HCL Tech, Tech Mahindra) with their median ratios and whether the company is above, below or in line.
- **Inconsistent information is flagged**: missing items, stale statements, net income above revenue, assets not equal to liabilities + equity, EPS mismatch, currency mismatch (ADRs).
- The agent is a **LangGraph** graph: fetch -> compute metrics -> compare peers -> interpret -> finalize.

**Notebook 2 - financial stability model** (`02_financial_stability_model.ipynb`)

- Dataset: 6,819 Taiwanese companies, 95 ratios, 3.2% went bankrupt.
- **Data quality:** 13 ratio columns contained impossible values (> 1, up to 9.9 billion) - replaced with training medians.
- **Key discovery:** the dataset's "Debt ratio %" had been rescaled by its publisher (median 11%, unrealistic). The `Liability-Assets Flag` (liabilities > assets, i.e. a true debt ratio of 1.0) switches at 0.30, so the real ratio = stored value x 3.33 (median 37%). Undoing this lets the model use **real balance-sheet ratios** the app computes for any company.
- Six deployable features: debt ratio, current assets / assets, quick assets / assets, cash / assets, current liabilities / assets, fixed assets / assets.
- Five algorithms + ensemble, 5-fold cross-validation, decision threshold tuned for F1, 20% held-out test set.

| Model (6 ratios) | Test accuracy |
|---|---|
| KNN | 93.3% |
| Decision Tree | 95.8% |
| Random Forest | 94.1% |
| Gradient Boosting | 95.6% |
| Logistic Regression | 93.8% |
| **Ensemble (deployed)** | **96.0%** (ROC-AUC 0.86) |

Benchmark with all 95 ratios: best F1 from Gradient Boosting - 96.1% accuracy, 72.7% recall, ROC-AUC 0.95.

### Module 4 - Technical Analysis Agent

**Approach**
- Indicators are pure Python functions: **SMA, EMA, RSI (Wilder), MACD (12/26/9), annualised volatility**, trend line (log-linear fit with R²), maximum drawdown. Each is checked against an **independent pandas/numpy calculation** in `test_indicators.py`.
- **Warm-up:** a 200-day SMA needs 200 days before the window starts, so the agent fetches a longer history and reports only the requested window.
- **17 predefined conditions** (price above/below SMA-50/200, golden/death cross, RSI overbought/oversold, MACD crosses, near 52-week high/low, high volatility, steady up/downtrend). A fixed rule turns them into **upward / downward / mixed**, as the document's example describes.
- **Charts:** candlesticks with SMA/EMA overlays, RSI, MACD and volatility panels.
- **Multi-stock comparison** (the mentor's sketch): several stocks on one chart, each rebased to 100 so different prices compare fairly, each tagged **Rising / Stable / Dropping** by the trend model.
- **Similar companies** appear under every analysis with a sparkline, % change and trend tag, and a "Compare all" button.

**Notebook 3 - trend model** (`03_trend_model.ipynb`)

- Label: the trend of the **last 20 trading days** - rising if a fitted line gained more than 3%, dropping if it lost more than 3%, stable otherwise.
- 12 indicator features computed with the same code as the live agent.
- **Out-of-time split:** train 2000-2016 (180,096 rows), test 2017-2021 (51,499 rows), with a 20-day gap so no label window overlaps.

| Model | Test accuracy |
|---|---|
| KNN | 85.9% |
| Decision Tree | 86.3% |
| Random Forest | 89.5% |
| Gradient Boosting | 93.8% |
| **Logistic Regression (deployed)** | **94.3%** |
| Ensemble | 94.0% |

Per-stock accuracy ranges from 92.6% to 95.6% and every test year is above 93.8%. Errors are almost only between neighbouring classes (stable vs rising/dropping); rising is never mistaken for dropping.

**Honesty check:** the same features predict the *next* 20 days with only 38% accuracy (always guessing the most common class: 40%). So the label describes the recent trend and is never presented as a forecast - consistent with the document: *"Technical indicators ... should not be treated as guaranteed predictions."*

### Dashboard and user experience

- "Welcome to the Multi-Agent Platform" page with the agents and their status, quick searches and sector comparisons.
- **Black, orange and beige** theme across every page and chart.
- **Simple vs Detailed** toggle on every analysis page, defaulting to the user's experience level. Simple shows plain-language explanations and a glossary; Detailed shows every indicator, condition and table.

### Evaluation summary

| Metric (from the document) | Evidence |
|---|---|
| Calculation accuracy | Every ratio and indicator tested against hand or independent pandas calculations |
| Citation coverage / correctness | Every data point stored with source URL, retrieval time and hash; listed in each report; grounding check on any LLM text |
| Agent completion / error recovery | Failed data sources, missing statements, model or LLM errors are recorded and the task still completes with limitations listed |
| Report completeness | Report sections: overview, price data, technical, fundamental, limitations, sources |
| ML accuracy targets | Every algorithm >= 85%, deployed models 94.3% and 96.0% |

### Questions you may be asked

**Why is the stability model's accuracy so high if bankruptcy is hard to predict?**
Because 97% of companies don't go bankrupt, accuracy is easy to inflate. That's why the notebook also reports balanced accuracy, recall, F1 and ROC-AUC, and tunes the threshold for F1 - the ROC-AUC of 0.86 shows the model genuinely ranks risky companies higher.

**Is the trend model predicting the stock price?**
No. It recognises the trend of the last month from indicators. Notebook 3 shows forecasting with the same features is no better than guessing.

**Why a time-based split instead of a random one?**
Neighbouring days are almost identical. A random split would put near-copies of test days into training and inflate accuracy.

**Why does Infosys show "+26% over 6 months" and "Dropping" at the same time?**
The percentage covers the whole period; the label covers only the last 20 trading days. Both are labelled on screen.

**Where does the data come from?**
Live: Yahoo Finance via the `yfinance` library (no key). Training and offline demo: the Kaggle NIFTY-50 and Company Bankruptcy Prediction datasets, cleaned in notebooks 1 and 2.

**What happens if Yahoo Finance fails?**
The error is recorded on the task, other steps still run where possible, and the report lists the limitation. For demos, `MARKET_DATA_PROVIDER=dataset` works fully offline.

**How is the password stored?**
As a bcrypt hash only; the plain password is never stored or logged.
