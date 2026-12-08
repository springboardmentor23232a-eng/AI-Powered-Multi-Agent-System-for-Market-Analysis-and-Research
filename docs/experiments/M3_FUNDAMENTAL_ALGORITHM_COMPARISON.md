# M3 — Fundamental Analysis Algorithm Comparison Report

## 1. Existing Baseline
- **Authoritative Baseline (`app.agents.fundamental.score_fundamentals`):** Deterministic 5-rule evaluation (`revenue_growth > 5%`, `net_margin_improved`, `net_margin >= 0`, `debt_to_equity < 0.5x`, `roe > 15%`) producing `bullish` / `neutral` / `bearish`, backed by `FACT` and `CALC` claims (`app.tools.fundamentals`).

## 2. Candidate Algorithms
1. **Existing Financial Ratio Baseline** (Deterministic / Rule-based)
2. **Weighted Financial Health Score** (`app.algorithms.fundamental.scoring.weighted_health_score`, 0–100 composite across 5 dimensions)
3. **Altman Z-Score** (`Z` / `Z''` variants, excluded for Financial Services)
4. **Logistic Regression** (Supervised ML, class-weighted L2-regularized with train-only 1%–99% winsorization)
5. **Random Forest** (Supervised ML, pure-NumPy bagged CART trees, `n_estimators=50`, `max_depth=8`)
6. **Gradient Boosting (`PureNumpyGBDT`)** (Supervised ML, pure-NumPy Newton GBDT, `n_estimators=80`, `learning_rate=0.08`, `max_depth=3`, `subsample=0.8`)
7. **XGBoost** (Supervised ML — **NOT EVALUATED**: `xgboost` not installed in `backend/requirements.txt`)
8. **Isolation Forest** (`app.algorithms.fundamental.anomalies.IsolationForestDetector`, Unsupervised ML)

## 3. Dataset Sources & Leakage-Safe Split Methodology
1. **UCI Polish Companies Bankruptcy (`1year.arff`):**
   - Raw rows: `7,027` (`64` financial ratios, `1.30%` missing cells, `271` bankrupt `3.86%`).
   - **Data Hygiene Fix:** Identified and removed **`82` exact duplicate rows** prior to splitting (`6,945` unique observations) to prevent duplicate-entity leakage across splits.
   - **Split:** Stratified 80/20 split (`train_val = 5,556`, `untouched test = 1,389`, `seed=42`). Inside `train_val`, 5-fold stratified CV was used with `TabularFoldPreprocessor` (median imputation, missingness-count flags, optional winsorization, z-score scaling) fitted **strictly on each training fold**.
2. **SEC EDGAR CompanyFacts API:** Verified accessible (`CIK0000320193`, `3.86 MB` JSON) for US GAAP XBRL provenance.
3. **EquityLens Cached Yahoo Financials (`veritas_dev.db`):** `51` snapshots -> `36` unique companies (`26` non-financial, `10` Financial Services), **no distress labels**.

## 4. Actual Results (`python -m app.experiments.m3_fundamental.run_uci_cv_benchmark`)
- **Primary ML Evaluation Metric:** **ROC-AUC** on the untouched stratified test set (`n = 1,389`), paired with **PR-AUC** and **Macro-F1** due to the `3.89%` positive class imbalance.

### A. 5-Fold Stratified Cross-Validation (`train_val = 5,556`)
| Algorithm | CV ROC-AUC (mean ± std) | CV PR-AUC (mean ± std) | CV Macro-F1 (mean ± std) |
|---|---|---|---|
| **Logistic Regression (winsorized)** | `0.8638 ± 0.0187` | `0.2207 ± 0.0332` | `0.5782 ± 0.0137` |
| **Random Forest (`50` trees, `depth=8`)** | `0.8845 ± 0.0236` | `0.4037 ± 0.0529` | `0.6827 ± 0.0309` |
| **Gradient Boosting (`gbdt_d3_n80`)** | `0.9270 ± 0.0211` | `0.6650 ± 0.0563` | `0.8096 ± 0.0310` |
| **Gradient Boosting (`gbdt_d4_n120`, selected)** | **`0.9378 ± 0.0230`** | **`0.7058`** | **`0.8094`** |

### B. Untouched Final Test Set (`n = 1,389`, `54` bankrupt / `1,335` non-bankrupt)
| Algorithm | Accuracy | Precision | Recall | Macro-F1 | **ROC-AUC** | PR-AUC | Confusion Matrix `[[TN,FP],[FN,TP]]` | Runtime (ms) |
|---|---|---|---|---|---|---|---|---|
| **Logistic Regression** | `0.8107` | `0.1433` | `0.7778` | `0.5669` | `0.8810` | `0.2276` | `[[1084, 251], [12, 42]]` | `129.32` |
| **Random Forest** | `0.9582` | `0.4655` | `0.5000` | `0.7302` | `0.8848` | `0.5484` | `[[1304, 31], [27, 27]]` | `5250.64` |
| **Gradient Boosting (`gbdt_d4_n120`)** | **`0.9777`** | **`0.7674`** | `0.6111` | **`0.8344`** | **`0.9101`** | **`0.6880`** | `[[1325, 10], [21, 33]]` | `9858.50` |
| **Isolation Forest** | `0.9165` | `0.0571` | `0.0741` | `0.5104` | `0.4680` | `0.0395` | `[[1269, 66], [50, 4]]` | `2191.31` |
| **XGBoost** | — | — | — | — | — | — | **NOT EVALUATED** (`xgboost` not in `requirements.txt`) | — |

### C. EquityLens Cached Cohort (`n = 36` unique companies)
- **Baseline (`score_fundamentals`):** `27` bullish, `9` neutral, `0` bearish (`0.125 ms`).
- **Weighted Health Score:** `20` strong (`>=70`), `13` moderate (`45–69.9`), `3` weak (`<45`), mean `69.45/100` (`0.722 ms`).
- **Altman Z-Score:** `10` `not_applicable` (Financial Services), `26` `incomplete_inputs` (`retained_earnings` not extracted by `YahooProvider`), `0` `computed`.
- **Isolation Forest:** `0.954` seed stability correlation (`18` train / `8` eval non-financial); flags `NVDA`, `TITAN.BO`, `TSLA` as statistically rare profiles.

## 5. Model Selection & Live-Agent Boundary Justification
- **External Benchmark Winner:** **`PureNumpyGBDT (gbdt_d4_n120)`** selected via 5-fold CV (`93.78% ± 2.30%` CV ROC-AUC), achieving **`91.01%` ROC-AUC (`> 90%`)**, **`0.6880` PR-AUC**, and **`83.44%` Macro-F1** on the untouched UCI Polish test set.
- **Live-Agent Boundary (Why Not Integrated for NSE/BSE/US Equities):** `PureNumpyGBDT` is trained on Polish enterprises (2000–2013) with 64 Polish accounting ratios. Deploying it on Indian (`NSE`/`BSE`) or US (`NYSE`/`NASDAQ`) equities would be out-of-distribution. Therefore, `FundamentalAgent.model_insights.distress_ml` remains **`blocked`** for live equities, while deterministic ratios, `weighted_health_score`, and `altman_z_score` remain authoritative/non-overriding.
