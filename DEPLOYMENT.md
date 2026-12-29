# FinCrew Production Deployment Guide

FinCrew uses a split architecture:
- **Frontend (`frontend/`)**: React + Vite static SPA deployed to **Vercel**
- **Backend (`backend/`)**: FastAPI + LangGraph multi-agent API + PostgreSQL deployed to a persistent Python host (e.g., Render, Railway, Fly.io)

---

## 1. Backend Deployment (`backend/`)

### Start Command
When the service root directory is `backend/` (using [`backend/Procfile`](backend/Procfile)):
```bash
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```
When starting from repository root:
```bash
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000}
```

### Database Migrations (Non-Destructive)
Before or during backend deploy:
- For an existing database:
  ```bash
  alembic -c backend/alembic.ini upgrade head
  ```
- Note on a brand-new empty PostgreSQL database: historical initial migration `e95fa867d4d8` is a schema-baseline no-op and `e77f0f47aeb6` originally created `ticker` with length `10` (later widened to `30` in PostgreSQL to support NSE tickers like `TATAMOTORS.NS`). On a brand-new empty database, initialize tables from the SQLAlchemy models first and stamp Alembic head without losing future additive migrations:
  ```bash
  PYTHONPATH=backend python -c "from app.database import Base, engine; import app.models; Base.metadata.create_all(bind=engine)"
  alembic -c backend/alembic.ini stamp head
  ```

### Required Backend Environment Variables
Set these strictly server-side (never expose in `VITE_*` variables):

| Variable | Example / Requirement |
|---|---|
| `ENV` | `production` |
| `DEBUG` | `False` |
| `PORT` | `8000` (or platform-injected `$PORT`) |
| `DATABASE_URL` | `postgresql+psycopg://<user>:<pass>@<host>:5432/<db>?sslmode=require` (`postgres://` and `postgresql://` are normalized automatically) |
| `SECRET_KEY` | Random cryptographic secret >= 32 chars (`openssl rand -hex 32`) |
| `ALGORITHM` | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` |
| `CORS_ORIGINS` | `https://your-fincrew-app.vercel.app` (comma-separated or JSON array; wildcard `*` is rejected in production) |
| `LLM_PROVIDER` | `gemini` (or `openai`, `anthropic`, `openai_compatible`, `disabled`) |
| `LLM_MODEL` | `gemini-3-flash-preview` |
| `LLM_API_KEY` | Server-side provider API key (required unless `LLM_PROVIDER=disabled` or `openai_compatible`) |
| `LLM_TIMEOUT_SECONDS` | `25` |
| `SMS_PROVIDER` | `disabled` (default), `twilio`, or `msg91` — required to enable live SMS OTP verification/login |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_FROM_NUMBER` | Required server-side when `SMS_PROVIDER=twilio` |
| `MSG91_AUTH_KEY` / `MSG91_TEMPLATE_ID` | Required server-side when `SMS_PROVIDER=msg91` |
| `EMAIL_PROVIDER` | `disabled` (default), `resend`, `sendgrid`, or `smtp` — required to enable live Email OTP verification/login |
| `EMAIL_API_KEY` / `EMAIL_FROM` | Required server-side when `EMAIL_PROVIDER=resend` or `sendgrid` (sender email also used by `smtp`) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` | Required server-side when `EMAIL_PROVIDER=smtp` (e.g., AWS SES SMTP) |
| `OTP_EXPIRY_SECONDS` / `OTP_RESEND_COOLDOWN_SECONDS` | Optional OTP lifetime (`300`) and resend cooldown (`60`) |

Startup validation (`Settings.validate_production_readiness()`) automatically fails fast if `ENV=production` is paired with `DEBUG=True`, placeholder/short `SECRET_KEY`, invalid `DATABASE_URL`, wildcard/empty `CORS_ORIGINS`, or missing `LLM_API_KEY`.

---

## 2. Frontend Deployment on Vercel (`frontend/`)

1. Import the GitHub repository into **Vercel**.
2. Set **Root Directory** to **`frontend`** (`frontend/vercel.json` is configured for Vite + SPA route fallback with no hardcoded backend rewrite).
3. Build settings (auto-detected from `frontend/vercel.json`):
   - **Framework Preset**: `Vite`
   - **Install Command**: `npm ci`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
4. Set Vercel **Environment Variables**:
   - **`VITE_API_BASE_URL`**: Full origin of your deployed FastAPI backend without a trailing slash, e.g. `https://fincrew-api.example.com`
5. Redeploy Vercel after setting `VITE_API_BASE_URL` (Vite inlines `VITE_*` variables at build time), then ensure that Vercel URL (`https://your-fincrew-app.vercel.app`) is included in the backend's `CORS_ORIGINS`.

---

## 3. Local Development (Unchanged)

- Keep `VITE_API_BASE_URL` unset/empty in `frontend/` so `frontend/vite.config.js` proxies `/api/*` to `http://127.0.0.1:8000`.
- Keep `ENV=development` and `DEBUG=True` in `backend/.env`.
