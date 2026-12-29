# Testing

## Run everything
```powershell
cd backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q                       # SQLite, no network, no keys (about 15 s)
$env:TEST_DATABASE_URL="postgresql+psycopg2://postgres:postgres@localhost:5432/stockresearch_test"; python -m pytest -q   # PostgreSQL
```
The tests force the offline demo providers (`tests/conftest.py`), so they never call Yahoo, SEC or BSE and need no API keys. In GitHub Actions (`deploy/ci.yml.template`) both databases are tested on every push.

## What is covered (364 tests)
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

| Free-text request, exports, link check, smoke test, endpoint inventory | `test_m4b_*.py` | request parsing never guesses; Markdown charts + ZIP bundle; link verification (mocked HTTP); the deployment smoke test runs against the app; **every OpenAPI operation never returns 5xx and anonymous calls are refused** |

## Coverage (measured)
`python -m pytest -q --cov=app --cov-report=term` -> **364 passed, 94 % of `app/` lines covered** (4232 statements, 239 not run). Routers: research 98 %, evaluation 100 %, market 98 %, watchlist 94 %, auth 90 %, preferences 86 %. Not covered by design: `tools/check_live.py` and `tools/reset_db.py` (manual tools), the real network branches of the providers (tested with mocked HTTP instead).

**Endpoint inventory:** `tests/test_m4b_endpoint_inventory.py` reads the API's own OpenAPI list (33 operations), calls every one with a valid session and with odd input ({}, SQL-injection text) and fails on any 5xx; it also calls every non-public one without login and fails if it is not refused (401/403/422). A new endpoint is therefore checked automatically.

## Manual and API testing
- **Postman:** import `docs/postman_collection.json`, run the folders in order with the Collection Runner (login stores the CSRF token automatically). Each request has assertions on the status code. It was checked against the real API in development.
- **After deploying:** `python -m app.tools.smoke_test https://YOUR-URL` runs ~20 live checks (HTTPS, HSTS, headers, cookie flags, CSRF, register -> login -> research -> PDF/MD/ZIP). The script itself is tested here against the app; running it against your real URL is your step.
- **Swagger:** http://localhost:8000/docs
- **Live sources** (needs internet): `python -m app.tools.check_live` prints PASS/FAIL per provider.
- **Quality and cost:** `python -m app.tools.evaluate --benchmark --markdown ../docs/EVALUATION.md` (see `docs/EVALUATION.md` for results and how each metric is measured).
