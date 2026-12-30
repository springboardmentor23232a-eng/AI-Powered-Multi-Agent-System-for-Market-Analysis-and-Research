# Testing Guide

---

## Test Stack

| Layer | Tool | Location |
|---|---|---|
| Backend unit & integration | pytest | `backend/app/tests/` |
| Frontend unit & component | Vitest + jsdom + Testing Library | `frontend/src/**/*.test.ts(x)` |
| CI | GitHub Actions | `.github/workflows/ci.yml` |
| API exploration | Postman | `docs/MultiAgentStockAnalyst.postman_collection.json` |

---

## Running the Backend Tests

### Prerequisites

Use the project virtual environment and install dependencies:

```bash
# From the repo root
.venv\Scripts\activate          # Windows
# or
source .venv/bin/activate       # macOS / Linux

pip install -r backend/requirements.txt
```

### Full test suite

```bash
cd backend
pytest
# equivalent, run from the repo root:
# .venv\Scripts\python.exe -m pytest backend/app/tests
```

**Latest verified result (full suite, sequential run):**

```
176 passed, 1 skipped, 4 warnings in ~115 s
```

The single skip is intentional — see *Live PostgreSQL gate* below.

### With coverage

```bash
cd backend
pytest --cov=app --cov-report=term-missing
```

### Run a specific suite or test

```bash
cd backend
pytest app/tests/test_evaluation_metrics.py
pytest app/tests/test_rate_limit_and_async.py::TestRateLimitBackoff
pytest -k "nse"
```

---

## What Each Backend Suite Covers

| File (under `backend/app/tests/`) | Tests | Coverage |
|---|---|---|
| `test_groq_integration.py` | 29 | Groq provider detection, API-key isolation from OpenAI/Ollama placeholders, model defaults, `ChatGroq` client construction, connectivity preflight, deterministic-fallback labelling |
| `test_llm_integration.py` | 30 | Connectivity probes, structured-output validation retries, Ollama JSON-mode fallback, wall-clock deadline enforcement, auth/rate-limit/timeout classification, key priority rules |
| `test_rate_limit_and_async.py` | 24 | `Retry-After` extraction, Groq 429 backoff with bounded retries, sequential LLM gate serialisation, provider-specific error messages, async research creation (HTTP 202) + status polling, news-agent compact-schema selection for Groq/Ollama |
| `test_evaluation_metrics.py` | 23 | `compute_evaluation_metrics` reference checks: calculation accuracy, citation coverage/correctness, agent completion rate (full/partial/none), error-recovery classification, report completeness, passthrough timing/cost |
| `test_postgresql_integration.py` | 13 | PostgreSQL URL normalisation + password masking, no silent SQLite fallback, NaN/Infinity JSON sanitisation; SQLite-backed schema parity for all six tables, unique constraints, cascade deletes, user isolation, 1:1 report↔task; plus one gated live-PostgreSQL end-to-end test |
| `test_market_data_validation.py` | 13 | Invalid OHLCV row rejection, weekend-aware staleness, weekday-only session-gap analysis, response-level propagation of validation notes, and NSE/BSE ticker normalisation plus Indian KNOWN_TICKERS/INR coverage |
| `test_phase1_reliability.py` | 18 | End-to-end agent reliability, deterministic fallback accuracy, supervisor routing and failure containment |
| `test_agents_and_langgraph.py` | 7 | Full supervisor workflow with real LangGraph execution: retries-without-fabrication for failed news retrieval, invalid-ticker early failure, agent output schema validation, conflict detection, evaluation metrics emitted into the consolidated report |
| `test_api_integration.py` | 10 | Health endpoint + security headers, auth/register/login flows, user-preference lifecycle validation, research/history/report endpoints, Markdown and PDF export responses |
| `test_security_hardening.py` | 5 | JWT enforcement, 401 on unauthenticated access, sensitive-value redaction in 422 responses |
| `test_calculations_and_indicators.py` | 5 | Financial ratios and technical indicators validated against independently computed reference values (P/E, ROE, D/E, margin, YoY growth, SMA/EMA/RSI/MACD, volatility, drawdown) |

