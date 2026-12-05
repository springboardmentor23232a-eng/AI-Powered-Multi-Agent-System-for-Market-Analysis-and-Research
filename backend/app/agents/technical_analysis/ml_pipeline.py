"""
Module 4: Technical Analysis Agent — End-to-End ML Pipeline Orchestrator

Coordinates:
- Task-specific feature/target construction (Tasks 1–6 and Task 8)
- Chronological purged/embargoed train/val/test splitting
- Data sufficiency validation
- Model & baseline training + untouched test-set evaluation
- Out-of-sample forecasting on the latest causal feature vector
"""

from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
import numpy as np

from app.shared.schemas.stock import HistoricalDataResponse
from app.agents.technical_analysis.ml_features import (
    TaskDataset,
    build_task1_trend_dataset,
    build_task2_sma_dataset,
    build_task3_ema_dataset,
    build_task4_rsi_dataset,
    build_task5_macd_dataset,
    build_task6_volatility_dataset,
    build_task8_conditions_datasets,
)
from app.agents.technical_analysis.ml_evaluation import (
    purged_chronological_split,
    check_data_sufficiency,
    evaluate_classification,
    evaluate_regression,
)
from app.agents.technical_analysis.ml_models import (
    train_and_select_classifier,
    train_and_select_regressor,
    save_model_artifact,
    load_model_artifact,
)

TASK_METADATA: Dict[str, Dict[str, Any]] = {
    "task1_trend": {
        "task_name": "Historical Price Trend Analysis",
        "primary_algo": "random_forest_classifier",
        "primary_label": "RandomForestClassifier",
        "baseline_algo": "logistic_regression",
        "baseline_label": "LogisticRegression + Persistence",
        "is_classification": True,
        "labels": ["Downward Trend", "Sideways Trend", "Upward Trend"],
        "target_description": "Forward 10-session price trend (>= +2% Upward, <= -2% Downward, else Sideways)",
        "use_perm": False,
    },
    "task2_sma": {
        "task_name": "Simple Moving Average (SMA)",
        "primary_algo": "random_forest_classifier",
        "primary_label": "RandomForestClassifier",
        "baseline_algo": "logistic_regression",
        "baseline_label": "LogisticRegression + Persistence",
        "is_classification": True,
        "labels": [0, 1],
        "label_names": {0: "Below/At SMA20", 1: "Above SMA20"},
        "target_description": "Whether closing price will be above SMA20 after 5 trading sessions",
        "use_perm": False,
    },
    "task3_ema": {
        "task_name": "Exponential Moving Average (EMA)",
        "primary_algo": "xgboost_classifier",
        "primary_label": "XGBClassifier",
        "baseline_algo": "decision_tree",
        "baseline_label": "DecisionTreeClassifier (Shallow)",
        "is_classification": True,
        "labels": [0, 1],
        "label_names": {0: "Bearish / Unaligned", 1: "Bullish (Close > Current & > EMA20)"},
        "target_description": "Whether after 5 sessions Close_{t+5} > Close_t AND Close_{t+5} > EMA20_{t+5}",
        "use_perm": False,
    },
    "task4_rsi": {
        "task_name": "Relative Strength Index (RSI)",
        "primary_algo": "random_forest_classifier",
        "primary_label": "RandomForestClassifier",
        "baseline_algo": "knn_classifier",
        "baseline_label": "KNeighborsClassifier + Persistence",
        "is_classification": True,
        "labels": ["Oversold", "Neutral", "Overbought"],
        "target_description": "RSI category after 5 sessions (Oversold <= 30, 30 < Neutral < 70, Overbought >= 70)",
        "use_perm": True,
    },
    "task5_macd": {
        "task_name": "Moving Average Convergence Divergence (MACD)",
        "primary_algo": "xgboost_classifier",
        "primary_label": "XGBClassifier",
        "baseline_algo": "logistic_regression",
        "baseline_label": "LogisticRegression + Persistence",
        "is_classification": True,
        "labels": [0, 1],
        "label_names": {0: "Bearish Momentum", 1: "Bullish (Histogram > 0 or Bullish Crossover)"},
        "target_description": "Whether MACD histogram > 0 at t+5 or bullish crossover occurs within 5 sessions",
        "use_perm": False,
    },
    "task6_volatility": {
        "task_name": "Historical Volatility Calculation",
        "primary_algo": "random_forest_regressor",
        "primary_label": "RandomForestRegressor",
        "baseline_algo": "linear_regression",
        "baseline_label": "LinearRegression (HAR-style) + Persistence",
        "is_classification": False,
        "target_description": "Forward 20-session realized annualized volatility using unbridged consecutive log returns",
        "use_perm": False,
    },
}


