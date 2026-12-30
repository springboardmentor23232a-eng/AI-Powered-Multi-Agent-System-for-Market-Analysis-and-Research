# QuantAgent Studio — AI-Powered Multi-Agent Stock Research Analyst

[![Live Frontend](https://img.shields.io/badge/Frontend-Live%20on%20Vercel-0A624C?style=for-the-badge&logo=vercel)](https://quantagent-stock-research.vercel.app)
[![Live Backend](https://img.shields.io/badge/Backend-Live%20on%20Render-1E3A5F?style=for-the-badge&logo=render)](https://ai-powered-multi-agent-system-for-market-73ik.onrender.com/api/health)
[![API Docs](https://img.shields.io/badge/API-Swagger%20UI-0D7A5F?style=for-the-badge&logo=fastapi)](https://ai-powered-multi-agent-system-for-market-73ik.onrender.com/api/docs)
[![Tests](https://img.shields.io/badge/Pytest-32%2F32%20Passing-16A34A?style=for-the-badge&logo=pytest)](#evaluation-scorecard)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph%20StateGraph-D97706?style=for-the-badge)](#architecture)

A full-stack, **production-deployed** AI equity research platform built with **React 19 + Vite + Tailwind CSS + Plotly**, **FastAPI + SQLAlchemy + PostgreSQL**, **LangGraph** multi-agent orchestration, and **ReportLab** PDF generation.

Supports global equities across **NSE, BSE, NASDAQ, and NYSE** — combining deterministic financial/technical math, live market & news intelligence, cross-agent conflict detection, and downloadable **PDF & Markdown** dossiers that explicitly separate **Factual Data**, **Calculated Metrics**, and **AI-Generated Interpretations**.

---

## Live Deployment

| Component | URL |
| --- | --- |
| **Web App (Vercel)** | https://quantagent-stock-research.vercel.app |
| **Backend API (Render)** | https://ai-powered-multi-agent-system-for-market-73ik.onrender.com |
| **Health Check** | https://ai-powered-multi-agent-system-for-market-73ik.onrender.com/api/health |
| **Interactive API Docs** | https://ai-powered-multi-agent-system-for-market-73ik.onrender.com/api/docs |

> **Instant Demo Login:** Click **`Quick Direct Sign In (Demo Analyst)`** on the login page (`demo@quantagent.com` / `DemoAnalyst@2026`), or click **Register now** to create your own personal workspace.  
> *(Note: Render Free tier sleeps after inactivity, so the first request may take ~30–50 seconds to wake up.)*

---

## Architecture

```mermaid
flowchart LR
    U["User / Analyst"] --> FE["React 19 + Vite + Plotly\n(Vercel)"]
    FE -- "Same-Origin /api Proxy" --> API["FastAPI + JWT Auth\n(Render)"]
    API --> DB[("PostgreSQL\nUsers • Tasks • Results\nReports • Sources • Watchlist")]
    API --> SUP["LangGraph Supervisor\n(StateGraph + Retries)"]

    SUP --> M2["M2: Market Data\nOHLCV & Validation"]
    SUP --> M3["M3: Fundamental Agent\nP/E • P/B • ROE • Peers"]
    SUP --> M4["M4: Technical Agent\nSMA • EMA • RSI • MACD"]
    SUP --> M5["M5: News & Sentiment\nEvents • Sources • Links"]
    SUP --> M6["M6: Risk Analysis\nVaR • Drawdown • Conflicts"]

    M2 & M3 & M4 & M5 & M6 --> SYN["M8: Report Synthesizer\nPDF (ReportLab) & Markdown"]
    SYN --> DB
```

---

## Completed Modules (1–10)

| Module | Status | Key Capabilities |
| --- | --- | --- |
| **M1 — Auth & Research Workspace** | Complete | JWT login/register, bcrypt hashing, rate limiting, user preferences, saved stocks/watchlists, research history, direct Demo login. |
| **M2 — Stock Search & Market Data** | Complete | Ticker/name search (NSE/BSE/NYSE/NASDAQ), OHLCV retrieval, duplicate/missing/inconsistency validation, company profiles, financial statements, SHA-256 provenance. |
| **M3 — Fundamental Analysis Agent** | Complete | Revenue/earnings growth, gross/operating/net margins, debt & liquidity stability, P/E, P/B, ROE, historical & peer comparisons, data-gap detection. |
| **M4 — Technical Analysis Agent** | Complete | SMA (20/50/200), EMA (12/26/50), Wilder RSI-14, MACD, annualized volatility, interactive Plotly charts, predefined technical trend signals. |
| **M5 — News & Sentiment Agent** | Complete | Financial news & official announcements, corporate events (earnings, M&A, regulatory), Positive/Negative/Neutral sentiment, source links & dates, conflicting headlines, non-fabricated `UNAVAILABLE` fallback. |
| **M6 — Risk Analysis Agent** | Complete | Annualized volatility, max drawdown, 95% daily VaR, Sharpe proxy, financial/sector risks, structured cross-agent `conflicting_findings`, missing/outdated info checks, Bull/Base/Bear scenarios. |
| **M7 — LangGraph Supervisor** | Complete | Typed `StateGraph(SupervisorState)` with `supervisor_plan`, conditional retry edge (`should_retry_news`), structured output validation, optional `selected_agents` filtering, and live `routing_trace`. |
| **M8 — AI Research Report Generation** | Complete | Consolidated dossier with downloadable **PDF** & **Markdown** exports, sources & timestamps, limitations, and explicit **Factual Data / Calculated Metric / AI Interpretation** badges. |
| **M9 — Dashboard & Research History** | Complete | Warm Alabaster & Forest Emerald UI, all M2–M8 modules in **both** top navbar & sidebar, live ticker strip, Plotly donut & indicator charts, watchlists, inline PDF/MD exports. |
| **M10 — Testing, Evaluation & Deploy** | Complete | **32/32** automated `pytest` tests, benchmark evaluator (`EVALUATION_REPORT.md`), structured request logging, env-based CORS, Docker Compose, Render, Vercel, and one-click `run.bat`. |

---

## Evaluation Scorecard

Measured by running `python backend/scripts/evaluate_pipeline.py` (full snapshot in [EVALUATION_REPORT.md](EVALUATION_REPORT.md)):

| Metric | Result | Target | Status |
| --- | --- | --- | --- |
| **Calculation Accuracy** | **100.0%** (`5/5` reference checks) | 100% | PASS |
| **Citation Coverage** | **100.0%** | >= 90% | PASS |
| **Citation Correctness** | **100.0%** (valid URLs, hashed, timestamped) | >= 90% | PASS |
| **Agent Completion Rate** | **100.0%** (`6/6` agents) | 100% | PASS |
| **Report Completeness** | **100.0%** (`11/11` required sections) | 100% | PASS |
| **Error Recovery (LangGraph retry)** | **Recovered** (`2` attempts) | Recovered | PASS |
| **End-to-End Response Time** | **950.67 ms** (benchmark) | < 5000 ms | PASS |
| **Operational Cost / Report** | **$0.00** (zero paid LLM token calls) | Minimal | PASS |

---

## Repository Structure

```text
├── frontend/                   # React 19 + Vite + Tailwind CSS + Plotly SPA
│   ├── src/
│   │   ├── api/client.js       # Axios client with JWT interceptor & same-origin /api proxy
│   │   ├── components/         # Navbar, Sidebar, TechnicalCharts, Analysis Panels, Modals
│   │   ├── pages/              # Dashboard, Explorer, AgentRunner, ReportView, History, Watchlist
│   │   └── context/            # Auth & Preferences state
│   ├── vercel.json             # Same-origin /api/* proxy rewrite to Render + SPA routing
│   ├── Dockerfile & nginx.conf
├── backend/                    # FastAPI + SQLAlchemy + LangGraph + ReportLab
│   ├── app/
│   │   ├── core/               # Config, bcrypt, JWT security, rate limiter
│   │   ├── models/             # users, user_preferences, saved_stocks, research_tasks,
│   │   │                       # agent_results, source_documents, research_reports
│   │   ├── routers/            # auth, users, preferences, watchlist, stocks, research
│   │   └── services/
│   │       ├── agents/         # fundamental, technical, news, risk
│   │       ├── research_engine.py   # LangGraph StateGraph Supervisor + Markdown exporter
│   │       ├── report_pdf.py        # Styled ReportLab PDF generator
│   │       └── evaluation_service.py # Accuracy, citation, latency & cost evaluator
│   ├── scripts/
│   │   ├── evaluate_pipeline.py     # Generates EVALUATION_REPORT.md
│   │   └── system_overview.py       # Local DB & system summary
│   ├── tests/                  # 32 pytest unit & integration tests
│   └── Dockerfile
├── docker-compose.yml          # PostgreSQL 16 + FastAPI + Nginx/React
├── render.yaml                 # Render Blueprint (backend + managed Postgres)
├── run.bat                     # One-click Windows local launcher
├── DOCUMENTATION.md            # Full docs, limitations & future enhancements
└── EVALUATION_REPORT.md        # Live benchmark scorecard
```

---

## Quick Start (Local)

### Option 1 — One-Click Windows Launcher
Double-click **`run.bat`** (starts FastAPI on `:8000`, Vite on `:5174`, and opens your browser).

### Option 2 — Manual
```powershell
# Backend
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (new terminal)
cd frontend
npm install
npm run dev -- --port 5174 --strictPort
```

### Option 3 — Docker Compose
```bash
docker compose up --build
```

---

## Running Tests & Evaluation
```powershell
cd backend
pytest tests -v
python scripts/evaluate_pipeline.py
```

---

## Key Differentiators
- **Real LangGraph `StateGraph` orchestration** with conditional retry routing and non-fabricated `UNAVAILABLE` fallbacks.
- **Epistemic transparency** across UI, Markdown, and PDF exports: every key output is tagged as **Factual Data**, **Calculated Metric**, or **AI Interpretation**.
- **Zero-CORS production architecture:** Vercel rewrites `/api/*` same-origin to Render, eliminating browser preflight failures and third-party cookie issues.
- **Standalone + Orchestrated execution:** Every module (`M2`–`M8`) can be run individually from the navbar/sidebar or together through the LangGraph Supervisor.
- **Reproducible, zero-cost evaluation pipeline** proving 100% calculation accuracy, citation coverage, and report completeness.

---

## Documentation
See [DOCUMENTATION.md](DOCUMENTATION.md) for deployment details, project limitations, and future enhancements, and [EVALUATION_REPORT.md](EVALUATION_REPORT.md) for full benchmark metrics.

*Branch maintained by **Sasvanthu G** (`Sasvanthu-G`).*
