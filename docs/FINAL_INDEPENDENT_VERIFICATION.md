# Final Independent Acceptance Verification

**Date:** 2026-11-30 · **Mode:** Read-only independent audit · **Branch:** `chandu`

## Final Status: **CONDITIONAL PASS**

The application passes all automated backend, PostgreSQL, frontend, build, OAuth security, and specification-parity checks, **but is not labeled production-ready** because:
1. Human labeling of the 40-row citation review worksheet (`CITATION_REVIEW_WORKSHEET.md`) is still `pending`.
2. Live Anthropic LLM token cost/latency (`LLM_API_KEY` unset) and live Google OAuth credentials have not been exercised against production endpoints.
3. Production host deployment (`docker-compose.prod.yml` / `deploy/Caddyfile`) has not been executed.

---

## 1. Google OAuth Security Review
- **Backend (`backend/app/api/auth.py:68-107`, `backend/app/schemas/research.py:25-30`):**
  - `verify_signature=False`, base64 JSON fallback, and raw `body.email` fallback are **removed**.
  - Uses `google.oauth2.id_token.verify_oauth2_token` with Google's RS256 JWKS certs, enforcing `aud == settings.google_client_id`, `iss in ("accounts.google.com", "https://accounts.google.com")`, `exp`, `email_verified is True`, and `401` on invalid/expired/forged tokens.
  - Returns `501` when `google_client_id` is empty or starts with `dev-` / contains `placeholder`.
  - **Nonce binding (resolved in closure sprint):** `POST /auth/google/nonce` mints a server-issued single-use random nonce (stored with 600s TTL and bound via an `HttpOnly`, `SameSite=Lax` cookie), `POST /auth/google` requires the cookie to be present (rejecting missing cookies with `401`), enforces cookie-body match, and atomically consumes the nonce alongside `payload.get("nonce") == body.nonce`. Frontend `LoginPage.tsx` fetches and binds the nonce into Google Identity Services / OAuth popup requests. `deploy/Caddyfile` CSP allowlists `https://accounts.google.com/gsi/client` (script), `https://accounts.google.com` (connect, frame). Covered by backend unit/integration tests (`test_google_oauth_security.py`, `test_google_oauth_cookie_binding.py`, `test_auth.py`) and frontend tests (`GoogleOAuthNonce.test.tsx`); live Google OAuth credentials remain unexercised.
  - **Logging:** Access logs record method, path, status, duration, and `X-Request-ID` only — no tokens or credentials are logged.

## 2. PostgreSQL vs. SQLite Verification Review
- **PostgreSQL (Disposable PostgreSQL 18.6 at `/tmp/pg_disposable`, port `55432`):**
  - `tests/integration/test_postgres.py` (**2 passed** in `2.09s`, exit code `0`): `test_migrations_match_models` (Alembic schema matches SQLAlchemy `Base.metadata`) and `test_concurrent_workflows_on_postgres` (multi-threaded workflow execution, claim verification, and report persistence).
  - `alembic downgrade 0005 && alembic upgrade head` executed cleanly against PostgreSQL (exit code `0`).
- **SQLite (`test_stage1_watchlist_drawdown.py`):**
  - Verified `0005 -> 0006 -> 0005` row preservation (`market='NSE'` backfill), multi-market uniqueness (`NSE:TCS`, `BSE:RELIANCE`, `NASDAQ:META`, `NYSE:JPM`), and `RuntimeError("Refusing unsafe downgrade...")` when duplicate `(user_id, ticker)` entries exist across markets.

## 3. Market-Data & Citation Evidence Review
- **Market-Data Reliability (`test_market_data_reliability.py`):** Confirmed `validate_ohlcv` drops null OHLC rows and marks `< 15` usable rows as `is_usable=False`, causing `TechnicalAgent` and `RiskAgent` to return `AgentStatus.unavailable` with `claims=[]` and `data={}`. Non-positive/loss-making fundamentals return `None` for `pe`, `pb`, `roe`, `debt_to_equity`, and `cash_conversion`.
- **Citation Worksheet (`docs/evaluation_results/20261125-all-markets/CITATION_REVIEW_WORKSHEET.md`):**
  - All **40 rows** from `citation_audit_sample.csv` are accounted for (`42` markdown table lines: header + separator + `40` data rows), preserving `claim_text` and `source_url`.
  - All `40` rows remain marked `pending` with zero fabricated reviewer decisions. Automated quote matching (`100.0%` in `source_documents.content_excerpt`) is explicitly separated from pending human source-support verification.

## 4. Exact Regression Verification Results (2026-11-30)

| Check | Command | Exit Code | Result |
|---|---|---|---|
| **OAuth Security Tests** | `cd backend && ../.venv/bin/pytest tests/unit/test_google_oauth_security.py tests/unit/test_google_oauth_cookie_binding.py -vv -q` | `0` | **6 passed** (`0.89s`) |
| **Banned-Language Check** | `cd backend && ../.venv/bin/pytest tests/unit/test_banned_language.py -q` | `0` | **3 passed** |
| **PostgreSQL Suite & Migrations** | `TEST_DATABASE_URL="postgresql+psycopg2://postgres@/veritas_test?host=/tmp/pg_disposable&port=55432" ../.venv/bin/pytest tests/integration/test_postgres.py -vv` + `alembic downgrade 0005 && upgrade head` | `0` | **2 passed** (`3.55s`), migrations clean |
| **Frontend Tests & Build** | `cd frontend && npm test -- --run && npm run build` | `0` | **10 test files, 37 passed** (`607ms`); `tsc --noEmit && vite build` (`977ms`) |
| **Module 3 & 4 Spec Verifier** | `.venv/bin/python .../verify_modules_3_4.py` | `0` | **25 PASS, 3 PARTIAL, 0 FAIL** |
| **Full Backend Suite (SQLite)** | `cd backend && ../.venv/bin/pytest -q` | `0` | **208 passed, 2 skipped** (`30.28s`; `test_postgres.py` skipped when `TEST_DATABASE_URL` unset) |

## 5. Explicit Human-Review & Pre-Production Requirements
1. Complete human labeling of all 40 rows in `CITATION_REVIEW_WORKSHEET.md` / `citation_audit_sample.csv` and score with `--score-audit`.
2. Before enabling live Google Sign-In in production: configure live `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`, reject missing (`None`) `google_oauth_nonce` cookies in `auth.py:132` with dedicated missing/mismatched cookie tests, and update `deploy/Caddyfile` CSP for Google Identity Services.
3. Configure `LLM_API_KEY` to benchmark live Anthropic token cost, and execute `docker-compose.prod.yml` host deployment acceptance (single-worker unless `_PENDING_NONCES` is moved to PostgreSQL/Redis).

