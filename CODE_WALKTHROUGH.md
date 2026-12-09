# Code walkthrough

| Component | Role |
|---|---|
| `backend/app/routers/auth.py` | Account registration, sign-in, token cookies and optional Google OAuth |
| `backend/app/services/fundamentals.py` | Local catalog, fiscal-year metrics, benchmarks, bundled model and optional headline CSV |
| `backend/app/routers/market_data.py` | Authenticated dataset search and fundamental analysis endpoints |
| `backend/app/routers/workspace.py` | Preferences, watchlist, research history and persisted report snapshots |
| `frontend/src/MarketDataView.jsx` | Company search, year selection and saving reports |
| `frontend/src/FundamentalAnalysis.jsx` | Charts, peer benchmarking, model diagnostics and headline sentiment |
| `backend/app/services/prices.py` | Local OHLCV validation and technical indicators |
| `backend/app/services/research.py` | LangGraph stages and PDF export |
| `backend/app/routers/trading.py` | Simulated orders and per-account paper portfolio |
| `frontend/src/ResearchExtras.jsx` | Price charts, evaluation, source logs and trading UI |
| `frontend/src/App.jsx` | Workspace navigation and saved research report viewer |

The dashboard retrieves a fiscal-year report from `GET /api/market/fundamentals/{ticker}`. Saving via `POST /api/research-tasks` computes the selected fiscal year server-side and writes `research_tasks`, `research_reports`, `agent_results`, and `source_documents` together. The history endpoint checks task ownership before returning the stored snapshot.
