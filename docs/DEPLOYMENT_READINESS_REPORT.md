# Deployment Readiness Report

**Inspected:** `docker-compose.prod.yml`, `deploy/Caddyfile`, `backend/app/core/config.py`, `backend/app/main.py`.

## 1. Infrastructure & Configuration Assessment
- **Reverse Proxy & TLS (`deploy/Caddyfile`):** Automatic HTTPS for `{$DOMAIN}`, HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `-Server`, strips `/api/*` to `backend:8000`, serves `frontend:80`.
- **Database (`docker-compose.prod.yml`):** PostgreSQL 16 (`pgdata` volume) with `pg_isready` healthcheck; backend runs `alembic upgrade head` on boot before starting `uvicorn --workers 1`.
- **Health Checks (`backend/app/main.py`):** `/health` (liveness) and `/ready` (`SELECT 1` DB readiness, `503` on DB failure).
- **Production Safety Guard (`config.py:validate_production`):** Blocks startup in `environment=production` if `jwt_secret` is weak/default, `database_url` is SQLite, `cors_origins` has `*`, or `DATA_PROVIDER`/`NEWS_PROVIDER` is `synthetic`.

## 2. Free-Tier Sustainability & Paid-Service Dependencies
- **Free-Tier Viable:** PostgreSQL, Caddy, React, FastAPI, `yfinance`, Google News RSS, and SEC EDGAR (`10-K`/`10-Q`/`8-K`) all operate without paid subscriptions.
- **Optional Paid / Credentialed Services:**
  - `LLM_API_KEY` (Anthropic) if switching from deterministic `TemplateLLM` (`$0.0`) to live LLM prose generation.
  - `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` if enabling Google Sign-In (RS256 JWKS verification implemented in `auth.py`).
  - Licensed Indian market-data / NSE-BSE announcement API if replacing unofficial `yfinance` `.BO` feeds and blocked `C4` announcements.

## 3. Pre-Deployment Checklist
1. **[Completed in Remediation]** RS256 JWKS Google ID-token verification added and tested (`test_google_oauth_security.py`).
2. **[Completed in Remediation]** PostgreSQL migration & concurrency suite (`test_postgres.py`) executed against disposable PostgreSQL.
3. **[Optional]** Configure `LLM_API_KEY` and benchmark live token cost per report.

