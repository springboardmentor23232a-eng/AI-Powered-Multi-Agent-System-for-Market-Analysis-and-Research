# SAI ANALYSIS — Project Report

## 1. Executive Summary
**SAI ANALYSIS — Multi-Agent Stock Research Analyst** is a full-stack financial research web application built with React 19, Vite, Tailwind CSS, FastAPI, and PostgreSQL/SQLAlchemy. It provides authenticated multi-user workspaces, persistent per-user watchlists and preferences, multi-market stock search (`NSE`, `BSE`, `NASDAQ`, `NYSE`), and five completed analytical modules covering data validation, fundamental analysis, technical indicators & ML forecasting, and financial news & sentiment analysis.

---

## 2. Implemented Modules & Workflows

### Module 1 — Authentication, Watchlist, Preferences & Research Workspace
- **Authentication (`backend/app/routes/auth.py`)**: Registration, login, current-user inspection (`/api/auth/me`), and logout using JWT tokens stored in HTTP-only cookies (with Bearer token support).
- **Watchlist (`backend/app/routes/watchlist.py`, `frontend/src/components/watchlist/WatchlistSection.jsx`)**: Per-user PostgreSQL persistence in `saved_stocks` with ticker normalization, duplicate prevention (`409 Conflict`), and strict `user_id` isolation. The frontend supports adding tickers, searching/filtering, pinning favorites, reordering, toggling columns (`Exchange`, `Saved Date`), and one-click stock research.
- **User Preferences (`backend/app/routes/preference.py`)**: Persists default `market` and `analysis_period` per user in `user_preferences`.
- **Research History (`backend/app/routes/research.py`, `backend/app/services/research_service.py`)**: Executes `Pending -> Processing -> Completed` workflows and persists `ResearchTask` and `ResearchReport` records in PostgreSQL.

### Module 2 — Stock Search, Market Data & Dataset Validation
- **Market Data (`backend/app/shared/services/stock_data_service.py`)**: Provides symbol search (`yfinance` + predefined universe), company overview, historical OHLCV candles, and financial statements.
- **Dataset Validation (`backend/app/agents/dataset_validation/`)**: Runs deterministic OHLCV validation rules, stores validation reports, and supports report listing and downloads via `DatasetValidationDashboard.jsx`.

### Module 3 — Fundamental Analysis Agent
- **Backend (`backend/app/agents/fundamental_analysis/agent.py`)**: Evaluates revenue/earnings growth, profitability, financial stability, valuation ratios, historical comparisons, peer benchmarking, and data integrity.
- **Frontend (`FundamentalAnalysisView.jsx`, `FinancialStatementsView.jsx`)**: Displays multi-tab fundamental metrics and annual/quarterly Income Statement, Balance Sheet, and Cash Flow tables.

### Module 4 — Technical Analysis & ML Forecasting Agent
- **Backend (`backend/app/agents/technical_analysis/`)**: Computes Trend, SMA, EMA, RSI, MACD, Historical Volatility, and Technical Conditions, plus scikit-learn ML classification/forecasting endpoints (`/ml/trend`, `/ml/sma`, `/ml/ema`, `/ml/rsi`, `/ml/macd`, `/ml/volatility`, `/ml/conditions`, `/ml/summary`, `/ml/price-forecast`).
- **Frontend (`TechnicalAnalysisDashboard.jsx`)**: Renders interactive SVG charts (`HistoricalPriceChart.jsx`, `SMAChart.jsx`, `ActualVsPredictedPriceChart.jsx`, `MultiStockComparisonView.jsx`, etc.) with `animate-chart-line` / `animate-chart-bar` animations and `prefers-reduced-motion` support.

### Module 5 — News & Sentiment Agent (Tasks 1–7)
- **Task 1 — Financial News Retrieval (`providers.py`)**: `FinnhubNewsProvider` (optional `FINNHUB_API_KEY`) with `YFinanceNewsProvider` fallback, normalization, and deduplication.
- **Task 2 — Official Company Announcements (`announcement_providers.py`)**: `NSEBSEAnnouncementProvider` and `SECSubmissionsProvider` (SEC EDGAR `company_tickers.json` + `submissions/CIK*.json`) with 8-category deterministic classification.
- **Task 3 — Corporate Event Summaries (`events.py`)**: Evidence-grounded extraction separating `event_date` from `publication_date`.
- **Task 4 — Financial Developments (`developments.py`)**: Materiality (`High`/`Medium`/`Low`) and impact direction classification.
- **Task 5 — News Sentiment Classification (`sentiment_engine.py`)**: Financial-domain lexicon + negation-aware scoring (`[-1.0, +1.0]`) with confidence flags.
- **Task 6 — Source Traceability (`source_utils.py`)**: Strict `http://`/`https://` URL validation and timezone-preserving date normalization.
- **Task 7 — Conflicting Reports & Uncertainty (`conflicts.py`)**: Cross-source figure/date contradiction detection and speculative/unverified claim flagging.

---

## 3. Cross-Cutting Upgrades Implemented
- **Financial Terminal UI**: Deep navy/charcoal surfaces (`#050a14`, `#070e1d`, `#0a1224`), cyan/blue primary interactions, semantic teal/amber/violet/red indicators, and a restrained desktop-only `CursorEffect.jsx`.
- **On-Demand PDF Export (`frontend/src/utils/pdfReportGenerator.js`, `PDFExportButton.jsx`)**: Dynamically imports `jspdf` and `jspdf-autotable` only when exporting, generating branded multi-page PDFs across Terminal Overview, Research Reports, Fundamental Analysis, Financial Statements, Technical Analysis, Multi-Stock Comparison, Dataset Validation, and all 6 News & Sentiment tabs.
- **Performance Optimization**: Added thread-safe `TTLCache` (`backend/app/core/cache.py`), concurrent `ThreadPoolExecutor` execution in `research_service.py`, `stocks.py`, and `news_sentiment/agent.py`, PostgreSQL connection pooling in `core/database.py`, `AbortController` request cancellation in `DashboardPage.jsx`, and `React.lazy` code splitting in `agentRegistry.js`.

---

## 4. Known Limitations & Pending Verification
- **Live Browser QA Pending**: Automated Chrome DevTools browser inspection could not run because `DevToolsActivePort` was unavailable in this environment. Live DOM rendering, interactive click flows, and browser-triggered `.pdf` downloads remain unverified in a real browser.
- **Planned Modules**: Module 6 (Risk Analysis) and Module 7 (Supervisor Agent) are scaffolded as planned placeholders.
- **In-Memory Cache Scope**: `market_cache` is process-local in memory (suitable for single-worker dev/deployment; multi-worker deployments would need Redis).
