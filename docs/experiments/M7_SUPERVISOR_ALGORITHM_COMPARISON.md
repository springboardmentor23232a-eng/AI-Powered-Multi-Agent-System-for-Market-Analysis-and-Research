# M7 — Supervisor Agent & Multi-Agent Orchestration Algorithm Comparison

## 1. Functional Requirement Traceability (`9 / 9 = 100.0%` PASS)
Implemented in [workflow.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/graph/workflow.py) and [research.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/services/research.py):
1. Understands user research request (`ticker`, `market`, `period`, `as_of`).
2. Plans required research steps (`fundamental`, `technical`, plus `news` when not in replay mode).
3. Assigns tasks in parallel to specialized agents (`plan` -> `[fundamental | technical | news]` -> `risk`).
4. Tracks task progress (`task.progress`, `attempts`, `latency_ms`) and persists agent outputs.
5. Validates structured outputs against Pydantic schemas (`OUTPUT_SCHEMAS[name].model_validate`).
6. Handles failed data retrieval and incomplete outputs (`ProviderError` -> `AgentStatus.unavailable`, never invents content).
7. Retries failed steps within configured limits (`run_with_retry` up to `deps.max_retries` with backoff).
8. Identifies conflicting findings via `RiskAgent` + `detect_contradictions`.
9. Triggers claim verification (`verify_claims`) and final report generation (`build_report`) once required analyses complete.

## 2. ML Benchmark: 4-Class Agent-Claim Attribution (`run_m7_supervisor_benchmark.py`)
> **Independent Audit Rename Notice:** Although originally titled "Supervisor Agent Routing", an independent label-provenance audit confirmed that target labels come directly from `claims.agent_name` (the originating agent that emitted each claim), **not** independently annotated user-request routing ground truth. Accordingly, this benchmark is classified as **4-Class Agent-Claim Attribution** and does **not** establish independent supervisor request-routing accuracy.

- **Dataset:** `1,599` deduplicated real claims across `31` unique equities from `veritas_dev.db` + `evaluation.db`.
- **Splits (`seed=42`, ticker-grouped):**
  - `train`: `868` rows / `18` tickers (`fundamental=419`, `news=195`, `risk=95`, `technical=159`)
  - `val`: `459` rows / `6` tickers (`fundamental=197`, `news=109`, `risk=46`, `technical=107`)
  - `untouched_test`: `272` rows / `7` unseen tickers (`fundamental=123`, `news=85`, `risk=24`, `technical=40`)
- **Preprocessing & Tuning Boundary:** Unigram+bigram TF-IDF vocabulary (`2,500` terms) and IDF weights are fitted exclusively on `train` (`tr_texts`); Multinomial NB `alpha=0.5` is selected on `val` (`val_macro_f1=0.9606`); `tfidf_ridge_classifier` (`lambda=1.0`) and `tfidf_logistic_regression` (`lr=1.2`, `reg=1e-4`, `120` epochs) use fixed hyperparameters without test-set tuning.

| Algorithm | Test Accuracy | **Test Macro-F1** | Fundamental F1 | News F1 | Risk F1 | Technical F1 | Runtime (ms) |
|---|---|---|---|---|---|---|---|
| **Keyword Rule Baseline** | `56.25%` | `51.32%` | `0.5475` | `0.6820` | `0.6389` | `0.1842` | `0.83` |
| **TF-IDF + Logistic Regression** | `97.79%` | `96.62%` | `0.9801` | `0.9882` | `0.9091` | `0.9873` | `1,882.36` |
| **Multinomial NB (`alpha=0.5`, val-tuned)** | `97.79%` | `97.16%` | `0.9750` | `0.9884` | `0.9231` | **`1.0000`** | `114.57` |
| **TF-IDF + Ridge Classifier** | **`99.63%`** | **`99.32%`** | **`1.0000`** | **`0.9942`** | **`0.9787`** | **`1.0000`** | `540.04` |

- **TF-IDF Ridge Bootstrap 95% CI (`2,000` resamples on `272` test rows):** Accuracy `[98.90%, 100.00%]`, Macro-F1 `[97.56%, 100.00%]`.
- **TF-IDF Ridge Confusion Matrix (`[fundamental, news, risk, technical]`):** `[[123, 0, 0, 0], [0, 85, 0, 0], [0, 1, 23, 0], [0, 0, 0, 40]]` (`1` risk claim predicted as `news`).

## 3. Independent Audit Findings (Circularity & Template Leakage)
1. **Circular Label Source:** Labels are `claims.agent_name` emitted by the four agents themselves, not independent supervisor routing labels for user queries.
2. **Template-Skeleton Overlap:** Even after ticker-grouped splitting and exact-string deduplication, **`171 / 272` (`62.87%`)** of untouched test claims match an exact normalized template skeleton (tickers/numbers masked) already present in `train` (`47` shared skeletons out of `143` unique test skeletons), e.g., `"risk findings. volatility: <N>%; ..."` (`122x`), `"fundamental findings. revenue growth: <N>%; ..."` (`48x`), `"news findings. headlines reviewed: <N>; ..."` (`49x`).
3. **Agent-Name & Keyword Presence:** Exact class words appear inside claim text (`fundamental`: `8.32%`, `technical`: `8.51%`, `news`: `4.57%`, `risk`: `7.63%`; `"agent"` / `"supervisor"`: `0.00%`).
4. **Live Boundary Verified:** In [workflow.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/graph/workflow.py#L149-L157) and [live_ml.py](file:///home/chandu/Projects/Work/infosys-springboard/backend/app/algorithms/live_ml.py#L313-L420), `supervisor_orchestration_insights()` is invoked **only** inside `report(state)` after deterministic LangGraph `plan -> agents -> risk -> verify` execution completes. It uses cached Multinomial NB solely for advisory `routing_coherence_pct` telemetry and cannot alter routing, retries, or `Verifier` outputs.

## 4. Final M7 Acceptance Decision
- **Functional Acceptance:** **PASS (`100%`, `9 / 9` requirements)**.
- **Agent-Claim Attribution Benchmark:** `99.63%` Accuracy / `99.32%` Macro-F1 (`TF-IDF Ridge`, reproducible, train-only fit, ticker-grouped test split) — **qualified by circular `claims.agent_name` labels and `62.87%` template-skeleton overlap**.
- **Independent Supervisor Routing ML Acceptance:** **NOT ESTABLISHED** (no independent user-request routing ground-truth dataset exists; deterministic LangGraph routing, retries, and `Verifier` remain authoritative).
- **Live Integration:** **Advisory telemetry only** (`orchestration_insights` in `workflow.py::report()`).

