# SAI ANALYSIS — System Architecture

## 1. High-Level Topology

```mermaid
flowchart LR
    UI["React 19 + Vite SPA\n(Dashboard, Watchlist, Agent Views, PDF Export)"] -->|"HTTP + JWT Cookie / Bearer\n(/api/*)"| API["FastAPI Backend\n(app/main.py)"]
    API --> AUTH["Core Auth & Dependencies\n(core/database.py, dependencies.py)"]
    API --> CACHE["In-Memory TTLCache\n(core/cache.py: market_cache)"]
    API --> AGENTS["Multi-Agent Modules\n(Dataset, Fundamental, Technical/ML, News/Sentiment)"]
    AUTH --> DB[("PostgreSQL / SQLite\n(users, saved_stocks, user_preferences,\nresearch_tasks, research_reports)")]
    AGENTS --> EXT["External Providers\n(yfinance, Finnhub, SEC EDGAR, NSE/BSE)"]
```

---

## 2. Folder Structure & Key Files

### Backend (`backend/app/`)
- `main.py` — FastAPI application entry point, CORS/exception handlers, and router registration (`/api/auth`, `/api/stocks`, `/api/research`, `/api/watchlist`, `/api/preferences`, `/api/dataset`, `/api/fundamental`, `/api/technical-analysis`, `/api/sentiment`).
- `core/`
  - `config.py` — Environment settings (`DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS`, etc.).
  - `database.py` — SQLAlchemy engine (`pool_pre_ping=True`; PostgreSQL `pool_size=10`, `max_overflow=20`, `pool_recycle=1800`), `SessionLocal`, `Base`, `get_db()`, and `init_db()`.
  - `cache.py` — Thread-safe `TTLCache` (`market_cache`, max 1024 entries) for user-independent market/SEC/news/fundamental responses.
- `models/`
  - `user.py` (`users`), `saved_stock.py` (`saved_stocks`), `user_preference.py` (`user_preferences`), `research_task.py` (`research_tasks`), `research_report.py` (`research_reports`).
- `routes/` — Core platform routers (`auth.py`, `stocks.py`, `research.py`, `watchlist.py`, `preference.py`).
- `services/` — Business services (`research_service.py`, `watchlist_service.py`, `stock_service.py`, `fundamental_service.py`, `security.py`, `validation_service.py`).
- `shared/` — Shared market data provider (`shared/services/stock_data_service.py`), ticker validation (`shared/services/validation_service.py`), and shared Pydantic schemas (`shared/schemas/`).
- `agents/`
  - `dataset_validation/` — Module 2 OHLCV validation engine & report routes.
  - `fundamental_analysis/` — Module 3 fundamental ratios, peer benchmarking & integrity audit.
  - `technical_analysis/` — Module 4 technical indicators + `scikit-learn` ML forecasting.
  - `news_sentiment/` — Module 5 news retrieval (`providers.py`), official announcements (`announcement_providers.py`), events (`events.py`), developments (`developments.py`), sentiment (`sentiment_engine.py`), source validation (`source_utils.py`), and conflict detection (`conflicts.py`).
  - `risk_analysis/`, `supervisor/` — Planned Modules 6 & 7 placeholders.

### Frontend (`frontend/src/`)
- `App.jsx` — React Router routes (`/register`, `/login`, `/dashboard`) and `<CursorEffect />`.
- `index.css` — Deep navy/charcoal terminal tokens, semantic badges, SVG chart animations (`animate-chart-line`, `animate-chart-bar`), and `@media (prefers-reduced-motion: reduce)`.
- `config/agentRegistry.js` — Declarative agent registry with `React.lazy` code splitting for `TechnicalAnalysisDashboard` and `NewsSentimentDashboard`.
- `pages/` — `LoginPage.jsx`, `RegisterPage.jsx`, `DashboardPage.jsx` (with `AbortController` research cancellation).
- `components/`
  - `terminal/` — `TerminalSidebar.jsx`, `TerminalCommandBar.jsx`, `TerminalOverviewWorkspace.jsx`, `WorkspaceViewSwitcher.jsx`.
  - `watchlist/` — `WatchlistSection.jsx` (Add ticker, search, favorites, reorder, column toggles, research, remove), `WatchlistManager.jsx`, `WatchlistItem.jsx`.
  - `market/` — `StockPerformanceChart.jsx`, `chartHelpers.js`.
  - `research/` — `ResearchHistorySection.jsx`, `ReportModal.jsx`.
  - `ui/` — `PDFExportButton.jsx`, `CursorEffect.jsx`, `AnimatedCard.jsx`, `AnimatedChartWrapper.jsx`, `ReportHeader.jsx`, `ReportFooter.jsx`, `Spinner.jsx`, `AlertBanner.jsx`.
- `utils/pdfReportGenerator.js` — Lazy-loads `jspdf` and `jspdf-autotable` on export.
- `agents/` — Module-specific UI dashboards (`datasetValidation/`, `fundamentalAnalysis/`, `technicalAnalysis/`, `newsSentiment/`, `riskAnalysis/`, `supervisor/`).

---

## 3. Database Schema & Relationships

Verified directly from SQLAlchemy `Base.metadata.tables`:

```mermaid
erDiagram
    users ||--o{ saved_stocks : "owns"
    users ||--o| user_preferences : "configures"
    users ||--o{ research_tasks : "initiates"
    research_tasks ||--o| research_reports : "produces"

    users {
        INTEGER user_id PK
        VARCHAR_100 full_name
        VARCHAR_255 email
        VARCHAR_255 password_hash
        DATETIME created_at
    }
    saved_stocks {
        INTEGER saved_stock_id PK
        INTEGER user_id FK
        VARCHAR_20 ticker
        DATETIME created_at
    }
    user_preferences {
        INTEGER preference_id PK
        INTEGER user_id FK
        VARCHAR_20 market
        VARCHAR_20 analysis_period
        DATETIME updated_at
    }
    research_tasks {
        INTEGER task_id PK
        INTEGER user_id FK
        VARCHAR_20 ticker
        VARCHAR_255 company_name
        VARCHAR_50 market
        VARCHAR_20 requested_period
        VARCHAR_20 status
        DATETIME created_at
        DATETIME completed_at
    }
    research_reports {
        INTEGER report_id PK
        INTEGER task_id FK
        JSON report_content
        JSON overview_data
        JSON history_data
        TEXT summary
        TEXT limitations
        DATETIME created_at
    }
```

---

## 4. Caching & Concurrent Execution Architecture
- **Cache Isolation**: `market_cache` (`TTLCache`) caches only user-independent market/SEC/analytical payloads keyed by normalized parameters (e.g. `search:{q}`, `overview:{ticker}`, `ohlcv:{ticker}:{period}`, `financials:{ticker}`, `fundamental:{ticker}`, `sec:ticker_to_cik`, `sec:sub:{cik}`). Auth, watchlist, preferences, and user research history are never cached in `market_cache`.
- **Concurrency**:
  - `research_service.py`: Runs `get_company_overview`, `get_historical_ohlcv`, and `get_financial_statements` concurrently in `ThreadPoolExecutor(max_workers=3)` (25s timeout); DB commits remain strictly on the request thread.
  - `routes/stocks.py`: Runs `get_company_overview` and `get_financial_statements` concurrently in `ThreadPoolExecutor(max_workers=2)` before `run_fundamental_analysis`.
  - `news_sentiment/agent.py`: Runs `retrieve_official_announcements` and `retrieve_financial_news` concurrently in `ThreadPoolExecutor(max_workers=2)` (20s timeout) with partial failure resilience.
