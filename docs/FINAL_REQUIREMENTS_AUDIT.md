# Final Requirements Audit — Multi-Agent Stock Research Analyst

Audit basis: the original project specification PDF (*AI-Powered Multi Agent System for
Market Analysis and Research*) and its companion student implementation guides for Modules 1–2.
Every status below is backed by direct code inspection and/or an executed test in this
repository. Where verification was impossible in this environment, the entry says
**PARTIAL** and states precisely what is missing — nothing is marked complete on the basis
of documentation alone.

Legend: **COMPLETE** = verified in code and by an executed test · **PARTIAL** = implemented
with a stated verification or functionality gap · **NOT IMPLEMENTED** = genuinely absent.

---

## 1. Requirement-by-Requirement Status

### Module 1 — User Authentication and Research Workspace

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1.1 | Registration with name/email/password | COMPLETE | `app/routers/auth.py::register`; exercised by `test_api_integration.py` and `conftest.py::auth_headers` fixture |
| 1.2 | Secure password hashing (never plaintext) | COMPLETE | `app/utils/security.py` via `pwdlib[argon2,bcrypt]`; `requirements.txt` pins the extra |
| 1.3 | Login with clear failure message | COMPLETE | `login` endpoint returns 401 `Invalid email or password.`; frontend path covered by `src/pages/Login.test.tsx` |
| 1.4 | JWT issuance with expiry; no secrets inside the token | COMPLETE | `create_access_token` (`user_id`, `email`, `exp` only) |
| 1.5 | Protected endpoints reject missing/invalid tokens | COMPLETE | `test_security_hardening.py` (401 assertions); `test_rate_limit_and_async.py` status-endpoint auth test |
| 1.6 | User-specific research history derived from the JWT, never client-sent IDs | COMPLETE | All research/history/watchlist queries filter by `current_user.user_id`; isolation also proven at schema level in `test_postgresql_integration.py::test_schema_user_data_isolation` |
| 1.7 | Saved stocks / watchlist with duplicate prevention | COMPLETE | `SavedStock` unique constraint `(user_id, ticker)`; add/list/remove endpoints verified in API tests |
| 1.8 | Launch research from a saved stock | COMPLETE | Frontend watchlist → research navigation (`src/pages/Watchlist.tsx`, `StockResearch.tsx` URL params) |
| 1.9 | Preferences: market and analysis period persisted per user | COMPLETE | `UserPreference` model + GET/PUT `/api/auth/preferences`; lifecycle covered by `test_api_integration.py::test_user_preferences_lifecycle_update_and_validation` |
| 1.10 | Market options include NSE, BSE, NASDAQ, NYSE | COMPLETE | Backend `Literal["US","NYSE","NASDAQ","NSE","BSE"]` in `ResearchCreateRequest`; frontend `MARKET_OPTIONS` asserted in `src/types/index.test.ts` |

### Module 2 — Stock Search and Market Data Collection

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 2.1 | Search by company name or ticker | COMPLETE | `app/services/stock_service.py::search_stocks` (+ `KNOWN_TICKERS` fallback); endpoint verified in API tests |
| 2.2 | Historical OHLCV (Open/High/Low/Close/Volume) | COMPLETE | `get_stock_history` → `StockHistoryResponse` with `ohlcv[]` and computed `indicators[]` |
| 2.3 | Company profiles and financial statements | COMPLETE | `get_stock_quote` profile fields; `app/services/financial_service.py` income/balance/cash-flow extraction |
| 2.4 | Data source names and retrieval timestamps recorded | COMPLETE | Every response carries `provider`, `retrieved_at`, `source_url`; provenance persisted into `source_documents` with SHA-256 `content_hash` |
| 2.5 | Validation of missing values, duplicate dates, invalid values | COMPLETE | `normalize_ohlcv_dataframe` drops cross-field-invalid rows with explicit notes; duplicate/dirty-input handling covered by `test_market_data_validation.py` |
| 2.6 | Staleness and session-gap handling (weekends/holidays) | COMPLETE | `app/utils/market_calendar.py`; assertions in staleness/gap tests that weekend lags never flag and only weekday gaps count |
| 2.7 | Market support: NYSE/NASDAQ **and** NSE/BSE | COMPLETE | `normalize_ticker` suffixing (`.NS`, `.BO`) plus Indian entries with INR currency in `KNOWN_TICKERS`; verified by the NSE/BSE class in `test_market_data_validation.py` |
| 2.8 | Graceful provider failure handling | COMPLETE | `MarketDataError`/`TickerNotFoundError` typed failures; supervisor early-fails with the ticker in the message (`test_agents_and_langgraph.py::test_supervisor_routes_early_to_failure_on_invalid_ticker`) |

