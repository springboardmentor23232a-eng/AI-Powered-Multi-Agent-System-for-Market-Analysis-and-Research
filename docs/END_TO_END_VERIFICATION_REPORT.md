# End-to-End Verification Report

## 1. Automated Test & Build Results (Observed 2026-11-30)

| Check | Command | Exit Code | Result |
|---|---|---|---|
| **Backend suite (SQLite + Unit + Security)** | `cd backend && ../.venv/bin/pytest -q` | `0` | **202 passed** (`test_postgres.py` run separately below) |
| **PostgreSQL integration & migrations** | `TEST_DATABASE_URL="postgresql+psycopg2://postgres@/veritas_test?host=/tmp/pg_disposable&port=55432" ../.venv/bin/pytest tests/integration/test_postgres.py -vv` + `alembic downgrade 0005 && upgrade head` | `0` | **2 passed** (`2.31s`), Alembic `0006 -> 0005 -> 0006` clean |
| **Frontend unit suite** | `cd frontend && npm test -- --run` | `0` | **9 test files, 35 passed** (`748ms`) |
| **Frontend prod build** | `cd frontend && npm run build` | `0` | `tsc --noEmit && vite build` succeeded (`1.28s`) |
| **M3 & M4 spec check** | `.venv/bin/python .../verify_modules_3_4.py` | `0` | **25 PASS, 3 PARTIAL, 0 FAIL** (`23/23` M3 & `29/29` M4 claims with independent refs) |
| **Alembic chain** | `cd backend && ../.venv/bin/python -m alembic history` | `0` | Linear chain `<base> -> 0001 -> 0002 -> 0003 -> 0004 -> 0005 -> 0006 (head)` |

*Total backend coverage across SQLite + PostgreSQL runs: **204 passed, 0 failed, 0 skipped**.*

---

## 2. End-to-End Workflow Verification
- **Registration → Login → Search → Research → Orchestration → Claim Verification → Report → Dashboard → Watchlist → Evolution:**
  - Verified end-to-end with mocked/fake providers in `test_module1_flow.py`, `test_research_api.py`, `test_workflow.py`, `test_stage1_watchlist_drawdown.py`, `test_stage2_intelligence.py`, `test_stage3_events_risk.py`, and `test_stage4_temporal_evolution.py`.
  - **Live 59-Company, 4-Exchange Evaluation (`docs/evaluation_results/20261125-all-markets/evaluation_report.md`):**
    - `yfinance` + `google-news-rss` across `NSE` (20), `BSE` (20), `NASDAQ` (10), `NYSE` (9).
    - `2791/2791` (`100.0%`) calculation agreement (`max abs error 1.33e-15`), `4443/4443` (`100.0%`) claims verified, `5/5` failure drills passed, `100.0%` usable reports (`41` completed, `18` partial).
    - **Market breakdown:** `NASDAQ` `10/10`, `NYSE` `9/9`, `NSE` `18/20` (`2` news unavailable), `BSE` `4/20` (`14` `.BO` sparse/null OHLC degraded `technical`/`risk` to `unavailable`; `7` news unavailable).
  - **Curated Stage 3 Contradiction Evaluation (`test_labelled_contradiction_precision_and_recall`):**
    - `n=8` curated scenarios (`4` positive conflict, `4` clean): `precision=1.0`, `recall=1.0` on that fixture set (explicitly distinct from live-market recall).
  - **Pending Human Labeling:** `docs/evaluation_results/20261125-all-markets/citation_audit_sample.csv` (`supported` column blank) has not yet been manually labeled.

