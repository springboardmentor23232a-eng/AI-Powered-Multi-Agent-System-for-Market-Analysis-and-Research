# M6 — Risk / Hidden Risk Algorithm Comparison Report

## 1. Functional Requirement Traceability (`7 / 7 = 100.0%` PASS)
| # | Original Requirement | Implementation & Verification | Status |
|---|---|---|---|
| 1 | Analyze historical volatility | `backend/app/tools/risk.py::historical_volatility`, `backend/app/agents/risk.py` (daily log returns, $\sqrt{252}$ annualisation, `<60` session short-window disclosure) | **PASS** |
| 2 | Calculate maximum drawdown | `risk.py::max_drawdown`, `max_drawdown_detail` (`max_drawdown`, `peak_date`, `trough_date`, `recovery_status`, `recovery_date`) | **PASS** |
| 3 | Identify financial and sector-related risks | `risk.py::RiskAgent.run` (leverage, margin, revenue, negative news, regulatory news events, Financial Services rate/credit sensitivity, sector volatility) | **PASS** |
| 4 | Detect conflicting findings across agents | `backend/app/agents/contradictions.py::detect_contradictions` (12-case labelled benchmark: `Precision=1.0`, `Recall=1.0`, `Macro-F1=1.0`, `CM=[[6,0],[0,6]]` — deterministic rules) | **PASS** |
| 5 | Identify missing or outdated information | `stale_or_missing` tracks `validate_ohlcv` issues, unavailable upstream agents, missing sector, and undated news | **PASS** |
| 6 | Analyze alternative scenarios | Conditional, evidence-grounded scenarios for contradictions, speculative news, margin contraction, and volatility persistence | **PASS** |
| 7 | Explain uncertainty and limitations | Explicit sample-size, non-predictive disclaimer, upstream limitations, and `FACT`/`CALC`/`AI` separation | **PASS** |

---

## 2. Existing Baseline
- **Authoritative Baseline (`app.agents.risk.RiskAgent` + `app.tools.risk`):** Deterministic `historical_volatility`, `max_drawdown`, `max_drawdown_detail`, cross-agent `detect_contradictions()`, and rule-based `hidden_risks` (e.g., cash-flow divergence + margin deterioration).

## 2. Candidate Algorithms
1. **Historical Volatility (Rolling 20d)** (Statistical baseline)
2. **EWMA Volatility** (RiskMetrics $\lambda = 0.94$, Statistical)
3. **GARCH(1,1)** (Pure-NumPy QMLE fit on train returns only, Statistical)
4. **Maximum Drawdown + Historical VaR (95%, 99%) + Historical CVaR (95%, 99%)** (Deterministic / Statistical tail risk)
5. **Isolation Forest** (Unsupervised ML on 4 daily risk features)
6. **Local Outlier Factor (LOF, $k=15$)** (Unsupervised ML on 4 daily risk features)
7. **One-Class SVM** (**NOT EVALUATED**: `scikit-learn` not installed in `backend/requirements.txt`)

## 3. Dataset Sources & Experiment Configuration
- **Equity OHLCV Risk Pipeline:** `12` 5-year daily equities from `veritas_dev.db` (separate feature pipeline: `ret_1d`, `vol_20d`, `hl_range`, `vol_z`).
- **FRED VIXCLS (`backend/datasets/m6_risk/raw/VIXCLS.csv`):** `9,631` observations (`1990-01-02` to `2026-12-01`). Used **strictly** as a US market volatility benchmark (`1,235` aligned days on US equities; never applied to Indian NSE/BSE stocks).
- **Chronological Splits:** `80%` train / `20%` test for volatility QLIKE and VaR exceedance backtesting; `70%` train / `30%` test for Isolation Forest vs LOF (`LeakageSafePreprocessor` fitted on train only).

## 4. Actual Results (`python -m app.experiments.m6_risk.run_m6_comparison`)

### A. Out-of-Sample 1-Day Variance Forecasting (Mean QLIKE across 12 equities — lower is better)
| Model | Type | Mean QLIKE |
|---|---|---|
| **GARCH(1,1)** (train-only QMLE) | Statistical | **`-6.9141`** |
| **EWMA** ($\lambda = 0.94$) | Statistical | `-6.8580` |
| **Historical Volatility (20d)** | Statistical Baseline | `-6.7649` |

### B. Downside & Tail-Risk Backtest (Mean across 12 equities, held-out 20% window)
- **Historical VaR(95%) mean test exceedance:** `6.77%` (vs `5.00%` nominal)
- **Historical VaR(99%) mean test exceedance:** `1.34%` (vs `1.00%` nominal)
- **Sample Ticker Tail Risk:**
  - `AMZN`: Ann Vol `36.76%`, MaxDD `-54.05%`, VaR95 `-3.43%`, CVaR95 `-5.25%`
  - `INFY.NS`: Ann Vol `26.62%`, MaxDD `-50.73%`, VaR95 `-2.53%`, CVaR95 `-3.56%`
  - `AXISBANK.NS`: Ann Vol `24.36%`, MaxDD `-28.03%`, VaR95 `-2.16%`, CVaR95 `-3.32%`

### C. FRED VIX Benchmark Correlation (US Equities Only, `1,235` aligned days)
- `MA`: `0.6557` | `AMZN`: `0.5537` | `META`: `0.4667` | `NVDA`: `0.4017` | `JNJ`: `0.2639` | `AVGO`: `0.0752`

