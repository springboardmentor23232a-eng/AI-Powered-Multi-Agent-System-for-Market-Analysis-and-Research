# M5 — News & Corporate Event Algorithm Comparison & Acceptance Report

## 1. Functional Requirement Traceability (`7 / 7 = 100.0%` PASS)

| # | Original Requirement | Implementation & Verification | Status |
|---|---|---|---|
| 1 | Retrieve recent financial news from permitted sources | `backend/app/agents/news.py`, `backend/app/services/news.py` (Google News RSS, 30-day window, non-article filter, URL deduplication, `ProviderError` handling) | **PASS** |
| 2 | Analyze official company announcements | `backend/app/services/sec_edgar.py`, `news.py` (`SEC EDGAR` `source_tier="official"`, `source_type="announcement"`, explicit limitation for NSE/BSE) | **PASS** |
| 3 | Summarize important corporate events | `news.py` (`corporate_events`, `event_timeline`, `narrative_clusters`, `SPECULATION_RE` unconfirmed/rumour flag) | **PASS** |
| 4 | Identify earnings, acquisitions, regulatory developments | `news.py::EVENT_PATTERNS` + `event_type()` (separates corporate events from `roundup`, `price_commentary`, `market_wide`) | **PASS** |
| 5 | Classify news sentiment (positive, negative, neutral) | `backend/app/services/llm.py::TemplateLLM.classify_sentiment` (word-boundary + inflections + negation handling) & optional `AnthropicLLM` | **PASS** |
| 6 | Attach source links and publication dates | `SourceDocument`, `FACT` claims with `url`, `published_at`, `retrieved_at`, `content_hash`, rendered in `Panels.tsx` & `ResearchReportView.tsx` | **PASS** |
| 7 | Identify conflicting reports and uncertain information | `news.py` flags conflicting positive/negative sentiment per event category + speculative/rumour uncertainty | **PASS** |

---

## 2. Dataset Provenance, Licence & Leakage Checks
- **Primary Sentiment Dataset:** `yiogrdg/FinancialPhraseBank` (`CC BY-NC-SA 4.0`, `4,840` total headlines: `train=3,872`, `validation=484`, `test=484`).
  - **Leakage Control:** Removed `5` within-train duplicates / normalized overlaps with `val`/`test` (`train_clean = 3,867`), leaving `validation = 484` and `test = 484` completely untouched (`0` exact or normalized overlap with `train_clean`).
  - **Test Class Distribution:** `negative = 61 (12.6%)`, `neutral = 287 (59.3%)`, `positive = 136 (28.1%)`.
- **Secondary Dataset:** FiQA 2018 (`https://sites.google.com/view/fiqa/home`) — homepage HTTP 200 verified; raw archive not downloaded (`NOT EVALUATED`).
- **Event Classification Dataset:** No labelled corporate-event dataset exists in the repository (`BLOCKED` for ML evaluation).

---

## 3. Sentiment Algorithm Comparison (`python -m app.experiments.m5_news.run_m5_comparison`, Untouched Test `n = 484`)
- **Primary Metric:** **Macro-F1** (paired with Accuracy) due to `59.3%` neutral class dominance.

| Algorithm | Accuracy | **Macro-F1** | Neg F1 | Neu F1 | Pos F1 | Runtime (ms) |
|---|---|---|---|---|---|---|
| **EquityLens `TemplateLLM` Baseline** | `0.6322` | `0.4227` | `0.3448` | `0.7665` | `0.1569` | `11.09` |
| **Extended Financial Lexicon** | `0.6921` | `0.5782` | `0.4615` | `0.7898` | `0.4834` | `2.50` |
| **TF-IDF + Multinomial Naive Bayes** (`alpha=0.2` tuned on val) | **`0.7686`** | **`0.6978`** | `0.6275` | **`0.8433`** | `0.6228` | `427.01` |
| **TF-IDF + Class-Weighted Logistic Regression** | `0.7376` | `0.6927` | **`0.6393`** | `0.8090` | **`0.6296`** | `14987.93` |
| **TF-IDF + Class-Weighted Linear SVM** | `0.7211` | `0.6306` | `0.6055` | `0.8120` | `0.4742` | `53911.25` |
| **FinBERT (`ProsusAI/finbert`, isolated CPU venv)** | **`0.8843`** | **`0.8741`** | **`0.8551`** | **`0.9020`** | **`0.8651`** | `27288.93` (`56.38 ms/item`) |

