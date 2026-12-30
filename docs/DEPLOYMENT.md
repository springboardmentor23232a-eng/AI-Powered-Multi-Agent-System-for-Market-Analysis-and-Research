# Deployment guide

The project has three parts: the React **frontend**, the FastAPI **backend** and a **PostgreSQL** database. The recommended setup is:

| Part | Where | Why |
|---|---|---|
| Frontend | **Vercel** | Static React build, HTTPS and a global CDN included |
| Backend | **Render** (Docker web service) | Runs long-lived Python processes |
| Database | **Render PostgreSQL** | Managed, connected by one environment variable |

### Why the backend is not on Vercel
Vercel runs Python as short, stateless serverless functions. This backend starts each research task in a **background thread** that keeps working after the first response, writes progress to the database and takes 30 seconds to a few minutes. A serverless function can be frozen once it responds, so the task would stop part-way. Vercel also has no persistent disk. The frontend is the part Vercel is built for. If your mentor requires the backend on Vercel too, the task runner has to be changed to run inside the request, which needs separate testing.

## Option A: everything on Render (one Blueprint)
`render.yaml` creates three things: the **backend** web service, the **frontend** static site and the **PostgreSQL** database.
1. Push the repository to GitHub. In Render choose **New > Blueprint** and select the repository.
2. Render asks for the values marked secret. `GEMINI_API_KEY` and `SEC_USER_AGENT` can be entered now. For the other two you need the addresses Render gives the services, so enter a placeholder first (for example `https://placeholder.onrender.com`) and fix them in step 4:
   - `CORS_ORIGINS` (backend): the address of the frontend static site.
   - `VITE_API_URL` (frontend): the address of the backend web service.
3. When both services are created, copy their `https://<name>.onrender.com` addresses from the dashboard.
4. Backend > Environment: set `CORS_ORIGINS` to the **frontend** address. Frontend > Environment: set `VITE_API_URL` to the **backend** address. Both with no trailing slash and no path. Then **Manual Deploy > Deploy latest commit** on both. The frontend must be rebuilt because Vite reads `VITE_API_URL` at build time.
5. Open `<backend address>/health/ready` (expect `{"status":"ready"}`), then open the frontend address and register.

Option B below (frontend on Vercel) is only needed if your mentor requires Vercel.

## 1. Deploy the backend and database on Render
1. Push the repository to GitHub.
2. In Render choose **New > Blueprint** and select the repository. It reads `render.yaml` and creates the web service and the PostgreSQL database.
3. When asked, enter the values marked as secret:
   - `CORS_ORIGINS`: your Vercel address, for example `https://your-app.vercel.app` (add it after step 2 below, then redeploy). Use the exact address, never `*`.
   - `GEMINI_API_KEY`: your key from Google AI Studio (optional: without it everything runs rule-based).
   - `SEC_USER_AGENT`: for example `StockResearchAnalyst yourname@example.com`.
4. `SECRET_KEY` is generated for you. `ENVIRONMENT=production` is already set, so the backend refuses to start with a weak key or a wildcard CORS setting.
5. Open `https://<your-service>.onrender.com/health/ready`. It should return `{"status":"ready"}`.

## 2. Deploy the frontend on Vercel
1. In Vercel choose **Add New > Project**, import the repository and set **Root Directory** to `frontend`. `vercel.json` sets the Vite build and the single-page-app rewrite.
2. Add one environment variable: `VITE_API_URL` = your Render backend address (no trailing slash).
3. Deploy, then copy the Vercel address into the backend's `CORS_ORIGINS` on Render and redeploy the backend.

## 3. Requirements from the project manual
| Requirement | How it is met |
|---|---|
| HTTPS | Provided by Vercel and Render. The backend also sends an HSTS header in production |
| CORS | Only the addresses in `CORS_ORIGINS` are allowed. A wildcard is refused in production |
| Environment variables | `.env.example` lists every setting. API keys are read from the environment only and are never in the code or the repository |
| Logging | One line per request (method, path, status, time, request id) and error stack traces. No bodies, passwords, tokens or keys are logged. Set `LOG_LEVEL` to change detail |
| Access control | JWT login on every data endpoint, passwords hashed with bcrypt, every query filtered by the logged-in user, security headers on every response |
| PostgreSQL | `DATABASE_URL` from Render. Tables are created automatically on first start |
| Health checks | `/health` (process is up) and `/health/ready` (database answers) |

## 4. Check it works (a short end-to-end test)
1. Register, log in, open **Multi-Agent Research**, run a US stock such as AAPL.
2. Open the finished task in the workspace and download the PDF.
3. Open **Testing & Evaluation** and export the results.
4. Optionally run the Postman collection in `docs/postman` against the deployed address.

## Things to know
- **Free tiers sleep and expire.** A free Render service sleeps when idle, so the first request after a pause is slow. Check Render's current terms for how long the free database is kept, and export anything you need before it expires.
- **Yahoo Finance may block cloud servers.** Pages then show the failure or stored data, and never invented values.
- **A task still running when the service restarts** is marked failed after a timeout, not left "processing".
- **Local alternative:** `docker compose up --build` runs all three parts on your own computer (see the README). The Colab notebook is for demonstrations only.
- I could not deploy from my development environment. These files are prepared but have not been run on Render or Vercel, so expect to adjust small details such as the service name or port.
