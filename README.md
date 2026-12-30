# Multi-Agent Stock Research Analyst

React + FastAPI + LangGraph. Research support only, not investment advice.

## Build the project from the milestone folders
    python assemble.py          # all 4 milestones -> ./project
    python assemble.py 2        # only milestones 1-2 (for the Week 4 review)

## Run (from ./project)
Backend:

    cd backend
    python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
    pip install -r requirements-dev.txt
    cp ../.env.example .env                              # set JWT_SECRET
    uvicorn app.main:app --reload

Frontend (second terminal):

    cd frontend
    npm install
    npm run dev                                          # http://localhost:5173

API docs: http://localhost:8000/docs

## Local LLM (optional)
    ollama pull qwen2.5:7b
On Linux with Docker, start Ollama with OLLAMA_HOST=0.0.0.0 so the container can reach it (only on a trusted network).
Without it the app still works: all agents run and the summary is rule-based.
The LLM is used only to choose agents for a free-text request and to write the
summary. A summary containing a number that is not in the findings is rejected.
The check does not catch wrong wording, so read the summary against the findings.

## Offline demo
`DATA_PROVIDER=sample` gives synthetic data, clearly marked. Use it for testing, never as results.

## Tests and evaluation
    cd backend && python -m pytest -q
    python eval/evaluate.py --tickers TCS INFY RELIANCE --market NSE
    python eval/evaluate.py --score                      # after filling citation_review.csv

## Docker (PostgreSQL)
    cp .env.example .env        # set JWT_SECRET and add POSTGRES_PASSWORD=...  (letters/digits)
    docker compose up --build   # http://localhost:8080

## Deployment
Vercel: see DEPLOY.md. Or on your own server:

Run the compose file on a VM and put a TLS proxy in front of port 8080, e.g. Caddy:
`caddy reverse-proxy --from your.domain --to localhost:8080`. Set CORS_ORIGINS to https://your.domain.

## Known limitations
- Yahoo Finance via yfinance is unofficial and can break or rate-limit; check its terms and
  Google News RSS terms before any public or commercial use.
- Official announcements: US only (SEC EDGAR). NSE/BSE announcements are not fetched.
- Sector (industry) data and economic indicators from the diagram are not fetched; sector risks are general text.
- Chart patterns are limited to the rule-based conditions (moving averages, MACD, RSI).
- Ratios use annual statements, not trailing twelve months. ROE uses year-end equity.
- Citation correctness needs manual review.
- No login rate limiting and no database migrations (tables are created at startup).
