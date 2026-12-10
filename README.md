# Veritas Equity Research Platform

Multi-agent, evidence-audited equity research for **NSE, BSE, NASDAQ, and NYSE** equities (React, FastAPI, LangGraph, PostgreSQL, Google Gemini).

Every sentence in a report is a typed claim: `FACT` (sourced data), `CALC` (reproducible computation, stored as
`CALCULATED`) or `AI` (interpretation, stored as `INTERPRETATION`). A verifier blocks any claim it cannot check, and cross-agent disagreements are shown in a
contradiction matrix instead of being buried in prose.

## Run
```
cp .env.example .env
docker compose up --build   # API http://localhost:8000/docs, app http://localhost:5173
```
Local development:
```
cd backend  && pip install -r requirements.txt -r requirements-dev.txt && pytest -q
cd frontend && npm ci && npm test && npm run dev
```

## LLM Provider (Google Gemini Free-Tier)
- Primary live provider: `LLM_PROVIDER=gemini` using the official `google-genai` SDK with `GEMINI_MODEL=gemini-3.8-flash` (verified 2026-12-10 against Google AI Studio / Gemini Developer API docs for free-tier eligibility, schema-constrained JSON `response_schema`, and `usage_metadata` token counts).
- Set `GEMINI_API_KEY=<your-key>` in `.env` (never commit keys). For offline deterministic execution without an API key, set `LLM_PROVIDER=template`. Optional paid Anthropic support remains available via `LLM_PROVIDER=anthropic` and `LLM_API_KEY`.
- **Free-tier & privacy notes:** Google AI Studio free-tier quotas (RPM/RPD/TPM) are project-scoped and subject to change; on `429` quota exhaustion after bounded retries, agents preserve deterministic `FACT`/`CALC` results and disclose LLM unavailability rather than falling back silently. Under Google AI Studio free-tier terms, inputs may be used by Google to improve models—do not send PII, secrets, or confidential data. Live free-tier Gemini requests record `cost_usd=None` (never fabricated).
- **Per-agent telemetry:** Concurrency-safe `ScopedLLMClient` tracks per-agent `input_tokens`, `output_tokens`, `tokens_used`, and task totals (`alembic` `0007`) without double-counting retries, and uses bounded exponential backoff with jitter, `retryDelay` parsing, and execution deadlines.
- **Advisory ML disclosures (M3–M7):** Deterministic `FACT`/`CALC` tools, `Verifier`, and LangGraph routing remain authoritative; advisory ML insights (Peer Isolation Forest, experimental Ridge scenario cone, Multinomial NB sentiment, 20D tail-risk Isolation Forest, and orchestration telemetry) are strictly informational and disclosed via `MlDisclaimerBanner`.

## Layout
- `backend/app/core` config, security (argon2, JWT), database
- `backend/app/models`, `schemas` 10 tables and the claim and agent contracts
- `backend/app/tools` validated indicator, risk and ratio functions (no LLM arithmetic)
- `backend/app/agents` fundamental, technical, news, risk; contradiction detector
- `backend/app/graph` LangGraph supervisor with bounded retries
- `backend/app/services` market data, news, LLM, verifier, report, task executor
- `backend/app/api` auth, stocks, research, watchlist and preferences
- `frontend/src` dashboard: search, status, charts, contradiction matrix, claims drill-down, history, watchlist

## Scripts
- `scripts/phase1_live_verification.py`: runs live yfinance and Google News providers end-to-end for sample tickers and prints evidence coverage (live network verification).
- `scripts/phase1_field_scan.py`: diagnostic helper scanning financial field completeness across all 20 universe tickers.
- `scripts/seed_demo_real_pipeline.py`: executes the complete LangGraph multi-agent pipeline (`plan` -> `fundamental` -> `technical` -> `news` -> `risk` -> `verify` -> `report`) using offline `DATA_PROVIDER=synthetic` to populate the dev database with verified claims. Strictly refused in production configuration.
- `scripts/capture_stage2_screens.sh`: starts backend and preview server, seeds demo pipeline data, and captures all desktop (1440x900) and mobile (390x844) UI screenshots in headless Electron.
- `scripts/export_api_docs.py`: exports the FastAPI OpenAPI specification to `docs/openapi.json` and generates `docs/postman_collection.json`.

## Deploy
See `docs/DEPLOYMENT.md`: `docker-compose.prod.yml` runs Caddy (automatic HTTPS), the React app, the API and PostgreSQL
on one host, with only ports 80 and 443 public.

## Evaluation
```
cd backend
python -m app.evaluation.run --provider yahoo --news google --out eval_output --usd-per-mtok <rate>   # real run, 20 tickers
python -m app.evaluation.run --score-audit eval_output/citation_audit_sample.csv                       # after labelling
python -m app.evaluation.run --provider synthetic --news synthetic --tickers TCS,INFY,ITC             # harness self-test only
```
Produces `evaluation_report.md`, `results.json`, `citation_audit_sample.csv` (label the `supported` column
yes / partial / no) and `evaluation.db`. Metrics: calculation agreement with independent references,
citation coverage and correctness, completion rate, latency, cost per report, report completeness,
five failure drills, and replay calibration of the technical signal.