def _build_insufficient_result(
    ticker: str,
    period: str,
    dataset: TaskDataset,
    meta: Dict[str, Any],
    reason: str,
) -> Dict[str, Any]:
    return {
        "ticker": ticker,
        "period": period,
        "task_id": dataset.task_id,
        "task_name": meta["task_name"],
        "algorithm_name": meta["primary_label"],
        "baseline_algorithm": meta["baseline_label"],
        "model_status": "insufficient_data",
        "is_sufficient_data": False,
        "data_sufficiency_message": reason,
        "total_observations": dataset.total_raw_observations,
        "valid_feature_samples": dataset.valid_feature_rows,
        "valid_target_samples": dataset.valid_target_rows,
        "train_sample_count": 0,
        "val_sample_count": 0,
        "test_sample_count": 0,
        "embargo_sessions": dataset.horizon,
        "forecast_horizon": dataset.horizon,
        "prediction_timestamp": dataset.latest_date or datetime.now(timezone.utc).isoformat(),
        "input_features": dataset.feature_names,
        "target_description": meta["target_description"],
        "prediction": None,
        "prediction_probabilities": None,
        "current_observed_state": dataset.latest_current_value,
        "evaluation_metrics": None,
        "baseline_comparison": None,
        "confusion_matrix": None,
        "feature_importance": [],
        "test_series": [],
        "beats_baseline": None,
        "limitation_note": reason,
    }


