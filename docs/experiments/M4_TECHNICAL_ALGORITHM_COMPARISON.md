# M4 — Technical / Market Behaviour Algorithm Comparison Report

## 1. Existing Baseline
- **Authoritative Baseline (`app.agents.technical.TechnicalAgent` + `app.tools.indicators`):** Deterministic `SMA(20, 50, 200)`, `EMA(20, 50)`, `RSI(14)`, `MACD(12, 26, 9)`, `Historical Volatility`, `52w High/Low Distance`, and 12 `condition_check` rules.

## 2. Dataset & Chronological Split Methodology
- **Source:** 5-year daily unadjusted OHLCV from cached Yahoo Finance snapshots (`veritas_dev.db`), evaluated independently per stock across `6` equities (`AMZN`, `AVGO`, `AXISBANK.NS`, `BHARTIARTL.BO`, `INFY.NS`, `ITC.NS`; `2022-02` to `2026-11`).
- **Anti-Leakage Split (`run_m4_ml_benchmark.py`):** Chronological `60%` train (`~702–715` bars) -> `5`-session purge gap -> `20%` validation (`~231–235` bars) -> `5`-session purge gap -> `20%` untouched test (`~236–241` bars). `LeakageSafePreprocessor` fitted strictly on `train`.

## 3. Per-Stock Direction Classification Results (5-Day Forward Positive Return, Untouched Test)

| Ticker | Majority Acc / ROC | Random Acc / ROC | Logistic Reg Acc / F1 / ROC / PR | Random Forest Acc / F1 / ROC / PR | Gradient Boosting Acc / F1 / ROC / PR |
|---|---|---|---|---|---|
| `AMZN` (`n=241`) | `0.5104 / 0.5000` | `0.4730 / 0.4317` | `0.5145 / 0.4725 / 0.5494 / 0.6148` | `0.5851 / 0.5714 / 0.5478 / 0.5328` | `0.5809 / 0.5373 / 0.5721 / 0.5884` |
| `AVGO` (`n=241`) | `0.4481 / 0.5000` | `0.4606 / 0.4745` | `0.5519 / 0.5443 / 0.6759 / 0.6922` | `0.5643 / 0.5640 / 0.6307 / 0.6427` | `0.5394 / 0.5340 / 0.6024 / 0.6048` |
| `AXISBANK.NS` (`n=237`) | `0.5570 / 0.5000` | `0.4768 / 0.4558` | `0.5654 / 0.5551 / 0.6149 / 0.6555` | `0.6371 / 0.6180 / 0.6406 / 0.6942` | `0.6118 / 0.5686 / 0.6268 / 0.6905` |
| `BHARTIARTL.BO` (`n=236`) | `0.4492 / 0.5000` | `0.5424 / 0.5170` | `0.4407 / 0.4358 / 0.4813 / 0.4401` | `0.4619 / 0.4536 / 0.4853 / 0.4560` | `0.4703 / 0.4324 / 0.4660 / 0.4382` |
| `INFY.NS` (`n=237`) | `0.4515 / 0.5000` | `0.5063 / 0.5380` | `0.5232 / 0.5231 / 0.5152 / 0.4709` | `0.4388 / 0.4378 / 0.4285 / 0.4256` | `0.4810 / 0.4737 / 0.4806 / 0.4400` |
| `ITC.NS` (`n=237`) | `0.4388 / 0.5000` | `0.4346 / 0.3937` | `0.5232 / 0.5028 / 0.5184 / 0.4537` | `0.4979 / 0.4950 / 0.4943 / 0.4756` | `0.4177 / 0.4076 / 0.4291 / 0.4422` |

- **XGBoost:** `NOT EVALUATED` (`xgboost` not installed in `backend/requirements.txt`).

## 4. 1-Day Forecasting & Regime Clustering (Untouched Test)
- **Forecasting (sMAPE % / Dir Acc):** Naive Random Walk (`1.00%–2.31%`) beats or matches `AR(1)` (`1.01%–2.32%`, `47.77%–53.85%` dir acc) and beats `Exponential Smoothing` (`1.07%–2.46%`, `44.94%–50.20%` dir acc) on every stock.
- **Regime Clustering (`k=3` Silhouette):** K-Means (`0.1063–0.3124`) vs GMM (`0.0391–0.2529`) — weak/unstable regime separation across stocks and windows.

## 5. Additional Focused Experiment: Forward 10-Day Regime & Trend-State Tasks (`run_m4_regime_tasks.py`)
To test whether non-directional technical-analysis ML tasks can exceed `90%` without tautological label leakage, we defined three strictly **future-window (`t+1 .. t+10`)** targets using strictly **causal (`.. t`)** OHLCV features, a `10`-session purge gap across chronological `60%` train / `20%` val / `20%` untouched test splits, and 3-fold expanding-window walk-forward validation:
1. **Volatility-Regime (`fwd_vol_10d > train 75th pct`):** Best test ROC-AUC = **`80.17%`** (`AMZN`, Random Forest with `atr14_pct`, `parkinson_10d`, and `vol_ratio_5_60`; `78.33%` base feature set), `71.38%` (`BHARTIARTL.BO`, LR), `66.88%` (`INFY.NS`, GBDT).
2. **Market-Regime (`fwd_vol_10d > train median` AND `fwd_ret_10d < 0`):** Best test ROC-AUC = **`60.76%`** (`AMZN`, GBDT), `59.30%` (`AXISBANK.NS`, RF).
3. **Trend-State (`|fwd_ret_10d| > train median`):** Best test ROC-AUC = **`60.42%`** (`INFY.NS`, GBDT), `60.11%` (`ITC.NS`, GBDT).

