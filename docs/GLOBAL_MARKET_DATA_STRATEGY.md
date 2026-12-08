# Global Market Data Strategy (Free-Tier First)

## 1. Architectural Principle: Canonical Security Identity
Never assume a raw ticker uniquely identifies an equity globally (e.g., `RELIANCE` trades on both `NSE` and `BSE`; `META` is `NASDAQ`). Every market-data adapter normalizes requests through a canonical security identity:
- **Fields:** `market` (`NSE`, `BSE`, `NASDAQ`, `NYSE`), `ticker` (exchange symbol), `provider_symbol` (e.g., `.NS`, `.BO`, or bare US ticker), `company_name`, `currency` (`INR`, `USD`), `timezone` (`Asia/Kolkata`, `America/New_York`), `close_time`, `close_buffer_minutes`.
- **Current Registry:** `backend/app/data/markets.py` (`MARKET_REGISTRY`), with `normalize_ticker` and `provider_symbol` in `backend/app/services/market_data.py`.

---

## 2. Current & Candidate Free-Tier Providers (Honest Assessment)

| Provider | Current Status | Exchange Coverage | Statements & Profiles | Limits, Licensing & Observed Reliability |
|---|---|---|---|---|
| **Yahoo Finance (`yfinance`)** | **Implemented** (`YahooProvider`) | `NSE` (`.NS`), `BSE` (`.BO`), `NASDAQ`, `NYSE` + dynamic search | Annual financials, balance sheet, cashflow, profile (`t.info`) | Unofficial library; schema/rate limits can change without notice. Observed in 59-ticker run: `100%` OHLCV on `NSE`/`NASDAQ`/`NYSE`, **14/20 `BSE` `.BO` tickers had null OHLC rows** (dropped by `validate_ohlcv`). `NESTLEIND` had incomplete newest FY column; 6 NSE banks/NBFCs lacked `gross_profit`/`ebit`/`current_assets`. |
| **Google News RSS** | **Implemented** (`GoogleNewsRssProvider`) | Global (`hl`/`gl`/`ceid` per market) | Headlines, links, snippets, `pubDate`, `source` | Free public RSS; no full article text; 30-day filter; `3/20` NSE and `7/20` BSE tickers returned `unavailable` in 59-ticker run. |
| **SEC EDGAR (US)** | **Implemented (Stage 3)** (`SecEdgarProvider`) | `NASDAQ`, `NYSE` (US-domiciled issuers) | Official `10-K` / `10-Q` / `8-K` filings | Free public SEC API using configurable `SEC_EDGAR_USER_AGENT`; optional & failure-tolerant in `NewsAgent` (falls back to secondary news if unreachable). |
| **Alpha Vantage / FMP** | **Candidate** (not integrated) | US + select international | Statements, quotes, ratios | Free tiers heavily quota-limited (e.g., 25 req/day on Alpha Vantage free tier); unsuitable as primary multi-ticker batch source without caching. |
| **NSE / BSE Direct Scraping** | **Blocked (C4)** | `NSE`, `BSE` | Official corporate announcements | Tested in `docs/LIMITATIONS_AND_FUTURE_WORK.md`: BSE returned HTTP `403`; NSE reset connections. Not integrated; requires written authorization or licensed feed. |

---

## 3. Rollout & Data-Quality Rules
1. **Initial Supported Markets:** `NSE` (20 curated + dynamic), `BSE` (20 curated + dynamic), `NASDAQ` (10 curated + dynamic), `NYSE` (9 curated + dynamic).
2. **Subsequent Expansion:** `LSE` or other exchanges only after adapter validation and session-cutoff verification.
3. **Freshness & Cutoff:** Unfinished same-day intraday bars retrieved before market close + buffer (`16:00 IST` for NSE/BSE; `16:30 America/New_York` for NASDAQ/NYSE) are dropped; pre-close snapshots expire after close.
4. **No Synthetic Fallbacks in Production:** Unavailable providers return explicit `unavailable` status and limitations; synthetic providers are strictly gated for tests/dev seeding.