def _run_classification_task(
    ticker: str,
    period: str,
    dataset: TaskDataset,
    meta: Dict[str, Any],
    use_cache: bool = True,
) -> Dict[str, Any]:
    split = purged_chronological_split(len(dataset.X), horizon=dataset.horizon)
    sufficient, reason = check_data_sufficiency(
        dataset.y,
        split,
        is_classification=True,
        min_train_samples=60,
        min_val_samples=12,
        min_test_samples=12,
    )
    if not sufficient or dataset.latest_X is None:
        return _build_insufficient_result(
            ticker, period, dataset, meta,
            reason or "Insufficient valid latest features to generate prediction.",
        )

    cache_key = f"{ticker}:{period}:{dataset.task_id}:{dataset.latest_date}:{len(dataset.X)}"
    if use_cache:
        cached = load_model_artifact(cache_key)
        if cached is not None:
            return cached

    X_tr, y_tr = dataset.X[split.train_idx], dataset.y[split.train_idx]
    X_val, y_val = dataset.X[split.val_idx], dataset.y[split.val_idx]
    X_te, y_te = dataset.X[split.test_idx], dataset.y[split.test_idx]
    base_te = dataset.baseline_preds[split.test_idx]
    dates_te = [dataset.dates[i] for i in split.test_idx]

    model, algo_name, le, importances = train_and_select_classifier(
        meta["primary_algo"], X_tr, y_tr, X_val, y_val,
        dataset.feature_names, use_permutation_importance=meta.get("use_perm", False),
    )

    # Also train ML baseline model for fair comparison alongside persistence
    base_model, base_algo_name, base_le, _ = train_and_select_classifier(
        meta["baseline_algo"], X_tr, y_tr, X_val, y_val,
        dataset.feature_names, use_permutation_importance=False,
    )

    # Test-set predictions (untouched chronological test data)
    y_pred_enc = model.predict(X_te)
    y_pred = le.inverse_transform(y_pred_enc)  # type: ignore

    label_names_map: Optional[Dict[Any, str]] = meta.get("label_names")
    ordered_labels = meta["labels"]

    # Map probabilities to canonical ordered_labels
    y_proba_aligned: Optional[np.ndarray] = None
    if hasattr(model, "predict_proba"):
        raw_proba = model.predict_proba(X_te)
        cls_to_col = {c: idx for idx, c in enumerate(le.classes_)}  # type: ignore
        y_proba_aligned = np.zeros((len(X_te), len(ordered_labels)), dtype=float)
        for out_idx, lbl in enumerate(ordered_labels):
            if lbl in cls_to_col:
                y_proba_aligned[:, out_idx] = raw_proba[:, cls_to_col[lbl]]

    eval_out = evaluate_classification(y_te, y_pred, y_proba_aligned, ordered_labels, base_te)

    # Also evaluate ML baseline model on test set
    base_ml_pred = base_le.inverse_transform(base_model.predict(X_te))  # type: ignore
    base_ml_eval = evaluate_classification(y_te, base_ml_pred, None, ordered_labels, base_te)

    # Out-of-sample latest forecast
    latest_pred_raw = le.inverse_transform(model.predict(dataset.latest_X))[0]  # type: ignore
    latest_probs: Dict[str, float] = {}
    if hasattr(model, "predict_proba"):
        p_vec = model.predict_proba(dataset.latest_X)[0]
        cls_to_col = {c: idx for idx, c in enumerate(le.classes_)}  # type: ignore
        for lbl in ordered_labels:
            display_lbl = label_names_map[lbl] if label_names_map else str(lbl)
            latest_probs[display_lbl] = round(float(p_vec[cls_to_col[lbl]]), 4) if lbl in cls_to_col else 0.0

    pred_display = label_names_map[latest_pred_raw] if label_names_map else str(latest_pred_raw)
    curr_display = (
        label_names_map[dataset.latest_current_value]
        if (label_names_map and dataset.latest_current_value in label_names_map)
        else dataset.latest_current_value
    )

    # Rename confusion matrix labels if binary mapping exists
    cm_obj = eval_out["confusion_matrix"]
    if label_names_map:
        cm_obj["labels"] = [label_names_map[l] for l in ordered_labels]

    # Test series for Task 7 visualization (actual vs predicted on test set)
    test_series = [
        {
            "date": dates_te[i],
            "actual": label_names_map[y_te[i]] if label_names_map else str(y_te[i]),
            "predicted": label_names_map[y_pred[i]] if label_names_map else str(y_pred[i]),
            "correct": bool(y_te[i] == y_pred[i]),
        }
        for i in range(len(dates_te))
    ]

    beats_pers = eval_out["beats_baseline"]
    model_status = "trained_and_evaluated" if beats_pers else "no_predictive_edge_over_baseline"

    limitation_note = (
        "Trained on historical equity bars using strict chronological purged splitting "
        f"(embargo={split.embargo_sessions} sessions). "
        + (
            "Model outperformed the persistence baseline on the held-out test set."
            if beats_pers
            else "No predictive edge over persistence baseline on the held-out test set."
        )
    )
    if eval_out["notes"]:
        limitation_note += " " + " ".join(eval_out["notes"])

    result = {
        "ticker": ticker,
        "period": period,
        "task_id": dataset.task_id,
        "task_name": meta["task_name"],
        "algorithm_name": algo_name,
        "baseline_algorithm": f"{base_algo_name} / Persistence",
        "model_status": model_status,
        "is_sufficient_data": True,
        "data_sufficiency_message": "Sufficient chronological data available for training, validation, and out-of-sample testing.",
        "total_observations": dataset.total_raw_observations,
        "valid_feature_samples": dataset.valid_feature_rows,
        "valid_target_samples": dataset.valid_target_rows,
        "train_sample_count": len(X_tr),
        "val_sample_count": len(X_val),
        "test_sample_count": len(X_te),
        "embargo_sessions": split.embargo_sessions,
        "forecast_horizon": dataset.horizon,
        "prediction_timestamp": dataset.latest_date,
        "input_features": dataset.feature_names,
        "target_description": meta["target_description"],
        "prediction": pred_display,
        "prediction_probabilities": latest_probs,
        "current_observed_state": curr_display,
        "evaluation_metrics": eval_out["metrics"],
        "baseline_comparison": {
            "persistence_baseline": eval_out["baseline_metrics"],
            "ml_baseline_algorithm": base_algo_name,
            "ml_baseline_metrics": base_ml_eval["metrics"],
            "beats_persistence_baseline": beats_pers,
        },
        "confusion_matrix": cm_obj,
        "feature_importance": importances,
        "test_series": test_series[-60:],  # Last 60 test sessions for chart display
        "beats_baseline": beats_pers,
        "limitation_note": limitation_note,
    }

    if use_cache:
        save_model_artifact(cache_key, result)
    return result


