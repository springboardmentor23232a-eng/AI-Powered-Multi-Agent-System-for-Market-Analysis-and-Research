# Multi-Agent Stock Research Analyst

An AI-powered, multi-agent equity research platform built with **FastAPI**, **LangGraph**, **React + TypeScript**, **Tailwind CSS**, **Plotly.js**, and **PostgreSQL / SQLite**.

---

## Project Overview

Users can search publicly traded companies across **NYSE**, **NASDAQ**, **NSE**, and **BSE**, inspect historical OHLCV data and technical charts, and execute a coordinated **LangGraph** supervisor workflow across four specialized agents:

1. **Fundamental Analysis Agent** — Evaluates revenue/earnings growth, profit margins, ROE, Debt-to-Equity, P/E, P/B, multi-period statement history, and peer comparisons using validated Python calculations.
2. **Technical Analysis Agent** — Computes SMA (20, 50, 200), EMA (12, 26), RSI (14), MACD (12, 26, 9), annualized volatility, max drawdown, and volume trends using pandas & NumPy.
3. **News & Sentiment Analysis Agent** — Retrieves verifiable company headlines from NewsAPI (when configured) and Yahoo Finance (`yfinance`), classifying positive/negative/neutral sentiment without fabricating articles.
4. **Risk Analysis Agent** — Computes a transparent, rule-based risk score (0–100) across volatility, drawdown, leverage, profitability, liquidity, news sentiment, and data completeness, and flags conflicting cross-agent evidence.
5. **Supervisor Agent (LangGraph)** — Collects and validates market data, dispatches specialized agents with independent failure handling & retries, and generates a 13-section consolidated research report persisted in the database.

---

## Architecture

```
React + Vite + Plotly.js Frontend
          │  (Axios + JWT Bearer)
          ▼
FastAPI REST API (Auth, Stocks, Research, Reports, Watchlist)
          │
          ▼
LangGraph Supervisor StateGraph
   ├── collect_stock_data (yfinance + NewsAPI)
   ├── validate_data
   ├── [parallel fan-out]
   │     ├── Fundamental Analysis Agent
   │     ├── Technical Analysis Agent
   │     └── News & Sentiment Agent
   ├── Risk Analysis Agent
   ├── validate_agent_results
   └── generate_consolidated_report ──▶ SQLAlchemy (PostgreSQL / SQLite)
```

---

## Technology Stack

- **Frontend:** React 18, Vite, TypeScript, Tailwind CSS, React Router, Axios, Plotly.js (`plotly.js-dist-min`), Lucide React
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Uvicorn, PyJWT, pwdlib (Argon2/Bcrypt)
- **AI Orchestration:** LangGraph, LangChain, OpenAI-compatible structured outputs (with deterministic fallback mode when `LLM_API_KEY` is omitted)
- **Financial Data & Math:** `yfinance`, `pandas`, `numpy`, `httpx`
- **Database:** PostgreSQL 16 (Docker) with SQLite fallback for local development
- **Testing:** `pytest`, FastAPI `TestClient`

---

## Folder Structure

