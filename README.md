# Multi-Agent Stock Research Analyst

A stock research platform where a team of AI agents collects market data, analyses a company's
financials and technical trends, and explains the results. Built with React, FastAPI, PostgreSQL,
LangGraph and scikit-learn.

**Status: Modules 1-4 complete** (branch `modules-1-4`).

| Module | What it does | Machine learning |
|---|---|---|
| **1. Authentication & workspace** | Register/login (bcrypt + JWT in HTTP-only cookie, CSRF protection), research history, recently viewed stocks, saved comparisons with one-click "Compare again", watchlist, preferences (market, period, new trader / professional) | - |
| **2. Stock search & market data** | Search by name or ticker, OHLCV history, company profiles, financial statements (Yahoo Finance via `yfinance`), NSE/BSE/NASDAQ/NYSE, data validation, sources with timestamps and hashes | Notebook 1 cleans the Kaggle NIFTY-50 dataset |
| **3. Fundamental Analysis Agent** | Revenue & earnings, profitability, debt & stability, P/E, P/B, ROE and more, history, peer comparison (e.g. Infosys vs TCS, Wipro), missing/inconsistent data flags | Notebook 2: financial-stability classifier, **96.0%** test accuracy |
| **4. Technical Analysis Agent** | SMA, EMA, RSI, MACD, volatility, trend, predefined conditions, indicator charts, **multi-stock comparison chart** and **similar-companies suggestions** | Notebook 3: Rising / Stable / Dropping classifier, **94.3%** test accuracy |
| Dashboard | "Welcome to the Multi-Agent Platform", agent overview, black / orange / beige theme, simple vs detailed view | - |
| 5-10 | News, risk, supervisor, reports, deployment | coming |

Full guide - setup, daily workflow, and how every module was built: **[docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md)**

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
cd backend && pytest                                   # 101 tests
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
  routers/        auth, preferences, watchlist, market (search, prices, technicals, compare, similar), research
  market_data/    provider interface, yfinance provider, NIFTY-50 dataset provider, markets, validation
  fundamentals/   ratio formulas, statement mapping, metrics, peer groups
  technicals/     indicators (SMA/EMA/RSI/MACD/volatility), analysis + conditions, multi-stock comparison
  ml/             shared feature code, model registry, trained models (models/*.joblib + *.json)
  agents/         Fundamental and Technical Analysis Agents (LangGraph), optional LLM wrapper, grounding check
  workflow/       research task runner and Markdown report
backend/tests/    97 pytest tests (auth, access control, data checks, formulas vs pandas, models, endpoints)
notebooks/        01 data cleaning, 02 financial stability model, 03 trend model
data/             README with dataset downloads; processed outputs from notebook 1
frontend/src/     React pages (dashboard, stock, compare, research) and components
docs/             PROJECT_GUIDE.md
```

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
| GET | `/api/market/compare?tickers=INFY,TCS&market=NSE&period=1Y` | Several stocks on one chart, each Rising / Stable / Dropping |
| GET | `/api/market/{ticker}/similar?market=&period=` | Same-sector companies to suggest below an analysis |
| POST/GET/DELETE | `/api/research`, `/api/research/{id}` | Research tasks and history |
| GET | `/api/research/{id}/report.md` | Markdown report download |
| GET/POST/DELETE | `/api/history/searches` | Recently viewed stocks |
| GET/POST | `/api/history/comparisons`, DELETE `/api/history/comparisons/{id}` | Saved comparisons ("Compare again") |

Not investment advice. Indicators and model labels describe past data.
