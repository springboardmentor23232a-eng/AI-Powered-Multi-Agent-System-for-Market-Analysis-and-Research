# Module 5: News & Sentiment Agent (Active)

Implemented six-tab financial intelligence and sentiment workspace in `NewsSentimentDashboard.jsx` backed by `backend/app/agents/news_sentiment/`:

1. **Financial News** — Real-time news retrieval (`Finnhub` primary when configured, `yfinance` fallback) with publisher attribution, deduplication, and lookback filtering.
2. **Official Announcements** — Regulatory filings and exchange disclosures (SEC EDGAR, NSE/BSE corporate announcements).
3. **Corporate Events** — Categorized corporate actions (Earnings, Dividends, M&A, Board Decisions, Management Changes) with extracted figures and event dates.
4. **Financial Developments** — Material financial development tracking with structured impact classifications.
5. **Sentiment Classification** — Deterministic polarity (`Positive`, `Negative`, `Neutral`) with confidence scores and calibrated explanations.
6. **Conflicts & Uncertainty** — Pairwise cross-source figure/date conflict detection, unverified/rumor flagging, and source comparison evidence cards.

Includes ticker-scoped state isolation and complete section PDF export via `pdfReportGenerator.js`.
