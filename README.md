# Stock Research Analyst | Dataset edition

The React workspace uses the bundled `backend/data/Financial Statements.csv` for company search, annual financial research and Random Forest inputs. It contains 12 historical ticker symbols. Financial data is read locally. SQLite or PostgreSQL stores accounts, watchlists, reports and paper orders.

## Run on Windows

Use Python 3.11 or 3.12 and Node.js 20 or 22. Open PowerShell in the extracted project folder.

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48)); print('SESSION_SECRET_KEY=' + secrets.token_urlsafe(48))"
```

Leave `DATABASE_URL` commented out to start with local SQLite. For an existing Module 1 PostgreSQL database, set `DATABASE_URL` in `backend/.env` using the `postgresql+psycopg://` prefix. Paste the generated secret values into the same file. Startup creates missing tables, including the new paper order ledger. Google sign-in is optional and uses the existing OAuth settings.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second terminal, from the extracted project folder:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 and sign in. Use `localhost` for both frontend and backend so the authentication cookies work. API docs are at http://localhost:8000/docs.

## Use the dashboard

1. Open **Fundamental Analysis** for the bundled company history. Choose **View Yahoo Finance statements** for more recent years, or open **Fundamental Analysis** from a ticker in **Market Data** to view its live annual statements. The fiscal-year selector lists the years available from the selected source.
2. Explore financial metrics, revenue and earnings charts, same-year peers, annual statements, cash flow and model diagnostics.
3. Click **Save research report**. The completed snapshot opens from **Research history**. The backend writes the task, report, source log and corresponding `agent_results` rows in one database transaction.

Financial amounts are in USD millions as represented in the training data, except market cap (USD billions) and EPS (USD per share). The CSV provides fiscal-year labels. YoY growth requires consecutive years and a positive prior-year value. Implied valuation uses annual market cap divided by net income (P/E) or book equity (P/B), with matching monetary units. A positive denominator is required for both. The CSV lacks a market-cap observation date, so these are dataset-based historical approximations.

Peer comparisons use the same category and fiscal year. The 12-company CSV has no Infosys (INFY) or TCS rows. It has no daily OHLCV, 52-week prices, standalone R&D, operating margin, or headline records. Daily features use a separate local price dataset.

## Random Forest and optional headline data

The saved model uses the original 20 numeric input columns and predicts positive versus zero/negative net income for the next fiscal year. It displays uncalibrated class scores, the original inputs and an example path from one tree. Historical holdout accuracy was 94.29% (33/35), with 2/4 non-profitable rows detected.

To enable headlines, place a local `news.csv` in `backend/data` with columns `ticker,date,headline` and ISO dates such as `2022-10-01`. The panel summarizes the 10 newest matching headlines through the selected calendar year using keyword-based sentiment. The fiscal-year dataset contains no article dates, and news has no effect on the Random Forest.

## Verification

Run `python -m pytest -q` from the configured backend environment and `npm run build` from the frontend. The tests use an isolated in-memory database, check dataset calculations and predictions, and exercise authenticated report persistence and ownership.

## Live market data

Open **Market Data** for the Modules 1–3 Yahoo Finance workflow. It supports exchange-filtered stock search, OHLCV charts and CSV export, company profiles, financial statements, and per-account market data snapshots.

The profitability forecast uses the existing forest and targets FY2027 from FY2026 annual USD statements retrieved from Yahoo Finance. The selected historical fiscal year still controls the bundled statement history and peers. When FY2026 statements or the required inputs are unavailable, the forecast displays the reason.

## Module 4 technical analysis

Open **Technical Analysis** in Market Data or Fundamental Analysis. New research reports save the technical data and next-session model result alongside the fundamental findings. Older reports offer a separate current technical view. The source date is shown for both live data and local fallback data.

The bundled decision tree classifies whether the next close is above its SMA50. The app displays a 7-calendar-day conditional scenario at or above 25% annualized 20-session volatility, or a 30-calendar-day scenario below that threshold. The first score uses observed daily bars. Later scores assume flat closes and zero daily range. Scenario dates use weekdays without an exchange holiday adjustment.

## Daily prices, technical analysis and paper trading

Put your trusted historical USD daily prices in `backend/data/prices.csv`. Use one record per trading session and this header:

