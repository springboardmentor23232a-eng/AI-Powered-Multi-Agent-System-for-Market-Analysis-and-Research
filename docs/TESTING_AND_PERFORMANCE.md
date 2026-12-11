# SAI ANALYSIS — Testing & Performance Report

## 1. Automated Verification Results

### Backend Full Regression Suite
- **Command**: `.\venv\Scripts\pytest.exe backend\tests -q`
- **Result**: **321 passed, 0 failed, 0 skipped, 23 warnings** in **76.44s (0:01:16)** (reduced from `215.21s` prior to caching and concurrency optimizations).
- **Coverage**: Modules 1–5 including authentication, user preferences, watchlist isolation/persistence, dataset validation, fundamental analysis, technical analysis & ML forecasting, and all 7 Module 5 news & sentiment test suites.

### Frontend Lint (`oxlint`)
- **Command**: `cd frontend; npm run lint`
- **Result**: **0 errors, 10 warnings** across 70 files (`169ms`).
  - Warnings are non-blocking: `react(purity)` on `new Date()` in footers (4), `react(set-state-in-effect)` on async fetch/mount effects (4), `eslint(no-unused-vars)` on `emaData` in `TechnicalOverviewCard.jsx` (1), and `react(preserve-manual-memoization)` in `TechnicalAnalysisDashboard.jsx` (1).

### Frontend Production Build (`vite build`)
- **Command**: `cd frontend; npm run build`
- **Result**: **Passed in 1.76s** (`2338` modules transformed).
- **Bundle Breakdown**:
  - Main chunk (`index-CM1qwheB.js`): **531.68 kB** (`137.78 kB` gzip) — reduced from `1,162.65 kB` (`314.09 kB` gzip).
  - Lazy chunks: `TechnicalAnalysisDashboard` (`167.45 kB`), `NewsSentimentDashboard` (`35.13 kB`), `jspdf.es.min` (`399.72 kB`), `jspdf.plugin.autotable` (`30.30 kB`).

### Cache Correctness & Watchlist E2E Verification (`TestClient(app)`)
- Verified `TTLCache` key isolation across tickers (`ohlcv:AAPL:1mo` vs `ohlcv:MSFT:1mo`) and timeframes (`ohlcv:AAPL:1mo` vs `ohlcv:AAPL:6mo`), plus TTL expiration (`0.2s` -> `None` after `0.25s`).
- Verified multi-user watchlist isolation: User A added `AAPL` (`201 Created`), duplicate `POST` returned `409 Conflict`, User B saw `0` items and received `404 Not Found` attempting to delete User A's item, and User A deleted `AAPL` (`200 OK`).
- Verified `jspdf` + `jspdf-autotable` produces valid `%PDF-1.3` output (`4,118` bytes) in Node ESM.

---

## 2. Measured Performance (Before vs. After)

Measured in-process via FastAPI `TestClient(app)` against live `yfinance` / SEC EDGAR providers:

| Operation | Before | After (Cold / Warm Median / Warm p95) | Optimization |
| :--- | :--- | :--- | :--- |
| **Stock search** | `1688.8 ms` | `1110.9 ms` / **`5.3 ms`** / `7.5 ms` | 120s TTL cache (`market_cache`) |
| **Stock overview** | `802.0 ms` | `414.8 ms` / **`5.7 ms`** / `6.5 ms` | 60s TTL cache |
| **Fundamental analysis** | `9527.6 ms` | `4303.2 ms` / **`6.1 ms`** / `7.0 ms` | Concurrent `overview` + `financials` fetch + 300s TTL cache |
| **Financial statements** | `572.1 ms` | `9.2 ms` / **`5.2 ms`** / `5.8 ms` | 300s TTL cache |
| **Technical analysis (SMA)** | *Not measured in baseline* | `271.8 ms` / **`6.4 ms`** / `7.9 ms` | Cached `get_historical_ohlcv` (120s TTL) |
| **News retrieval** | `1712.6 ms` | `345.3 ms` / **`150.4 ms`** / `264.0 ms` | Cached `get_company_overview` |
| **Sentiment classification** | `2464.8 ms` | `1317.2 ms` / **`10.9 ms`** / `76.2 ms` | Parallel announcements + news + cached SEC ticker/submissions |
| **Conflicts & uncertainty** | `1167.7 ms` | `138.5 ms` / **`6.9 ms`** / `7.7 ms` | Parallel announcements + news + cached SEC ticker/submissions |
| **Multi-agent research workflow** | *Not measured in baseline* | `1344.2 ms` / **`1033.5 ms`** / `1173.9 ms` | Concurrent `overview` + `history` + `financials` (`ThreadPoolExecutor(3)`) |
| **Initial JS bundle** | `1,162.65 kB` | **`531.68 kB`** (`137.78 kB` gzip) | Dynamic `import()` for `jspdf` + `React.lazy` agent dashboards |

---

## 3. Pending / Unverified Items
- **Live Browser Verification Pending**: Automated Chrome DevTools verification could not run because `DevToolsActivePort` was unavailable (`ENOENT`). Live browser network waterfall timings, interactive DOM flows (watchlist favorites/reordering/refresh persistence), visual inspection of chart animations, and browser-triggered `.pdf` file downloads remain **unverified** until Chrome remote debugging is enabled.