```
multi-agent-stock-analyst/
├── backend/
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/20261202_0001_initial_schema.py
│   ├── alembic.ini
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models/ (user.py, research.py, agent_result.py, report.py)
│   │   ├── schemas/ (auth.py, stock.py, agent.py, research.py, watchlist.py)
│   │   ├── routers/ (auth.py, stocks.py, research.py, reports.py, watchlist.py)
│   │   ├── agents/ (fundamental_agent.py, technical_agent.py, news_agent.py, risk_agent.py, supervisor.py, llm_client.py)
│   │   ├── services/ (stock_service.py, financial_service.py, news_service.py, report_service.py)
│   │   ├── utils/ (calculations.py, indicators.py, security.py)
│   │   └── tests/ (conftest.py, test_calculations_and_indicators.py, test_agents_and_langgraph.py, test_api_integration.py)
│   ├── requirements.txt
│   ├── .env.example
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/ (Layout.tsx, PlotlyChart.tsx, StockChartsPanel.tsx, AgentStatusGrid.tsx, ReportView.tsx)
│   │   ├── context/AuthContext.tsx
│   │   ├── pages/ (Login.tsx, Register.tsx, Dashboard.tsx, StockResearch.tsx, ResearchHistory.tsx, Watchlist.tsx)
│   │   ├── services/api.ts
│   │   ├── types/
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── package.json
│   ├── .env.example
│   ├── nginx.conf
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## Prerequisites

- Python 3.11+
- Node.js 18+ and npm
- PostgreSQL 15+ (optional locally; SQLite works out of the box)
- Docker & Docker Compose (for containerized deployment)

---

## Environment Configuration (100% Free & Open-Source Stack)

1. Copy `.env.example` files:
   ```powershell
   copy .env.example .env
   copy backend\.env.example backend\.env
   copy frontend\.env.example frontend\.env
   ```
2. Set `JWT_SECRET_KEY` to a strong random value.
3. **Free Local LLM (Recommended — $0.00 cost, no API key or credit card required):**
   - Install [Ollama](https://ollama.com/) locally and pull a free open-weight model:
     ```powershell
     ollama pull llama3.2
     ```
   - Set in `backend/.env`:
     ```env
     LLM_PROVIDER=ollama
     LLM_BASE_URL=http://localhost:11434/v1
     LLM_MODEL=llama3.2
     ```
   - When Ollama is stopped or omitted, all agents run cleanly in `DETERMINISTIC_FALLBACK` mode without fabricating data.
4. **Groq Cloud LLM (Alternative — free tier available):**
   - Create a free key at <https://console.groq.com/> and set in `backend/.env`:
     ```env
     LLM_PROVIDER=groq
     GROQ_API_KEY=gsk_your_key_here
     LLM_MODEL=openai/gpt-oss-120b
     ```
   - Groq runs are automatically serialised (agents execute one at a time) so
     free-tier token-per-minute limits are respected; `Retry-After` on HTTP 429 is
     honoured with bounded retries. See `docs/DEPLOYMENT.md` for the full variable table.
5. **Free Market Data, Financials, Filings & News:**
   - `yfinance` (free Yahoo Finance quotes, OHLCV, statements; delayed/unofficial rate-limited endpoint).
   - Yahoo Finance RSS, Google News RSS, and official **SEC EDGAR** filings (free public endpoints).
   - `NEWS_API_KEY` is optional (NewsAPI free developer tier has a 100 requests/day & 24h-delayed non-commercial limit; leave blank to use RSS + SEC EDGAR).

---

## Local Setup & Execution (Windows PowerShell)

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
..\.venv\Scripts\python.exe test_openai_connection.py
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Backend API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

- Frontend UI: `http://localhost:5173`

### Production Build (Frontend)

```powershell
cd frontend
npm run build
```

---

## CI/CD & Postman API Testing

- **GitHub Actions CI:** `.github/workflows/ci.yml` runs `pytest -v` and `npm run build` automatically.
- **Postman Collection:** Import `docs/MultiAgentStockAnalyst.postman_collection.json` to test Health, Auth, Preferences, Stocks, Research, Reports (MD/PDF export), and Watchlist endpoints.

---

## Docker Deployment

```bash
cp .env.example .env
docker compose up --build -d
```

Services started:
- PostgreSQL (`5432`) with `pg_isready` health check
- FastAPI Backend (`8000`) running `alembic upgrade head` then `uvicorn`
- React Frontend (`5173` mapped to Nginx port `80`)

---

## Running Tests

```bash
# Backend (from repo root, using the project venv)
cd backend
pytest                       # latest verified result: 176 passed, 1 intentional gated skip

# Frontend unit & component tests (Vitest)
cd ../frontend
npm test                     # latest verified result: 18 passed across 4 test files

# Frontend type check + production build
npm run build                # tsc: zero errors; vite build emits dist/
```

Backend suites live in `backend/app/tests/` and use deterministic synthetic datasets and
FastAPI `TestClient`, so numerical and API integration tests run reliably offline. The only
gated skip is the live-PostgreSQL end-to-end test, which activates when `POSTGRES_TEST_URL`
is set — see `docs/TESTING.md` for per-suite coverage and `docs/FINAL_REQUIREMENTS_AUDIT.md`
for the requirement-by-requirement audit.


---

## Example Stock Tickers

- **US (NASDAQ / NYSE):** `AAPL`, `MSFT`, `GOOGL`, `TSLA`, `JPM`
- **NSE (India):** `RELIANCE.NS`, `TCS.NS`, `INFY.NS`, `HDFCBANK.NS`
- **BSE (India):** `RELIANCE.BO`, `TCS.BO`, `INFY.BO`, `HDFCBANK.BO`

---

## Troubleshooting

- **Missing LLM or News API Keys:** The platform still computes all fundamental ratios, technical indicators, risk scores, and consolidated reports using deterministic fallback explanations and marks the report accordingly.
- **yfinance Rate Limits / Network Issues:** Retry after a few seconds; unavailable fields are explicitly listed under `missing_data` / `missing_fields`.
- **CORS Errors:** Ensure `FRONTEND_ORIGIN` in `backend/.env` matches the frontend origin (default `http://localhost:5173`).

---

## Screenshots

- *Dashboard Terminal View* — *(Placeholder: capture after launching frontend)*
- *Stock Research & Plotly Technical Charts* — *(Placeholder: capture after running AAPL / RELIANCE.NS analysis)*
- *Consolidated 13-Section AI Report* — *(Placeholder: capture after workflow completion)*

---

## Financial Disclaimer

> This report is generated for informational and educational purposes only. It is not financial advice. Market data may be delayed or incomplete. Historical performance and technical indicators do not guarantee future results.