def _run_regression_task(
    ticker: str,
    period: str,
    dataset: TaskDataset,
    meta: Dict[str, Any],
    use_cache: bool = True,
) -> Dict[str, Any]:
    split = purged_chronological_split(len(dataset.X), horizon=dataset.horizon)
    sufficient, reason = check_data_sufficiency(
        dataset.y,
        split,
        is_classification=False,
        min_train_samples=60,
        min_val_samples=12,
        min_test_samples=12,
    )
    if not sufficient or dataset.latest_X is None:
        return _build_insufficient_result(
            ticker, period, dataset, meta,
            reason or "Insufficient valid latest features to generate volatility forecast.",
        )

    cache_key = f"{ticker}:{period}:{dataset.task_id}:{dataset.latest_date}:{len(dataset.X)}"
    if use_cache:
        cached = load_model_artifact(cache_key)
        if cached is not None:
            return cached

    X_tr, y_tr = dataset.X[split.train_idx], dataset.y[split.train_idx]
    X_val, y_val = dataset.X[split.val_idx], dataset.y[split.val_idx]
    X_te, y_te = dataset.X[split.test_idx], dataset.y[split.test_idx]
    base_te = dataset.baseline_preds[split.test_idx]
    dates_te = [dataset.dates[i] for i in split.test_idx]

    model, algo_name, importances = train_and_select_regressor(
        meta["primary_algo"], X_tr, y_tr, X_val, y_val, dataset.feature_names
    )
    base_model, base_algo_name, _ = train_and_select_regressor(
        meta["baseline_algo"], X_tr, y_tr, X_val, y_val, dataset.feature_names
    )

    y_pred = model.predict(X_te)
    base_ml_pred = base_model.predict(X_te)

    eval_out = evaluate_regression(y_te, y_pred, base_te)
    base_ml_eval = evaluate_regression(y_te, base_ml_pred, base_te)

    latest_forecast = round(float(max(0.0, model.predict(dataset.latest_X)[0])), 2)
    beats_pers = eval_out["beats_baseline"]

    test_series = [
        {
            "date": dates_te[i],
            "actual": round(float(y_te[i]), 2),
            "predicted": round(float(max(0.0, y_pred[i])), 2),
            "baseline": round(float(base_te[i]), 2),
        }
        for i in range(len(dates_te))
    ]

    result = {
        "ticker": ticker,
        "period": period,
        "task_id": dataset.task_id,
        "task_name": meta["task_name"],
        "algorithm_name": algo_name,
        "baseline_algorithm": f"{base_algo_name} / Persistence",
        "model_status": "trained_and_evaluated" if beats_pers else "no_predictive_edge_over_baseline",
        "is_sufficient_data": True,
        "data_sufficiency_message": "Sufficient chronological volatility observations available for training and out-of-sample evaluation.",
        "total_observations": dataset.total_raw_observations,
        "valid_feature_samples": dataset.valid_feature_rows,
        "valid_target_samples": dataset.valid_target_rows,
        "train_sample_count": len(X_tr),
        "val_sample_count": len(X_val),
        "test_sample_count": len(X_te),
        "embargo_sessions": split.embargo_sessions,
        "forecast_horizon": dataset.horizon,
        "prediction_timestamp": dataset.latest_date,
        "input_features": dataset.feature_names,
        "target_description": meta["target_description"],
        "prediction": latest_forecast,
        "prediction_probabilities": None,
        "current_observed_state": round(float(dataset.latest_current_value), 2) if dataset.latest_current_value is not None else None,
        "evaluation_metrics": eval_out["metrics"],
        "baseline_comparison": {
            "persistence_baseline": eval_out["baseline_metrics"],
            "ml_baseline_algorithm": base_algo_name,
            "ml_baseline_metrics": base_ml_eval["metrics"],
            "beats_persistence_baseline": beats_pers,
        },
        "confusion_matrix": None,  # Regression task: no confusion matrix
        "feature_importance": importances,
        "test_series": test_series[-60:],
        "beats_baseline": beats_pers,
        "limitation_note": (
            f"Continuous volatility regression evaluated with embargo={split.embargo_sessions} sessions using unbridged log returns. "
            + (
                "Outperformed persistence baseline on test RMSE."
                if beats_pers
                else "No predictive edge over persistence baseline on test RMSE."
            )
        ),
    }

    if use_cache:
        save_model_artifact(cache_key, result)
    return result


