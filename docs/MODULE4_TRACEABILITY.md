# Module 4 Traceability Matrix: Technical Analysis Agent

**Specification:** `docs/PROJECT_SPECIFICATION.pdf` Section 4.4 (Technical Analysis Agent) & Master Prompt Phase M4 (M4-1 to M4-9)

| Requirement | Implementation Target(s) | Verification Test / Evidence | Status |
|---|---|---|---|
| **M4-1** Trend analysis (1M/3M/6M/1Y returns, 52W high/low distance, Upward/Mixed/Downward label) | `backend/app/agents/technical.py`<br>`backend/app/tools/indicators.py` | `test_agents.py::test_technical_ema20_and_historical_returns`<br>`test_agents.py::test_m4_technical_conditions_four_part_summary_and_replay_parity` | **DONE** |
| **M4-2** SMA (20, 50, 200) & EMA (20, 50) with TA-Lib parity | `backend/app/tools/indicators.py`<br>`backend/app/agents/technical.py` | `test_tools_indicators.py::test_sma_matches_talib`<br>`test_tools_indicators.py::test_ema_matches_talib` | **DONE** |
| **M4-3** RSI (14) & MACD (12, 26, 9) with crossover date & TA-Lib parity | `backend/app/tools/indicators.py`<br>`backend/app/tools/conditions.py` | `test_tools_indicators.py::test_rsi_matches_talib`<br>`test_tools_indicators.py::test_macd_matches_talib` | **DONE** |
| **M4-4** Historical volatility & rolling 20-session series | `backend/app/tools/risk.py`<br>`backend/app/agents/technical.py` | `test_tools_risk_fundamentals.py::test_volatility_reference`<br>`test_agents.py::test_m4_technical_conditions_four_part_summary_and_replay_parity` | **DONE** |
| **M4-5** Interactive charts (candlestick/line, overlays, volume, RSI, MACD, rolling volatility) | `frontend/src/components/Charts.tsx` | `frontend/src/components/PriceChart.test.tsx` | **DONE** |
| **M4-6** 12 predefined deterministic conditions | `backend/app/tools/conditions.py`<br>`docs/TECHNICAL_CONDITIONS.md` | `test_tools_indicators.py::test_m4_conditions_and_distance_match_registry_and_reference` | **DONE** |
| **M4-7** Four-part labelled explanation (Trend, Momentum, Volatility, Conditions) | `backend/app/agents/technical.py`<br>`frontend/src/components/Panels.tsx` | `test_agents.py::test_m4_technical_conditions_four_part_summary_and_replay_parity` | **DONE** |
| **M4-8** Historical-conditions disclaimer | `backend/app/agents/technical.py`<br>`frontend/src/components/Panels.tsx` | `test_agents.py::test_m4_technical_conditions_four_part_summary_and_replay_parity` | **DONE** |
| **M4-9** Validation, short-window periods & replay parity | `backend/app/evaluation/reference.py` | `test_periods.py::test_research_period_1mo`<br>`test_agents.py::test_m4_technical_conditions_four_part_summary_and_replay_parity` | **DONE** |

