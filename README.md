# Multi-Agent Stock Research Analyst

AI-powered stock research platform: React + FastAPI + PostgreSQL + LangGraph + Gemini.

This repository currently implements **Modules 1–3** of the project spec:

| Module | Status | What it does |
|---|---|---|
| 1. User Authentication & Research Workspace | ✅ | Registration, login, JWT auth (HTTP-only cookie + CSRF), research history, watchlist, market & period preferences |
| 2. Stock Search & Market Data Collection | ✅ | Ticker/company search, OHLCV history, company profile, financial statements, NSE/BSE/NASDAQ/NYSE symbols, data validation, source + timestamp tracking |
| 3. Fundamental Analysis Agent | ✅ | LangGraph agent: revenue/earnings, profitability, debt & stability, P/E, P/B, ROE and more, historical and peer comparison, missing/inconsistent data detection, Gemini explanation with rule-based fallback |
| 4–10 | ⏳ | Technical, News, Risk agents, Supervisor, full report generation, dashboard polish, deployment |

## Architecture

```
frontend/  React (Vite) + Tailwind + Plotly
   │  /api (same origin via Vite proxy in dev, nginx in Docker)
backend/   FastAPI
   ├── app/routers/        auth, preferences, watchlist, market, research
   ├── app/market_data/    provider interface, yfinance provider, markets/tickers, validation
   ├── app/fundamentals/   ratio formulas, statement mapping, metrics, peer groups
   ├── app/agents/         Gemini wrapper, Fundamental Analysis Agent (LangGraph)
   ├── app/workflow/       research task runner + Markdown report builder
   └── tests/              pytest (fake provider, no network needed)
PostgreSQL: users, user_preferences, saved_stocks, research_tasks,
            agent_results, source_documents, research_reports
```

**Research flow:** `POST /api/research` creates a task (`Pending`) and returns at once. A background job sets it to
`Processing`, fetches and validates price data, runs the Fundamental Analysis Agent, writes agent results, sources
(with SHA-256 content hashes) and a Markdown report, then marks it `Completed` (or `Failed` with a reason).

**Fundamental agent graph:** `fetch_company → compute_metrics → compare_peers → interpret → finalize`.
All numbers come from tested Python functions; Gemini only writes the explanation, as structured JSON. A grounding
check flags any number in Gemini's text that doesn't match a computed metric. Without a key (or if Gemini fails),
a rule-based explanation is used, so research never stalls and never invents data.

## Setup

### 1. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env        # then edit .env: JWT_SECRET_KEY, GEMINI_API_KEY, DATABASE_URL
docker compose up -d db     # from the repo root; or use your own PostgreSQL
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs. Tables are created automatically on first start.

No PostgreSQL handy? Set `DATABASE_URL=sqlite:///./dev.db` for local development.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173 (proxies /api to :8000)
```

### 3. Everything in Docker

```bash
cp backend/.env.example backend/.env   # fill in secrets
docker compose up --build              # app at http://localhost:8080
```

### Keys you need to add

| Variable | Where | Notes |
|---|---|---|
| `JWT_SECRET_KEY` | `backend/.env` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `GEMINI_API_KEY` | `backend/.env` | From Google AI Studio. Optional; without it explanations are rule-based |
| `GEMINI_MODEL` | `backend/.env` | Default `gemini-2.5-flash`; change if your key uses another model |

Market data uses Yahoo Finance via `yfinance` (no key). Check it works on your machine:

```bash
cd backend
python -m scripts.check_provider RELIANCE NSE
python -m scripts.check_provider AAPL NASDAQ --agent    # also runs the agent (uses Gemini if configured)
```

## Tests

```bash
cd backend && pytest
```

51 tests cover: registration validation, bcrypt hashing, login, JWT expiry/tampering, CSRF, access control between
users, watchlist duplicates, preferences, research task lifecycle, ticker formats per market, price-data validation,
every ratio formula against hand calculations, peer comparison, the agent with and without the LLM, LLM failure
fallback and the grounding check. Tests use an in-memory fake provider, so they need no network or API keys.

## API overview

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create account |
| POST | `/api/auth/login` | Sets `access_token` (HTTP-only) and `csrf_token` cookies |
| POST | `/api/auth/logout` | Clears cookies |
| GET | `/api/auth/me` | Current user |
| GET/PUT | `/api/preferences` | Market and analysis period |
| GET | `/api/preferences/options` | Allowed markets and periods |
| GET/POST | `/api/watchlist` | List / add saved stocks |
| DELETE | `/api/watchlist/{id}` | Remove saved stock |
| GET | `/api/market/search?q=&market=` | Search companies |
| GET | `/api/market/{ticker}/prices?market=&period=` | Validated OHLCV + checks + source |
| GET | `/api/market/{ticker}/profile?market=` | Company profile |
| GET | `/api/market/{ticker}/financials?market=` | Annual statements |
| POST | `/api/research` | Start research (`ticker`, optional `market`, `period`, `peers`) |
| GET | `/api/research` | Your research history |
| GET | `/api/research/{id}` | Task with agent results, sources and report |
| GET | `/api/research/{id}/report.md` | Download Markdown report |
| DELETE | `/api/research/{id}` | Delete a finished task |

Changing requests authenticated by cookie must send the `X-CSRF-Token` header (value of the `csrf_token` cookie).
API clients can use `Authorization: Bearer <token>` instead.

## Security notes

- Passwords hashed with bcrypt; never stored or logged in plain text.
- JWT holds only the user id and timing claims; stored in an HTTP-only, SameSite cookie (`Secure` in production).
- User identity always comes from the verified token, never from a `user_id` sent by the client; other users' records return 404.
- In production (`ENVIRONMENT=production`) the app refuses to start without a strong `JWT_SECRET_KEY` and `COOKIE_SECURE=true`.
- Secrets live in `.env`, which is git-ignored.

## Data notes and limitations

- Yahoo Finance data is unofficial. Indian (NSE/BSE) financial statements are often incomplete; the agent reports
  every missing field and which ratios it affects instead of guessing.
- P/E uses the current price and the latest **annual** diluted EPS; ROE uses period-end equity. Both are stated in the output.
- If shares trade in a different currency from the statements (ADRs, e.g. INFY on NYSE), P/E and P/B are not computed.
- Default peer groups (`app/fundamentals/peers.py`) are small and hand-picked; pass `peers` to override.
- Not investment advice.
