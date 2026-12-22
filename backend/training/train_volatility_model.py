
"""
MarketMind AI - Volatility Forecast Model Training

Trains and compares:
1. Random Forest Regressor
2. HistGradientBoosting Regressor

Uses a chronological train/test split with a 20-session
purge per ticker to prevent overlapping target windows.

The existing ML risk classifier is not modified.
"""

from pathlib import Path
import json

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import (
    RandomForestRegressor,
    HistGradientBoostingRegressor
)

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_FILE = (
    BASE_DIR
    / "datasets"
    / "volatility_training_features.csv"
)

MODEL_DIR = BASE_DIR / "models"

MODEL_FILE = (
    MODEL_DIR
    / "volatility_forecast_model.joblib"
)

METADATA_FILE = (
    MODEL_DIR
    / "volatility_forecast_metadata.json"
)

FORECAST_HORIZON = 20

TEST_SIZE = 0.20

RANDOM_STATE = 42


# ==================================================
# FEATURES AND TARGET
# ==================================================

FEATURE_COLUMNS = [
    "daily_return",
    "return_5d",
    "return_20d",
    "volatility_20d",
    "volatility_60d",
    "rsi_14",
    "sma_20_ratio",
    "sma_50_ratio",
    "volume_ratio_20d",
    "historical_drawdown_63d"
]

TARGET_COLUMN = "future_volatility_20d"


# ==================================================
# METRIC CALCULATION
# ==================================================

def calculate_metrics(y_true, predictions):

    mae = mean_absolute_error(
        y_true,
        predictions
    )

    rmse = np.sqrt(
        mean_squared_error(
            y_true,
            predictions
        )
    )

    r2 = r2_score(
        y_true,
        predictions
    )

    return {
        "MAE_percent": float(mae * 100),
        "RMSE_percent": float(rmse * 100),
        "R2": float(r2)
    }


# ==================================================
# LOAD AND VALIDATE DATASET
# ==================================================

def load_dataset():

    print("\nLoading volatility training dataset...")

    if not DATASET_FILE.exists():

        raise FileNotFoundError(
            f"Dataset not found: {DATASET_FILE}"
        )

    df = pd.read_csv(DATASET_FILE)

    required_columns = (
        ["date", "ticker"]
        + FEATURE_COLUMNS
        + [TARGET_COLUMN]
    )

    missing = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing:

        raise ValueError(
            f"Missing columns: {missing}"
        )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    df = df.dropna(
        subset=required_columns
    ).copy()

    df = df.replace(
        [np.inf, -np.inf],
        np.nan
    ).dropna(
        subset=FEATURE_COLUMNS + [TARGET_COLUMN]
    )

    if (df[TARGET_COLUMN] < 0).any():

        raise ValueError(
            "Negative volatility targets detected."
        )

    if (df["volatility_20d"] < 0).any():

        raise ValueError(
            "Negative historical volatility detected."
        )

    df = df.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    print("Dataset records:", len(df))

    print("Unique stocks:", df["ticker"].nunique())

    print(
        "Date range:",
        df["date"].min().date(),
        "to",
        df["date"].max().date()
    )

    return df


# ==================================================
# CHRONOLOGICAL SPLIT WITH PER-STOCK PURGE
# ==================================================

def chronological_split(df):

    print("\nPreparing chronological train/test split...")

    unique_dates = np.sort(
        df["date"].unique()
    )

    split_index = int(
        len(unique_dates) * (1 - TEST_SIZE)
    )

    if split_index <= FORECAST_HORIZON + 1:

        raise ValueError(
            "Insufficient dates for the requested split."
        )

    test_start_date = pd.Timestamp(
        unique_dates[split_index]
    )

    df = df.copy()

    # Each stock receives its own chronological row index.
    # This allows the purge to respect its actual trading sessions.
    df["_ticker_row_index"] = (
        df.groupby("ticker").cumcount()
    )

    test_mask = (
        df["date"] >= test_start_date
    )

    test_first_indices = (
        df.loc[test_mask]
        .groupby("ticker")["_ticker_row_index"]
        .min()
    )

    # For each stock, training target windows must end
    # before that stock's first test observation.
    first_test_index = (
        df["ticker"]
        .map(test_first_indices)
    )

    train_mask = (
        (df["date"] < test_start_date)
        &
        (
            df["_ticker_row_index"]
            <= first_test_index - FORECAST_HORIZON - 1
        )
    )

    train_df = df.loc[train_mask].copy()

    test_df = df.loc[test_mask].copy()

    if train_df.empty or test_df.empty:

        raise ValueError(
            "Chronological split produced an empty dataset."
        )

    train_df = train_df.drop(
        columns=["_ticker_row_index"]
    )

    test_df = test_df.drop(
        columns=["_ticker_row_index"]
    )

    print("\nSplit summary")

    print("Training records:", len(train_df))

    print("Testing records:", len(test_df))

    print(
        "Training date range:",
        train_df["date"].min().date(),
        "to",
        train_df["date"].max().date()
    )

    print(
        "Testing date range:",
        test_df["date"].min().date(),
        "to",
        test_df["date"].max().date()
    )

    print("Test begins:", test_start_date.date())

    print(
        "Purged overlapping target windows:",
        len(df) - len(train_df) - len(test_df)
    )

    return train_df, test_df


# ==================================================
# MODEL DEFINITIONS
# ==================================================