### Live PostgreSQL gate

`test_postgresql_integration.py::test_live_postgresql_end_to_end_operations` runs **only**
when a real PostgreSQL instance is reachable. Provide either:

```bash
set POSTGRES_TEST_URL=postgresql+psycopg://user:pass@localhost:5432/stock_analyst_test
# or a postgresql:// value in DATABASE_URL
```

Without it, the test is skipped with an explicit reason and the remaining 12
schema-parity tests still run against SQLite. The skip message states exactly this —
no live-PostgreSQL claim is made unless that test passes against a real server.

---

## Running the Frontend Tests

Vitest is configured in `frontend/vite.config.ts` (jsdom environment, Testing Library
matchers, and an in-memory `localStorage` shim installed via `frontend/src/test/setup.ts`).

```bash
cd frontend
npm test          # vitest run (single pass)
npm run test:watch   # vitest in watch mode
```

**Latest verified result:**

```
Test Files  4 passed (4)
     Tests  18 passed (18)
```

### Frontend test files

| File | Tests | Coverage |
|---|---|---|
| `src/services/api.test.ts` | 5 | `extractErrorMessage` for Axios errors with backend `detail`, Axios network messages, plain `Error` instances, unknown throwables; JWT storage key constant |
| `src/types/index.test.ts` | 8 | `coerceMarket`/`coercePeriod` pass-through, fallback, and custom-fallback behaviour; MARKET_OPTIONS includes NSE/BSE/NYSE/NASDAQ; PERIOD_OPTIONS span 1mo–5y |
| `src/components/AgentStatusGrid.test.tsx` | 3 | Running-state placeholder cards per expected agent; REAL_LLM mode + model rendering; DETERMINISTIC_FALLBACK / FAILED / mixed-mode rendering with supervisor status label |
| `src/pages/Login.test.tsx` | 2 | Login form renders email/password/submit controls; failed login surfaces the backend `detail` message and re-enables the button (auth API module mocked; `extractErrorMessage` exercised for real) |

### TypeScript check and production build

```bash
cd frontend
npm run build     # tsc && vite build
```

**Latest verified result:** `tsc` reports zero type errors and Vite emits the production
bundle (`dist/index.html`, hashed CSS/JS assets). Test files and `src/test/` are excluded
from the production compile via `tsconfig.json`.

---

## Writing New Tests

### Backend

1. Add a file under `backend/app/tests/` named `test_<feature>.py`.
2. Import shared fixtures (`client`, `auth_headers`, `test_db_session`, `make_synthetic_ohlcv_df`) from `app/tests/conftest.py`.
3. For Groq/Ollama behaviour, monkeypatch `llm_client.get_settings`/`get_chat_llm` exactly as the existing suites do — never ship a real API key in a test.
4. Keep each test focused on one behaviour; use descriptive names (`test_<action>_<expected_outcome>`).

```python
from fastapi.testclient import TestClient


def test_my_feature_returns_200(client: TestClient, auth_headers: dict) -> None:
    response = client.get("/api/my-endpoint", headers=auth_headers)
    assert response.status_code == 200
```

### Frontend

1. Co-locate tests as `src/**/<module>.test.ts` or `.test.tsx`.
2. Use explicit `import { describe, expect, it, vi } from 'vitest'` and add
   `import '@testing-library/jest-dom/vitest';` to files using DOM matchers.
3. Mock the network surface of `src/services/api.ts` (see `src/pages/Login.test.tsx`)
   so component tests never issue real HTTP requests.

---

## CI Pipeline

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs on every push and pull request:

1. Sets up Python, installs backend requirements, and runs `pytest`.
2. Sets up Node, installs frontend dependencies, runs `npm test`, and runs `npm run build`.
3. Fails the build when any test or the production build fails.

The default CI run needs no secrets: backend tests use SQLite and mocked LLM clients,
and frontend tests mock the API layer.