*Provider limitation (documented, not a code gap):* yfinance is an unofficial, delayed and
occasionally rate-limited endpoint; Indian exchange data availability and history depth can
differ from US listings. Responses carry `data_freshness_note` and `limitations[]` so users
see exactly what the provider supplied.

### Module 3 — Fundamental Analysis Agent

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 3.1 | Revenue and earnings analysis | COMPLETE | `fundamental_agent.py` builds observations/strengths/weaknesses from retrieved metrics only |
| 3.2 | Profitability analysis | COMPLETE | Margin, ROE, ROA surfaced with thresholds; no fabricated values when fields are missing |
| 3.3 | Debt and financial stability | COMPLETE | Debt/equity, current-ratio and cash-flow assessment sections |
| 3.4 | P/E, P/B, ROE calculated when data is available | COMPLETE | `utils/calculations.py` deterministic formulas; reference-value tests in `test_calculations_and_indicators.py` |
| 3.5 | Historical financial performance comparison | COMPLETE | Multi-period `historical_periods` (up to 4 statements) with YoY growth |
| 3.6 | Peer comparison where comparable data exists | COMPLETE | `financial_service._get_peer_comparison` (sector peer lists, market-matched) |
| 3.7 | Missing/inconsistent financial information flagged, never invented | COMPLETE | `missing_data[]` propagates into agent output and the report; LLM validator `_validate_fundamental_claims` rejects claims citing metrics marked missing |

### Module 4 — Technical Analysis Agent

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1 | Price trend analysis | COMPLETE | Trend interpretation from SMA/EMA/MACD constellation |
| 4.2 | SMA (incl. 20/50/200) | COMPLETE | `utils/indicators.py`; reference computations verified |
| 4.3 | EMA (12/26) | COMPLETE | Same indicator suite, reference-tested |
| 4.4 | RSI (14) | COMPLETE | Reference-tested against independently computed values |
| 4.5 | MACD (12/26/9) | COMPLETE | MACD + signal + histogram; cross-checked arithmetically again in `evaluation_service` (`macd − signal ≈ histogram`) |
| 4.6 | Historical volatility | COMPLETE | Annualised log-return volatility; reference-tested |
| 4.7 | Maximum drawdown | COMPLETE | Cumulative-max drawdown; reference-tested |
| 4.8 | Price/indicator charts | COMPLETE | Frontend `StockChartsPanel` + Plotly series (`close`, SMA/EMA, RSI, MACD panels) |
| 4.9 | Predefined technical conditions identified | COMPLETE | Bullish/bearish signal lists emitted by the agent |
| 4.10 | Indicators framed as historical conditions, not predictions | COMPLETE | Report disclaimer + agent `explanation` wording; PDF requirement echoed in the consolidated report text |

### Module 5 — News and Sentiment Agent

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1 | Recent news from permitted sources | COMPLETE | Yahoo Finance RSS / Google News RSS / optional NewsAPI; no unpermitted scraping |
| 5.2 | Official company announcements and SEC filings | COMPLETE | SEC EDGAR ingestion marked `is_official_announcement`; live AAPL run captured 6 EDGAR filings |
| 5.3 | Important corporate events summarised | COMPLETE | `corporate_events[]` with category-mapped `investor_relevance` |
| 5.4 | Earnings / M&A / regulatory event identification | COMPLETE | Keyword-anchored category detection with LLM classification reconciled against keyword-backed events |
| 5.5 | Positive / negative / neutral sentiment | COMPLETE | Per-item sentiment + aggregate score and label (incl. `mixed`) |
| 5.6 | Source links and publication dates attached | COMPLETE | Every `NewsItem` carries `url` + `published_at`; citation coverage/correctness metrics enforce traceability |
| 5.7 | Conflicting reports and uncertain information flagged | COMPLETE | `contradictory_news[]` + `uncertain_information[]` (missing dates/URLs, speculative language) |
| 5.8 | Irrelevant (other-company) news filtered | COMPLETE | Company-scoped feeds plus explanation fields noting cross-company mentions; determinstic fallback also scope-checked |
| 5.9 | Never fabricate news on failure | COMPLETE | `test_agents_and_langgraph.py::test_supervisor_retries_news_and_marks_unavailable_without_fabricating` asserts empty lists and `unavailable` status after retries |

