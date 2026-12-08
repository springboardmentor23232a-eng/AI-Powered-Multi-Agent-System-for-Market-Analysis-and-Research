# Evaluation Framework

## 1. Baseline & Extended Metrics
Implemented in `backend/app/evaluation/run.py`, `metrics.py`, `reference.py`, `drills.py`, and `replay.py`.

| Metric | How It Is Measured | Latest Observed Result (`20261125-all-markets`, 59 Tickers) |
|---|---|---|
| **Calculation accuracy** | Re-runs every `CALCULATED` claim against `reference.py` (plain Python + `math`, tol `1e-06`) | **100.0%** of `2791` claims (`max abs error 1.33e-15`) |
| **Verifier claim check** | `verify_claims` checks `FACT` quotes/hashes, `CALCULATED` tool re-runs, `INTERPRETATION` supports | **100.0%** (`4443/4443`) |
| **Citation coverage** | % of `FACT` claims linked to a `SourceDocument` with URL | **100.0%** of `942` (`565/565` docs have URLs) |
| **Citation correctness (auto)** | Verbatim quote match in `source_documents.content_excerpt` | **100.0%** |
| **Citation correctness (manual)** | Human labeling (`yes`/`partial`/`no`) on `citation_audit_sample.csv` (40 rows) | Pending manual labeling (`--score-audit`) |
| **Task completion & reliability** | All 4 agents succeeded (`completed`) vs. graceful `partial` | `69.49%` full (`41/59`), `100.0%` usable (`59/59`): NASDAQ `10/10`, NYSE `9/9`, NSE `18/20`, BSE `4/20` |
| **Failure drills** | 5 simulated outage/dirty-data drills (`drills.py`) | **5/5 PASS** |
| **Report completeness** | Presence of all required sections in `ResearchReport` | **100.0%** |
| **Technical replay calibration** | Walk-forward 30-day directional hit rate vs. base rate (`as_of` mode) | `58.3%` (`28/48` calls, `95% CI (44.3, 71.2)`) vs. `43.7%` base rate |
| **Latency & Cost** | `p50`/`p95` task latency; token cost (`LLM_API_KEY` required for live LLM) | `2048 ms` / `6688 ms`; `$0.0` (`TemplateLLM`) |

---

## 2. Stage 2 Reference & Regression Extensions
- **Independent Reference Parity:** Added `ref_max_drawdown_detail`, `ref_volatility_regime`, `ref_volume_price_divergence`, and `ref_support_resistance_levels` in `backend/app/evaluation/reference.py`.
- **Stage 1 & 2 Test Suites:** `test_stage1_watchlist_drawdown.py` (5+ tests including multi-market Alembic downgrade) and `test_stage2_intelligence.py` (claim schema v2.0, health signals, market behaviour, full workflow verification).
- **Stage 3 Labelled Precision/Recall:** `test_labelled_contradiction_precision_and_recall` in `backend/tests/unit/test_stage3_events_risk.py` evaluates `detect_contradictions` on an `n=8` curated labelled dataset (4 positive conflict scenarios, 4 clean scenarios: `precision=1.0`, `recall=1.0` on that fixture set).
- **Stage 4 Temporal Diff Validation:** `test_stage4_temporal_evolution.py` and `EvolutionPanel.test.tsx` verify snapshot immutability, user ownership isolation, 7-way diff classification, period/currency `INCOMPARABLE` guards, and UI rendering.
- **Data Freshness & Coverage:** Track age of `MarketSnapshot` and `SourceDocument` per exchange (`NSE`, `BSE`, `NASDAQ`, `NYSE`).
- **Temporal Diff Accuracy:** Verify `research_diff.py` detects newly added claims, signal flips, and resolved/new contradictions across sequential snapshots.

