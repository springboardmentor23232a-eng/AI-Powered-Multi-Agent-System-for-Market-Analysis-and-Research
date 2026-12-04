# AI-Powered Multi-Agent System for Market Analysis and Research (EquityLens)

A full-stack stock market analysis app. Users register and log in, search NSE/BSE and NASDAQ/NYSE stocks, view live quotes, price history charts, company profiles, fundamentals and financial statements, and manage a personal watchlist and preferences. Two analysis agents, Fundamental and Technical, turn this data into a written assessment with tables and charts.

> **Status:** Milestone 1 (data layer, authentication, dashboard) complete. Milestone 2: Fundamental Analysis Agent and Technical Analysis Agent added.

## Features

- User registration and login (JWT in an httpOnly cookie)
- Stock search with NSE / BSE and NASDAQ / NYSE market support
- Quote, price history, profile, financials and statements (annual / quarterly)
- Interactive charts (Plotly)
- Watchlist, preferences and profile panel
- Data integrity checks on provider data (missing columns, short history)
- Short in-memory cache to avoid hitting the data provider repeatedly
- **Fundamental Analysis Agent**: revenue, profitability and debt analysis, P/E, P/B and ROE, historical and peer comparison, missing-data detection
- **Technical Analysis Agent**: price trend, SMA, EMA, RSI, MACD, historical volatility, price and indicator charts, predefined technical conditions

Both agents are rule-based (no LLM). The same data always gives the same result, and each agent returns structured JSON.

## Tech Stack

| Layer    | Tools |
|----------|-------|
| Frontend | React 18, Vite, React Router, Plotly |
| Backend  | FastAPI, SQLAlchemy-style models, pandas, numpy, yfinance (Yahoo Finance) |
| Database | SQLite (`app.db`, created locally) |
| Testing  | pytest (47 tests) |

## Project Structure

```
.
├── backend/
│   ├── app/
│   │   ├── agents/         # fundamental.py, technical.py
│   │   ├── routers/        # API routes (auth, market, ...)
│   │   └── services/       # market data, ticker helpers
│   ├── tests/
│   ├── pytest.ini
│   └── requirements.txt
├── database/               # README.md and schema.sql (table definitions)
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/     # incl. FundamentalCard.jsx, TechnicalCard.jsx
│   │   ├── pages/          # Login, Register, Dashboard
│   │   └── peers.js        # suggested peers for the peer comparison
│   ├── index.html
│   ├── package.json
│   └── vite.config.js
└── LICENSE
```

## Local URLs

| Service  | URL |
|----------|-----|
| Frontend (Dashboard) | http://localhost:5173/dashboard#dashboard |
| Backend API | http://127.0.0.1:8000 |

## Getting Started

### 1. Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
```

Create a `.env` file inside `backend/` (never commit it) with your secrets, for example:

```
SECRET_KEY=your-secret-key
```

Run the server:

```bash
uvicorn app.main:app --reload
```

Backend runs at **http://127.0.0.1:8000** (interactive API docs at http://127.0.0.1:8000/docs).

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend runs at **http://localhost:5173**, and the dashboard is at **http://localhost:5173/dashboard#dashboard**. To point at a different backend, set `VITE_API_URL` in `frontend/.env`.

### 3. Tests

```bash
cd backend
pytest
```

All 47 tests pass.

## API Overview (market)

All routes need a logged-in user.

| Method | Endpoint                         | Description |
|--------|----------------------------------|-------------|
| GET    | `/market/{ticker}/history`       | OHLCV history (`period`: 1mo, 3mo, 6mo, 1y, 5y) |
| GET    | `/market/{ticker}/quote`         | Latest quote with 52-week range |
| GET    | `/market/{ticker}/profile`       | Company profile |
| GET    | `/market/{ticker}/financials`    | Key financial metrics |
| GET    | `/market/{ticker}/statements`    | Statements (`frequency`: annual / quarterly) |
| GET    | `/market/{ticker}/fundamental`   | Fundamental analysis report (optional peer tickers) |
| GET    | `/market/{ticker}/technical`     | Technical analysis report (`period`: 6mo, 1y, 5y) |

Query param `market` accepts `NSE` (default), `BSE`, `NASDAQ` or `NYSE`.

## Fundamental Analysis Agent

The agent analyses a company's financial performance and condition from its annual statements (Yahoo Finance via yfinance).

- **Revenue and earnings:** growth, 3-year CAGR, net income trend
- **Profitability:** gross, operating and net margin, ROE, ROA
- **Debt and stability:** debt-to-equity, net debt, current ratio, interest coverage, free cash flow
- **Valuation:** P/E, P/B and ROE, shown next to the provider's own figures for comparison
- **Historical comparison:** last 4 fiscal years
- **Peer comparison:** up to 4 peers, with peer median and above/below position
- **Data quality:** missing or inconsistent data detection with a data-confidence rating

Code: `backend/app/agents/fundamental.py`, tests in `backend/tests/test_fundamental.py`, UI in `frontend/src/components/FundamentalCard.jsx`.

*This is an analysis aid, not investment advice.*

## Technical Analysis Agent

The agent analyses historical daily prices. Indicators are calculated on up to five years of closing prices (Yahoo Finance via yfinance), so the long averages are valid even for the 6-month view. All formulas are written in Python (pandas and numpy), without a ready-made indicator library.

- **Price trend:** return over 1, 3, 6 and 12 months, distance from the 52-week high and low, largest fall in the period
- **Moving averages:** SMA 20, 50 and 200, and EMA 12 and 26
- **RSI (14):** Wilder's smoothing, with overbought (70) and oversold (30) zones
- **MACD (12, 26, 9):** MACD line, signal line and histogram
- **Historical volatility:** annualised, over 20 and 60 days, compared with the past year
- **Charts (Plotly):** price with switchable moving averages, RSI, MACD and volatility
- **Predefined conditions:** 12 rules, such as golden cross, death cross, RSI overbought or oversold, MACD crossover, price near the 52-week high or low, and high or low volatility
- **Assessment:** six indicators (price vs SMA 50, price vs SMA 200, SMA 50 vs SMA 200, EMA 12 vs EMA 26, MACD vs signal line, RSI) are combined into an upward trend, a downward trend or mixed signals. The text adds a note when the one-year price change disagrees with the result.

Validation: EMA is checked against pandas, RSI against a published StockCharts example, and MACD with unit tests.

Code: `backend/app/agents/technical.py`, tests in `backend/tests/test_technical.py`, UI in `frontend/src/components/TechnicalCard.jsx`.

*Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.*

## Database

EquityLens uses a SQLite database (`backend/app.db`, created automatically, not committed to Git). Its tables are:

| Table | Purpose |
|---|---|
| `users` | Registered accounts (passwords are stored as hashes) |
| `user_preferences` | Default market and analysis period per user |
| `saved_stocks` | Watchlist per user |
| `research_tasks` | One row per research run: stock, market, period, status and times |
| `agent_results` | Output of an agent for a task |
| `research_reports` | Report of a task with summary and limitations |
| `source_documents` | Data sources of a task, with link, retrieval time and content hash |

The table definitions are in `backend/app/models.py`, and the exported structure is in `database/schema.sql`. See `database/README.md` for details.

## Notes

- `.env`, `venv/`, `node_modules/`, `dist/` and `*.db` are git-ignored.
- Market data comes from Yahoo Finance via `yfinance`; availability can vary.

## License

See the [LICENSE](LICENSE) file.