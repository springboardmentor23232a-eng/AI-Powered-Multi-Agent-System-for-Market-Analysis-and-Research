# Deploying StockIT on Vercel

The whole app runs on Vercel:
- The React frontend is served as static files.
- The FastAPI backend runs as one Python Function (`api/index.py`).
- PostgreSQL comes from Neon.

Local development (uvicorn + Vite, SQLite or local Postgres) is unchanged.

## What is already set up in the repository

| File | Purpose |
|---|---|
| `vercel.json` | Builds `frontend/` into `frontend/dist`. Sets up the function `api/index.py` (300 s max duration, region `bom1` Mumbai) and the files it includes. Rewrites `/api/*` to the function (FastAPI sees the original `/api/...` path) and every other path to `index.html` for the React router. |
| `api/index.py` | Entry point. Adds `backend/` to the import path and points every on-disk cache to `/tmp` (matplotlib, yfinance, XDG, joblib, a read-only `HOME`). Checks the production settings, then exports the FastAPI `app`. |
| `requirements.txt` (root) | The function's dependencies: production only, with the same pins as `backend/requirements.txt`. |
| `.python-version` | `3.13`: the version the tests and the ML models were run with. |
| `.vercelignore` | Keeps notebooks, raw data, tests, `node_modules`, databases and `.env` out of the upload. |

**Research runs inside a request** (`RUN_MODE=request`). A Vercel function stops when its response is sent, so nothing can run "in the background".
1. `POST /api/research` only creates the task and its plan.
2. The browser then calls `POST /api/research/{id}/execute`. That request runs the Supervisor and answers when the task is finished, usually in 10–60 s.
3. While it runs, the page polls `/steps` every 1.5 s, so the agent map moves as usual.

A task is claimed atomically, so a double click or a second tab never runs it twice. If a run is cut off and its heartbeat goes quiet for 330 s, the research page shows **"This research didn't finish – Run again"**.

**Bundle size.** Measured with Linux wheels for Python 3.13, installed the way Vercel's `uv` installs them (no bytecode):
- Dependencies: 479 MB.
- `backend/app`: 5.7 MB.
- The two Evaluation files: 18 KB.

That's about 485 MB, under the 500 MB limit. To fit, `google-genai` is left out of the root `requirements.txt`. It's only used when `GEMINI_API_KEY` is set; without it the agents use their rule-based text, as they do now.

## Steps

1. **Create the project.** Either:
   - In the Vercel dashboard: *Add New… → Project*, import the GitHub repository, and keep the root directory as the repository root.
   - From the repository root: `npx vercel` (log in, then link or create the project).

   The build settings come from `vercel.json`, so leave the framework preset at *Other*.
2. **Add the database.** In the project, open *Storage → Create Database → Neon (Postgres)*, choose a region near Mumbai (for example AWS ap-southeast-1, Singapore), and connect it to the project. This sets `DATABASE_URL` (pooled), `DATABASE_URL_UNPOOLED`, `POSTGRES_URL` and others. The app uses `DATABASE_URL`, and falls back to `POSTGRES_URL`, then `DATABASE_URL_UNPOOLED`. Any `postgres://` / `postgresql://` form works. The tables are created on the first request.
3. **Set the environment variables** under *Settings → Environment Variables*, for Production:

   | Name | Value |
   |---|---|
   | `ENVIRONMENT` | `production` |
   | `JWT_SECRET_KEY` | a random string of 32+ characters, e.g. the output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `COOKIE_SECURE` | `true` |
   | `COOKIE_SAMESITE` | `lax` |
   | `RUN_MODE` | `request` |
   | `MARKET_DATA_PROVIDER` | `yfinance` |
   | `DEMO_FAULTS_ENABLED` | `true` (enables the demo fault buttons; leave it out to hide them) |
   | `LOG_LEVEL` | `INFO` |
   | `CORS_ORIGINS` | optional: your Vercel URL, e.g. `https://stockit.vercel.app` (frontend and API share one domain, so it isn't needed) |
   | `VERCEL_SUPPORT_LARGE_FUNCTIONS` | `1`, **only if** the build reports that the function is over 500 MB |

4. **Deploy**: `npx vercel --prod`, or push to the branch Vercel deploys.
5. **Check it**: open `https://<your-app>.vercel.app/api/health`. Expect
   `{"status":"ok","db":"ok","run_mode":"request",...}`.
   - `"db":"error"` (HTTP 503) means the database URL or the Neon connection is wrong.
   - A start-up error saying `Set a strong JWT_SECRET_KEY` or `COOKIE_SECURE must be true` means a variable is missing.

   Then register, run "Full analysis of TCS", and download the PDF.

**Redeploy** after a change: `npx vercel --prod`, or push again. Environment variable changes need a redeploy too.

## Limits to keep in mind
- One research run must finish within 300 s, the Hobby maximum. Runs measured locally take 10–60 s, but slow Yahoo Finance responses count against it.
- Hobby functions have 2 GB of memory. `vercel.json` sets `memory: 2048`. If Vercel says memory can't be configured on your plan, delete that line.
- The function bundle is close to 500 MB. If a new dependency pushes it over, set `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` (beta), or remove something.
- Yahoo Finance may limit requests coming from cloud IP addresses more often than from home connections. The app then shows "not available" for that data and never invents it.
