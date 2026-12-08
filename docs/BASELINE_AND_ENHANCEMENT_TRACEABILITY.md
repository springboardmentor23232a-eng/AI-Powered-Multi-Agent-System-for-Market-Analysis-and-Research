# Baseline and Enhancement Traceability Matrix

Maps every requirement in `docs/PROJECT_SPECIFICATION.pdf` and the Master Product Development Directive to its exact implementation, API, database, test evidence, and classification.

**Categories:**
- **Mandatory Baseline:** Required by `PROJECT_SPECIFICATION.pdf`.
- **Existing Implementation:** Verified in the current codebase (`chandu` branch).
- **Required Corrections:** Gaps or fixes needed to harden existing baseline behavior.
- **Proposed Enhancements:** Differentiation features planned in `docs/PRODUCT_DIFFERENTIATION_ROADMAP.md`.
- **Future Extensions:** Features requiring external paid APIs, authorization, or production infrastructure.

---

## 1. Mandatory Baseline & Existing Implementation (Modules 1–10)

| Spec ID | Requirement | Implementation File(s) | Function / Class | API Integration | Database Support | Test Evidence | Status |
|---|---|---|---|---|---|---|---|
| **M1.1** | User registration & login | `backend/app/api/auth.py`, `frontend/src/pages/LoginPage.tsx` | `register`, `login`, `google_auth`, `logout` | `POST /auth/register`, `POST /auth/login`, `POST /auth/google`, `POST /auth/logout` | `users` (`User`) | `test_auth.py`, `test_module1_flow.py` | **COMPLETE** |
| **M1.2** | JWT + Argon2id + CSRF + isolation | `backend/app/core/security.py`, `backend/app/api/deps.py` | `hash_password`, `create_access_token`, `current_user`, `verify_csrf` | All protected routes | `users` | `test_token_storage.py`, `test_hardening.py` | **COMPLETE** |
| **M1.3** | Research history & preferences | `backend/app/api/research.py`, `backend/app/api/workspace.py` | `history`, `get_preferences`, `update_preferences` | `GET /research/history`, `GET/PUT /preferences` | `research_tasks`, `users.preferences` | `test_research_api.py`, `test_module1_flow.py` | **COMPLETE** |
| **M1.4** | Saved stocks & watchlists | `backend/app/api/workspace.py`, `backend/alembic/versions/0006_saved_stock_market.py`, `frontend/src/pages/WatchlistPage.tsx` | `_get_user_watchlists`, `_save_user_watchlists`, `add_to_watchlist` | `GET/POST/DELETE /watchlist` | `saved_stocks` (`SavedStock.market`) | `test_module1_flow.py`, `test_stage1_watchlist_drawdown.py` | **COMPLETE** |
| **M2.1** | Search by name/ticker & multi-market | `backend/app/api/stocks.py`, `backend/app/data/markets.py` | `search`, `universe`, `MARKET_REGISTRY` | `GET /stocks/search`, `GET /stocks/universe` | `market_snapshots` | `test_stocks_api.py` | **COMPLETE** |
| **M2.2** | OHLCV, profile, statements, timestamps | `backend/app/services/market_data.py` | `YahooProvider`, `get_prices`, `get_financials` | `GET /stocks/{t}/overview`, `prices`, `financials` | `market_snapshots`, `source_documents` | `test_market_data.py` | **COMPLETE** |
| **M2.3** | Missing/duplicate/inconsistent validation | `backend/app/services/validation.py` | `validate_ohlcv`, `validate_financials` | Embedded in `prices` & `agents` | `source_documents` | `test_validation.py` | **COMPLETE** |
| **M3.1** | Revenue, earnings, profitability, debt, ratios | `backend/app/agents/fundamental.py`, `backend/app/tools/fundamentals.py` | `FundamentalAgent`, `pe_ratio`, `pb_ratio`, `roe`, `roa`, `cagr`, `margin`, `debt_to_equity` | `GET /research/{id}/agents` | `agent_results`, `claims` | `test_tools_risk_fundamentals.py`, `test_agents.py` | **COMPLETE** |
| **M3.2** | 5Y history, peer comparison, sector & gap checks | `backend/app/agents/fundamental.py` | `_peer_inputs`, `_check_fundamental_consistency` | `GET /research/{id}/agents` | `agent_results`, `claims` | `test_agents.py`, `test_evaluation.py` | **COMPLETE** |
| **M4.1** | Trend, SMA, EMA, RSI, MACD, volatility, 12 conditions | `backend/app/agents/technical.py`, `backend/app/tools/indicators.py`, `backend/app/tools/conditions.py` | `TechnicalAgent`, `sma`, `ema`, `rsi`, `macd`, `condition_check` | `GET /research/{id}/agents` | `agent_results`, `claims` | `test_tools_indicators.py`, `test_agents.py`, `test_periods.py` | **COMPLETE** |
| **M4.2** | Price & indicator charts + non-prediction disclaimer | `frontend/src/components/Charts.tsx`, `PriceChart.tsx`, `PlotlyChart.tsx` | `TechnicalCharts`, `PriceChart` | `GET /stocks/{t}/prices`, `GET /research/{id}` | `market_snapshots` | `PriceChart.test.tsx`, `banned_language.test.ts` | **COMPLETE** |
| **M5.1** | News retrieval, events, sentiment, links, conflicts | `backend/app/agents/news.py`, `backend/app/services/news.py`, `backend/app/schemas/agents.py` | `NewsAgent`, `GoogleNewsRssProvider`, `event_type`, `NewsItem`, `NewsOutput` | `GET /research/{id}/agents` | `source_documents`, `agent_results`, `claims` | `test_agents.py`, `test_verifier_report.py` | **COMPLETE** |
| **M5.2** | Official company announcements | `docs/LIMITATIONS_AND_FUTURE_WORK.md` | — | — | — | Tested (BSE 403, NSE reset) | **BLOCKED** (future feed) |
| **M6.1** | Volatility, max drawdown, sector risks, conflicts, scenarios | `backend/app/agents/risk.py`, `backend/app/agents/contradictions.py`, `backend/app/tools/risk.py` | `RiskAgent`, `detect_contradictions`, `historical_volatility`, `max_drawdown` | `GET /research/{id}/agents` | `agent_results`, `claims`, `contradictions` | `test_agents.py`, `test_tools_risk_fundamentals.py` | **COMPLETE** |
| **M7.1** | LangGraph supervisor, retries, partial handling | `backend/app/graph/workflow.py`, `backend/app/services/research.py` | `build_graph`, `run_with_retry`, `execute_task` | `POST /research`, `GET /research/{id}` | `research_tasks`, `agent_results` | `test_workflow.py`, `test_research_api.py` | **COMPLETE** |
| **M8.1** | Evidence-tagged report (`FACT`/`CALC`/`AI`), MD/PDF | `backend/app/services/report.py`, `backend/app/services/verifier.py` | `build_report`, `verify_claims`, `evidence_score` | `GET /research/{id}/report`, `export` | `research_reports`, `claims` | `test_verifier_report.py` | **COMPLETE** |
| **M9.1** | Interactive dashboard, matrix, history, export | `frontend/src/pages/*`, `frontend/src/components/*` | `HomePage`, `StockResearchPage`, `ResearchPage`, `ContradictionMatrix` | All `/stocks/*`, `/research/*`, `/watchlist/*` | All tables | `vitest` (33 passed), `vite build` | **COMPLETE** |
| **M10.1** | Evaluation harness, independent refs, drills, deploy | `backend/app/evaluation/*`, `deploy/Caddyfile`, `docker-compose.prod.yml` | `run_evaluation`, `reference_value`, `run_drills` | `docs/openapi.json` | `evaluation_runs` | `test_evaluation.py`, `test_openapi_export.py` | **COMPLETE** (live deploy pending) |

