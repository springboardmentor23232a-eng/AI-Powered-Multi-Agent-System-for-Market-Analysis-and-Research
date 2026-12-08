# Implementation Tracker

| Stage | Scope | Dependencies | Acceptance Criteria | Current Status |
|---|---|---|---|---|
| **Stage 0** | Repo audit, baseline tests, governance docs | None | `pytest` (179 passed), `vitest` (33 passed), 7 governance docs created | **DONE** |
| **Stage 1** | Persist `saved_stocks.market` (Alembic + API + UI) & `max_drawdown_detail` peak/trough dates | Stage 0 | Multi-market watchlist persists in DB; drawdown dates & downgrade edge case pass | **DONE** |
| **Stage 2** | Shared Claim/Evidence v2.0 + M3 Financial Health + M4 Market Behaviour Intelligence | Stage 1 | Unit + reference + workflow tests pass (`100%` claim verification) | **DONE** |
| **Stage 3** | M5 Corporate Event Intelligence (SEC EDGAR + timeline) & M6 Hidden Risk + Disagreement Analysis | Stage 2 | Event/risk/disagreement + labelled precision/recall + downgrade-refusal tests pass | **DONE** |
| **Stage 4** | Shared Evidence & Temporal Intelligence (`research_diff.py`, `/research/{id}/compare`, `EvolutionPanel`) | Stage 3 | Snapshot immutability, 7 diff statuses, period/currency guards, UI & API tests pass | **DONE** |
| **Stage 5** | Module 6 Hidden Risk structured objects & horizon-aware contradictions | Stages 2–4 | Conflict precision & missing-data != zero-risk tests pass | **PENDING** |
| **Stage 6** | Shared Evidence & Temporal Intelligence (`research_diff.py`) | Stages 2–5 | Historical report comparison works across 2+ tasks for same ticker | **PENDING** |
| **Stage 7** | Supervisor & Report integration (`## Historical Comparison`, quality indicators) | Stage 6 | MD/PDF exports include all 13 report sections; 100% verifier pass | **PENDING** |
| **Stage 8** | Dashboard UI panels (Event Timeline, Quality Panel, Report Diff view) | Stage 7 | `vitest` + `vite build` + Playwright smoke checks pass | **PENDING** |
| **Stage 9** | Multi-market evaluation re-run, manual citation audit scoring, deployment | Stage 8 | Updated evaluation report + scored `citation_audit_sample.csv` | **PENDING** |

**Active Blockers / External Constraints:**
- Official NSE/BSE announcement scraping (`C4`) is blocked upstream (BSE HTTP 403, NSE connection reset).
- Yahoo Finance `.BO` feed returns sparse/null OHLC on 14/20 BSE tickers.
- Live Anthropic token cost and live Google OAuth require production credentials in `.env`.

