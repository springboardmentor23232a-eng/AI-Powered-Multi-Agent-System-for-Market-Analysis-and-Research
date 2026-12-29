# Deployment guide

Everything below uses ONE origin (the API also serves the React app), so cookies, CSRF and CORS work without extra setup. None of the cloud steps could be run from the development sandbox; follow them on your side and use the checklist at the end.

## Option A - Docker Compose on any server (PostgreSQL + HTTPS via Caddy)
1. Install Docker on a server (any VPS) and point a domain's DNS A record at it.
2. Copy the project, then create `backend/.env` from `backend/.env.example`. Set at least: `SECRET_KEY` (`python -c "import secrets; print(secrets.token_urlsafe(48))"`), `COOKIE_SECURE=true`, `EXPOSE_TOKEN_IN_BODY=false`, `SEC_USER_AGENT="Your Name you@example.com"`, `MARKET_DATA_PROVIDER=yahoo`, `NEWS_PROVIDER=yahoo`.
3. Start:
   ```bash
   export POSTGRES_PASSWORD='a-long-random-password'
   export PUBLIC_BASE_URL='https://research.example.com'
   export SITE_ADDRESS='research.example.com' COOKIE_SECURE=true SECRET_KEY='<the key from step 2>'
   docker compose --profile https up -d --build
   ```
   Caddy obtains and renews the HTTPS certificate automatically (ports 80 and 443 must be open). Without the `https` profile the app is at http://localhost:8000 (good for a local test: `docker compose up --build`).
4. Check: `curl https://research.example.com/api/health` -> `{"status":"ok"}`.
5. Back up the database: `docker compose exec db pg_dump -U postgres stockresearch > backup.sql`.

## Option B - Render (free tier, one click from `render.yaml`)
1. Push the repo to GitHub. Render -> New -> **Blueprint** -> select the repo (if the project sits in a sub-folder such as `module1/`, set the Blueprint path / root directory to it).
2. Render creates the PostgreSQL database and the web service (Docker image from `Dockerfile`) and generates `SECRET_KEY`. HTTPS is provided automatically.
3. After the first deploy copy the service URL, then set `PUBLIC_BASE_URL` (e.g. `https://stockresearch.onrender.com`), `CORS_ORIGINS` (`["https://stockresearch.onrender.com"]`) and `SEC_USER_AGENT`, and redeploy.
4. Free instances sleep when idle (the first request is slow) and Render's free PostgreSQL expires after a trial period; use a paid plan for anything permanent.

## Option C - frontend and backend on separate hosts
Possible, but cookies then become cross-site: you must set `COOKIE_SAMESITE=none`, `COOKIE_SECURE=true`, `CORS_ORIGINS=["https://your-frontend"]` and serve both over HTTPS. Option A/B avoids all of this.

## PostgreSQL, environment variables, HTTPS and CORS - quick reference
| Need | Setting |
|---|---|
| Database | `DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@HOST:5432/DBNAME` (tables are created on start; `database/schema.sql` shows the schema) |
| Secrets | only in environment variables / `.env` (never in Git). `COOKIE_SECURE=true` with the default `SECRET_KEY` refuses to start |
| HTTPS | Caddy (compose) or the host's TLS; `COOKIE_SECURE=true` also turns on the HSTS header |
| CORS | `CORS_ORIGINS=["https://your-domain"]` - only these origins may call the API with cookies |
| Logs | `LOG_LEVEL=INFO`; one line per request with a request id (`X-Request-ID`) and timing; no bodies, cookies or tokens are logged |
| Abuse limits | `RATE_LIMIT_AUTH_PER_MINUTE`, `RATE_LIMIT_RESEARCH_PER_MINUTE` (HTTP 429 when exceeded) |

## CI (GitHub Actions)
GitHub only runs workflows from the **repository root**. Copy `deploy/ci.yml.template` to `<repo>/.github/workflows/ci.yml`. It runs the tests on SQLite and PostgreSQL, builds the frontend and builds the Docker image on every push.

## Post-deployment checklist
**Automatic first:** `python -m app.tools.smoke_test https://YOUR-URL` (from `backend/`, any computer with internet). It prints PASS/FAIL for HTTPS, HSTS, security headers, cookie flags, CSRF, and the whole register -> login -> research -> download flow, and exits 1 on any failure. Then the manual items:

- [ ] `/api/health` returns ok over HTTPS; the padlock is shown in the browser
- [ ] Register, log in, log out; the cookie is `Secure` and `HttpOnly` (browser dev tools -> Application -> Cookies)
- [ ] Start a research task for AAPL and TCS; the report opens; PDF and Markdown download
- [ ] `python -m app.tools.check_live` (run on the server: `docker compose exec app python -m app.tools.check_live`) - note that some hosts' IP ranges are blocked by Yahoo/BSE
- [ ] Quality tab shows the metrics; `docs/EVALUATION.md` regenerated with real data
- [ ] Postman collection passes against the deployed URL (change the `base` variable)
