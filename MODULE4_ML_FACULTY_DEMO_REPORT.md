# SAI ANALYSIS — Module 4: Technical Analysis Agent (ML Integration) Faculty Demonstration Report

**Project**: AI-Powered Multi-Agent System for Market Analysis and Research
**Module**: Module 4 — Technical Analysis Agent
**Branch**: `sai-kumar` (Local Only — Not Pushed to GitHub)
**Date**: December 4, 2026

---

## 1. Module 4 Overview

Module 4 combines **two complementary layers** without replacing or modifying any existing deterministic calculations:
1. **Deterministic & Rule-Based Layer (Tasks 1–8)**: Exact mathematical implementations for OLS Trend, SMA, EMA, Wilder RSI, MACD, unbridged Historical Volatility ($\sqrt{252}$), SVG Candlestick/Indicator Charts, and 25 Predefined Technical Conditions.
2. **Machine Learning Layer (Tasks 1–6, Task 8, visualized in Task 7)**: A leakage-free, chronological ML pipeline built with `scikit-learn` (and `xgboost` with graceful `GradientBoostingClassifier` fallback) that trains on historical equity data, tunes hyperparameters on a validation fold, evaluates on an untouched held-out test fold, compares against persistence & ML baselines, and surfaces honest out-of-sample predictions, probabilities, confusion matrices, and feature importances.

---

## 2. Data Leakage Prevention & Evaluation Methodology

- **Strictly Causal Features**: Every feature at session $t$ is computed using only observations $\le t$.
- **Purged Chronological Split (`70% / 15% / 15%`)**: Implemented in `purged_chronological_split` (`ml_evaluation.py`) with an **embargo gap equal to the forecast horizon $h$** between `train` $\rightarrow$ `val` and `val` $\rightarrow$ `test` so no target window $[t, t+h]$ overlaps the next evaluation split.
- **Training-Only Preprocessing**: `StandardScaler` and `LabelEncoder` are fit exclusively on the training fold and `.transform()`-ed on validation/test folds.
- **Data Sufficiency Checks**: Short periods (e.g., `1mo`, `3mo`) or series with $< 60$ training / $< 12$ validation / $< 12$ test samples or fewer than 2 classes return an explicit `insufficient_data` status without fabricating metrics.

---

## 3. All Eight Official Tasks — Algorithms, Features, Targets & Outputs

| Task | Primary ML Algorithm | Baseline Algorithm | Input Features ($\le t$) | Target Variable ($t + h$) | Evaluation Metrics & Diagnostics |
|---|---|---|---|---|---|
| **1. Historical Price Trend** | `RandomForestClassifier` | `LogisticRegression` + Persistence | `ret_1d`, `ret_5d`, `ret_10d`, `ret_20d`, `rolling_slope_10`, `rolling_r2_10`, `intraday_range`, `close_open_ret`, `volume_ratio_20` | Forward 10-session trend (`Upward Trend` $\ge +2\%$, `Downward Trend` $\le -2\%$, else `Sideways Trend`) | Macro F1, Balanced Accuracy, Per-class Precision/Recall, Log Loss, 3-class Confusion Matrix, Feature Importance |
| **2. Simple Moving Average (SMA)** | `RandomForestClassifier` | `LogisticRegression` + Persistence | `dist_sma20`, `dist_sma50`, `sma20_slope_5`, `sma20_50_spread`, `consec_above_sma20` | Binary: `Close_{t+5} > SMA20_{t+5}` | ROC-AUC, Accuracy, F1-score, Brier Score, 2-class Confusion Matrix, Feature Importance |
| **3. Exponential Moving Average (EMA)** | `XGBClassifier` *(with `GradientBoostingClassifier` fallback)* | `DecisionTreeClassifier` (Shallow) | `dist_ema12`, `dist_ema26`, `ema20_slope_5`, `ema20_accel_5`, `ema12_26_spread`, `volume_ratio_20` | Binary: `Close_{t+5} > Close_t` AND `Close_{t+5} > EMA20_{t+5}` | ROC-AUC, PR-AUC, F1-score, Log Loss, 2-class Confusion Matrix, Feature Importance |
| **4. Relative Strength Index (RSI)** | `RandomForestClassifier` (`class_weight="balanced"`) | `KNeighborsClassifier` + Persistence | `rsi_14`, `rsi_lag1`, `rsi_lag3`, `rsi_lag5`, `rsi_velocity_3`, `rsi_min_5`, `rsi_max_5`, `ret_1d`, `vol_20` | 3-class RSI tier at $t+5$: `Oversold` ($\le 30$), `Neutral` ($30 < x < 70$), `Overbought` ($\ge 70$) | Macro F1, Balanced Accuracy, Per-class Recall, 3-class Confusion Matrix, Permutation Feature Importance |
| **5. MACD** | `XGBClassifier` *(with `GradientBoostingClassifier` fallback)* | `LogisticRegression` + Persistence | `macd_norm`, `signal_norm`, `hist_norm`, `hist_delta_1`, `hist_delta_3`, `dist_zero_norm`, `rsi_14`, `vol_20` | Binary: `Hist_{t+5} > 0` OR bullish crossover in $[t+1, t+5]$ | ROC-AUC, Accuracy, F1-score, Log Loss, 2-class Confusion Matrix, Feature Importance |
| **6. Historical Volatility** | `RandomForestRegressor` | `LinearRegression` (HAR-style) + Persistence | `vol_20`, `vol_5`, `vol_lag5`, `vol_lag10`, `abs_ret_1d`, `downside_ret_1d`, `parkinson_range`, `volume_shock_20` | Continuous forward 20-session realized annualized volatility using **unbridged** consecutive valid log returns | RMSE, MAE, $R^2$, QLIKE, Baseline Comparison, Feature Importance *(No confusion matrix)* |
| **7. Price & Indicator Charts** | *Visualization Only (No Independent Model)* | N/A | Outputs from Tasks 1–6 & Task 8 | N/A | Renders out-of-sample Actual vs. Predicted test-set timelines/charts, confusion matrices, and feature importances |
| **8. Predefined Technical Conditions** | `RandomForestClassifier` (Independent Binary Models) | Persistence Model | `dist_sma20`, `dist_ema20`, `rsi_14`, `macd_norm`, `signal_norm`, `hist_norm`, `vol_20`, `rolling_slope_10`, `rolling_r2_10`, `volume_ratio_20`, `rsi_delta_1`, `hist_delta_1` | Binary 5-session forward status for 7 supported conditions (`price_above_sma`, `price_above_ema`, `macd_positive_histogram`, `rsi_oversold`, `rsi_overbought`, `volatility_high`, `upward_trend`) | F1, ROC-AUC, Balanced Accuracy, Brier Score, Confusion Matrix, Feature Importance, explicit `No predictive edge over persistence` flag |

