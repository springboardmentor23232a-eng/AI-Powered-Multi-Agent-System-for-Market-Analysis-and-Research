# OAuth Deployment Compatibility and Final Regression Audit

**Date:** 2026-11-30 · **Mode:** Independent review (no features added, no production changes, no commits/pushes)

## 1. OAuth Cross-Origin & Cookie Compatibility

### Deployment Topologies Inspected
- **Production (`docker-compose.prod.yml` + `deploy/Caddyfile`):**
  - Caddy terminates TLS for `https://${DOMAIN}`, routes `/api/*` (`handle_path /api/*`) to `backend:8000` (stripping `/api`), and routes all other paths to `frontend:80`.
  - Frontend is built with `VITE_API_URL=/api`.
  - **Result:** Production frontend and API are **same-origin** (`https://${DOMAIN}`) and **same-site**.
- **Local Development (`frontend/src/api/client.ts` + `backend/app/core/config.py`):**
  - Vite serves on `http://localhost:5173` / `http://127.0.0.1:5173`; `getBaseUrl()` targets `${protocol}//${hostname}:8001`.
  - **Result:** Different ports (`5173` vs `8001`) on the same host are **cross-origin** (CORS applies) **but same-site**.

### Cookie, CORS, and Fetch Verification
| Check | Finding | Source |
|---|---|---|
| **`SameSite=Lax` compatibility** | Permits `google_oauth_nonce` cookie on both same-origin production requests (`/api/auth/google*`) and same-site cross-port local dev `fetch` requests. `SameSite=None; Secure` is **not** needed for the Caddy same-origin topology (would only be needed if frontend and API were split across different registrable domains). | [auth.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/api/auth.py#L103-L111) |
| **Credentialed CORS** | `CORSMiddleware` sets `allow_credentials=True` with explicit `allow_origins` from `settings.cors_origins` (`http://localhost:5173,http://127.0.0.1:5173` in dev; `https://${DOMAIN}` in `docker-compose.prod.yml`). `validate_production` rejects `*` or empty `CORS_ORIGINS`. | [main.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/main.py#L31-L37), [config.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/core/config.py#L49-L50) |
| **Frontend credentials mode** | `request()` passes `credentials: init.credentials ?? "include"` on all requests, including `POST /auth/google/nonce` and `POST /auth/google`. | [client.ts](file:///home/chandu/Projects/Work/infosys-springboard/frontend/src/api/client.ts#L45) |
| **Cookie attributes** | `google_oauth_nonce` uses `httponly=True`, `samesite="lax"`, `secure=settings.is_production`, `path="/"`, `max_age=600`, and is deleted on `POST /auth/google`. | [auth.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/api/auth.py#L103-L136) |
| **Atomic consumption & expiry** | `_issue_google_nonce()` acquires `_NONCE_LOCK`, purges expired entries (`exp <= now` via `time.monotonic()`), and stores `now + 600`. `_consume_google_nonce()` acquires `_NONCE_LOCK` and atomically calls `_PENDING_NONCES.pop(nonce, None)`, verifying `exp > now`. | [auth.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/api/auth.py#L19-L41) |
| **Browser-binding cookie check (Gap)** | **Mismatched** cookie (`google_oauth_nonce is not None and google_oauth_nonce != body.nonce`) is rejected with `401`. However, **missing** cookie (`google_oauth_nonce is None`) is **not rejected** by `auth.py:132`, making cookie binding optional when a caller omits the cookie. | [auth.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/api/auth.py#L132-L133) |
| **Caddy CSP note for live Google Sign-In** | `deploy/Caddyfile` sets `default-src 'self'` and `connect-src 'self'`. Before enabling live Google Identity Services (`accounts.google.com/gsi/client`) in production, CSP must allowlist Google's script/connect origins. | [Caddyfile](file:///home/chandu/Projects/Work/infosys-springboard/deploy/Caddyfile#L10) |

---

## 2. Multi-Worker and Multi-Instance Safety

- `_PENDING_NONCES` in [auth.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/api/auth.py#L20-L21) is an in-process Python `dict` guarded by `threading.Lock()`.
- **Single-worker safe only:** This is compatible with `docker-compose.prod.yml` (`--workers 1`), which already notes that rate limiting and background tasks are in-process.
- **Multi-worker / multi-instance failure mode:** If `--workers > 1` or multiple backend containers run behind a load balancer, `POST /auth/google/nonce` on worker A and `POST /auth/google` on worker B will not share `_PENDING_NONCES`, causing worker B to return `401 Invalid, expired, or replayed Google login nonce`.
- **Free/open-source multi-worker options (for future scaling):**
  - **PostgreSQL (already in stack):** Store `(nonce PRIMARY KEY, expires_at TIMESTAMPTZ)` and consume atomically via `DELETE FROM google_oauth_nonces WHERE nonce = :nonce AND expires_at > NOW() RETURNING nonce`.
  - **Redis (OSS):** `SETEX oauth_nonce:<nonce> 600 1` on issue and atomic `GETDEL oauth_nonce:<nonce>` on verify.

---

## 3. OAuth Security Test Inventory

### Collected Tests
- **Backend (`pytest --collect-only -q tests/unit/test_google_oauth_security.py tests/integration/test_auth.py` — 8 tests collected):**
  1. `tests/unit/test_google_oauth_security.py::test_google_oauth_rejects_forged_and_invalid_tokens` (12 numbered assertions in one function)
  2. `tests/integration/test_auth.py::test_health`
  3. `tests/integration/test_auth.py::test_register_login_and_protected_route`
  4. `tests/integration/test_auth.py::test_bad_credentials_and_missing_token`
  5. `tests/integration/test_auth.py::test_registration_full_name_and_password_confirmation`
  6. `tests/integration/test_auth.py::test_password_hashing_argon2id`
  7. `tests/integration/test_auth.py::test_jwt_payload_cleanliness`
  8. `tests/integration/test_auth.py::test_google_auth_endpoint_config_guard_and_flow`
- **Frontend (`vitest run --run src/pages/GoogleOAuthNonce.test.tsx --reporter=verbose` — 2 tests):**
  1. `builds official OAuth URL with id_token response_type and encoded nonce`
  2. `requests a server nonce via POST /auth/google/nonce and sends nonce with id_token to POST /auth/google`

### Security Case Coverage Matrix
| Case | Status | Evidence |
|---|---|---|
| Valid signature and nonce | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#10, RS256 + `_mint_nonce`) & `test_google_auth_endpoint_config_guard_and_flow` |
| Forged token | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#1, `"not-a-jwt"` → `401`) |
| Wrong signing key | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#2, `other_priv` → `401`) |
| Expired token | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#3, `exp=now-60` → `401`) |
| Wrong issuer | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#4, `iss="https://evil.example.com"` → `401`) |
| Wrong audience | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#5, `aud="other-client..."` → `401`) |
| Unverified email | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#6, `email_verified=False` → `401`) |
| Missing nonce | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#7, no `nonce` in body → `401`) |
| Mismatched nonce | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#8, `"wrong-nonce"` → `401`) |
| Replayed nonce | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#11, second use → `401`) |
| Cross-attempt nonce substitution | **Covered** | `test_google_oauth_rejects_forged_and_invalid_tokens` (#9, `nonce_a` with `tok_b` → `401`) |
| Missing / mismatched browser cookie | **Partial / Gap** | Mismatched cookie is triggered incidentally in #9 (`nonce_b` overwrote `client` cookie before sending `nonce_a`), **but** there is no dedicated isolated mismatched-cookie test, and missing cookie (`google_oauth_nonce is None`) is currently **not rejected** by `auth.py:132`. |
| Missing or placeholder client ID | **Covered** | `test_google_auth_endpoint_config_guard_and_flow` (`""` → `501`) & `test_google_oauth_rejects_forged_and_invalid_tokens` (#12, `"dev-placeholder-id"` → `501` on both `/nonce` and `/google`) |

---

## 4. Backend Concurrency & Final Regression Results

| Check | Command | Exit Code | Result |
|---|---|---|---|
| **Stage 2 Individual + Unavailable-Agent** | `pytest tests/unit/test_stage2_intelligence.py -k "test_stage2_full_workflow_verifies_all_claims or test_stage2_workflow_returns_partial_when_news_unavailable" -vv` | `0` | **2 passed, 5 deselected** (`0.67s`) |
| **Stage 2 10x Repeat** | `for i in $(seq 1 10); do pytest ... -k "test_stage2_full_workflow_verifies_all_claims" -q; done` | `0` | **10/10 passed** |
| **Complete Backend Suite (SQLite)** | `cd backend && ../.venv/bin/pytest -q` | `0` | **203 passed, 2 skipped** (`35.15s`; `test_postgres.py` skipped without `TEST_DATABASE_URL`; zero tests weakened or excluded) |
| **PostgreSQL Suite & Migrations** | `TEST_DATABASE_URL=... pytest tests/integration/test_postgres.py -vv` + `alembic downgrade 0005 && upgrade head` on `/tmp/pg_disposable` (`55432`) | `0` | **2 passed** (`2.24s`), migrations clean |
| **Frontend Tests & Build** | `cd frontend && npm test -- --run && npm run build` | `0` | **10 test files, 37 passed** (`808ms`); `tsc --noEmit && vite build` (`1.17s`) |
| **Module 3 & 4 Spec Verifier** | `.venv/bin/python .../verify_modules_3_4.py` | `0` | **25 PASS, 3 PARTIAL, 0 FAIL** |
| **Banned-Language Check** | `cd backend && ../.venv/bin/pytest tests/unit/test_banned_language.py -q` | `0` | **3 passed** (`0.16s`) |

---

## 5. Readiness Assessment

- **Local development readiness:** **READY** — All backend, PostgreSQL, frontend, and build checks pass; same-site cross-port cookies and CORS work with `credentials: "include"`.
- **Single-worker demo readiness:** **READY** (with email/password auth and synthetic/free-tier providers) — Matches `docker-compose.prod.yml` (`--workers 1`, Caddy same-origin proxy).
- **Multi-worker production readiness:** **NOT READY** — `_PENDING_NONCES` (plus `auth_limiter` and in-process background tasks) are single-process only; requires PostgreSQL or Redis backing before scaling beyond `--workers 1`.
- **Live Google OAuth readiness:** **CONDITIONAL / NOT EXERCISED** — Requires live `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`, enforcing mandatory `google_oauth_nonce` cookie presence in `auth.py:132` (plus dedicated missing/mismatched cookie tests), and allowlisting Google origins in Caddy's CSP before production activation.
- **Remaining human citation-review & live-provider requirements:** Human labeling of all `40` rows in `CITATION_REVIEW_WORKSHEET.md` remains `pending`, and live Anthropic LLM token cost/latency (`LLM_API_KEY`) has not been benchmarked.