def create_models():

    models = {

        "RandomForest": RandomForestRegressor(
            n_estimators=150,
            max_depth=14,
            min_samples_leaf=5,
            max_features=0.8,
            n_jobs=-1,
            random_state=RANDOM_STATE
        ),

        "HistGradientBoosting": HistGradientBoostingRegressor(
            max_iter=200,
            learning_rate=0.08,
            max_leaf_nodes=31,
            l2_regularization=1.0,
            random_state=RANDOM_STATE
        )

    }

    return models


# ==================================================
# MODEL TRAINING AND EVALUATION
# ==================================================

def train_and_evaluate(train_df, test_df):

    X_train = train_df[FEATURE_COLUMNS]

    y_train = train_df[TARGET_COLUMN]

    X_test = test_df[FEATURE_COLUMNS]

    y_test = test_df[TARGET_COLUMN]

    results = {}

    trained_models = {}

    print("\nTraining regression models...")

    models = create_models()

    for name, model in models.items():

        print("\n" + "=" * 60)

        print("Training:", name)

        print("=" * 60)

        model.fit(
            X_train,
            y_train
        )

        predictions = model.predict(
            X_test
        )

        # Volatility cannot be negative.
        predictions = np.maximum(
            predictions,
            0
        )

        metrics = calculate_metrics(
            y_test,
            predictions
        )

        results[name] = metrics

        trained_models[name] = model

        print("MAE:", round(metrics["MAE_percent"], 4), "%")

        print("RMSE:", round(metrics["RMSE_percent"], 4), "%")

        print("R2:", round(metrics["R2"], 4))

    # --------------------------------------------------
    # NAIVE BASELINE
    # --------------------------------------------------

    print("\n" + "=" * 60)

    print("Evaluating historical-volatility baseline")

    print("=" * 60)

    baseline_predictions = np.maximum(
        X_test["volatility_20d"].to_numpy(),
        0
    )

    baseline_metrics = calculate_metrics(
        y_test,
        baseline_predictions
    )

    results["HistoricalVolatilityBaseline"] = (
        baseline_metrics
    )

    print(
        "Baseline MAE:",
        round(baseline_metrics["MAE_percent"], 4),
        "%"
    )

    print(
        "Baseline RMSE:",
        round(baseline_metrics["RMSE_percent"], 4),
        "%"
    )

    print(
        "Baseline R2:",
        round(baseline_metrics["R2"], 4)
    )

    return results, trained_models


# ==================================================
# SELECT BEST MODEL
# ==================================================

def select_best_model(results, trained_models):

    candidate_names = [
        "RandomForest",
        "HistGradientBoosting"
    ]

    best_name = min(
        candidate_names,
        key=lambda name: results[name]["MAE_percent"]
    )

    best_model = trained_models[best_name]

    baseline_mae = results[
        "HistoricalVolatilityBaseline"
    ]["MAE_percent"]

    best_mae = results[best_name]["MAE_percent"]

    baseline_improved = (
        best_mae < baseline_mae
    )

    print("\n" + "=" * 60)

    print("MODEL SELECTION")

    print("=" * 60)

    print("Best regression model:", best_name)

    print("Best model MAE:", round(best_mae, 4), "%")

    print("Baseline MAE:", round(baseline_mae, 4), "%")

    print(
        "Improvement over baseline:",
        round(
            baseline_mae - best_mae,
            4
        ),
        "percentage points"
    )

    print(
        "Beats baseline:",
        baseline_improved
    )

    return best_name, best_model, baseline_improved


# ==================================================
# SAVE MODEL AND METADATA
# ==================================================

def save_model(
    model,
    model_name,
    results,
    train_df,
    test_df,
    baseline_improved
):

    MODEL_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    joblib.dump(
        model,
        MODEL_FILE
    )

    metadata = {

        "model_name": model_name,

        "model_type": "Regression",

        "target": TARGET_COLUMN,

        "forecast_horizon_trading_sessions": FORECAST_HORIZON,

        "target_unit": "decimal_annualized_volatility",

        "display_unit": "percentage",

        "feature_columns": FEATURE_COLUMNS,

        "training_records": int(len(train_df)),

        "testing_records": int(len(test_df)),

        "training_start_date": str(
            train_df["date"].min().date()
        ),

        "training_end_date": str(
            train_df["date"].max().date()
        ),

        "testing_start_date": str(
            test_df["date"].min().date()
        ),

        "testing_end_date": str(
            test_df["date"].max().date()
        ),

        "metrics": results,

        "beats_historical_baseline": baseline_improved,

        "deployment_ready": False,

        "note": (
            "Experimental model. Further validation is required "
            "before production deployment. Predictions are "
            "annualized realized-volatility estimates, not "
            "guaranteed future outcomes."
        )

    }

    with open(
        METADATA_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            metadata,
            file,
            indent=4
        )

    print("\nSaved model:", MODEL_FILE)

    print("Saved metadata:", METADATA_FILE)


# ==================================================
# MAIN
# ==================================================

def main():

    print("=" * 65)

    print("MARKETMIND AI - VOLATILITY MODEL TRAINING")

    print("=" * 65)

    df = load_dataset()

    train_df, test_df = chronological_split(df)

    results, trained_models = train_and_evaluate(
        train_df,
        test_df
    )

    best_name, best_model, baseline_improved = (
        select_best_model(
            results,
            trained_models
        )
    )

    save_model(
        best_model,
        best_name,
        results,
        train_df,
        test_df,
        baseline_improved
    )

    print("\n" + "=" * 65)

    print("VOLATILITY MODEL TRAINING COMPLETED")

    print("=" * 65)

    print(
        "\nImportant: deployment_ready remains False "
        "until additional validation is completed."
    )


if __name__ == "__main__":

    main()
