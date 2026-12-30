# GitHub + Vercel

One GitHub repo, two Vercel projects (backend and frontend). Run commands from the
folder that contains `backend/` and `frontend/`.

## A. Push to GitHub
1. Install Git. On github.com create a new EMPTY repository named `stock-research-analyst`
   (no README, no .gitignore).
2. In a terminal in the project folder:

       git init
       git add .
       git commit -m "Multi-agent stock research analyst"
       git branch -M main
       git remote add origin https://github.com/YOUR_USERNAME/stock-research-analyst.git
       git push -u origin main

   Never commit a `.env` file (.gitignore already excludes it).

## B. Database
Create a free Postgres database at neon.tech and copy its connection string
(`postgresql://...`). Tables are created automatically on first start.

## C. Backend on Vercel
1. vercel.com > Add New > Project > import the repo.
2. Project name: `stock-research-api`. **Root Directory: `backend`**. Preset: FastAPI.
3. Environment variables:

   | Name | Value |
   |---|---|
   | DATABASE_URL | the connection string from B |
   | JWT_SECRET | output of `python -c "import secrets;print(secrets.token_hex(32))"` |
   | DATA_PROVIDER | `yahoo` |
   | CORS_ORIGINS | `http://localhost:5173` for now |

4. Deploy, then open `https://YOUR-BACKEND.vercel.app/api/health`. Expect `"status":"ok"`.

## D. Frontend on Vercel
1. Add New > Project > import the SAME repo again.
2. **Root Directory: `frontend`**. Preset: Vite.
3. Environment variable `VITE_API_URL` = `https://YOUR-BACKEND.vercel.app`
4. Deploy and copy the frontend URL.

## E. Connect them
Backend project > Settings > Environment Variables: set CORS_ORIGINS to the frontend URL.
Then Deployments > latest > Redeploy. Open the frontend, create an account, research TCS.

Later changes: `git add .`, `git commit -m "..."`, `git push`. Vercel redeploys by itself.

## Optional: LLM summary
Ollama on your laptop cannot be reached from Vercel. Use a hosted OpenAI-compatible API
(for example Groq) by adding to the BACKEND project:
LLM_BASE_URL=`https://api.groq.com/openai/v1`, LLM_API_KEY=your key,
LLM_MODEL=a tool-calling model id from the provider's current list.

## What differs on Vercel
- Research runs inside the request, so the button waits until it finishes.
- FinBERT is too heavy here; keep the default lexicon sentiment.
- Yahoo Finance may rate-limit or block cloud servers. If searches fail only on Vercel,
  check the backend's Logs tab.
