# Testing

## Run everything
```powershell
cd backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q                       # SQLite, no network, no keys (about 15 s)
$env:TEST_DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/stockresearch_test"; python -m pytest -q   # PostgreSQL
```
The tests force the offline demo providers (`tests/conftest.py`), so they never call Yahoo, SEC or BSE and need no API keys. In GitHub Actions (`deploy/ci.yml.template`) both databases are tested on every push.

## What is covered (343 tests)
| Area | File | What it proves |
|---|---|---|
| Auth, JWT cookie, CSRF, social login | `test_auth.py`, `test_social_login.py` | register/login/logout rules, protected endpoints, OAuth state handling |
| Features, saved stocks, history, preferences | `test_features.py` | each user only sees their own data |
| Market data and validation | `test_market_data.py` | gaps/duplicates/outliers caught; provider failure -> 502, nothing invented; every retrieval logged |
| Calculations | `test_m2_calculations.py` | SMA/EMA/RSI/MACD, volatility, drawdown, VaR, every ratio against hand-computed values |
| Agents | `test_m2_agents.py` | structured outputs, "Unavailable" instead of guesses, labelled fact/calculated/interpretation |
| Supervisor | `test_m3_supervisor.py` | plan -> run -> validate -> retry with backoff -> consolidate -> report; conflicts; report withheld when core agents fail |
| Live sources (mocked HTTP) | `test_m4_live_sources.py` | Yahoo search/peers, SEC EDGAR and BSE parsing, event tagging |
| Spec completion | `test_m4_spec_completion.py` | DB columns, PDF fields and charts, chart patterns, "why it may matter", VIX context, metrics and cost, evaluation, rate limits, request ids, single-origin serving |
| **API reliability and failure recovery** | `test_m4_reliability.py` | each outside service x {timeout, connection refused, 500, 429, 403, invalid JSON, empty, wrong shape} -> a clear error type, never a crash; whole task ends Completed/Failed (never stuck); partial outage -> report with stated gaps; 502 not 500; CORS and security headers |

## Manual and API testing
- **Postman:** import `docs/postman_collection.json`, run the folders in order with the Collection Runner (login stores the CSRF token automatically). Each request has assertions on the status code. It was checked against the real API in development.
- **Swagger:** http://localhost:8000/docs
- **Live sources** (needs internet): `python -m app.tools.check_live` prints PASS/FAIL per provider.
- **Quality and cost:** `python -m app.tools.evaluate --benchmark --markdown ../docs/EVALUATION.md` (see `docs/EVALUATION.md` for results and how each metric is measured).