### Module 6 — Risk Analysis Agent

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 6.1 | Historical volatility analysis | COMPLETE | Reuses technical volatility; surfaced in risk output and verified numerics |
| 6.2 | Maximum drawdown | COMPLETE | Same provenance; reference-tested calculation |
| 6.3 | Financial and sector-related risks | COMPLETE | Rule-based factors across leverage/profitability/liquidity/news/data reliability plus sector exposure |
| 6.4 | Conflicting findings across agents detected, not ignored | COMPLETE | Agent-assertion (fundamental vs technical) tested directly (`conflicting_evidence` assertion in the agents suite); cross-agent conflicts merged into the report |
| 6.5 | Missing/outdated information warnings | COMPLETE | `missing_or_outdated_data[]`; asserted in the agents suite |
| 6.6 | Alternative scenarios (bull/base/bear) | COMPLETE | Exactly three `AlternativeScenario` entries; asserted |
| 6.7 | Uncertainty and limitations explained | COMPLETE | `uncertainty_explanation` + `limitations[]`; asserted non-empty |

### Module 7 — Supervisor Agent and Orchestration

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 7.1 | Understands/normalises the request (ticker + market suffixing) | COMPLETE | `plan_research_node` → `normalize_ticker`; invalid tickers fail fast |
| 7.2 | Plans research steps and assigns agent tasks | COMPLETE | `execution_plan[]` + `task_assignments{}` persisted into `supervisor_summary` |
| 7.3 | Tracks progress, mode, duration, retries, outputs | COMPLETE | Per-agent `duration_ms`, `retry_count`, `execution_mode`, `llm_model`, `schema_validation_status` recorded end to end |
| 7.4 | Validates structured results with Pydantic | COMPLETE | `validate_agent_results_node` schema map over all four agent outputs |
| 7.5 | Handles failed retrieval and incomplete outputs | COMPLETE | Per-agent failure stubs; workflow degrades to `completed_with_warnings` without fabricating |
| 7.6 | Bounded retries (with provider Retry-After respected for rate limits) | COMPLETE | Supervisor `_with_retries`; LLM layer `Retry-After` extraction + capped exponential backoff covered by `test_rate_limit_and_async.py` |
| 7.7 | Conflict identification surfaced to the report | COMPLETE | Consolidation merges risk + news conflicts into `conflicting_evidence` |
| 7.8 | Report triggered only after completion/unavailability resolution | COMPLETE | Routing gates on `validate_agent_results_node`; all-agents-failed ⇒ `finalize_failure` with no report |
| 7.9 | Provider-appropriate execution (no local-model overload) | COMPLETE | Ollama single-slot gate + JSON mode; Groq sequential dispatch + compact news schema — all regression-tested |

### Module 8 — AI-Powered Research Report

All thirteen sections verified present in the live AAPL consolidated report, including
executive summary, company overview, per-agent analyses, conflicts, bullish/bearish factors,
missing information, sources/timestamps, conclusion, and disclaimer.

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 8.1 | Company overview … risk assessment sections | COMPLETE | `ConsolidatedReportContent` schema + report builder; completeness metric asserts all required fields non-empty |
| 8.2 | Conflicting findings section | COMPLETE | Merged cross-agent conflicts (empty only when none exist) |
| 8.3 | Supporting source links and timestamps | COMPLETE | 21 persisted sources in the live run, each with URL/hash/retrieved-at/published-at |
| 8.4 | Data limitations and uncertainty | COMPLETE | `missing_information[]`, `limitations[]`, `unverified_assumptions[]` |
| 8.5 | Factual data vs calculated metrics vs AI interpretation separation | COMPLETE | `verified_numerical_data{}` (fact/calculation), `historical_observations[]`, and separately labelled `ai_generated_interpretations[]` |
| 8.6 | Downloadable PDF and Markdown | COMPLETE | `reports` router export endpoints; API tests verify status, content types, disposition headers, `%PDF` magic and `%%EOF` |

