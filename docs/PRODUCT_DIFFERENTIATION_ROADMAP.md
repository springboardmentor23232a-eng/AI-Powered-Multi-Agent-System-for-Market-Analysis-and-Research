# Product Differentiation Roadmap: Evidence-First Multi-Agent Equity Intelligence Platform

## 1. Repository Audit Summary (Current State)
- **Branch / Latest Commit:** `chandu` (`96d083e`, plus local uncommitted audit docs & `NewsItem.publisher` update).
- **Verified Baseline:**
  - Backend: `179 passed, 2 skipped` (`pytest -q`)
  - Frontend: `8 test files, 33 passed` (`npm test -- --run`) and `tsc --noEmit && vite build` passing.
  - Multi-market live evaluation (`docs/evaluation_results/20261125-all-markets/evaluation_report.md`): `59` companies across `NSE`, `BSE`, `NASDAQ`, `NYSE` — `100.0%` calculation accuracy (`2791/2791`), `100.0%` claim verification (`4443/4443`), `5/5` failure drills passed.
- **Core Baseline Status:** Modules 1–10 are implemented and verified, with two documented external-provider limits (`C4` official NSE/BSE announcement scraping blocked upstream; `BSE` `.BO` Yahoo feed returning sparse/null OHLC on 14/20 tickers) and one minor schema gap (`saved_stocks` lacks a `market` column).

---

## 2. Mandatory Baseline vs. Product Differentiation

| Layer | What Already Exists | Required Corrections | Proposed Differentiation Enhancements | Future Extensions (Blocked / Paid) |
|---|---|---|---|---|
| **M1: Auth & Workspace** | Argon2id, HttpOnly JWT + CSRF, rate limits, history, multi-sheet watchlists, preferences | Persist `market` on `saved_stocks` table (`alembic` migration) | Research collections/tags, versioned company research timeline, user intelligence history | Live production Google OAuth credentials |
| **M2: Search & Market Data** | `NSE`/`BSE`/`NASDAQ`/`NYSE` + live `YahooProvider.search`, 16:00 IST / 16:30 NY cutoffs, `validate_ohlcv`, `validate_financials`, `MarketSnapshot` | Surface `.BO` sparse-OHLC warnings clearly in UI | Data freshness badges, cross-provider comparison hook, historical data-quality score | Licensed NSE/BSE/US market data feed |
| **M3: Fundamental Intelligence** | 5Y comparison, 15+ ratios, `Financial Services` exclusions, peer median/rank, consistency flags | None blocking | **Financial Health Intelligence:** cash-flow vs. net-income divergence flags, multi-period margin deterioration detection, ratio anomaly alerts | Point-in-time historical filing snapshots |
| **M4: Technical Intelligence** | SMA(20/50/200), EMA(20/50), RSI(14), MACD, volatility, 12 conditions, Plotly charts, TA-Lib parity | None blocking | **Market Behaviour Intelligence:** volume-price divergence, volatility regime tag, support/resistance levels, benchmark relative return | Intraday / tick-level data |
| **M5: News & Events** | `GoogleNewsRssProvider`, 30d window, `is_non_article_page`, `event_type`, `publisher`, sentiment, conflict detection | Normalized-title dedup (careful to preserve URL-distinct test contract) | **Corporate Event Intelligence:** chronological event timeline, event-to-financial linkage, duplicate narrative clustering | Official NSE/BSE announcements API (blocked: 403/reset) |
| **M6: Risk & Disagreements** | `historical_volatility`, `max_drawdown`, sector risks, `detect_contradictions`, qualitative scenarios, `stale_or_missing` | Add peak/trough dates to `max_drawdown` detail | **Hidden Risk & Disagreement Intelligence:** structured risk objects (category, severity, evidence, timestamp), scope-vs-period disagreement classification | Quantitative factor/macro risk model |
| **Shared Infra & Report** | `ClaimBuilder`, `SourceDocument`, `Verifier` (`FACT`/`CALCULATED`/`INTERPRETATION`), LangGraph supervisor, MD/PDF | None blocking | **Temporal Intelligence:** research diffing (`previous_task_id` vs current: changed signals, new/resolved contradictions, emerging risks), report quality score | Redis + Celery/ARQ worker queue |

---

## 3. Staged Implementation Roadmap (Post-Approval)

### Stage 1 — Schema & Data Integrity Foundations (Priority 1)
1. Add `market` column to `saved_stocks` (`alembic` migration + `workspace.py` persistence) so multi-market watchlists persist natively.
2. Extend `tools/risk.py` with `max_drawdown_detail` (peak date, trough date, recovery status) validated by `evaluation/reference.py`.

### Stage 2 — Fundamental & Technical Intelligence Upgrades (Priority 2)
1. **Financial Health Intelligence (`agents/fundamental.py`):** Deterministic flags for cash-flow vs. net-income divergence (`operating_cash_flow < net_income` across consecutive years), multi-year margin deterioration, and debt-up + margin-down patterns.
2. **Market Behaviour Intelligence (`agents/technical.py`, `tools/indicators.py`):** Deterministic volume-price divergence, volatility regime (`low`/`normal`/`elevated`/`high`), historical support/resistance bounds, and benchmark comparison (e.g., NIFTY 50 / S&P 500 when available).

### Stage 3 — Corporate Event & Hidden Risk Intelligence (Priority 3)
1. **Corporate Event Intelligence (`agents/news.py`):** Chronological event timeline grouped by `event_type`, duplicate-narrative clustering (without breaking URL-distinct source storage), and event-to-metric linkage.
2. **Hidden Risk & Multi-Agent Disagreement (`agents/risk.py`, `agents/contradictions.py`):** Structured risk items (category, description, supporting claim IDs, severity, observation timestamp, limitations) and richer disagreement analysis (comparing timestamps & analytical horizons).

### Stage 4 — Temporal Intelligence & Report Evolution (Priority 4 & 5)
1. **Historical Research Comparison (`services/research_diff.py`, `services/report.py`):** When a prior completed task exists for the same `(user_id, ticker, market)`, compute deterministic diff: signal changes, metric deltas, new/resolved contradictions, and emerging risks; render in the report (`## Historical Comparison`) and UI.
2. **Research Quality Evaluation:** Surface evidence score, freshness summary, and missing-data coverage directly in the report header and History view.

