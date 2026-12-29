<h1 align="center">ORIONNEX</h1>

<p align="center">
  Multi-agent stock research system<br>
  <sub>Accounts and workspace | Market data collection | Fundamental analysis</sub>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React-18-20232A?logo=react&logoColor=61DAFB">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white">
  <img alt="License" src="https://img.shields.io/badge/License-MIT-lightgrey">
</p>

<p align="center">
  <img src="docs/screenshots/home.png" alt="ORIONNEX home page" width="100%">
</p>

<p align="center">
  <a href="#overview">Overview</a> |
  <a href="#screenshots">Screenshots</a> |
  <a href="#architecture">Architecture</a> |
  <a href="#getting-started">Getting started</a> |
  <a href="#api">API</a> |
  <a href="#security">Security</a> |
  <a href="#troubleshooting">Troubleshooting</a>
</p>

## Overview

ORIONNEX is a multi-agent stock research system. This repository currently contains three modules that the later analysis modules build on.

**Module 1: accounts and research workspace**

- Registration and login with JWT authentication
- A protected dashboard, available only to signed-in users
- A per-user watchlist, searched through Yahoo Finance (`yfinance`)
- Per-user preferences for market (NSE, BSE, NASDAQ, NYSE) and analysis period (1 month to 5 years)
- A per-user research history recording market, period, date and status for each task

**Module 2: stock search and market data collection**

- Company search by name or ticker for the selected market
- Historical daily prices as OHLCV (open, high, low, close, volume)
- Company profile and financial statements (income statement, balance sheet, cash flow) where the source has them
- The data source and retrieval time recorded for every collection
- Validation and cleaning of missing values, duplicate dates and inconsistent prices, with a report of what was found
- Support for NSE, BSE, NASDAQ and NYSE

**Module 3: fundamental analysis agent**

- Takes a company, retrieves its financial statements through the market data module, and explains the result in plain language
- Revenue and earnings analysis, profitability analysis, and debt and financial stability analysis
- P/E, P/B and ROE, plus other ratios, calculated only when the required figures are available
- Comparison with the company's own history, and with peers where comparable data is available
- Detection of missing or inconsistent figures in the statements
- Machine learning models (XGBoost and Random Forest) give a second view, and a rule-based validator checks them
- Runs from its own **Fundamental analysis** page in the dashboard

> [!NOTE]
> New research tasks are stored with the status `Pending`. The agents that process tasks and produce reports are outside this module. They will update the status and report columns that already exist in the database.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/register.png" alt="Registration"><br><sub>Registration with live password checks</sub></td>
    <td width="50%"><img src="docs/screenshots/overview.png" alt="Dashboard overview"><br><sub>Dashboard overview</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/watchlist.png" alt="Watchlist"><br><sub>Watchlist with yfinance search</sub></td>
    <td width="50%"><img src="docs/screenshots/research.png" alt="Research history"><br><sub>Research history</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/preferences.png" alt="Preferences"><br><sub>Market and analysis period preferences</sub></td>
    <td width="50%"><img src="docs/screenshots/market-data.png" alt="Market data collection"><br><sub>Collecting market data</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/market-detail.png" alt="Collected data"><br><sub>Collected prices with source and retrieval time</sub></td>
    <td width="50%"><img src="docs/screenshots/data-quality.png" alt="Data quality report"><br><sub>Data quality report</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/fundamental.png" alt="Fundamental analysis page"><br><sub>Fundamental analysis page</sub></td>
    <td width="50%"><img src="docs/screenshots/fundamental-summary.png" alt="Analysis summary"><br><sub>Analysis summary</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/fundamental-peers.png" alt="Peer comparison"><br><sub>Peer comparison</sub></td>
    <td width="50%"><img src="docs/screenshots/fundamental-issues.png" alt="Missing figures found"><br><sub>Missing or inconsistent figures</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/ai-model.png" alt="AI model tab"><br><sub>XGBoost and Random Forest, checked by rules</sub></td>
    <td width="50%"></td>
  </tr>
</table>



## Architecture

```mermaid
flowchart LR
    B["Browser<br/>React + Vite"] -->|"/api"| A["FastAPI"]
    A --> P[("PostgreSQL")]
    A -->|"search"| Y["yfinance<br/>Yahoo Finance"]
    A -->|"market data"| D{"DATA_SOURCE"}
    D --> S["Kaggle dataset"]
    D --> Y
```

