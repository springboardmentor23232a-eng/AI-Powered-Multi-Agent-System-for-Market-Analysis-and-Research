# Security and Reliability Audit

**Scope:** Read-only code & config audit of `backend/app/` and `deploy/`. No destructive testing against live services.

## 1. Findings Summary

| Severity | Location | Finding | Recommended Remediation |
|---|---|---|---|
| **Resolved (P0)** | `backend/app/api/auth.py:68-107` (`google_auth`) | Previously decoded `id_token` with `verify_signature=False`. | **Remediated:** Now verifies RS256 JWKS signatures via `google.oauth2.id_token.verify_oauth2_token` and validates `iss`, `aud`, `exp`, `email_verified`, and `nonce` (`test_google_oauth_security.py`). |
| **Low** | `deploy/Caddyfile:10` | CSP includes `style-src 'self' 'unsafe-inline'` (standard for Tailwind/Plotly inline styles). | Verify Plotly rendering under strict CSP during staging browser check. |
| **Info** | `backend/app/core/ratelimit.py` | Auth rate limiting (`10/min` per IP) is in-process, which works with `--workers 1` in `docker-compose.prod.yml` but does not share state across multiple workers. | Move rate limiter to Redis if scaling beyond 1 Uvicorn worker. |

---

## 2. Verified Security Controls
- **Password Hashing (`backend/app/core/security.py`):** Argon2id (`argon2.PasswordHasher`); never stores plaintext passwords.
- **JWT & Cookie Hardening (`auth.py:18-41`):** HS256 JWT stored in `HttpOnly`, `SameSite=Lax` cookie (`Secure=True` in production); zero `localStorage`/`sessionStorage` token exposure (`test_token_storage.py`).
- **CSRF Protection (`deps.py`):** Double-submit `csrf_token` cookie + `X-CSRF-Token` header enforced on mutating endpoints.
- **Authorization & Isolation (`research.py:_own_task`, `workspace.py`):** Every task, claim, contradiction, comparison, and watchlist query filters by `user.user_id`.
- **Production Config Guard (`config.py:40-56`):** `validate_production` refuses startup if `jwt_secret` is default/`< 32` chars, `database_url` is SQLite, `cors_origins` contains `*`, or `DATA_PROVIDER`/`NEWS_PROVIDER` is `synthetic`.
- **SQL Injection & Input Validation:** All queries use SQLAlchemy ORM / bound parameters; inputs validated via Pydantic schemas; `format="md"` export uses fixed filename pattern.
- **Reliability & Error Handling:** `run_with_retry` (`workflow.py`) retries `ProviderError` up to `max_retries=2` with backoff, catches unexpected/validation exceptions into `AgentStatus.failed`, and degrades missing providers to `AgentStatus.unavailable` without fabricating content.

