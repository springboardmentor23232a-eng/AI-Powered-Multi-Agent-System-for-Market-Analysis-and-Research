# Specification Traceability Matrix (`docs/PROJECT_SPECIFICATION.pdf`)

Maps every module and evaluation criterion in `docs/PROJECT_SPECIFICATION.pdf` to its implementation, tests, and honest status.

## Module-by-Module Compliance (Section 4)

| Spec Module | Requirement | Code / Docs | Verification / Evidence | Status |
|---|---|---|---|---|
| **M1** | User registration, login, JWT auth | `backend/app/api/auth.py`, `backend/app/core/security.py`, `frontend/src/pages/LoginPage.tsx` | `test_auth.py`, `test_token_storage.py`, `test_module1_flow.py` | **DONE** |
| **M1** | User-specific history, watchlist, preferences | `backend/app/api/research.py`, `backend/app/api/workspace.py`, `docs/MODULE1_TRACEABILITY.md` | `test_research_api.py`, `test_module1_flow.py` | **DONE** |
| **M2** | Stock search, OHLCV, profiles & statements | `backend/app/api/stocks.py`, `backend/app/services/market_data.py` | `test_stocks_api.py`, `test_market_data.py` | **DONE** |
| **M2** | Sources, timestamps, validation | `backend/app/services/validation.py`, `frontend/src/pages/StockResearchPage.tsx` | `test_validation.py`, `test_market_data.py` | **DONE** |
| **M2** | Multi-market support (NSE, BSE, NASDAQ, NYSE) | `backend/app/data/markets.py` | `test_stocks_api.py`, `test_market_data.py`, live `yfinance` checks | **DONE** |
| **M3** | Revenue, profitability, debt, valuation, 5Y comparison, peers, consistency | `backend/app/agents/fundamental.py`, `backend/app/tools/fundamentals.py`, `docs/MODULE3_TRACEABILITY.md` | `test_tools_risk_fundamentals.py`, `test_agents.py` | **DONE** |
| **M4** | Trend, SMA/EMA, RSI, MACD, volatility, charts, 12 conditions, disclaimer | `backend/app/agents/technical.py`, `backend/app/tools/indicators.py`, `backend/app/tools/conditions.py`, `docs/MODULE4_TRACEABILITY.md` | `test_tools_indicators.py`, `test_agents.py`, `test_periods.py` | **DONE** |
| **M5** | Financial news retrieval, sentiment, links, dates, conflicts | `backend/app/agents/news.py`, `backend/app/services/news.py` | `test_agents.py`, `test_verifier_report.py` | **DONE** |
| **M5** | Official company announcements | `docs/LIMITATIONS_AND_FUTURE_WORK.md` | Feasibility tested (BSE 403, NSE reset); no permitted automated feed confirmed | **NOT DONE** (documented limitation) |
| **M6** | Volatility, drawdown, sector-aware risks, contradictions, scenarios, limits | `backend/app/agents/risk.py`, `backend/app/agents/contradictions.py`, `backend/app/tools/risk.py` | `test_agents.py`, `test_tools_risk_fundamentals.py` | **DONE** |
| **M7** | Supervisor & LangGraph orchestration, retries, validation | `backend/app/graph/workflow.py`, `backend/app/services/research.py` | `test_workflow.py`, `test_research_api.py` | **DONE** |
| **M8** | Structured report (FACT/CALC/AI), sources, limitations, MD & print-to-PDF | `backend/app/services/report.py`, `backend/app/services/verifier.py`, `frontend/src/pages/ResearchPage.tsx` | `test_verifier_report.py`, `test_workflow.py` | **DONE** |
| **M9** | Interactive React dashboard, charts, history, watchlist, export | `frontend/src/pages/`, `frontend/src/components/` | `npm test` (33 passed), `npm run build` | **DONE** (live browser check pending Phase E) |
| **M10** | Endpoint tests, independent reference checks, retries, evaluation | `backend/tests/`, `backend/app/evaluation/` | `pytest` (179 passed, 2 skipped), `test_evaluation.py` | **DONE** |
| **M10** | Postman collection & OpenAPI export | `docs/openapi.json`, `docs/postman_collection.json` | `test_openapi_export.py` | **DONE** |
| **M10** | HTTPS deployment, CORS, logging, access controls | `deploy/Caddyfile`, `docker-compose.prod.yml`, `backend/app/core/config.py` | `test_hardening.py`, `test_config_guards.py` | **PARTIAL** (config ready; production deployment pending Phase F) |
| **M10** | Real LLM cost per report | `backend/app/services/llm.py`, `backend/app/evaluation/run.py` | Measured only when `LLM_API_KEY` is provided; `TemplateLLM` is 0 tokens | **PARTIAL** (needs live `LLM_API_KEY`) |