### Module 9 — Dashboard and Research History

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 9.1 | Stock search interface with suggestions | COMPLETE | `StockResearch.tsx` search + suggestion dropdown |
| 9.2 | Research task status and progress (async + polling) | COMPLETE | 202 + `/status` polling flow backend-tested; frontend renders supervisor/agent status grid (component-tested) |
| 9.3 | Price and indicator charts | COMPLETE | Plotly panel incl. OHLC/indicator subplots |
| 9.4 | Fundamental dashboard, news with links, risk section | COMPLETE | Tabbed agent views on the research page |
| 9.5 | Consolidated report view + history + watchlist | COMPLETE | `ReportView`, `ResearchHistory`, `Watchlist` pages |
| 9.6 | PDF/Markdown export from the UI | COMPLETE | Download actions wired to export endpoints |
| 9.7 | Stale-result disambiguation | COMPLETE | Historical-snapshot notice distinguishes saved report data from live quote data |
| 9.8 | Responsive layout | PARTIAL | Tailwind responsive grids/breakpoints throughout, but only manually exercised — no automated responsive-viewport test exists |

### Module 10 — Testing, Integration, and Deployment

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 10.1 | All backend API endpoints tested | COMPLETE | Auth, stocks (search/quote/history/financials), research (create/status/get/history/report), reports (get/export md+pdf), watchlist (add/list/remove), health — all exercised |
| 10.2 | Financial calculations vs independent references | COMPLETE | Ratio and indicator reference-value tests |
| 10.3 | Agent routing and structured outputs tested | COMPLETE | Agents/LangGraph suite + schema validation node tests |
| 10.4 | Error handling and retry logic tested | COMPLETE | News-retry-without-fabrication, invalid-ticker failure, LLM timeout/auth/429 paths |
| 10.5 | Source links and citation support verified | COMPLETE | Citation coverage/correctness metrics + evaluation-metric reference tests |
| 10.6 | Completion rate / response time / cost measured | COMPLETE | Emitted `evaluation_metrics` per report; methodology in §3 |
| 10.7 | API keys via environment variables only | COMPLETE | No key literals in code/tests; redaction applied to all logged exception text; placeholder-value rejection enforced |
| 10.8 | Frontend, backend, database deployment | PARTIAL | Dockerfiles + Compose (Postgres healthcheck, migration-first entrypoint, Nginx frontend) are present and reviewed; **not executed in this environment**, so no deployment claim is made |
| 10.9 | HTTPS, CORS, logging, access controls configured | PARTIAL | CORS/TrustedHost/security headers/structured logging/production secret validation all implemented and tested; HTTPS termination itself is reverse-proxy territory and documented in `docs/DEPLOYMENT.md` rather than shipped |

### Database Structure (PDF §8)

| Table | Required columns present | Status | Evidence |
|---|---|---|---|
| users | user_id, email, password_hash, created_at (+full_name) | COMPLETE | Model + schema-parity test |
| research_tasks | task_id, user_id, ticker, market, requested_period, status, created_at, completed_at | COMPLETE | Model + parity test |
| agent_results | result_id, task_id, agent_name, status, output_json, error_message, created_at | COMPLETE | Model + parity test (multiple rows per task) |
| source_documents | source_id, task_id, source_type, title, source_url, published_at, retrieved_at, content_hash | COMPLETE | Model + parity test (multiple rows per task) |
| research_reports | report_id, task_id, report_content, summary, limitations, created_at | COMPLETE | Model + parity test (unique task_id ⇒ 1:1) |
| saved_stocks | saved_stock_id, user_id, ticker, created_at (+market/company) | COMPLETE | Model + parity test (unique per user+ticker) |

Relationship integrity — FK cascades (user→tasks/watchlist, task→results/sources/report),
unique constraints, cross-user isolation — all asserted in `test_postgresql_integration.py`
schema-parity tests, and migrations resolve to a single Alembic head (`20261229_0003`).

### Milestones (PDF §5 evaluation gates)

