# SAI ANALYSIS — API Documentation

All API routes are mounted under `/api` in `backend/app/main.py` (except `/` and `/api/health`).
Protected endpoints enforce authentication via `Depends(get_current_user)` using the HTTP-only JWT cookie or `Authorization: Bearer <token>` header.

---

## 1. System & Health

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | Root service status |
| `GET` | `/api/health` | Public | Health check and database connectivity status |

---

## 2. Authentication (`/api/auth`)

| Method | Endpoint | Auth | Request / Parameters | Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public | JSON: `full_name`, `email`, `password`, `confirm_password` | `201 Created` user profile |
| `POST` | `/api/auth/login` | Public | JSON: `email`, `password` | `200 OK` + sets HTTP-only JWT cookie |
| `GET` | `/api/auth/me` | Required | — | `200 OK` authenticated user details |
| `POST` | `/api/auth/logout` | Public/Auth | — | `200 OK` clears auth cookie |

---

## 3. Stock Market & Fundamental Analysis (`/api/stocks` & `/api/fundamental`)

| Method | Endpoint | Auth | Parameters | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/stocks/search` | Required | `q` (query string, min length 1) | `StockSearchResponse` |
| `GET` | `/api/stocks/{ticker}/overview` | Required | `ticker` path param | `StockOverviewResponse` |
| `GET` | `/api/stocks/{ticker}/history` | Required | `ticker` path, `period` (`1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`, `max`) | `HistoricalDataResponse` |
| `GET` | `/api/stocks/{ticker}/financials` | Required | `ticker` path param | `FinancialStatementsResponse` |
| `GET` | `/api/stocks/{ticker}/fundamental` | Required | `ticker` path param | `FundamentalAnalysisResponse` |
| `GET` | `/api/fundamental/{ticker}` | Required | `ticker` path param | `FundamentalAnalysisResponse` |

---

## 4. Watchlist, Preferences & Research History

### Watchlist (`/api/watchlist`)
| Method | Endpoint | Auth | Request / Parameters | Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/watchlist` | Required | JSON: `{"ticker": "AAPL"}` | `201 Created` (`SavedStockResponse`); `409` on duplicate |
| `GET` | `/api/watchlist` | Required | — | `200 OK` (`WatchlistResponse`, scoped to `current_user.user_id`) |
| `DELETE` | `/api/watchlist/{saved_stock_id}` | Required | `saved_stock_id` path param | `200 OK` on own record; `404` if missing or owned by another user |

### Preferences (`/api/preferences`)
| Method | Endpoint | Auth | Request / Parameters | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/preferences` | Required | — | Current user's `market` and `analysis_period` |
| `PUT` | `/api/preferences` | Required | JSON: `market`, `analysis_period` | Updated preferences |

### Research Tasks (`/api/research`)
| Method | Endpoint | Auth | Request / Parameters | Response |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/research/tasks` | Required | JSON: `ticker`, `period`, `market` | `201 Created` (`ResearchTaskDetailResponse`) |
| `GET` | `/api/research/history` | Required | — | `ResearchHistoryResponse` (user-scoped) |
| `GET` | `/api/research/tasks/{task_id}` | Required | `task_id` path param | `ResearchTaskDetailResponse` (`404` if not owned by user) |

---

## 5. Dataset Validation Agent (`/api/dataset`)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/dataset/collect-and-validate` | Required | Collect OHLCV dataset and run deterministic validation |
| `GET` | `/api/dataset/reports` | Required | List saved dataset validation reports |
| `GET` | `/api/dataset/reports/{report_id}` | Required | Retrieve single validation report |
| `GET` | `/api/dataset/reports/{report_id}/download` | Required | Download validation report (`format` query param) |

---

## 6. Technical Analysis & ML Forecasting (`/api/technical-analysis`)

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/technical-analysis/{ticker}/trend` | Required | Price trend analysis |
| `GET` | `/api/technical-analysis/{ticker}/sma` | Required | Simple Moving Average (`period`, `window`) |
| `GET` | `/api/technical-analysis/{ticker}/ema` | Required | Exponential Moving Average |
| `GET` | `/api/technical-analysis/{ticker}/rsi` | Required | Relative Strength Index |
| `GET` | `/api/technical-analysis/{ticker}/macd` | Required | MACD indicator |
| `GET` | `/api/technical-analysis/{ticker}/volatility` | Required | Historical volatility |
| `GET` | `/api/technical-analysis/{ticker}/conditions` | Required | Technical conditions summary |
| `GET` | `/api/technical-analysis/{ticker}/ml/trend` | Required | ML trend classification (Task 1) |
| `GET` | `/api/technical-analysis/{ticker}/ml/sma` | Required | ML SMA position prediction (Task 2) |
| `GET` | `/api/technical-analysis/{ticker}/ml/ema` | Required | ML EMA momentum prediction (Task 3) |
| `GET` | `/api/technical-analysis/{ticker}/ml/rsi` | Required | ML RSI regime prediction (Task 4) |
| `GET` | `/api/technical-analysis/{ticker}/ml/macd` | Required | ML MACD momentum prediction (Task 5) |
| `GET` | `/api/technical-analysis/{ticker}/ml/volatility` | Required | ML volatility forecast (Task 6) |
| `GET` | `/api/technical-analysis/{ticker}/ml/conditions` | Required | ML future conditions outlook (Task 8) |
| `GET` | `/api/technical-analysis/{ticker}/ml/summary` | Required | Unified ML summary |
| `GET` | `/api/technical-analysis/{ticker}/ml/price-forecast` | Required | ML actual vs predicted price forecast (+5d / +10d) |

---

## 7. News & Sentiment Agent (`/api/sentiment`)

| Method | Endpoint | Auth | Parameters | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/sentiment/{ticker}/news` | Required | `days` (1–90), `limit` (1–50) | `FinancialNewsResponse` |
| `GET` | `/api/sentiment/{ticker}/announcements` | Required | `days` (1–365), `limit` (1–50) | `OfficialAnnouncementsResponse` |
| `GET` | `/api/sentiment/{ticker}/events` | Required | `days` (1–365), `limit` (1–50) | `CorporateEventsResponse` |
| `GET` | `/api/sentiment/{ticker}/developments` | Required | `days` (1–365), `limit` (1–50) | `FinancialDevelopmentsResponse` |
| `GET` | `/api/sentiment/{ticker}/classify` | Required | `days` (1–365), `limit` (1–50) | `NewsSentimentClassificationResponse` |
| `GET` | `/api/sentiment/{ticker}/conflicts` | Required | `days` (1–365), `limit` (1–50) | `ConflictsUncertaintyResponse` |
