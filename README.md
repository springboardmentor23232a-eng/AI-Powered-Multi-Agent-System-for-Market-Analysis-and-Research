# EquityLens: AI-Powered Multi-Agent System for Market Analysis and Research

**Live demo:** https://ai-powered-multi-agent-system-for-m-mu.vercel.app/

One stock, four agents, one report. A user searches a listed company (NSE/BSE or NASDAQ/NYSE). A **LangGraph supervisor** runs four specialist agents (Fundamental, Technical, News and Sentiment, Risk) and joins their results into one report with source links, timestamps and limitations. The report downloads as PDF or Markdown.

## Modules

| # | Module | What it does |
|---|--------|--------------|
| 1 | Authentication and workspace | Register and login (JWT in httpOnly cookie), private research history, watchlist, preferences (market, period) |
| 2 | Stock search and market data | Search by name or ticker, OHLCV prices, profile, financial statements, source and retrieval time, data validation (duplicates, missing, invalid rows) |
| 3 | Fundamental agent | Revenue, profitability, debt, P/E, P/B, ROE, yearly comparison, peer comparison, missing-data notes |
| 4 | Technical agent | SMA, EMA, RSI, MACD, volatility, trend verdict, predefined conditions, Plotly charts |
| 5 | News and sentiment agent | News and press releases with links and dates, events, sentiment, conflicting and uncertain reports |
| 6 | Risk agent | Volatility, max drawdown, financial and sector risks, cross-agent conflicts, scenarios, reliability score |
| 7 | Supervisor (LangGraph) | Plans two stages, validates outputs, retries failures (max 2), marks an agent `unavailable` instead of inventing data, detects conflicts |
| 8 | Report generation | One report; every line labelled `[Fact]`, `[Calculated]` or `[AI interpretation]`; PDF and Markdown export |
| 9 | Dashboard and history | Search, task status, charts, agent cards, watchlist, saved reports |
| 10 | Testing and deployment | pytest suite, independent calculation checks, Docker, CORS, logging, access control |

## Architecture

```
React (Vite, Plotly)  --->  FastAPI  --->  Supervisor (LangGraph)
                                             |-- Stage 1: Fundamental | Technical | News (parallel)
                                             |-- Stage 2: Risk (uses stage 1 results)
                                             |-- Validate -> Retry (max 2) -> Unavailable
                                             |-- Detect conflicts
                                             '-- Report builder -> DB -> PDF / Markdown
Database: SQLite (local) or PostgreSQL (Docker, Neon)
```

## Tech stack

Frontend: React, Vite, Plotly, plain CSS. Backend: FastAPI, SQLAlchemy, Pydantic, pandas, numpy, yfinance. Orchestration: LangGraph. Export: reportlab. Database: SQLite, PostgreSQL. Testing: pytest, FastAPI TestClient.

## Deployment

| Part | Host |
|------|------|
| Frontend | Vercel |
| Backend | Render (Docker) |
| Database | Neon PostgreSQL |

Free tiers sleep when idle, so the first request after a pause can take about 50 seconds.

## Run locally

```
cd backend
python -m venv ..\.venv
..\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

```
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Or run everything with PostgreSQL: `docker compose up --build`.

### Environment variables (backend)

`DATABASE_URL`, `SECRET_KEY`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `CORS_ORIGINS`. Frontend: `VITE_API_URL`. See `backend/.env.example`. Never commit `.env`.

## Tests and evaluation

```
cd backend
python -m pytest -q        # 122 tests
python evaluate.py         # options: --quick, --check-links
```

| Metric | Result |
|--------|--------|
| Task completion | 5/5 |
| Agent completion | 20/20 |
| Calculation accuracy | 50/50 indicator checks match independent pandas formulas |
| Citation coverage | 97/97 news items have a link and a date |
| Link reachability | 32/39 (some sites block bots) |
| Cost per report | 0 (no paid API) |

## Limitations

- `[AI interpretation]` text is rule-based. No LLM is used yet.
- Styling uses plain CSS, not Tailwind.
- Citation checks confirm that a link and date exist, not that the link proves the claim.
- SEC EDGAR needs a `SEC_USER_AGENT` setting; NSE/BSE filings are not connected.
- Some foreign-listed companies report statements in another currency; P/E and P/B are hidden when they differ greatly from the provider's values.
- The technical agent supports 6mo, 1y and 5y only.
- Not investment advice.

## Future work

LLM-written summaries, claim-level citation checks, Excel export, CI with GitHub Actions.