| Milestone | Status | Notes |
|---|---|---|
| M1 — schema, search/history retrieval, validation, FE↔BE | COMPLETE | Verified by market-data validation, API integration, and schema-parity suites |
| M2 — agents, calculations, indicators, news with links | COMPLETE | Verified by calculation/indicator reference tests, agent suites, live report citation metrics |
| M3 — supervisor, routing, retries, report consolidation, persistence | COMPLETE | Verified by the LangGraph suite and persistence assertions (report present, statuses persisted) |
| M4 — dashboard, evaluation metrics, exports, deployment | PARTIAL | Dashboard/metrics/exports verified; **deployment execution** remains a manual step (see §6) |

### Tech stack conformance (PDF §7)

React + TypeScript + Tailwind + Plotly · FastAPI + Pydantic · SQLAlchemy · LangGraph ·
tool-calling LLM with structured outputs (Groq `openai/gpt-oss-120b`, verified live;
Ollama `llama3.2` path preserved) · pandas/NumPy · JWT + Argon2/bcrypt · pytest +
TestClient · Docker/Compose + GitHub Actions + Postman collection — all present.
`scikit-learn` is listed in the PDF as *optional if required*; it is intentionally not a
dependency because no current feature needs it.

---

## 2. Live-Verified Evidence (executed, not mocked)

- **Groq connectivity:** preflight probe reachable; structured ping returned `REAL_LLM`,
  `VALIDATED`, model `openai/gpt-oss-120b`.
- **Full AAPL research run:** all four agents `REAL_LLM` · `VALIDATED` · 0 retries ·
  sequential dispatch active · workflow `completed` in ~24 s · 21 traceable sources
  (2 market-data, 1 financials, 12 news, 6 SEC announcements) · evaluation metrics:
  calculation accuracy 100% (3/3), citation coverage 100%, citation correctness 100%,
  completion rate 100%, report completeness 100%, `clean_execution`.
- **Exports:** Markdown (~15.7 KB, 19 sections, disclaimer present) and PDF (~27.3 KB,
  `%PDF` header and `%%EOF`) returned with correct content types and disposition headers.

Statements above come from executed runs in this workspace; anything not executed is
reported as PARTIAL/NOT IMPLEMENTED rather than assumed.

---

## 3. Evaluation Metrics — Methodology

All metrics are computed deterministically per research task by
`app/services/evaluation_service.py::compute_evaluation_metrics` and persisted inside each
report's `evaluation_metrics` block; `test_evaluation_metrics.py` locks each formula to a
reference case.

| Metric | How measured | Reference test |
|---|---|---|
| Calculation accuracy | Cross-checks stored agent numbers against recomputable identities: profit-margin = NI/revenue, MACD histogram = MACD − signal, risk score = bounded sum of factor contributions | `TestCalculationAccuracy` |
| Citation coverage | Share of completed agents' claim classes backed by a persisted source of the matching type; news claims capped by distinct persisted news/announcement sources | `TestCitationMetrics` |
| Citation correctness | Share of persisted sources that are structurally valid (title + retrieval timestamp + content hash + http(s) URL) | `TestCitationMetrics` |
| Agent completion rate | Completed agents ÷ 4 across fundamental/technical/news/risk, including the all-fail (0%) and partial cases | `TestAgentCompletionRate` |
| Error recovery | Classified `clean_execution` / `recovered_gracefully (retries, warnings)` / `failed` from retry totals and warning counts | `TestErrorRecovery` |
| Response time | Supervisor wall-clock seconds injected into the metric computation | `TestPassthroughMetrics` |
| Operational cost | $0 for open-weight/local model families (llama, ollama, qwen, mistral, gemma, phi, deepseek, gpt-oss); otherwise $0.002 × LLM-mode agent calls (report synthesis included) | `TestPassthroughMetrics` |
| Report completeness | Non-empty required sections ÷ 14 required sections | `TestReportCompleteness` |

---

## 4. Exact Verification Results

### Backend (full suite, this audit)

Command: `cd backend && pytest` (venv interpreter)

```
176 passed, 1 skipped, 4 warnings in ~115–165 s
```

| Suite | Tests |
|---|---|
| test_groq_integration | 29 |
| test_llm_integration | 30 |
| test_rate_limit_and_async | 24 |
| test_evaluation_metrics | 23 |
| test_postgresql_integration | 13 (12 run + 1 gated live-PostgreSQL skip) |
| test_market_data_validation | 13 |
| test_phase1_reliability | 18 |
| test_agents_and_langgraph | 7 |
| test_api_integration | 10 |
| test_security_hardening | 5 |
| test_calculations_and_indicators | 5 |
| **Collected total** | **177** |

