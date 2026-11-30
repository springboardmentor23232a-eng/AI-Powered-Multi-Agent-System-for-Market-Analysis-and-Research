# Limitations and Future Work

## 1. Data Source Constraints
- **Unofficial data providers:** Market prices, company profiles, and financial statements are retrieved via the unofficial `yfinance` Python library, and news headlines come from the public Google News RSS feed. Neither is a licensed institutional feed, and upstream schema or availability changes can occur without notice.
- **Official company announcements (C4 — Not Integrated):** Automated retrieval from BSE and NSE announcement pages was tested once per exchange with a clear `User-Agent` (BSE returned HTTP 403; NSE reset the connection; terms pages could not be retrieved). Because automated access is not confirmed as permitted, official exchange announcements are not integrated. Unblocking this requires written authorization or a licensed exchange/corporate-filings feed with explicit rate limits.
- **Sector-specific statement gaps:** Live inspection of the 20-ticker NSE universe shows that all 6 banks and NBFCs (`HDFCBANK`, `ICICIBANK`, `SBIN`, `KOTAKBANK`, `AXISBANK`, `BAJFINANCE`) lack `operating_income`, `gross_profit`, `ebit`, `current_assets`, and `current_liabilities` on Yahoo Finance. Leverage (`debt_to_equity`) and operating margin are excluded from scoring, criteria, risk flags, and peer medians for `Financial Services`, with a visible limitation. `NESTLEIND`'s newest fiscal column is also incomplete on Yahoo; the Fundamental agent skips incomplete newer columns (C7) and reports the fiscal year actually used.

## 2. Citation Audit & Verification Limits
- **Self-consistency vs. independent truth:** Automated verification checks that `FACT` quotes appear verbatim in stored `source_documents.content_excerpt` with matching SHA-256 `content_hash`, that `CALCULATED` claims reproduce when re-run via `app/tools/registry.py`, and that `INTERPRETATION` claims rest only on verified claims. Because price and financial facts originate from Yahoo Finance and are checked against stored Yahoo snapshots, automated checks verify faithful storage rather than independent ground truth.
- **Baseline citation audit findings (and fixes applied):**
  - *Intraday bars stored as closes:* All 5 baseline audited price rows were fetched at or before 13:50 IST and differed from settled closes by -0.44% to +0.13%. Mitigated by dropping same-day bars retrieved before the market's close + buffer (`16:00 IST` for NSE/BSE; `16:30 America/New_York` for NASDAQ/NYSE) and expiring pre-close snapshots once the close passes.
  - *Non-article news pages:* ~7 of 30 baseline audited news items were quote/chart pages rather than articles. Mitigated by anchored title/publisher filtering (`is_non_article_page`) and excluding `roundup` and `price_commentary` items from sentiment scoring.
  - *Missing source links:* Baseline price and financial `SourceDocument` rows had empty `source_url`. Mitigated by recording canonical Yahoo Finance URLs (`.../history/`, `.../financials/`, `.../`).
  - *Multi-stock roundups:* Roundup headlines are accurate citations but weak single-company evidence; they are tagged `event_type="roundup"` and excluded from sentiment signals.

## 3. Architectural & Operational Limits
- **Single API worker & in-process rate limiting:** The API runs with one Uvicorn worker and an in-process sliding-window rate limiter; horizontal scaling would require a shared store (e.g., Redis) and a dedicated background worker queue.
- **Replay mode honesty:** Historical replay (`as_of`) trims prices to `<= as_of` and calibrates technical indicators, but skips news (not point-in-time) and uses the latest available financial statements (not point-in-time).
- **Deterministic planner (C9 — Design Only):** The LangGraph supervisor uses a deterministic `plan` node (`plan -> [fundamental | technical | news] -> risk -> verify -> report`). An LLM-based planner is **not** enabled; a future constrained design would restrict structured LLM output to selecting from the three analysis agents plus an optional focus note, behind a feature flag with deterministic fallback.
- **Multi-market evaluation scope:** All four supported universes (`NSE`: 20, `BSE`: 20, `NASDAQ`: 10, `NYSE`: 9 — 59 curated tickers total) are covered by the automated evaluation harness (`docs/evaluation_results/20261125-all-markets/evaluation_report.md`). On `BSE`, Yahoo Finance's `.BO` feed returned null OHLC rows on 14 of 20 tickers, causing `technical` and `risk` to degrade to `unavailable`; arbitrary dynamically searched mid/small-cap tickers outside the curated 59-company universe are not yet benchmarked.

## 4. Unmeasured / Pending Items
- **Real LLM cost per report:** Unless `LLM_API_KEY` is configured for a live Anthropic run, token cost is unmeasured (`TemplateLLM` deterministic mode uses 0 tokens).
- **Live Google OAuth sign-in:** Implemented and tested against mocks; real end-to-end Google sign-in requires production OAuth credentials (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`).
- **Production HTTPS deployment & browser smoke test:** Caddy HTTPS configuration (`deploy/Caddyfile`, `docker-compose.prod.yml`) is ready, pending host/domain deployment (Phase F) and live-browser verification (Phase E).

## 5. Prioritised Future Enhancements
1. Integrate a licensed market-data and official exchange-announcements feed (e.g., NSE/BSE corporate announcements API).
2. Add point-in-time financial statement snapshots so replay mode is fully point-in-time across fundamentals as well as prices.
3. Run the live Anthropic LLM cost benchmark and enable real Google OAuth credentials in production deployment.
4. Move background task execution and rate limiting to a dedicated worker queue + Redis if scaling beyond a single worker.