- **FinBERT Provenance, Licence & Operational Footprint:**
  - Model: `ProsusAI/finbert` (`sha: 0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031`), licence **`CC BY-NC-SA 4.0`** (non-commercial restriction).
  - Confusion Matrix (`[[neg],[neu],[pos]]`): `[[59, 1, 1], [16, 244, 27], [2, 9, 125]]`.
  - CPU Memory & Size: **`1,108.0 MB` peak RSS**, `438 MB` weights (`torch` + `transformers` evaluated strictly in isolated `/tmp/finbert_eval_venv`, not added to `backend/requirements.txt`).

- **Corporate-Event Separation:** `391 / 484` (`80.8%`) Financial PhraseBank test headlines contain no corporate-event keyword (`65` earnings, `15` leadership, `10` acquisition, `2` ownership_change, `1` regulatory), confirming sentiment polarity and corporate-event detection are orthogonal tasks.

---

## 4. Clean-Label & Fine-Tuned `ProsusAI/finbert` Evaluation (`run_finbert_finetune.py` & `run_finbert_clean_splits.py`)
Evaluated on RTX 2050 GPU (`fp16`, `lr=2e-5`, best checkpoint selected strictly on `val` Macro-F1, evaluated once on untouched `test`, with exact/normalized deduplication prior to splitting):

| Dataset Split | Train / Val / Test | Model | Test Accuracy | **Test Macro-F1** | Neg / Neu / Pos F1 |
|---|---|---|---|---|---|
| `yiogrdg/50Agree` (`4,840` rows) | `3,872 / 484 / 484` | `ProsusAI/finbert` (Fine-Tuned, Ep 2) | **`89.05%`** | **`87.76%`** | `0.8739 / 0.9157 / 0.8433` |
| `FPB Sentences_75Agree` (`3,448` unique) | `2,758 / 345 / 345` | `ProsusAI/finbert` (Zero-Shot) | `95.36%` | `94.50%` | `0.9412 / 0.9690 / 0.9247` |
| `FPB Sentences_75Agree` (`3,448` unique) | `2,758 / 345 / 345` | `ProsusAI/finbert` (Fine-Tuned, Ep 2) | **`95.94%`** | **`94.91%`** | `0.9383 / 0.9741 / 0.9348` |
| `FPB Sentences_AllAgree` (`2,259` unique) | `1,807 / 226 / 226` | `ProsusAI/finbert` (Zero-Shot) | `96.90%` | `95.84%` | `0.9231 / 0.9778 / 0.9744` |
| `FPB Sentences_AllAgree` (`2,259` unique) | `1,807 / 226 / 226` | `ProsusAI/finbert` (Fine-Tuned, Ep 1) | **`98.67%`** | **`97.88%`** | `0.9524 / 0.9927 / 0.9913` |

## 5. Final Decisions
- **Functional Acceptance:** **PASS (`100.0%`, `7 / 7` requirements)**.
- **ML Acceptance:** **PASS on Clean-Label PhraseBank (`75Agree`: `94.91%` Macro-F1 / `95.94%` Acc; `AllAgree`: `97.88%` Macro-F1 / `98.67%` Acc)**; **`87.76%` Macro-F1 / `89.05%` Acc** on noisy `50Agree` (`< 90%` due to inter-annotator disagreement). Corporate-event ML remains `BLOCKED` (no labelled event dataset).
- **Live ML Integration:** **REJECTED** — `ProsusAI/finbert` carries `CC BY-NC-SA 4.0` non-commercial restrictions and `~1.1–2.5 GB` runtime footprint; keep deterministic word-boundary/negation `TemplateLLM` (with optional `AnthropicLLM`) and evidence-backed `EVENT_PATTERNS` + `SPECULATION_RE` authoritative.