The frontend talks only to the FastAPI backend. The backend stores accounts, preferences, watchlists, research tasks and collected market data in PostgreSQL. Company search goes to yfinance. Market data collection reads from the source chosen by `DATA_SOURCE`, which is the downloaded Kaggle dataset by default.

### Stack

| Area | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS, React Router |
| Backend | FastAPI, SQLAlchemy 2, Pydantic |
| Database | PostgreSQL |
| Authentication | PyJWT, bcrypt |
| Market data | yfinance |

### Repository layout

```
backend/
  app/
    main.py          application entry point
    config.py        environment configuration
    database.py      engine and session
    models.py        users, user_preferences, saved_stocks, research_tasks
    schemas.py       request and response models
    security.py      password hashing and token handling
    deps.py          current-user and CSRF dependencies
    market.py        yfinance search and ticker validation
    fundamental/     fundamental analysis agent (module 3)
      metrics.py     ratios from the statements
      checks.py      missing and inconsistent figures
      agent.py       explanation, signals and peer comparison
      service.py     runs the agent and finds peers
    ml/              XGBoost and Random Forest models and their rule-based validator
      features.py    the inputs, shared by training and live analysis

      training.py    trains, evaluates, saves and loads the models
      predict.py     scores a company; retrains automatically if the saved models cannot load
      rules.py       the rule-based validation
    marketdata/      data collection (module 2)
      providers/     Kaggle dataset, yfinance and test-data sources
      validation.py  checks and cleaning for OHLCV data
      collector.py   retrieves, validates and stores a collection
    routers/         auth, preferences, watchlist, research, marketdata, fundamental
  models/            the trained XGBoost and Random Forest files and their model card
  data/ml/           custom training dataset
  data/kaggle/       put the downloaded Kaggle files here (see its README)
  tests/fixtures/    synthetic fixtures used only by the automated tests (never by the app)
  scripts/           generate_training_data.py, build_training_data.py, train_models.py,
                     check_kaggle_data.py
  tests/             automated tests
  init_db.py         creates the database and tables
  schema.sql         the same schema as plain SQL
  requirements.txt
  requirements-dev.txt
  .env.example
frontend/            React application
docs/screenshots/    images used in this README
```

## Getting started

### Requirements

- Python 3.10 or later
- Node.js 18 or later
- PostgreSQL 14 or later
- Internet access, since search and price checks go through Yahoo Finance

### 1. Clone

```
git clone https://github.com/springboardmentor23232a-eng/AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research.git
cd AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research
git checkout Pavithra-S
```

### 2. Backend

```
cd backend
pip install -r requirements.txt
```

Copy `.env.example` to `.env` (`copy` on Windows, `cp` elsewhere) and set the values for your machine:

```
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASSWORD=<your PostgreSQL password>
DB_NAME=stock_research
SECRET_KEY=<a long random string>
ACCESS_TOKEN_EXPIRE_MINUTES=60
COOKIE_SECURE=false
DATA_SOURCE=kaggle
```

| Variable | Purpose |
|---|---|
| `DB_PASSWORD` | PostgreSQL password. It may contain any characters. |
| `SECRET_KEY` | Signs session tokens. Keep it private. |
| `COOKIE_SECURE` | `false` for local HTTP, `true` for any HTTPS deployment. |
| `DATA_SOURCE` | `yfinance` (default) collects live Yahoo Finance data for every agent. `kaggle` reads the downloaded 2010-2016 dataset for offline work. |
| `DATABASE_URL` | Optional. A complete URL can be set instead of the `DB_*` values. |

> [!IMPORTANT]
> Do not commit `.env`. It holds the database password and the signing key, and is excluded through `.gitignore`.

With PostgreSQL running, create the database and tables:

```
python init_db.py
```

Successful output ends with `Tables ready:` followed by the table names (users, user_preferences, saved_stocks, research_tasks, data_collections, price_bars, fundamental_analyses).

### 3. Frontend

```
cd frontend
npm install
```

### 4. Run

Start the backend from `backend/`:

```
python -m uvicorn app.main:app --reload
```

The API listens on http://localhost:8000, with interactive documentation at http://localhost:8000/docs.

In a second terminal, start the frontend from `frontend/`:

```
npm run dev
```

Open http://localhost:5173. The development server proxies `/api` to port 8000, so both processes need to be running.

### 5. Verify