---

## 2. Stage 1, Stage 2 & Stage 3 Implemented Enhancements
1. **Multi-Market Watchlist Persistence (`0006_saved_stock_market.py`, `workspace.py`):** `saved_stocks.market` column with `'NSE'` backfill and explicit refusal of unsafe multi-market downgrades (`test_stage1_watchlist_drawdown.py`).
2. **Drawdown Peak/Trough & Recovery (`tools/risk.py`, `evaluation/reference.py`):** `max_drawdown_detail` + independent `ref_max_drawdown_detail`.
3. **Shared Claim/Evidence Contract v2.0 (`schemas/claims.py`, `agents/base.py`):** `schema_version`, `reporting_period`, `retrieved_at`, `methodology`, `unit`, `limitations`.
4. **Financial Health Intelligence (`agents/fundamental.py`, `FundamentalOutput.health_signals`):** Deterministic cash-flow divergence, margin deterioration, liquidity pressure, debt/coverage warning, and earnings-quality divergence (`test_stage2_intelligence.py`).
5. **Market Behaviour Intelligence (`tools/indicators.py`, `agents/technical.py`, `TechnicalOutput.market_behaviour`):** `volatility_regime`, `volume_price_divergence`, `support_resistance_levels`, and `unusual_moves` with independent reference parity (`test_stage2_intelligence.py`).
6. **Corporate Event Intelligence (`services/sec_edgar.py`, `agents/news.py`, `NewsOutput`):** Optional modular `SecEdgarProvider` (`10-K`/`10-Q`/`8-K` for US tickers), `official` vs `secondary` `source_tier`, `leadership` event classification, `corporate_events`, `event_timeline`, and `narrative_clusters` (`test_stage3_events_risk.py`).
7. **Hidden Risk & Disagreement Analysis (`agents/risk.py`, `agents/contradictions.py`, `RiskOutput`, `ContradictionOut`):** Evidence-backed `hidden_risks`, `drawdown_detail`, and `disagreement_type` / `resolution_needed` / competing evidence preservation (`test_stage3_events_risk.py`).
8. **Temporal Intelligence & Research Evolution (`services/research_diff.py`, `api/research.py`, `EvolutionPanel.tsx`):** Deterministic snapshot comparison across 7 statuses (`NEW`, `RESOLVED`, `PERSISTENT`, `IMPROVING`, `WORSENING`, `CHANGED`, `INCOMPARABLE`), `/research/{id}/versions`, `/research/{id}/compare`, and `Evolution` tab (`test_stage4_temporal_evolution.py`, `EvolutionPanel.test.tsx`).

---

## 3. Proposed Differentiation Enhancements (Stages 2–4)
- **Financial Health Intelligence (`fundamental.py`):** Cash-flow vs. net-income divergence, multi-period margin deterioration, debt-up + profitability-down warnings.
- **Market Behaviour Intelligence (`technical.py`, `indicators.py`):** Volume-price divergence, volatility regime classification, historical support/resistance bounds, benchmark relative comparison.
- **Corporate Event Intelligence (`news.py`):** Chronological event timeline, narrative clustering, event-to-financial linkage.
- **Hidden Risk & Disagreement Analysis (`risk.py`, `contradictions.py`):** Structured risk objects with severity, observation timestamp, and scope/horizon-aware disagreement explanations.
- **Temporal Intelligence (`services/research_diff.py`, `report.py`):** Cross-version research comparison when prior reports exist for the same ticker and market.

---

## 4. Future Extensions (External / Infrastructure Dependencies)
- Licensed official exchange announcements & point-in-time historical filings feed.
- Live Anthropic `LLM_API_KEY` cost benchmark & production Google OAuth credentials.
- Redis + dedicated background worker queue for multi-worker horizontal scaling.

