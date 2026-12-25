# EquityLens: AI-Powered Multi-Agent System for Market Analysis and Research

A full-stack stock research app. A user searches a listed company (NSE/BSE or NASDAQ/NYSE), and a **supervisor** runs four specialist agents (Fundamental, Technical, News and Sentiment, Risk). It joins their results into one report with source links, timestamps and limitations. The report can be downloaded as PDF or Markdown.

> **Status:** Milestones 1 to 3 complete (data layer, four agents, supervisor, report). Milestone 4 in progress (dashboard polish and evaluation done, deployment pending).

## Features

- Registration and login (JWT in an httpOnly cookie), preferences, watchlist, research history
- Stock search, quotes, OHLCV history, profile and financial statements, with data validation
- **Fundamental agent**: revenue, profitability, debt, P/E, P/B, ROE, history and peer comparison, data-quality checks
- **Technical agent**: trend, SMA, EMA, RSI, MACD, volatility, predefined conditions, charts
- **News and Sentiment agent**: news with links and dates, events, sentiment, uncertain items
- **Risk agent**: volatility, maximum drawdown, financial and sector risks, scenarios, conflicts, reliability score
- **Supervisor (LangGraph)**: plans the steps, runs agents in two stages, validates outputs (required keys + Pydantic), retries failures (max 2), marks an agent `unavailable` instead of inventing data, detects conflicting findings
- **Report**: company overview, all four analyses, conflicts, sources, limitations. Every line is labelled `[Fact]`, `[Calculated]` or `[AI interpretation]`
- **Export**: PDF and Markdown download
- Interactive charts (Plotly)

## Architecture

```
React (Vite)  --->  FastAPI  --->  Supervisor (LangGraph)
                                     |-- Stage 1: Fundamental | Technical | News   (parallel)
                                     |-- Stage 2: Risk (uses stage 1 results)
                                     |-- Validate -> Retry (max 2) -> Unavailable
                                     |-- Detect conflicts
                                     '-- Report builder -> DB -> PDF / Markdown
Database: SQLite (local) or PostgreSQL (Docker)
```

## Tech Stack

| Layer | Tools |
|-------|-------|
| Frontend | React 18, Vite, React Router, Plotly, plain CSS |
| Backend | FastAPI, SQLAlchemy, Pydantic, pandas, numpy, yfinance |
| Orchestration | LangGraph |
| Export | reportlab (PDF) |
| Database | SQLite (local), PostgreSQL (docker-compose) |
| Testing | pytest, FastAPI TestClient |

## Project Structure

```
.
|-- backend/
|   |-- app/
|   |   |-- agents/      fundamental, technical, news, risk, supervisor, output_schemas
|   |   |-- routers/     auth, market, stocks, watchlist, preferences, research
|   |   '-- services/    market_data, tickers, report_builder, pdf_export, supervised_research
|   |-- tests/
|   |-- evaluate.py      evaluation script
|   '-- Dockerfile
|-- frontend/            React app
|-- database/            schema and helper scripts
|-- scripts/             one-time patch scripts
'-- docker-compose.yml
```

## Setup

**Backend**

```
cd backend
python -m venv ..\.venv
..\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Set `SECRET_KEY` in `.env` before running.

**Frontend**

```
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

**Docker (PostgreSQL)**

```
docker compose up --build
```

## Tests and evaluation

```
cd backend
python -m pytest -q
python evaluate.py
```

`evaluate.py` also accepts `--quick` and `--check-links`.

Evaluation on 5 tickers (TCS, INFY, RELIANCE, AAPL, MSFT):

| Metric | Result |
|--------|--------|
| Task completion | 5/5 |
| Agent completion | 20/20 |
| Calculation accuracy | 50/50 checks match independent pandas formulas |
| Citation coverage | 97/97 news items have a link and a date |
| Link reachability | 32/39 (some sites block bots) |
| Response time | about 3 s with cached data |
| Cost per report | 0 (no paid API) |

## Limitations

- The `[AI interpretation]` text is **rule-based**. No LLM is used yet.
- Styling uses plain CSS, not Tailwind.
- PostgreSQL is configured in `docker-compose.yml`; the main testing was done on SQLite.
- Data comes from Yahoo Finance. Some foreign-listed companies report statements in a different currency than the price. A guard hides P/E and P/B when they differ a lot from the provider's values.
- NSE/BSE filings are not connected.
- The technical agent supports 6mo, 1y and 5y only.
- Citation checks confirm that a link and date exist, not that the link supports the claim.
- Not investment advice.

## Future work

LLM-written summaries, Excel export, cloud deployment with HTTPS, GitHub Actions CI.