### D. Unsupervised Risk Anomaly Detection (3 US Equities, `eval_n = 371`)
| Ticker | Isolation Forest Flagged | LOF Flagged | Jaccard Overlap | IF Runtime (ms) | LOF Runtime (ms) |
|---|---|---|---|---|---|
| `AMZN` | `12` | `20` | `0.1852` | `352.74` | `169.55` |
| `AVGO` | `22` | `24` | `0.4375` | `305.43` | `157.65` |
| `JNJ` | `26` | `59` | `0.3710` | `317.42` | `161.14` |

## 5. Limitations
- Historical VaR/CVaR slightly under-predicts tail exceedances during volatility regime shifts (`6.77%` vs `5.00%` at 95%).
- Unsupervised anomaly detectors (`Isolation Forest`, `LOF`) have no labelled fraud/loss ground truth; low-to-moderate overlap (`0.19–0.44`) reflects global vs local density sensitivity.

## 7. Independent Corporate Default-Risk Benchmark (`run_m6_risk_benchmark.py`)
- **Dataset:** UCI Taiwanese Bankruptcy Prediction (`1999–2009`, `CC BY 4.0`, `6,819` rows, `95` ratios, `0` missing values, `0` exact/feature-only duplicates, `3.23%` default rate / `220` defaults).
- **Split, Company-Independence & Leakage Controls:** Stratified `80/20` (`train_val = 5,455`, `untouched test = 1,364` with `44` defaults, `seed=42`); 5-fold stratified CV inside `train_val`; train-only scaling/winsorization. `data.csv` contains no company ID, firm name, or year/date column (anonymized cross-sectional release), so strict company-level grouping cannot be verified from metadata; however, cross-split standardized feature checks show `0` exact duplicates, minimum Euclidean distance `0.5884` (`p01 = 1.2781`, `median = 2.9917`), and maximum cosine similarity `0.996593` (`0` pairs `> 0.999`).
- **Bootstrap Confidence Intervals (`PureNumpyGBDT`, 1,000 stratified resamples on untouched test set, `seed=42`):**
  - **Test ROC-AUC:** `0.9432` — 95% CI **`[0.9177, 0.9654]`** (`std = 0.0119`)
  - **Test PR-AUC:** `0.4988` — 95% CI **`[0.3677, 0.6305]`** (`std = 0.0683`)

| Algorithm | CV ROC-AUC (mean ± std) | Test Accuracy | Test Precision | Test Recall | Test Macro-F1 | **Test ROC-AUC** | Test PR-AUC | Confusion Matrix `[[TN,FP],[FN,TP]]` | Runtime (ms) |
|---|---|---|---|---|---|---|---|---|---|
| **Gradient Boosting (`PureNumpyGBDT`)** | **`0.9484 ± 0.0109`** | **`0.9560`** | **`0.3824`** | `0.5909` | **`0.7207`** | **`0.9432`** | **`0.4988`** | `[[1278, 42], [18, 26]]` | `11483.01` |
| **Logistic Regression** | `0.9347 ± 0.0166` | `0.8519` | `0.1653` | **`0.8864`** | `0.5980` | `0.9356` | `0.4263` | `[[1123, 197], [5, 39]]` | `454.86` |
| **Random Forest** | `0.9467 ± 0.0121` | `0.9428` | `0.3152` | `0.6591` | `0.6982` | `0.9303` | `0.4123` | `[[1257, 63], [15, 29]]` | `4722.94` |
| **Isolation Forest (Unsupervised)** | — | `0.9274` | `0.1605` | `0.2955` | `0.5850` | `0.8071` | `0.1593` | `[[1252, 68], [31, 13]]` | `2768.04` |
| **Local Outlier Factor (Unsupervised)** | — | `0.9245` | `0.1266` | `0.2273` | `0.5615` | `0.7072` | `0.0824` | `[[1251, 69], [34, 10]]` | `20612.28` |

## 8. Limitations & Final M6 Acceptance Decision
- **Limitations:**
  1. **No temporal validation:** Cross-sectional `1999–2009` Taiwanese data evaluated with a random stratified `80/20` split (not chronological out-of-time).
  2. **Small positive test sample (`44` defaults) & operating-point tradeoff:** While ROC-AUC (`0.9432`, 95% CI `[0.9177, 0.9654]`) exceeds `90%`, `3.23%` class imbalance yields `0.4988` PR-AUC (95% CI `[0.3677, 0.6305]`), `38.24%` precision, and `59.09%` recall (`18/44` defaults missed at `0.20` threshold).
  3. **Domain & scope:** Taiwanese corporate default data does not generalize to live NSE/BSE/US equities, anomaly/fraud detection, or cross-agent contradiction classification.
- **Functional Acceptance:** **PASS (`100%`, `7/7`)**.
- **ML Acceptance:** **PASS (External Corporate Default-Risk Benchmark Only: `94.32%` Test ROC-AUC [95% CI `91.77%–96.54%`], `94.84% ± 1.09%` CV)**; **NOT ACHIEVED** for live equity risk, anomaly/fraud detection, or cross-agent contradiction ML.
- **Live ML Integration:** **REJECTED** — keep deterministic `historical_volatility`, `max_drawdown`, `detect_contradictions`, and `hidden_risks` authoritative.