def run_ml_task(
    task_key: str,
    ticker: str,
    period: str,
    historical_data: HistoricalDataResponse,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    Runs a single ML task (task1_trend .. task6_volatility).
    """
    builders = {
        "task1_trend": build_task1_trend_dataset,
        "task2_sma": build_task2_sma_dataset,
        "task3_ema": build_task3_ema_dataset,
        "task4_rsi": build_task4_rsi_dataset,
        "task5_macd": build_task5_macd_dataset,
        "task6_volatility": build_task6_volatility_dataset,
    }
    if task_key not in builders:
        raise ValueError(f"Unknown ML task key: {task_key}")

    dataset = builders[task_key](historical_data)
    meta = TASK_METADATA[task_key]

    if meta["is_classification"]:
        return _run_classification_task(ticker, period, dataset, meta, use_cache=use_cache)
    return _run_regression_task(ticker, period, dataset, meta, use_cache=use_cache)


def run_ml_conditions_task(
    ticker: str,
    period: str,
    historical_data: HistoricalDataResponse,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    Runs independent binary RandomForestClassifiers for supported Task 8 predefined conditions
    to predict whether each condition will hold after 5 trading sessions.
    """
    cond_datasets = build_task8_conditions_datasets(historical_data, horizon=5)
    condition_names = {
        "price_above_sma": "Price Above SMA (20)",
        "price_above_ema": "Price Above EMA (20)",
        "macd_positive_histogram": "Positive MACD Histogram",
        "rsi_oversold": "RSI Oversold (<= 30)",
        "rsi_overbought": "RSI Overbought (>= 70)",
        "volatility_high": "High Volatility (30% - 50%)",
        "upward_trend": "Upward Price Trend (10d >= +2%)",
    }

    results: List[Dict[str, Any]] = []
    trained_count = 0
    edge_count = 0

    for cond_id, ds in cond_datasets.items():
        meta = {
            "task_name": condition_names.get(cond_id, cond_id),
            "primary_algo": "random_forest_classifier",
            "primary_label": "RandomForestClassifier",
            "baseline_algo": "logistic_regression",
            "baseline_label": "Persistence Baseline",
            "is_classification": True,
            "labels": [0, 1],
            "label_names": {0: "Not Detected", 1: "Detected"},
            "target_description": f"Whether '{condition_names.get(cond_id, cond_id)}' holds after 5 trading sessions",
            "use_perm": False,
        }
        res = _run_classification_task(ticker, period, ds, meta, use_cache=use_cache)
        res["condition_id"] = cond_id
        res["condition_name"] = condition_names.get(cond_id, cond_id)
        if res["is_sufficient_data"]:
            trained_count += 1
        if res.get("beats_baseline"):
            edge_count += 1
        results.append(res)

    return {
        "ticker": ticker,
        "period": period,
        "task_id": "task8_conditions",
        "task_name": "Identification of Predefined Technical Conditions (5-Session ML Outlook)",
        "algorithm_name": "RandomForestClassifier (Independent Binary Models)",
        "baseline_algorithm": "Persistence Model",
        "forecast_horizon": 5,
        "trained_conditions_count": trained_count,
        "edge_over_persistence_count": edge_count,
        "total_supported_conditions": len(results),
        "conditions": results,
        "disclaimer": (
            "ML condition forecasts evaluate historical feature patterns against 5-session future condition states "
            "using chronological purged splits. Conditions that do not outperform the persistence baseline are "
            "explicitly marked 'No predictive edge over persistence'."
        ),
    }


def run_ml_summary(
    ticker: str,
    period: str,
    historical_data: HistoricalDataResponse,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    Executes all applicable ML tasks (Tasks 1–6 and Task 8) for unified dashboard rendering.
    """
    return {
        "ticker": ticker,
        "period": period,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tasks": {
            "trend": run_ml_task("task1_trend", ticker, period, historical_data, use_cache=use_cache),
            "sma": run_ml_task("task2_sma", ticker, period, historical_data, use_cache=use_cache),
            "ema": run_ml_task("task3_ema", ticker, period, historical_data, use_cache=use_cache),
            "rsi": run_ml_task("task4_rsi", ticker, period, historical_data, use_cache=use_cache),
            "macd": run_ml_task("task5_macd", ticker, period, historical_data, use_cache=use_cache),
            "volatility": run_ml_task("task6_volatility", ticker, period, historical_data, use_cache=use_cache),
        },
        "conditions": run_ml_conditions_task(ticker, period, historical_data, use_cache=use_cache),
        "visualization_note": "Task 7 visualizes actual deterministic series alongside these out-of-sample ML outputs without an independent ML model.",
    }


def run_ml_price_forecast(
    ticker: str,
    period: str,
    historical_data: HistoricalDataResponse,
    use_cache: bool = True,
) -> Dict[str, Any]:
    """
    Forecasts +5, +10, +20, and +30 trading session closing prices using RandomForestRegressor
    on causal features with chronological purged validation/testing.
    """
    from datetime import timedelta, date as dt_date
    from app.agents.technical_analysis.ml_features import build_price_forecast_dataset

    horizons = (5, 10, 20, 30)
    candles = sorted(historical_data.candles or [], key=lambda c: str(c.date))
    actual_series = [
        {"date": str(c.date), "close": round(float(c.close), 2)}
        for c in candles[-60:]
        if c.close is not None and c.close > 0
    ]

    if not actual_series:
        return {
            "ticker": ticker,
            "period": period,
            "algorithm_name": "RandomForestRegressor",
            "baseline_algorithm": "Random Walk Persistence (0% return)",
            "model_status": "insufficient_data",
            "is_sufficient_data": False,
            "message": "No valid historical closing prices available.",
            "latest_date": None,
            "latest_close": None,
            "actual_series": [],
            "forecast_points": [],
            "evaluations": {},
        }

    latest_close = float(actual_series[-1]["close"])
    latest_date_str = actual_series[-1]["date"]

    try:
        base_dt = dt_date.fromisoformat(latest_date_str[:10])
    except Exception:
        base_dt = dt_date.today()

    def _add_trading_days(d: dt_date, days: int) -> str:
        cur = d
        added = 0
        while added < days:
            cur += timedelta(days=1)
            if cur.weekday() < 5:
                added += 1
        return cur.isoformat()

    forecast_points: List[Dict[str, Any]] = []
    evaluations: Dict[str, Any] = {}
    insufficient_reasons: List[str] = []
    any_beats_baseline = False

    for h in horizons:
        ds = build_price_forecast_dataset(historical_data, horizon=h)
        split = purged_chronological_split(len(ds.X), horizon=h)
        suf, reason = check_data_sufficiency(ds.y, split, is_classification=False)

        if not suf or ds.latest_X is None:
            insufficient_reasons.append(f"+{h}d: {reason}")
            evaluations[str(h)] = {"status": "insufficient_data", "message": reason}
            continue

        X_tr, y_tr = ds.X[split.train_idx], ds.y[split.train_idx]
        X_val, y_val = ds.X[split.val_idx], ds.y[split.val_idx]
        X_te, y_te = ds.X[split.test_idx], ds.y[split.test_idx]
        base_te = ds.baseline_preds[split.test_idx]

        model, algo_name, _ = train_and_select_regressor(
            "random_forest_regressor", X_tr, y_tr, X_val, y_val, ds.feature_names
        )
        y_pred = model.predict(X_te)
        eval_out = evaluate_regression(y_te, y_pred, base_te)
        pred_ret = float(model.predict(ds.latest_X)[0])
        pred_price = round(latest_close * float(np.exp(pred_ret)), 2)

        # Statistically derived uncertainty band from RandomForestRegressor tree ensemble (25th-75th pct)
        band_low = None
        band_high = None
        if hasattr(model, "estimators_") and len(model.estimators_) >= 10:
            tree_rets = np.array([float(est.predict(ds.latest_X)[0]) for est in model.estimators_])
            q25, q75 = np.percentile(tree_rets, [25, 75])
            band_low = round(latest_close * float(np.exp(q25)), 2)
            band_high = round(latest_close * float(np.exp(q75)), 2)

        if eval_out["beats_baseline"]:
            any_beats_baseline = True

        evaluations[str(h)] = {
            "status": "trained_and_evaluated",
            "algorithm_name": algo_name,
            "predicted_price": pred_price,
            "predicted_return_pct": round(pred_ret * 100.0, 2),
            "metrics": eval_out["metrics"],
            "baseline_metrics": eval_out["baseline_metrics"],
            "beats_baseline": eval_out["beats_baseline"],
            "train_count": len(X_tr),
            "test_count": len(X_te),
        }
        forecast_points.append({
            "horizon": h,
            "date": _add_trading_days(base_dt, h),
            "predicted_close": pred_price,
            "predicted_return_pct": round(pred_ret * 100.0, 2),
            "band_low": band_low,
            "band_high": band_high,
        })

    if not forecast_points:
        return {
            "ticker": ticker,
            "period": period,
            "algorithm_name": "RandomForestRegressor",
            "baseline_algorithm": "Random Walk Persistence (0% return)",
            "model_status": "insufficient_data",
            "is_sufficient_data": False,
            "message": "; ".join(insufficient_reasons) or "Insufficient data for price forecasting.",
            "latest_date": latest_date_str,
            "latest_close": round(latest_close, 2),
            "actual_series": actual_series,
            "forecast_points": [],
            "evaluations": evaluations,
        }

    return {
        "ticker": ticker,
        "period": period,
        "algorithm_name": "RandomForestRegressor",
        "baseline_algorithm": "Random Walk Persistence (0% return)",
        "model_status": "trained_and_evaluated" if any_beats_baseline else "no_predictive_edge_over_baseline",
        "is_sufficient_data": True,
        "message": "ML forecasts are experimental estimates, not guaranteed future prices or investment advice.",
        "latest_date": latest_date_str,
        "latest_close": round(latest_close, 2),
        "actual_series": actual_series,
        "forecast_points": forecast_points,
        "evaluations": evaluations,
        "evaluation_5d": evaluations.get("5"),
        "evaluation_10d": evaluations.get("10"),
    }
