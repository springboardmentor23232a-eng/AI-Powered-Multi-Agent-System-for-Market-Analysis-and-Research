# Deployment Guide

This project ships as three Docker services orchestrated by `docker-compose.yml`:
`postgres`, `backend` (FastAPI), and `frontend` (Vite + Nginx).

---

## Prerequisites

- Docker ≥ 24 and Docker Compose v2 (bundled with Docker Desktop)
- 2 GB free RAM minimum (more if running a local Ollama LLM)
- Ports 5432, 8000, and 5173 available on the host

---

## Quick Start

```bash
# 1. Copy and fill in secrets
cp .env.example .env
# Edit .env — set at minimum JWT_SECRET_KEY and POSTGRES_PASSWORD

# 2. Build and start all services
docker compose up --build -d

# 3. Apply database migrations (runs automatically via backend entrypoint,
#    but you can also trigger manually)
docker compose exec backend alembic upgrade head

# 4. Open the app
#   Frontend: http://localhost:5173
#   API docs:  http://localhost:8000/docs
```

---

## Environment Variables

All variables are read from the root `.env` file (copied from `.env.example`).

| Variable | Required | Default | Description |
|---|---|---|---|
| `POSTGRES_USER` | No | `postgres` | PostgreSQL superuser name |
| `POSTGRES_PASSWORD` | **Yes** | `postgres` | PostgreSQL password — change before production |
| `POSTGRES_DB` | No | `stock_analyst` | Database name |
| `DATABASE_URL` | No | derived from above | Full SQLAlchemy URL (`postgresql+psycopg://...`) |
| `JWT_SECRET_KEY` | **Yes** | — | ≥32-char random secret for signing JWTs |
| `MARKET_DATA_PROVIDER` | No | `yfinance` | Market data back-end (`yfinance`) |
| `FRONTEND_ORIGIN` | No | `http://localhost:5173,http://localhost:3000` | CORS allowed origins |
| `VITE_API_BASE_URL` | No | `http://localhost:8000` | Backend URL baked into the frontend at build time |
| `LLM_PROVIDER` | No | `ollama` | LLM back-end (`ollama`, `openai`, `groq`) |
| `LLM_BASE_URL` | No | `http://host.docker.internal:11434/v1` | Base URL for the LLM API |
| `LLM_MODEL` | No | `llama3.2` | Model name passed to the LLM |
| `LLM_TEMPERATURE` | No | `0.1` | Sampling temperature |
| `LLM_TIMEOUT_SECONDS` | No | `45` | Per-request LLM timeout |
| `LLM_MAX_RETRIES` | No | `2` | LLM retry attempts on transient errors |
| `OPENAI_API_KEY` | No | — | Required when `LLM_PROVIDER=openai` |
| `LLM_API_KEY` | No | — | Generic LLM API key (used by some providers) |
| `GROQ_API_KEY` | No | — | Required when `LLM_PROVIDER=groq` |
| `LLM_SEQUENTIAL_AGENTS` | No | auto | Force sequential agent execution. Auto-enabled for Groq to prevent TPM quota exhaustion on models with ≤8K tokens/min |
| `NEWS_API_KEY` | No | — | [NewsAPI.org](https://newsapi.org) key for the news agent |

### Using Groq instead of Ollama

Groq's free-tier models such as `openai/gpt-oss-120b` have an **8,000 tokens-per-minute** limit.
The backend automatically serialises the four agent calls when `LLM_PROVIDER=groq`, so no extra
configuration is needed to avoid rate-limit errors.

```env
LLM_PROVIDER=groq
LLM_MODEL=openai/gpt-oss-120b
GROQ_API_KEY=gsk_...
# LLM_SEQUENTIAL_AGENTS is automatically true for Groq — no need to set it manually
```

For higher-throughput Groq models you can disable serialisation explicitly:
```env
LLM_SEQUENTIAL_AGENTS=false
```

### Using OpenAI

```env
LLM_PROVIDER=openai
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-...
```

---

## Health Check URLs

| Service | URL | Expected response |
|---|---|---|
| Backend liveness | `http://localhost:8000/health` | `{"status": "ok"}` |
| Backend API docs | `http://localhost:8000/docs` | Swagger UI |
| Frontend | `http://localhost:5173` | HTML page |
| PostgreSQL | `pg_isready` via Docker healthcheck | automatic |

---

## Production Notes

- Run behind a reverse proxy (Nginx, Caddy, Traefik) with TLS termination.
- Set `FRONTEND_ORIGIN` to your real domain.
- Replace the default `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` with secrets from a vault (e.g. Docker Secrets, AWS Secrets Manager).
- The `postgres_data` named volume persists across `docker compose down` restarts. To fully reset: `docker compose down -v`.

---

## Alembic Migrations

Migrations live in `backend/alembic/versions/`. The current chain is:

```
20261202_0001 (base)
├── 20261203_0002  user_preferences table
└── 20261229_0002  compatibility no-op
    └── (both merged by)
        20261229_0003  merge head  ← single head
```

To apply manually:

```bash
docker compose exec backend alembic upgrade head
```

To generate a new migration after changing SQLAlchemy models:

```bash
docker compose exec backend alembic revision --autogenerate -m "describe_your_change"
```
