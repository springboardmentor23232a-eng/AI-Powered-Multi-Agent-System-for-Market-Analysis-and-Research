# Project limitations and future enhancements

## Limitations (what this system does NOT do)
**Not investment advice.** Every statement is a rule-based reading of past data or a calculated number. There are no predictions, price targets or buy/sell calls, and the optional AI summary is rejected if it sounds like advice or contains a number that is not in the analysis.

**Data**
- Prices, financials, news and the volatility index come from Yahoo Finance's unofficial public endpoints (no key). They can change, rate-limit or block at any time; Yahoo's terms are meant for personal use. The system then reports "unavailable" instead of guessing.
- Official announcements: SEC EDGAR (US) and the BSE announcements API (India, 20 mapped stocks). The BSE API may block automated requests; the report then says so. Announcement documents are listed and event-tagged, but their text is **not read or scored**.
- News is scored from headline and summary only (keyword/lexicon rules, with an "uncertain wording" flag) - not from the full article, and it can misread sarcasm or context.
- The Kaggle financial-statements file covers 12 large companies (2009-2023), amounts in USD millions; other companies use Yahoo's statements (usually the latest 4 years). Valuation ratios (P/E, P/B) are refused when financials are older than a year or in another currency.
- Economic indicators are limited to the VIX / India VIX volatility index. GDP, inflation or interest-rate series are not included.
- Sector peers: the dataset's categories first, otherwise Yahoo's "similar companies" (needs at least 2 with usable financials). Peer medians are small samples.
- Markets: NSE, BSE, NASDAQ, NYSE; daily bars only (no intraday, no corporate-action adjustment checks beyond Yahoo's adjusted close).

**Analysis**
- Technical indicators and chart patterns (support/resistance, double top/bottom, breakouts) are simple deterministic rules on daily data; they describe history and are not forecasts. No machine-learning model is used.
- Risk scenarios are percentiles of past 21-day returns. They ignore events that never occurred in the sample.
- Sector, regulatory, geopolitical and ESG risks are not quantified.
- The Supervisor is a fixed plan with bounded retries (default 2). It is not an open-ended planner that can invent new agents.

**Engineering**
- Rate limiting is in memory per server process (use a shared store such as Redis, or proxy limits, when running several instances). Background tasks run inside the API process; a restart while a task is Processing leaves it stuck (re-run it).
- No email verification, password reset, MFA or admin role. Tables are created automatically and small column additions are handled by `ensure_columns`; use Alembic for larger schema changes.
- Reports store at most the latest 300 daily bars, so recalculation checks for 5-year windows are partly skipped.
- Evaluation proves arithmetic and traceability (a second implementation of the same formulas; citations point to stored retrievals). It cannot prove the publisher's article says what the headline implies, or that a formula suits every company.
- The free-text request box is a keyword/rule parser, not a language model: it understands ticker or company name, market words and period words ("1 year", "6 months", "5y"), not arbitrary questions. The "executive summary written by" label tells whether the rule-based engine or an AI model wrote it; interpretations are always rule-based.
- *Verify links* needs internet on the server and some sites answer 403/429 to bots (shown as "blocked", not broken). It is on demand and not part of the automatic score.
- Not verified from the development sandbox (no internet / Docker daemon): live provider responses, the Docker image build, the cloud deployment and the GitHub Actions run. Run `python -m app.tools.check_live` and follow `DEPLOY.md` on your side.

## Future enhancements
1. Read announcement documents (10-K/10-Q/8-K, BSE PDFs) with an LLM that must quote the passage it relies on, and score them.
2. Add paid or official data feeds (e.g. Polygon, Alpha Vantage, NSE/BSE licensed data) behind the existing provider switch, plus caching to save calls.
3. Economic indicators (FRED / RBI / MOSPI series) and sector indices as additional Risk inputs.
4. Backtest the pattern rules and the risk thresholds, then tune them with evidence.
5. A job queue (Celery/RQ or Postgres-based) with progress streaming (SSE/WebSocket) instead of polling.
6. Alembic migrations, email verification, password reset, MFA, per-user quotas and an admin dashboard.
7. Redis-backed rate limiting and response caching; horizontal scaling.
8. Portfolio view: combine saved stocks, correlation and diversification risk; scheduled re-runs with alerts.
9. Larger evaluation set with human-labelled citations, and tracking quality over time.