## Scope decision
Veritas supports four exchanges with market-appropriate currency, trading-session, and news-locale rules:
- **NSE** (`20` curated large-cap Indian equities, `.NS`, `INR`, `15:30 IST` close)
- **BSE** (`14` curated Indian equities, `.BO`, `INR`, `15:30 IST` close)
- **NASDAQ** (`10` curated US equities, `USD`)
- **NYSE** (`9` curated US equities, `USD`)

Unsupported markets (e.g. `LSE`) are rejected with `HTTP 422`, and unlisted symbols are rejected with `HTTP 404` unless verified by the configured market provider. Daily OHLCV `Close` prices are **unadjusted** (`auto_adjust=False`).

## Module 1 demo walkthrough

Module 1 (*User Authentication and Research Workspace*) implements a complete authentication and personalized equity research workspace aligning with Steps 1–53 of the Student Implementation Guide:

1. **User Registration (`/register`):**
   - Clean registration form requiring Full Name, Email Address, Password (min 8 chars), and Confirm Password.
   - Client-side validation checks field lengths, email format, and password matching before dispatching `POST /auth/register`.
   - FastAPI backend checks duplicate email (returning 409 Conflict), hashes the password using Argon2id (never storing plaintext passwords), and inserts the user into PostgreSQL `users` table.
   - Displays a success confirmation banner ("Registration successful. Please sign in.") and switches cleanly to the login tab without auto-logging in.

2. **User Login & Token Hardening (`/login`):**
   - User inputs registered email and password.
   - On valid credentials, FastAPI generates a signed JWT and returns it exclusively via modern **HTTP-only cookie storage (`access_token`)** configured with `SameSite=Lax` and environment-aware `Secure` flags.
   - A companion double-submit CSRF cookie (`csrf_token`) is issued with `SameSite=Lax` for state-changing requests (`POST`, `PUT`, `DELETE`, `PATCH`).
   - **Zero Web Storage Exposure:** Neither `localStorage` nor `sessionStorage` contains JWT auth tokens. The client library attaches the cookie automatically with `credentials: "include"` (or `"same-origin"` under reverse proxies like Caddy) and attaches `X-CSRF-Token` headers.
   - Any mutating request originating without the `X-CSRF-Token` header is rejected with HTTP 403 Forbidden.

3. **Personalized Research Workspace (`/` and `/history`):**
   - User research history displays tasks in a real-time table showing Company, Ticker, Exchange (NSE), Analysis Period, Creation Date, and Status badges (`Pending`, `Processing`, `Completed`, `Partial`, `Failed`).
   - Clicking any task opens the comprehensive multi-agent research dossier (`/research/:id`).
   - Query isolation ensures analysts can only retrieve and access their own research tasks.

4. **Stock Search & Watchlist (`/` and `/watchlist`):**
   - Debounced search bar across the supported **NSE, BSE, NASDAQ, and NYSE** universes with clear scope guidance.
   - Unsupported markets return `HTTP 422` and unlisted symbols return `HTTP 404`.
   - "Add to Watchlist" persists tickers per market (`user_id`, `ticker`, `market`) to PostgreSQL `saved_stocks` with unique constraints preventing duplicate additions (HTTP 409 Conflict).
   - Sidebar displays live watchlist items with current prices and one-click removal (`DELETE /watchlist/:ticker`).

5. **User Preferences (`/preferences`):**
   - Allows users to configure default exchange (`NSE`, `BSE`, `NASDAQ`, `NYSE` supported; unsupported exchanges such as `LSE` rejected with `HTTP 422`) and analysis periods (`1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`).
   - Preferences are stored in PostgreSQL JSON column (`users.preferences`) and automatically loaded on login.

6. **Logout & Session Expiration:**
   - "Logout" triggers `POST /auth/logout`, deleting both `access_token` and `csrf_token` cookies with `Max-Age=0`.
   - Page refresh immediately resets the UI back to `/login`.
   - Unauthorized attempts or expired sessions redirect smoothly to `/session-expired`.

7. **Automated Verification:**
   - **End-to-End Playwright Suite:** Run `npm run test:e2e` inside `frontend/` to execute the automated Playwright test suite against headless Chromium. It verifies registration, login, cookie flags, zero localStorage tokens, session persistence across refresh, CSRF rejection, and cookie clearing upon logout across both local dev cross-origin (port 5173 to port 8001 with CORS & credentials) and an HTTP same-origin reverse-proxy simulator (port 8080, routing `/api/*` to backend without TLS; not real Caddy/HTTPS). Real Caddy with automated HTTPS is verified upon server deployment.
   - **Traceability Verification:** Run `pytest backend/tests/unit/test_traceability_citations.py` to parse `docs/MODULE1_TRACEABILITY.md` and verify that every cited source file and pytest test function exists.

## Status
- **Modules M1–M10:** Functional implementation, dashboard, M3–M7 advisory ML disclosures, M8 report generation (Markdown + print-to-PDF), M9 history/watchlists, and M10 Alembic `0001–0007` + Gemini `3.8-flash` integration complete.
- **Verified locally:** Backend SQLite suite (`247 passed, 2 skipped`), PostgreSQL 16 integration (`2 passed`, concurrent workflows & `alembic upgrade head`), Frontend (`41 passed`, `tsc --noEmit && vite build`), live `gemini-3.8-flash` E2E workflow (`75/75` claims verified, `429` graceful degradation observed), and Docker Compose / Caddyfile config validation.
- **External host verification remaining:** Public DNS, live Caddy Let's Encrypt HTTPS certificate issuance, and live Google OAuth origin/redirect verification on the target production server.