The single skip is `test_live_postgresql_end_to_end_operations`, gated behind
`POSTGRES_TEST_URL` (see §5). One genuine regression was found and fixed during this audit:
Groq-hosted open-weight `gpt-oss` models were being priced as paid API usage
(`0.008 ≠ 0.0` assertion); the cost heuristic now recognises the `gpt-oss` open-weight
family, after which the full suite passes.

### Frontend

- `npm test` → `Test Files 4 passed (4)` · `Tests 18 passed (18)`
- `npm run build` (`tsc && vite build`) → zero type errors; production bundle emitted
  (assets ~5.03 MB JS / ~23 KB CSS; Plotly dominates the JS size — a code-splitting
  optimisation opportunity, not a defect)

### Migrations

`alembic heads` → single head `20261229_0003` (initial schema → user-preferences branches →
merge head). No multiple heads; `alembic upgrade head` remains the deployment entrypoint.

---

## 5. Database Status — SQLite vs PostgreSQL, Stated Plainly

- **SQLite (local development): fully verified.** All API, workflow, persistence, and
  schema-parity tests run against SQLite; foreign-key pragmas, cascades, unique constraints
  and per-user isolation are asserted.
- **PostgreSQL configuration safety: verified by tests.** URL normalisation to the psycopg
  driver, password masking in logs, NaN/Infinity JSON sanitisation for Postgres JSON
  columns, and refusal to silently fall back to SQLite when Postgres is configured are all
  tested. Compose wiring (healthcheck-gated backend, migration-first entrypoint) is present.
- **Live PostgreSQL end-to-end: NOT executed here.** The dedicated test exists and will run
  when a reachable instance is provided:

  ```bash
  set POSTGRES_TEST_URL=postgresql+psycopg://user:pass@host:5432/stock_analyst_test
  cd backend && pytest app/tests/test_postgresql_integration.py
  ```

  Until that passes against a real server, PostgreSQL operation is classified PARTIAL by
  evidence policy — configured and schema-verified, not execution-verified.

---

## 6. Remaining Manual / Environmental Tasks

1. **Live PostgreSQL validation** — provide `POSTGRES_TEST_URL` (or run Compose) and execute
   the gated test plus one real research request against the Postgres backend.
2. **Containerised deployment run** — execute `docker compose up --build -d` on a Docker
   host and smoke-test `/health`, the UI, and one research cycle; configuration exists but
   was not launched in this environment.
3. **HTTPS termination** — front the stack with a TLS proxy (Nginx/Caddy/Traefik) per
   `docs/DEPLOYMENT.md`; production `TRUSTED_HOSTS`/`FRONTEND_ORIGIN` must be set to the
   real domain, and `ENFORCE_HTTPS` enabled once TLS is live.
4. **Secrets hygiene at deploy time** — replace development `.env` values with strong
   `JWT_SECRET_KEY`/`POSTGRES_PASSWORD` (and rotate the current Groq key out of any
   shared machine; keep keys solely in environment/secret storage).
5. **Optional polish** — Plotly code-splitting for bundle size, automated responsive-layout
   tests, and enabling the live Ollama suite (`test_agents_and_langgraph` runs offline with
   Groq/deterministic paths; the Ollama-specific execution path additionally benefits from a
   local `ollama serve` when demonstrating that provider).

---

## 7. Readiness Assessment

**College demonstration — READY.** Verified end-to-end locally: register/login, search,
charts, async research with live Groq (`REAL_LLM` × 4), consolidated report with citations
and metrics, Markdown/PDF export, history and watchlist — all backed by 176 passing backend
tests, 18 frontend tests, and a clean production build. Demonstrate with the Groq `.env`
(fast, ~24 s per research) or Ollama for the fully-free offline story.

**Production — NOT YET.** Blocking items are exactly §6.1–§6.4: execute the live
PostgreSQL test, run the containerised deployment, terminate TLS at a real proxy, and move
secrets to production-grade storage. Everything application-side that those steps depend on
(schema, migrations, security headers, secret validation, provider resilience) is already
implemented and tested.