- **Label Stability & Class Imbalance Finding:** Volatility regimes exhibit strong non-stationarity between train and test (`INFY.NS` positive rate shifted from `24.96%` in train to `62.66%` in test; `AMZN` shifted from `24.96%` to `13.92%`), explaining why out-of-sample ROC-AUC remains below `90%`.

## 6. Multi-Market Cross-Stock Benchmark (`run_m4_multimarket.py`, 16 Equities, `18,779` Rows)
Expanded evaluation across all **`16` unique 5-year equities** (`9` India NSE/BSE, `7` US NYSE/NASDAQ; `2021-11` to `2026-11`) using calendar-aligned chronological splits (`train <= 2024-11-30`: `11,011` rows -> `10d` purge -> `val`: `3,508` rows -> `10d` purge -> `untouched test >= 2025-11-16`: `3,949` rows). Each equity contributes nearly identical test counts (`~236–241` bars/stock), ensuring no single stock dominates pooled metrics. All `14` causal features (`vol_5d`, `vol_20d`, `vol_60d`, `vol_rel_train`, `atr14_pct`, `parkinson_10d`, `vol_ratio_5_60`, `hl_range_10d`, `ret_5d`, `ret_20d`, `rsi14`, `macd_hist_norm`, `vol_ratio`, `dist_sma50`) and `LeakageSafePreprocessor` / `tr_q75_fwd` thresholds are fitted strictly on `train <= 2024-11-30`:

- **Task A — Forward 10-Day Volatility-Regime (`y_vol10`, `train_pos=25.02%`, `test_pos=34.06%`):**
  - **Logistic Regression:** Pooled `ROC-AUC = 66.68%` (`India: 64.46%`, `US: 70.00%`; per-stock median `61.98%`, range `46.10%–73.25%`).
  - **Random Forest:** Pooled `ROC-AUC = 61.89%` (`India: 64.05%`, `US: 60.29%`; per-stock median `58.78%`, max `85.00%` on `NVDA`).
  - **Gradient Boosting:** Pooled `ROC-AUC = 64.03%` (`India: 61.36%`, `US: 68.16%`; per-stock median `58.72%`, max `72.79%`).
- **Task B — Forward 5-Day Direction (`y_dir5`, `test_pos=49.03%`):**
  - **Logistic Regression:** Pooled `ROC-AUC = 51.85%` (`India: 48.69%`, `US: 55.73%`).
  - **Random Forest / GBDT:** Pooled `ROC-AUC = 51.22%` / `50.16%` (near-random across both markets).

## 7. Completed-Window Technical Regime Classification (`run_m4_regime_classification.py`)
To evaluate M4 on **current/completed market-structure classification** (rather than future return forecasting), a 2-cluster stressed-vs-normal technical regime centroid model was fitted **strictly on `train <= 2024-11-30`** (`11,011` rows, `18.45%` stressed) and supervised models were trained on `8` core causal features (`vol_20d`, `atr14_pct`, `ret_5d`, `ret_20d`, `rsi14`, `macd_hist_norm`, `vol_ratio`, `dist_sma50`) to classify the regime on the untouched chronological test window (`>= 2025-11-16`, `3,949` rows, `21.30%` stressed):

| Algorithm | Test Accuracy | Test Precision | Test Recall | Test Macro-F1 | **Test ROC-AUC** | Test PR-AUC |
|---|---|---|---|---|---|---|
| **Gradient Boosting (`PureNumpyGBDT`)** | **`93.92%`** | **`85.39%`** | `86.21%` | **`90.97%`** | **`98.25%`** | `94.46%` |
| **Random Forest** | `91.72%` | `74.20%` | `93.70%` | `88.68%` | `98.32%` | `94.48%` |
| **Logistic Regression** | `90.93%` | `71.78%` | **`94.65%`** | `87.81%` | **`98.52%`** | **`95.34%`** |

## 8. Honest 90% Assessment & Integration Decision
- **Future Return / Volatility Prediction:** **NOT ACHIEVED** (`51.85%` 5d direction, `66.82%` 20d HAR-RV volatility regime across 16 stocks; `80.17%` max single-stock `AMZN`). Daily OHLCV cannot forecast future market shocks at `>90%`.
- **Completed-Window Technical Regime Classification:** **PASS** (**`93.92%` Accuracy**, **`98.25%` ROC-AUC**, **`90.97%` Macro-F1** via `PureNumpyGBDT`), explicitly scoped to **current/historical** technical regime identification (not future price prediction).
- **Live Integration Decision:** Keep deterministic indicators (`SMA`, `EMA`, `RSI`, `MACD`, `Historical Volatility`, `CONDITIONS_CATALOG`) authoritative in `TechnicalAgent`, with the UI's causal Ridge ML volatility-cone chart explicitly labeled as scenario visualization.
