# SAI ANALYSIS — Multi-Agent Stock Research Analyst

**Enterprise-grade full-stack financial intelligence and stock research terminal** combining a public interactive fintech landing page (`/`), JWT authentication (`/login`, `/register`), PostgreSQL-persisted watchlists and research history (`/dashboard`), and five active analytical modules.

**Milestone:** Modules 1–5 Complete + Public Landing Page
**Frontend Stack:** React 19.3.1, Vite 8.3.6, Tailwind CSS 3.4.19, GSAP + ScrollTrigger, Lenis, `lucide-react`, `react-router-dom`, `jspdf` / `jspdf-autotable`
**Backend Stack:** FastAPI, SQLAlchemy, PostgreSQL (with SQLite fallback for local testing), Pydantic v2, `yfinance`, `scikit-learn`, `xgboost`, `httpx`

---

## Application Routes

| Route | Purpose |
| :--- | :--- |
| `/` | Public cinematic landing page introducing Modules 1–5, interactive chart previews, custom desktop cursor, and platform navigation |
| `/login` | User authentication sign-in (`/api/auth/login`) |
| `/register` | New user registration (`/api/auth/register`) |
| `/dashboard` | Protected Research Terminal workspace (supports `?workspace=<agent-id>` deep links) |

---

## Implemented Modules

| Module | Capability | Key Components |
| :--- | :--- | :--- |
| **Module 1** | Authentication, Watchlist, Preferences, Research Workspace & Public Landing Page | `auth.py`, `watchlist.py`, `preference.py`, `research.py`, `LandingPage.jsx`, `DashboardPage.jsx`, `WatchlistSection.jsx` |
| **Module 2** | Stock Search, Market Data Collection & Dataset Validation | `stock_data_service.py`, `agents/market_data/`, `agents/dataset_validation/`, `MarketDataDashboard.jsx`, `DatasetValidationDashboard.jsx` |
| **Module 3** | Fundamental Analysis & Financial Statements | `agents/fundamental_analysis/`, `FundamentalAnalysisView.jsx`, `FinancialStatementsView.jsx` |
| **Module 4** | Technical Analysis, ML Forecasting & Multi-Stock Comparison | `agents/technical_analysis/` (Trend, SMA, EMA, RSI, MACD, Volatility, Conditions, ML Forecasts, Multi-Stock Comparison), `TechnicalAnalysisDashboard.jsx` |
| **Module 5** | News & Sentiment Agent (6 Views + Conflict Detection) | `agents/news_sentiment/` (Financial News, Official Announcements, Corporate Events, Financial Developments, Sentiment Classification, Source Traceability, Conflicts & Uncertainty), `NewsSentimentDashboard.jsx` |

> **Planned Scaffolds (Not Implemented):** `agents/risk_analysis/` (Module 6) and `agents/supervisor/` (Module 7) remain placeholder/teaser scaffolds only.

---

## Documentation Index

- **[Project Report](docs/PROJECT_REPORT.md)** — Executive summary, implemented workflows across Modules 1–5, UI/PDF/Watchlist upgrades, and known limitations.
- **[System Architecture](docs/ARCHITECTURE.md)** — Backend/frontend folder structure, database schema & ER relationships, TTL caching (`market_cache`), and concurrent execution model.
- **[API Documentation](docs/API_DOCUMENTATION.md)** — Complete REST endpoint reference with HTTP methods, authentication requirements, parameters, and response models.
- **[Setup Guide](docs/SETUP_GUIDE.md)** — Local installation, environment variables (`backend/.env.example`), database setup, and dev/production commands.
- **[Testing & Performance](docs/TESTING_AND_PERFORMANCE.md)** — Verified regression results (`321 passed`), frontend lint (`0 errors, 10 warnings`) and build (`1.76s`), measured before/after latencies, and pending live-browser verification disclosure.

---

## Quick Start

### Backend
```powershell
.\venv\Scripts\activate
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

### Verification Summary
- **Backend Tests (`.\venv\Scripts\pytest.exe backend\tests -q`)**: **322 passed, 0 failed, 23 warnings** (`99.84s`).
- **Frontend Lint (`npm run lint`)**: **0 errors, 10 warnings** (`oxlint` across `74` files).
- **Frontend Production Build (`npm run build`)**: **Passed in 3.01s** (`2355` modules transformed; code-split `LandingPage` chunk `195.77 kB`).
- **Live Browser & PDF QA (Chrome CDP)**: **Verified** — Landing page verified at `1440×900`, `1280×800`, `768×1024`, and `390×844` with `0` horizontal overflow and `0` console errors; Terminal Overview, Market Data, Fundamental Analysis, Technical Analysis, ML Forecast, Multi-Stock Comparison (`TCS.NS` + `INFY.NS`), and News & Sentiment PDF exports verified (Watchlist and Research Archive PDFs blocked only by empty test-account data; live Finnhub provider unverified without API key, using `yfinance` fallback).
