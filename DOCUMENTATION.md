# Multi-Agent Stock Research Analyst — Documentation

## Overview
Full-stack AI-powered equity research platform built with **React.js + Vite + Tailwind CSS + Plotly** (frontend), **FastAPI + SQLAlchemy + Alembic + PostgreSQL** (backend), **LangGraph** (Supervisor multi-agent orchestration), and **ReportLab** (styled PDF report generation).

## Modules Completed (1–10)
1. **User Authentication & Workspace** — JWT registration/login, user-specific history, watchlists, preferences, direct demo login.
2. **Stock Search & Market Data Collection** — NSE/BSE/NYSE/NASDAQ search, OHLCV validation (duplicates, missing values, OHLC consistency), financial statements, SHA-256 provenance.
3. **Fundamental Analysis Agent** — Revenue/earnings growth, profitability margins, debt & liquidity stability, P/E, P/B, ROE, peer comparison, data gaps.
4. **Technical Analysis Agent** — SMA (20/50/200), EMA (12/26/50), Wilder RSI-14, MACD, historical volatility, Plotly charts, trend posture.
5. **News & Sentiment Analysis Agent** — Headlines, official announcements, corporate events (earnings, M&A, regulatory), sentiment classification, source links/dates, `UNAVAILABLE` fallback without fabrication.
6. **Risk Analysis Agent** — Annualized volatility, max drawdown, 95% daily VaR, Sharpe proxy, financial/sector risks, cross-agent `conflicting_findings`, Bull/Base/Bear scenarios, missing/outdated info.
7. **LangGraph Supervisor Agent** — `StateGraph(SupervisorState)` with planning node, conditional bounded-retry routing (`should_retry_news`), structured output validation, optional `selected_agents`, and full `routing_trace`.
8. **AI-Powered Research Report Generation** — Consolidated dossier with downloadable **PDF** and **Markdown** reports, clearly distinguishing **Factual Data**, **Calculated Metrics**, and **AI-Generated Interpretations**.
9. **Dashboard & Research History** — Live explorer, all M2–M8 modules in top navbar & sidebar, watchlists, task status tracking, history archive, inline PDF/MD exports.
10. **Testing, Evaluation & Deployment** — Automated pytest suite (`backend/tests/`), benchmark evaluator (`backend/scripts/evaluate_pipeline.py` → `EVALUATION_REPORT.md`), structured request logging, env-based `CORS_ORIGINS`, Docker Compose, Render Blueprint, and Vercel config.

## Running Locally
- **One-click Windows launcher:** Double-click `run.bat` in the repo root.
- **Manual:**
  - Backend: `cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`
  - Frontend: `cd frontend && npm run dev -- --port 5174 --strictPort`
- **URLs:** Frontend `http://localhost:5174/` | Backend `http://127.0.0.1:8000` | Docs `http://127.0.0.1:8000/api/docs`

## Running Evaluation & Tests
```bash
cd backend
pytest tests -v
python scripts/evaluate_pipeline.py
```

## Production Deployment (HTTPS & CORS)
- **Docker Compose:** `docker compose up --build` (starts PostgreSQL 16, FastAPI, and Nginx-served React frontend). Put a TLS reverse proxy (Caddy/Traefik/Cloudflare) in front for HTTPS.
- **Render:** Connect the GitHub repository and deploy using `render.yaml` (automatic HTTPS + managed PostgreSQL). Set `CORS_ORIGINS` to your deployed frontend HTTPS URL.
- **Vercel (Frontend):** Deploy `frontend/` with `frontend/vercel.json` SPA rewrites and configure your backend API URL.

## Project Limitations
- Live market/news retrieval relies on open external feeds (`yfinance`), which can experience rate limiting or missing fields for smaller tickers.
- Sentiment classification uses deterministic financial lexicon and event rules rather than a paid fine-tuned LLM, trading subtle contextual nuance for zero token cost and full reproducibility.
- Historical volatility, drawdown, and VaR are backward-looking and do not guarantee future performance.
- Generated reports are for informational and educational purposes only, not personalized investment advice.

## Future Enhancements
- Optional LLM provider plugin (Gemini/OpenAI) via environment variables for deeper qualitative synthesis and SEC/NSE filing Q&A (RAG).
- Real-time WebSocket streaming of LangGraph node transitions into the UI during execution.
- Portfolio-level correlation, sector benchmark beta comparisons, and scheduled watchlist alerts.
- Role-based team workspaces and automated email/PDF briefing delivery.