1. Register an account, then log in.
2. Search for a company (for example `tcs` with BSE selected) and add it to the watchlist.
3. Change the market or period under Preferences and save.
4. Start research from a saved stock and confirm a `Pending` entry appears in the history.
5. Open Market data, pick `AAPL` (NASDAQ) and select Collect. Check the prices, profile and financials, then the Data quality tab.
6. Open Fundamental analysis, run `AAPL`, then run `MSFT` and run `AAPL` again. Both are in the Information Technology sector, so the second run compares them on the Peers tab.
7. Register a second account and confirm it sees none of the first account's data.

Stored records can be inspected with `psql` or pgAdmin, for example `SELECT user_id, email FROM users;`.

## Market data collection

Open **Market data** in the dashboard, choose a ticker and select **Collect**. The backend retrieves the data from the active source, validates and cleans it, and stores one collection for your account. Each collection keeps the cleaned daily prices, the company profile and financial statements when available, the name of the source, the exact retrieval time, and the validation report. The period comes from your saved preferences.

### Validation

Checks run in this order. Each runs on the rows left by the previous check, so a row is counted under the first problem found in it.

| Check | Rule | Action |
|---|---|---|
| Invalid dates | The date cannot be read | Row removed |
| Missing price values | Open, high, low or close is empty | Row removed |
| Duplicate dates | The same date appears more than once | Last row kept |
| Non-positive values | A price of zero or less, or a negative volume | Row removed |
| Inconsistent OHLC | High is below low, or open or close lies outside the high-low range | Row removed |
| Missing volume | Volume is empty | Filled with 0 |

The cleaned data has one row per trading date in date order. The report lists how many rows each check affected and example dates.

### Data sources