---

## 4. Backend API Endpoints

All endpoints are authenticated (`Depends(get_current_user)`) and mounted under `/api/technical-analysis/{ticker}/ml/`:
- `GET /{ticker}/ml/trend?period=2y`
- `GET /{ticker}/ml/sma?period=2y`
- `GET /{ticker}/ml/ema?period=2y`
- `GET /{ticker}/ml/rsi?period=2y`
- `GET /{ticker}/ml/macd?period=2y`
- `GET /{ticker}/ml/volatility?period=2y`
- `GET /{ticker}/ml/conditions?period=2y`
- `GET /{ticker}/ml/summary?period=2y`

---

## 5. Files Created & Modified

### Created
- `backend/app/agents/technical_analysis/ml_features.py`
- `backend/app/agents/technical_analysis/ml_evaluation.py`
- `backend/app/agents/technical_analysis/ml_models.py`
- `backend/app/agents/technical_analysis/ml_pipeline.py`
- `frontend/src/agents/technicalAnalysis/components/MLConfusionMatrix.jsx`
- `frontend/src/agents/technicalAnalysis/components/MLFeatureImportance.jsx`
- `frontend/src/agents/technicalAnalysis/components/MLPredictionChart.jsx`
- `frontend/src/agents/technicalAnalysis/components/MLPredictionCard.jsx`
- `frontend/src/agents/technicalAnalysis/components/MLAnalysisPanel.jsx`
- `MODULE4_ML_FACULTY_DEMO_REPORT.md`

### Modified
- `backend/requirements.txt` (added `scikit-learn>=1.5.0`, `xgboost>=2.1.0`, `joblib>=1.4.0`)
- `backend/app/agents/technical_analysis/schemas.py`
- `backend/app/agents/technical_analysis/agent.py`
- `backend/app/agents/technical_analysis/routes.py`
- `backend/tests/test_technical_analysis.py`
- `frontend/src/agents/technicalAnalysis/services/technicalAnalysisService.js`
- `frontend/src/agents/technicalAnalysis/TechnicalAnalysisDashboard.jsx`
- `frontend/src/agents/technicalAnalysis/index.js`

---

## 6. Known Limitations & Future Improvements

- **Financial Signal-to-Noise**: Daily equity direction is inherently noisy; models that do not beat persistence on the held-out test set honestly display `No Predictive Edge Over Baseline`.
- **Sample Size**: `1mo` and `3mo` periods are too short for ML training; `2y` or `5y` is recommended.
- **Future Improvements**: Walk-forward retraining schedules, multi-asset cross-sectional features, and integration with Module 5 (News & Sentiment) features.
