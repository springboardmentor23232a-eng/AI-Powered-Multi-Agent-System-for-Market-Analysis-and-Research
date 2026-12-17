# StockIT

_Multi-Agent Stock Research Analyst_

A stock research platform where a team of AI agents collects market data, analyses a company's
financials and technical trends, and explains the results. Built with React, FastAPI, PostgreSQL,
LangGraph and scikit-learn.

**Status: Modules 1-6 complete.**

| Module | What it does | Machine learning |
|---|---|---|
| **1. Authentication & workspace** | Register/login (bcrypt + JWT in HTTP-only cookie, CSRF protection), research history, recently viewed stocks, saved comparisons with one-click "Compare again", watchlist, preferences (market, period, new trader / professional) | - |
| **2. Stock search & market data** | Search by name or ticker, OHLCV history, company profiles, financial statements (Yahoo Finance via `yfinance`), NSE/BSE/NASDAQ/NYSE, data validation, sources with timestamps and hashes | Notebook 1 cleans the Kaggle NIFTY-50 dataset |
| **3. Fundamental Analysis Agent** | Revenue & earnings, profitability, debt & stability, P/E, P/B, ROE and more, history, peer comparison (e.g. Infosys vs TCS, Wipro), missing/inconsistent data flags | Notebook 2: financial-stability classifier, **96.0%** test accuracy |
| **4. Technical Analysis Agent** | SMA, EMA, RSI, MACD, volatility, trend, predefined conditions, indicator charts, **multi-stock comparison chart** and **similar-companies suggestions** | Notebook 3: Rising / Stable / Dropping classifier, **94.3%** test accuracy |
| **5. News & Sentiment Agent** | Yahoo Finance news and **official press releases** (no API key; company-name search fallback when a ticker has little news): relevance filter and de-duplication, **positive / negative / neutral** sentiment with negation handling, event tags (earnings, acquisition, regulatory, dividend, management, deal, guidance), key figures (money, %, EPS, quarters), per-event summaries with a fixed *why it may matter to investors* line and source links, announcement analysis, **unconfirmed-language flags and conflicting-report detection**. Every item keeps its link and date; no news means "unavailable", never invented items. The report labels each part as Fact / Calculated / Automated interpretation. New **Data sources** page lists every stored source | Notebook 4: news sentiment, TF-IDF + Linear SVM, **78.2%** test accuracy (lexicon fallback: 70.5%) |
| **6. Risk Analysis Agent** | Rule-based (no LLM, Yahoo Finance only): **historical volatility** (20 / 60 / 252 days, downside deviation, 1-day VaR 95%, beta and "x times as volatile" vs NIFTY 50 or S&P 500), **maximum drawdown** with peak, trough and recovery dates plus the top 3 drawdowns, **financial risk checks** (debt, interest cover, liquidity, margins, free cash flow, rising debt, stability model) and **sector risks** (labelled background knowledge) with peer-relative checks, **conflict detection** between the technical, fundamental and news findings (it highlights the disagreement instead of ignoring it), **missing or outdated data** checks, **scenarios** (bull / base / bear ranges and stress tests from the stock's own history: *historical ranges, not forecasts*) and an **overall risk level and research reliability** from a transparent points table, with the uncertainty and limitations spelled out. Shown on the research page, the stock page, the report and the PDF | Notebook 5 validates the calculations against independent pandas / numpy (largest difference 4e-15) and backtests the scenario ranges (80.3% inside the 10-90% band, ideal 80%) and VaR (5.46% of days beyond VaR 95%, ideal 5%) |
| Dashboard | "Welcome to StockIT", agent overview, black / orange / beige theme, simple vs detailed view | - |
| 7-10 | Supervisor, reports, deployment | coming |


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
cd backend && pytest                                   # 231 tests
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
  risk/           volatility, drawdown, financial and sector risk, conflicts, data quality, scenarios, assessment (Module 6)
  workflow/       research task runner and Markdown report
backend/tests/    231 pytest tests (auth, access control, data checks, formulas vs pandas, models, endpoints)
notebooks/        01 data cleaning, 02 financial stability model, 03 trend model, 04 news sentiment model, 05 risk calculation validation
data/             README with dataset downloads; processed outputs from notebook 1
frontend/src/     React pages (dashboard, stock, compare, research) and components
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
| GET | `/api/market/{ticker}/news?market=&limit=` | News and sentiment (agent output, not stored) |
| GET | `/api/market/{ticker}/risk?market=&period=` | Risk analysis (runs technical, fundamental, news and risk agents; not stored) |
| GET | `/api/sources?type=prices\|index\|profile\|financials\|news` | Your stored sources with the research task that used them |
| GET | `/api/market/compare?tickers=INFY,TCS&market=NSE&period=1Y` | Several stocks on one chart, each Rising / Stable / Dropping |
| GET | `/api/market/{ticker}/similar?market=&period=` | Same-sector companies to suggest below an analysis |
| POST/GET/DELETE | `/api/research`, `/api/research/{id}` | Research tasks and history |
| GET | `/api/research/{id}/report.pdf` | PDF report download |
| GET | `/api/research/{id}/report.md` | Markdown report download |
| GET/POST/DELETE | `/api/history/searches` | Recently viewed stocks |
| GET/POST | `/api/history/comparisons`, DELETE `/api/history/comparisons/{id}` | Saved comparisons ("Compare again") |

Not investment advice. Indicators and model labels describe past data.