```csv
ticker,date,open,high,low,close,volume
```

Dates must use YYYY-MM-DD and tickers must appear in Financial Statements.csv. Invalid values and duplicate dates are skipped for the selected ticker. Technical views use the most recent N observations, where N is 21, 63, 126, 252 or 1,260 for the respective period. They show candlestick or closing-price charts with volume, a CSV export, SMA-20/50, Wilder RSI-14, annualized daily volatility, maximum drawdown and a five-session linear extrapolation. The extrapolation describes the fitted trend. Its R² describes the historical fit.

On saved research, the LangGraph workflow combines annual fundamentals, Random Forest profitability diagnostics, technical metrics through the selected calendar year, and rule-based risk flags. Saved reports can be downloaded as PDF or JSON. The Data sources page records the local files and report timestamps.

Paper orders fill at the last eligible local close and record its date. They update a weighted-average-cost paper portfolio. Orders require available prices and sells cannot exceed holdings. The simulator does not connect to a broker or track cash, fees, corporate actions or live prices.

### Model training

Run `python train_random_forest.py` from the configured backend environment to reproduce the chronological train/test split. Optionally use `--output reproduced_model.joblib` with a new path. The app keeps using the bundled model unless `PROFITABILITY_MODEL_PATH` is set.

### Docker Compose and Postman

For a local Docker run, create `backend/.env` from the example and fill in the two generated secrets as above. From the project root:

```sh
docker compose up --build
```

Compose starts PostgreSQL, the API and the frontend on the same localhost ports. Add local CSV files under `backend/data` to make them visible to the backend container. For API testing, import `postman/Dataset_Research.postman_collection.json`, set the collection password, register, then sign in. Keep the Postman cookie jar enabled for session and CSRF cookies.


## Module 5 news and sentiment

Open **News and Sentiment Analysis** and enter a ticker and exchange. The page displays recent Yahoo Finance headlines with publisher links and publication dates. The bundled Linear SVM uses Financial PhraseBank and classifies headline text as positive, negative or neutral. New reports save the retrieved items, labels and source metadata, so reopening a report preserves its news snapshot. The model's historical benchmark score does not establish its accuracy on current headlines.

The training dataset is the [authors' Financial PhraseBank release](https://huggingface.co/datasets/takala/financial_phrasebank), listed as CC BY-NC-SA 3.0.

Module 5 also highlights earnings, acquisitions and regulatory developments reported in news. These headline-based matches are separate from official disclosures. For automated U.S. Form 8-K summaries, set `SEC_EDGAR_USER_AGENT` in the backend environment to your project name and contact email, then restart the backend. Indian exchange disclosures are linked to the NSE/BSE portals. The app does not ingest them automatically.


## Modules 6 and 7

Create a research request and open the report in Research History. Risk Analysis displays historical volatility, drawdown, financial and sector flags, disagreements and one-session sensitivity scenarios. The LangGraph supervisor plans the run, starts technical and news analysis in parallel after fundamentals, retries failed retrievals once, and records agent status and coverage. A failed optional agent appears as unavailable while the available findings are retained. The report and exports include the risk and supervisor results.

The sidebar has dedicated **Risk Analysis** and **Research Supervisor** pages. Risk Analysis lets you search for a company and view its current assessment directly. Research Supervisor tracks account-specific research requests. New Module 6 runs use published Yahoo Finance daily prices and annual statements, together with the attributed news already collected by Module 5. Local price files and bundled statements are excluded from the Module 6 calculations. Missing public inputs are identified in the assessment. Older risk reports remain in Research History.

## Modules 8 and 9 — Consolidated reports and dashboard

- **Overview** searches supported markets, starts company research and provides access to the individual agents.
- **Research Reports** runs the LangGraph supervisor for a saved company and opens the consolidated report directly. The report distinguishes reported facts, calculated metrics, agent interpretations, conflicting findings and limitations. Sources retain available links, publication dates and retrieval timestamps.
- **Research history** supports company/ticker/market and status filtering, and reopening saved reports. Both report views offer PDF, Markdown and JSON exports.
- Reports use the existing agents and trained model outputs, with structured synthesis. Missing source metadata and unavailable agent results are explicitly identified. No additional language model service is required.
