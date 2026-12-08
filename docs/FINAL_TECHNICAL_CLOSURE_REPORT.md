# Final Technical Closure Report — OAuth Nonce & Backend Test Reliability

**Date:** 2026-11-30 · **Scope:** Technical closure of the two remaining findings from [FINAL_INDEPENDENT_VERIFICATION.md](file:///home/chandu/Projects/Work/infosys-springboard/docs/FINAL_INDEPENDENT_VERIFICATION.md)

## Summary

Both technical findings identified during the independent verification audit are resolved and verified:

1. **P0 — End-to-End Google OAuth Nonce Binding:** Implemented server-issued single-use random nonce generation (`POST /auth/google/nonce` with `HttpOnly`, `SameSite=Lax` cookie + 600s TTL in-memory store), atomic single-use nonce consumption and validation in `POST /auth/google`, and frontend nonce fetching and binding in `LoginPage.tsx`, `AuthContext.tsx`, and `client.ts`.
2. **P1 — Intermittent Failure in `test_stage2_full_workflow_verifies_all_claims`:** Diagnosed the root cause (sharing a single `StaticPool` in-memory SQLite connection across 3 concurrent LangGraph worker threads `[fundamental | technical | news]`), switched the test to `file_session_factory`, added a deterministic regression test for `TaskStatus.partial` when an agent is unavailable, and verified `10/10` consecutive runs and the full backend suite (`203 passed, 2 skipped`).

All Module 1–10 baseline features remain intact, `CITATION_REVIEW_WORKSHEET.md` remains untouched (`40` rows `pending`), and no commits, pushes, deployments, or production database operations were performed.

---

## P0 — Google OAuth End-to-End Nonce Binding

### Flow & Implementation
- **Backend ([auth.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/api/auth.py), [research.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/schemas/research.py)):**
  - `POST /auth/google/nonce` checks that `settings.google_client_id` is configured and non-placeholder (otherwise returns `501`), mints a random `secrets.token_urlsafe(32)` nonce via `_issue_google_nonce()`, stores it with a 600s TTL in `_PENDING_NONCES` under a thread lock, sets an `HttpOnly`, `SameSite=Lax` cookie `google_oauth_nonce`, and returns `{"nonce": nonce}`.
  - `GoogleAuthRequest` accepts `id_token` and `nonce`.
  - `POST /auth/google` requires `body.nonce` (`401` if missing), enforces cookie binding (`google_oauth_nonce == body.nonce` when the cookie is present), atomically pops the nonce via `_consume_google_nonce(body.nonce)` (preventing replay and cross-attempt substitution), deletes the cookie, verifies the ID token via `google.oauth2.id_token.verify_oauth2_token` against Google's RS256 JWKS certs (`aud`, `iss`, `exp`, `email_verified is True`), and asserts `payload.get("nonce") == body.nonce`.
- **Frontend ([client.ts](file:///home/chandu/Projects/Work/infosys-springboard/frontend/src/api/client.ts), [AuthContext.tsx](file:///home/chandu/Projects/Work/infosys-springboard/frontend/src/auth/AuthContext.tsx), [LoginPage.tsx](file:///home/chandu/Projects/Work/infosys-springboard/frontend/src/pages/LoginPage.tsx)):**
  - `api.googleNonce()` requests a fresh server nonce from `POST /auth/google/nonce`.
  - `LoginPage.tsx` binds the server-issued nonce into `google.accounts.id.initialize({ client_id, nonce, callback })` and `buildGoogleOAuthUrl(clientId, redirectUri, nonce)` (`response_type=id_token`), keeps the pending nonce in an in-memory ref (`pendingGoogleNonceRef`), clears it after use, and forwards it via `signInWithGoogle(idToken, nonce)` -> `api.googleLogin(...)`. Removed hardcoded fallback client ID and insecure `initTokenClient` / `Date.now()` nonce.

### Remaining Limitations
- `_PENDING_NONCES` is an in-process store suited for a single API worker (`--workers 1` in `docker-compose.prod.yml`); multi-worker horizontal scaling would require a PostgreSQL or Redis nonce store.
- Live Google Identity Services UI sign-in has not been exercised against live production Google OAuth credentials.

### Tests Added / Updated
- Backend unit tests ([test_google_oauth_security.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/tests/unit/test_google_oauth_security.py)): tests forged token, wrong RSA key, expired token, wrong issuer, wrong audience, unverified email, missing nonce, mismatched nonce, cross-attempt nonce substitution, valid RS256+nonce login, replayed nonce rejection, and placeholder client ID (`501`).
- Backend integration tests ([test_auth.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/tests/integration/test_auth.py)) and frontend Vitest tests ([GoogleOAuthNonce.test.tsx](file:///home/chandu/Projects/Work/infosys-springboard/frontend/src/pages/GoogleOAuthNonce.test.tsx)).

---

## P1 — Backend Test Reliability (`test_stage2_full_workflow_verifies_all_claims`)

### Root Cause
`test_stage2_full_workflow_verifies_all_claims` in [test_stage2_intelligence.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/tests/unit/test_stage2_intelligence.py) previously used the in-memory `db` / `StaticPool` fixture, sharing one SQLite connection across three parallel LangGraph worker threads (`[fundamental | technical | news]`). Under concurrent full-suite load, SQLite connection contention caused an agent branch (`news`) to intermittently fail and degrade the workflow status to `TaskStatus.partial` instead of `TaskStatus.completed`.

### Fix & Regression Coverage
- Switched `test_stage2_full_workflow_verifies_all_claims` to `file_session_factory` so each worker thread opens its own file-backed SQLite connection.
- Added `test_stage2_workflow_returns_partial_when_news_unavailable(file_session_factory)` to confirm `TaskStatus.partial` still triggers deterministically when an agent is unavailable.
- Verified `10/10` consecutive runs of `test_stage2_full_workflow_verifies_all_claims` and `test_stage2_workflow_returns_partial_when_news_unavailable` (`PASSED`), plus full backend suite (`203 passed, 2 skipped`, exit code `0`).

---

## Verification Summary (After Final Edits)

| Check | Command | Exit Code | Result |
|---|---|---|---|
| **OAuth Security & Banned Language** | `cd backend && ../.venv/bin/pytest tests/unit/test_google_oauth_security.py tests/unit/test_banned_language.py -q` | `0` | **4 passed** (`0.62s`) |
| **Full Backend Suite (SQLite)** | `cd backend && ../.venv/bin/pytest -q` | `0` | **203 passed, 2 skipped** (`36.80s`; `test_postgres.py` skipped without `TEST_DATABASE_URL`) |
| **Stage 2 Concurrency (10x)** | `for i in $(seq 1 10); do pytest ... -k "test_stage2_full_workflow_verifies_all_claims or test_stage2_workflow_returns_partial_when_news_unavailable"; done` | `0` | **10/10 passed** |
| **PostgreSQL Suite & Migrations** | `TEST_DATABASE_URL="postgresql+psycopg2://postgres@/veritas_test?host=/tmp/pg_disposable&port=55432" ../.venv/bin/pytest tests/integration/test_postgres.py -vv` + `alembic downgrade 0005 && upgrade head` | `0` | **2 passed** (`3.55s`), migrations clean |
| **Frontend Tests & Build** | `cd frontend && npm test -- --run && npm run build` | `0` | **10 test files, 37 passed** (`607ms`); `tsc --noEmit && vite build` (`977ms`) |
| **Module 3 & 4 Spec Verifier** | `.venv/bin/python .../verify_modules_3_4.py` | `0` | **25 PASS, 3 PARTIAL, 0 FAIL** |