`DATA_SOURCE=kaggle` is the default. It reads the Kaggle dataset [New York Stock Exchange](https://www.kaggle.com/datasets/dgawlik/nyse) (`dgawlik/nyse`): S&P 500 companies with daily split-adjusted prices from 2010 to 2016, annual statements from SEC 10-K filings for 2012 to 2016, and GICS sectors used for peer comparison. The three files, `prices-split-adjusted.csv`, `securities.csv` and `fundamentals.csv`, go in `backend/data/kaggle/`. They are excluded from Git because the data belongs to its Kaggle author and the prices file is 53 MB, so anyone cloning the repository downloads them as described in the README in that folder. Run `python scripts/check_kaggle_data.py` from `backend/` to confirm they load.

What the real data looks like (checked by running every company through the pipeline): the prices have no missing values, duplicate dates or inconsistent rows, so validation reports nothing for them. The statements are messier. 58 of the 505 companies have prices but no statements, and about a quarter of the companies that do have them lack earnings per share in the latest year, so their P/E and P/B are left out. Some companies report gross profit that does not equal revenue less cost of revenue, and a few have negative equity. The agent reports all of these on the Data issues tab.

Limits of this dataset: it covers US companies only, so NSE and BSE tickers are reported as not found. It does not say whether a company trades on NYSE or NASDAQ, so a US ticker is accepted under either market. Periods are counted back from the end of the data (December 2016), so a 1 year analysis covers 2016. Statements are annual, and where the dataset lacks a figure (for example free cash flow) the page leaves it out. The validation runs on the real rows, so the issues it reports are whatever the dataset contains.

`DATA_SOURCE=yfinance` collects live data from Yahoo Finance. Company search in the watchlist always uses yfinance, so a searched company may not exist in the Kaggle dataset, in which case the collection says so.

The application never uses synthetic data. A small synthetic provider with planted defects lives in `backend/tests/` so the automated tests do not depend on the network.


## Tests

The tests run only against synthetic fixtures in `backend/tests/fixtures` and a temporary database, never the network or your own data.

```
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

They cover each validation check, the defects planted in the test fixtures, the test provider, the ratio calculations against hand-worked figures, the feature extraction, the training and prediction of both models, every rule of the validator, each missing and inconsistent figure check, peer comparison, and the collection and analysis APIs, including login, CSRF and separation between users.

## Fundamental analysis

Open **Fundamental analysis**, choose a ticker and select **Run analysis**. The agent collects the company's data if needed (it appears under Market data too), then works out the figures below from the latest fiscal year and the trend across the years available. Each run is saved with the figures, the written explanation and the data it used. An analysis can also be started from a collection with **Run fundamental analysis** on the Market data page.

| Area | What it calculates |
|---|---|
| Revenue and earnings | Revenue and net income, year-on-year growth, compound annual growth over the years available |
| Profitability | Gross, operating and net margin, return on equity, return on assets |
| Debt and stability | Debt to equity, net debt or net cash, interest cover, current ratio, free cash flow |
| Valuation | P/E from earnings per share, and P/B from book value per share. The share count is estimated as net income divided by earnings per share. |
| History | Every ratio for every fiscal year, with the trend over the period |
| Peers | The same figures for other companies in the same sector that you have collected data for, with the peer median and whether the company is above, below or in line |

A figure is left out, and the reason given, when the data it needs is missing or not meaningful, for example P/E when earnings are negative or earnings per share is missing.

**Missing and inconsistent figures.** The agent reports a core line item that is missing, fewer than two fiscal years, a missing statement or profile, gross profit that does not equal revenue less cost of revenue, a balance sheet where assets differ from liabilities plus equity by more than 2%, free cash flow that does not match cash flow less capital expenditure, earnings per share whose sign disagrees with net income, and very large year-on-year swings or negative equity as notes.

**Peers.** Peers are the companies in the same sector (taken from the profile) that your account has already collected data for. The same company listed on another exchange is not counted as a peer. When there are none, the page lists same-sector companies from the active data source that you could collect.

**How the explanation is written.** The text is produced by fixed rules over the calculated figures. It is not generated by a language model. Words such as high, moderate or low use fixed thresholds that are not adjusted for the company's sector. For example, net margin below 5% is described as thin and debt to equity above 1.5 as high. The analysis describes reported figures and does not recommend buying or selling.

The synthetic test fixtures in `backend/tests/fixtures/sample` include planted defects in some statements; they are used only by the tests.

## AI models and validation

The agent combines two views of a company. The rule-based analysis above explains the reported figures. Two machine learning models, **XGBoost** and **Random Forest**, then score the same figures, and a **rule-based validator** decides how far that score can be trusted.

**What the models predict.** Whether a company with these figures has above-median profitability (net margin) in the next fiscal year. It is not a price forecast.

**What they are trained on.** Real data: the Kaggle New York Stock Exchange dataset (S&P 500 statements and prices, 2012 to 2016). The label is whether a company's profit margin the next fiscal year is above the median company's; accuracy is measured on a later, unseen fiscal year and shown next to a 50% baseline. Retrain with `python scripts/setup_models.py`.

**The rule-based validator.** Every score goes through six checks, and the page lists each result.

| Check | Fails when |
|---|---|
| Inputs are present | More than 3 of the 14 inputs are missing |
| Inputs are within the training range | More than 3 inputs fall outside the 1st to 99th percentile of the training data |
| XGBoost and Random Forest agree | The two scores differ by more than 20 points |
| Earnings are positive | P/E is unavailable because earnings are not positive |
| Statements are complete and consistent | The agent found missing or inconsistent figures |
| Consistent with the rule-based analysis | The models read favourable (55% or more) and the rules unfavourable, or the reverse |

The result is **Validated** (all checks pass, and neutral against favourable is allowed), **Low confidence** (some check failed) or **Conflict** (the models and the rules point in opposite directions, so the score should not be relied on). With fewer than 4 inputs the score is withheld. The models are never trusted on their own, and if they cannot run the rest of the analysis still works.

**Retraining on real data.** Build a training set from a real source in the same layout, then train on it:

```
python scripts/build_training_data.py --source kaggle --out data/ml/kaggle_training.csv
python scripts/train_models.py --data data/ml/kaggle_training.csv --trained-on "Kaggle NYSE dataset"
```

For yfinance, use `--source yfinance --symbols AAPL,MSFT,JPM,KO,...` (yfinance cannot list its companies, so the symbols are given). For each company and fiscal year the builder takes the ratios, the price at fiscal year end and the return over the next 12 months, and labels it against the yearly median. The new model card replaces the old one, and the page then shows the new training source and accuracy. To rebuild the synthetic data and models: `python scripts/generate_training_data.py` then `python scripts/train_models.py`.

If the saved model files cannot be loaded, for example after a library upgrade, the app retrains on the Kaggle-derived data (`data/ml/kaggle_training.csv`) automatically.

## API

All routes are under `/api`. Everything except registration and login requires an authenticated session.

| Method | Route | Description |
|---|---|---|
| POST | `/auth/register` | Create an account |
| POST | `/auth/login` | Authenticate and set the session cookie |
| POST | `/auth/logout` | Clear the session cookie |
| GET | `/auth/me` | Return the current user |
| GET, PUT | `/preferences` | Read or update market and analysis period |
| GET | `/stocks/search?q=&market=` | Search listings through yfinance |
| GET, POST | `/watchlist` | List or add saved stocks |
| DELETE | `/watchlist/{id}` | Remove a saved stock |
| GET, POST | `/research` | List history or start a research task |
| GET | `/research/{id}` | Retrieve a single task |
| GET | `/market-data/source` | Active data source and the symbols it covers |
| POST | `/market-data/collect` | Collect, validate and store data for a ticker |
| GET | `/market-data` | List your collections |
| GET | `/market-data/{id}` | One collection with its profile, financials and validation report |
| GET | `/market-data/{id}/prices` | Cleaned daily prices for a collection |
| POST | `/fundamental/analyze` | Run the agent for a ticker and market, or for an existing collection |
| GET | `/fundamental` | List your analyses |
| GET | `/fundamental/{id}` | One analysis with its figures, explanation, peers and data issues |

## Security

- Passwords are hashed with bcrypt. Plain-text passwords are never stored or logged.
- The session token is a JWT carrying only the user id and an expiry time. It is delivered in an HTTP-only, SameSite=Lax cookie.
- State-changing requests must include an `X-Requested-With` header, which guards against cross-site request forgery.
- The user id is always taken from the verified token, never from request data. Every query for watchlist, preferences and research history is filtered by it.
- Before a stock is saved or a task is created, the ticker is normalised for the selected market (`.NS` for NSE, `.BO` for BSE) and checked against yfinance for price data over the chosen period.

## Troubleshooting

<details>
<summary>Common problems and fixes</summary>

<br>

| Symptom | Cause and fix |
|---|---|
| `uvicorn` is not recognised on Windows | Run it through Python: `python -m uvicorn app.main:app --reload` |
| Connection refused when running `init_db.py` | PostgreSQL is not running. Start the service. |
| Password authentication failed | `DB_PASSWORD` does not match the PostgreSQL user's password. |
| `KeyError: 'SECRET_KEY'` | `backend/.env` is missing or does not define `SECRET_KEY`. |
| "was not found in ... data/kaggle" | The Kaggle files are not downloaded yet. Follow `backend/data/kaggle/README.md`. |
| A ticker is "not in the Kaggle dataset" | The dataset covers S&P 500 companies listed in the US only. Pick one of the listed symbols, or set `DATA_SOURCE=yfinance` in `backend/.env` and restart the backend. |
| Stock search returns nothing or fails | Upgrade with `pip install -U yfinance`. A "Too Many Requests" response is a temporary rate limit. Some networks block Yahoo Finance. |
| "Saved models could not be loaded" in the backend log | The model files were saved by a different library version. The app retrained on the synthetic data automatically. Run `python scripts/train_models.py` to save fresh ones. |
| Frontend loads but requests fail | The backend is not running on port 8000. |
| `npm` is not recognised | Install Node.js and open a new terminal. |

</details>

## License

Released under the MIT License. See [LICENSE](LICENSE).

## Module 4: technical analysis agent

Runs from the **Technical analysis** page. It takes a company, collects up to 5 years of daily prices through the market data module, and explains the result in plain language.

- Trend: SMA 20/50/200, EMA 12/26, golden and death crosses
- Momentum: RSI (14), MACD with signal and histogram, Bollinger bands, 52-week range
- Volatility and volume: 20-day annualised volatility, ATR, volume spikes
- Predefined technical conditions, each reported as positive, cautious or neutral, then an overall trend verdict
- Charts: price with toggleable averages and bands, volume, RSI, MACD, volatility, all with hover read-outs
- **AI model tab**: two models (Histogram Gradient Boosting + Random Forest) trained on real S&P 500 daily prices from the Kaggle NYSE dataset (about 150,000 samples, 494 stocks): *direction* (higher after 10 trading days) and *volatility regime* (next 10 days more volatile than the stock's own 1-year norm). Shown with ROC curve, confusion matrix, feature importance, and a naive baseline.

Accuracy (tested out of time, on data after 2015-07-01 that the models never saw): **trend model 77.8%** against a 62.1% baseline (AUC 0.87); volatility model 63.7% against 53.3% (AUC 0.71). Module 3's model predicts whether a company's profitability (net margin) next fiscal year is above the median company, tested on fiscal 2015: about **83-85%** accuracy, AUC about 0.91, against a 50% baseline. These tasks are predictable because trends and profitability persist. The old synthetic-data 12-month-outperformance model is gone: on real stocks that question is a coin flip, and any high score for it would be fake.

Train everything on the real data (from `backend/`): `python scripts/setup_models.py`. Then run as usual. New tables are created automatically on start; for an existing database run `python init_db.py` or apply the `technical_analyses` block at the end of `schema.sql`.

Evaluation chart: `docs/ml/technical-model-evaluation.png`.

## Module 5: news and sentiment analysis agent

Runs from the **News and sentiment** page. It follows the Module 5 requirements one by one:

| Requirement | How it is done |
|---|---|
| Retrieve recent financial news from permitted sources | Public sources only: Yahoo Finance RSS and Google News RSS (links to the original publisher), plus an offline CSV mode. Last 30 days (`NEWS_LOOKBACK_DAYS`). Duplicate syndicated stories are merged. |
| Analyse official company announcements | SEC EDGAR Form 8-K filings (US stocks), shown as "Official filing", with the filing item (for example "Results of operations") translated into plain words. Press-wire releases (Business Wire, PR Newswire, GlobeNewswire) are marked as press releases. |
| Summarise important corporate events | The top events are ranked by official status, tone strength, recency and event type, each with a short summary and a "why it may matter to investors" note. |
| Identify earnings, acquisitions, regulatory developments | Rule-based event detector with 11 categories (earnings, guidance, acquisition / merger, regulatory / legal, analyst rating, dividend / buyback, leadership, product / partnership, restructuring, financing, operations / incident). |
| Classify sentiment positive, negative, neutral | Score from −1 to +1 per story, positive above +0.15 and negative below −0.15, then a recency-weighted overall score. |
| Attach source links and publication dates | Every story, key event and conflict carries its link, publisher and date. |
| Identify conflicting reports and uncertain information | Conflicts: opposite tone on the same event, a report next to a denial, or split overall sentiment. Uncertain: hedged wording such as "reportedly", "sources said", "could". Each story is labelled official, confirmed, reported or unconfirmed. |

Charts: overall score bar, positive / neutral / negative distribution, sentiment by day, events by count and tone. Tabs: Summary, Key events, Articles (filterable), Conflicts and uncertainty, Method (sources used, engine, how it works).

### Sentiment engine and accuracy

`SENTIMENT_ENGINE` in `.env` (default `auto`) picks the best engine available:

1. **finbert**: ProsusAI/finbert, a BERT model fine-tuned on financial text (about 85-88% accuracy is reported for it on Financial PhraseBank). Enable with `pip install transformers torch`; it downloads once.
2. **tfidf**: TF-IDF + logistic regression trained on a labelled financial corpus and blended with the lexicon. Train it with `python scripts/train_sentiment.py` after saving Financial PhraseBank (Kaggle: "Sentiment Analysis for Financial News", `all-data.csv`) as `backend/data/news/financial_phrasebank.csv`. The script prints held-out accuracy and macro F1 for the lexicon alone, the model alone and the blend, and the Method tab shows them.
3. **lexicon**: a finance lexicon with phrases, negation and intensifiers. It works offline with no training data and every score is explainable, but it is the least accurate engine.

No labelled news corpus was available when this module was built, so no accuracy figure is claimed for the lexicon engine; the unit tests only run hand-written sanity cases. Run `train_sentiment.py` (or install FinBERT) and report the measured number.

### Using your own news file

Set `NEWS_SOURCE=file` to read articles from CSV files you place in `backend/data/news/` (columns `ticker,title,url,source,published,text,kind`; `published` is an ISO date). No news data is bundled. By default (`NEWS_SOURCE=live`) news comes from yfinance, SEC EDGAR and Google News.

## Live data (yfinance) for every agent

`DATA_SOURCE=yfinance` (now the default in `.env.example`) makes all agents use live Yahoo Finance data: daily prices through today, company profiles, annual statements, market indexes for beta, news headlines and a live quote shown on the Technical and Risk pages. Requests are retried and cached briefly (prices 2 minutes, quotes 15 seconds, statements 1 hour) so runs are fast and a flaky response does not fail an analysis. Yahoo can delay some exchanges by up to 15 minutes, and its statements cover about 4 years. Set `DATA_SOURCE=kaggle` to work offline on the bundled S&P 500 dataset (2010-2016).

The rule-based systems are unchanged and still drive every verdict: the fundamental rules and validation, the technical conditions and trend verdict, the news event, certainty and conflict rules, and the risk thresholds below. The trained models only add a second opinion.

## Module 6: risk analysis agent

Runs from the **Risk analysis** page. It is the integration point of the research agents: one run executes the Fundamental, Technical and News agents on the same stock (each analysis is also saved on its own page and linked from the result), then examines the risks and judges how reliable the combined findings are. If an agent fails, the failure is recorded as missing evidence instead of stopping the run.

| Requirement | How it is done |
|---|---|
| Historical volatility analysis | 1-year, 3-month, all-history and EWMA volatility, downside volatility, percentile of today's volatility against its own history, rolling-volatility and return-distribution charts, 95% Value at Risk and expected shortfall, beta against the S&P 500 / Nifty 50 / Sensex. |
| Maximum drawdown calculation | Max drawdown over 1 year and the whole history with peak, trough and recovery dates, current drawdown, drawdown chart. |
| Financial and sector-related risks | Rules on debt to equity, current ratio, interest coverage, net margin and its trend, revenue and earnings declines, cash conversion; plus a sector knowledge base (11 sectors) of industry risks. |
| Detection of conflicting findings across agents | Rules compare the Fundamental, Technical and News stances and each agent's rules against its own model, for example *technical trend positive but profitability declining* (the specification's example) is reported as a high-severity disagreement with what to check next. |
| Identification of missing or outdated information | Checks price age, statement age and completeness, news freshness and volume, missing sector or index data, unavailable agents or models, unmeasured sentiment accuracy. |
| Analysis of alternative scenarios | 5,000-path simulations over about 3 months: base, optimistic, pessimistic, market stress (-20% times beta), volatility spike, plus a repeat of the worst past fall, with ranges and probability of losing more than 10% and 20%, and a fan chart. |
| Explanation of uncertainty and limitations | A list built from this run's facts: each model's accuracy against its baseline, training period, annual-statement lag, automatic sentiment, shared-data caveat, and assumptions of the scenarios. |

Two scores: **risk** (0 to 100, rule-based thresholds, categories weighted market 45%, financial 25%, news and sector 15%, model 15%) and **reliability** of the combined research (0 to 100, starting at 100 and losing points for missing or outdated data, agent disagreements, weak model evidence and unavailable agents). Thresholds are published in the Method section, so neither score is a machine-learned number and neither has an accuracy figure.

With `DATA_SOURCE=kaggle` the risk agent will correctly report that the price and statement data are outdated (2016). Use `DATA_SOURCE=yfinance` for current analysis. Re-run `python init_db.py` to add the `risk_analyses` table.

## Module 7: supervisor agent and multi-agent orchestration (LangGraph)

Runs from the **Research assistant** page. You type a request in plain language (for example *Full research report on AAPL* or *RELIANCE news and risk*); the Supervisor manages the whole process as a LangGraph state graph:

```
understand_request -> plan_steps -> select_task -+-> run_agent -> validate_output -+-> (retry) run_agent
                                       ^         |                                 |
                                       +---------+--------- next task -------------+
                       select_task -> (no tasks left) -> check_conflicts -> write_report -> END
```

| Requirement | How it is done |
|---|---|
| Understand the user's research request | Rule-based parser finds the ticker (`AAPL`, `$TSLA`, `RELIANCE.NS`), the market, the price period (for example "last 6 months") and which analyses are wanted. A request with no ticker is rejected with a clear message. |
| Plan the required research steps | Builds an ordered plan with reasons and dependencies, for example Risk needs Fundamental, Technical and News, and those need the shared market data. |
| Assign tasks to specialised agents | Hands each task to the Market data collector, or the Fundamental, Technical, News or Risk agent. |
| Track task progress and agent outputs | Every task has a status, attempts used, time taken, warnings and a link to its saved analysis; a timestamped trace records every decision. |
| Validate structured results | Each output is checked for required fields, matching series lengths, value ranges and valid labels (`supervisor/validators.py`). Incomplete output counts as a failure. |
| Handle failed retrieval and incomplete outputs | A failed step is caught; downstream steps that cannot run are skipped (for example no market data means no technical analysis) while independent ones continue. |
| Retry failed steps within configured limits | Provider or network failures and incomplete outputs are retried up to `SUPERVISOR_MAX_RETRIES` times (default 2) with doubling waits (`SUPERVISOR_BACKOFF_SECONDS`). Wrong symbols and too little data are not retried. |
| Identify conflicting findings | Reuses the Risk agent's rules, or runs them directly when Risk was not requested, to compare the agents and report disagreements with what to check. |
| Trigger final report generation | The report is written only once every planned task is finished or marked unavailable. It is composed solely from validated outputs, shows what is unavailable and why, and can be downloaded as Markdown. |

As the specification requires, if the News agent fails the supervisor retries and then marks the news analysis unavailable. It never invents news: the report lists the News analysis under "Unavailable analyses" and the Risk agent records the gap as missing evidence.

Install LangGraph with `pip install -r requirements.txt` (it is listed there). If the package is missing, a built-in runner executes the same nodes in the same order and the run records which engine was used. Settings: `SUPERVISOR_MAX_RETRIES`, `SUPERVISOR_BACKOFF_SECONDS`. Re-run `python init_db.py` to add the `supervisor_runs` table.

## Module 8: AI-powered research report generation

The Supervisor (Module 7) now ends by writing one structured report that combines the findings of all agents. It appears on the **Report** tab of a Research assistant run, with **Download PDF** and **Download Markdown** buttons.

| Required content | Where it is in the report |
|---|---|
| Company overview | Profile (sector, industry, country, exchange, currency, description), latest close, market capitalisation, 52-week range |
| Fundamental analysis | Reported statement figures, calculated ratios and growth, rule-based assessment, AI model estimate |
| Technical analysis | Last close and live quote, indicators (SMA, EMA, RSI, MACD, ATR, volatility, returns), trend verdict and conditions, model view, price chart |
| News and sentiment summary | Story counts, average score, events, key headlines with links and dates, why each matters, sentiment-by-day chart |
| Risk assessment | Volatility, drawdown, Value at Risk, beta, risk score, financial and sector risks, 6 scenarios, drawdown and scenario charts |
| Conflicting findings | Disagreements between agents with severity and what to check, and how each agent leans |
| Supporting source links and timestamps | A sources section: market data provider, statement fiscal year, every news item and SEC filing with its link and publication date, model training data |
| Data limitations and uncertainty | Unavailable analyses and why, incomplete parts, retries, missing or outdated data, and an explanation of limitations |
| Downloadable PDF or Markdown | `GET /api/supervisor/{run_id}/report.pdf` and `.md` |

**Fact, calculated metric or AI interpretation.** Every statement carries one of three labels, in the app (with checkboxes to show or hide each kind), in the PDF (colour-coded) and in the Markdown:

- **Fact**: reported by a source, such as statement figures, prices, headlines and the company profile, shown with its source and date.
- **Calculated**: computed by this system from those facts, such as ratios, indicators, volatility and simulated ranges.
- **AI interpretation**: a judgement from the agents' rules or machine-learning models, such as trend verdicts, sentiment labels, risk judgements and conflicts, with its basis stated (for example "rule-based" or "model, 78% accurate on unseen data").

The report only contains what the agents produced. An analysis that is unavailable is stated as unavailable and left out; nothing is estimated in its place. PDF generation uses `reportlab` and `matplotlib` (both in `requirements.txt`).

## Module 9: dashboard and research history

| Feature | Where |
|---|---|
| Stock search interface | Overview and **Stock dashboard** (search by company name or ticker, live from Yahoo Finance) |
| Research task status | Every research request is a row in `research_tasks` (Pending, Processing, Completed, Partial or Failed). It runs in the background; the status, steps done, retries and trace update live (the page refreshes every 2 seconds). |
| Stock price and indicator charts | **Stock dashboard**: price with SMA, RSI, MACD, volume |
| Fundamental analysis dashboard | Stock dashboard (margin, ROE, debt, P/E, P/B, signals) and the Fundamental page |
| News summary and source links | Stock dashboard and the News page; each story links to its source |
| Risk analysis section | Stock dashboard (score, areas, reliability, conflicts) and the Risk page |
| Consolidated research report | Research assistant, **Report** tab |
| Saved stocks and watchlists | Watchlist page |
| Previous research reports | **Research history**: search, filter by status, open, delete |
| PDF or Markdown export | Buttons on the report, the history list and the stock dashboard |

**Database (spec section 8).** `users`, `research_tasks`, `agent_results` (one row per agent per task, with output, status, attempts and error), `source_documents` (every news story, filing, price history and statement set with its link, published date, retrieval time and a SHA-256 content hash), `research_reports` (structured report, summary and limitations) and `saved_stocks` (`saved_stocks` table). The requested period is stored in the `analysis_period` column.

**Live data.** All agents read Yahoo Finance through yfinance (prices, profile, statements, news, live quote); SEC EDGAR and Google News add filings and headlines. The only bundled real datasets are the Kaggle NYSE files used to train the models. No dummy or synthetic data is used by the application.

**Upgrading an existing database.** Run `python init_db.py`; it creates the new tables and adds the new columns to `research_tasks`. Old tasks created by the earlier placeholder research button are hidden from the history.
