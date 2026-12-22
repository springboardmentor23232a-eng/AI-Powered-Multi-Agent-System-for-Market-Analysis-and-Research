
"""
MarketMind AI - Volatility Forecast Model Validation

Evaluates the saved model across:
1. NSE and US markets.
2. Individual stocks.
3. High-volatility observations.
4. Historical-volatility baseline comparison.

Does not retrain or overwrite the model.
"""

from pathlib import Path

import joblib
import numpy as np
import pandas as pd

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

MODEL_FILE = (
    BASE_DIR
    / "models"
    / "volatility_forecast_model.joblib"
)

FORECAST_HORIZON = 20

TEST_SIZE = 0.20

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
# METRICS
# ==================================================

def calculate_metrics(y_true, predictions):

    y_true = np.asarray(y_true)

    predictions = np.asarray(predictions)

    return {
        "observations": len(y_true),

        "MAE_percent": (
            mean_absolute_error(
                y_true,
                predictions
            ) * 100
        ),

        "RMSE_percent": (
            np.sqrt(
                mean_squared_error(
                    y_true,
                    predictions
                )
            ) * 100
        ),

        "R2": r2_score(
            y_true,
            predictions
        ) if len(y_true) > 1 else np.nan,

        "Bias_percent": (
            np.mean(predictions - y_true) * 100
        )
    }


# ==================================================
# LOAD DATA AND MODEL
# ==================================================

def load_resources():

    print("=" * 65)

    print("MARKETMIND AI - VOLATILITY MODEL VALIDATION")

    print("=" * 65)

    if not DATASET_FILE.exists():

        raise FileNotFoundError(DATASET_FILE)

    if not MODEL_FILE.exists():

        raise FileNotFoundError(MODEL_FILE)

    df = pd.read_csv(DATASET_FILE)

    model = joblib.load(MODEL_FILE)

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    required_columns = (
        ["date", "ticker", "market"]
        + FEATURE_COLUMNS
        + [TARGET_COLUMN]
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

    df = df.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    print("\nDataset records:", len(df))

    print("Stocks:", df["ticker"].nunique())

    return df, model


# ==================================================
# RECREATE THE ORIGINAL CHRONOLOGICAL SPLIT
# ==================================================

def get_test_dataset(df):

    unique_dates = np.sort(
        df["date"].unique()
    )

    split_index = int(
        len(unique_dates) * (1 - TEST_SIZE)
    )

    test_start_date = pd.Timestamp(
        unique_dates[split_index]
    )

    test_df = df[
        df["date"] >= test_start_date
    ].copy()

    train_first_indices = {}

    indexed_df = df.copy()

    indexed_df["_ticker_row_index"] = (
        indexed_df.groupby("ticker").cumcount()
    )

    test_first_indices = (
        indexed_df[
            indexed_df["date"] >= test_start_date
        ]
        .groupby("ticker")["_ticker_row_index"]
        .min()
    )

    train_first_indices = (
        indexed_df["ticker"]
        .map(test_first_indices)
    )

    train_df = indexed_df[
        (indexed_df["date"] < test_start_date)
        &
        (
            indexed_df["_ticker_row_index"]
            <= train_first_indices - FORECAST_HORIZON - 1
        )
    ].copy()

    print("\nChronological test period:")

    print(
        test_df["date"].min().date(),
        "to",
        test_df["date"].max().date()
    )

    print("Training records:", len(train_df))

    print("Testing records:", len(test_df))

    return test_df


# ==================================================
# GENERATE TEST PREDICTIONS
# ==================================================

def generate_predictions(test_df, model):

    X_test = test_df[FEATURE_COLUMNS]

    predictions = model.predict(X_test)

    # Volatility cannot be negative.
    predictions = np.maximum(
        predictions,
        0
    )

    results = test_df.copy()

    results["actual_volatility"] = (
        results[TARGET_COLUMN]
    )

    results["predicted_volatility"] = predictions

    results["baseline_volatility"] = (
        results["volatility_20d"]
    )

    results["absolute_error"] = (
        results["predicted_volatility"]
        - results["actual_volatility"]
    ).abs()

    results["baseline_absolute_error"] = (
        results["baseline_volatility"]
        - results["actual_volatility"]
    ).abs()

    return results


# ==================================================
# MARKET-LEVEL VALIDATION
# ==================================================

def evaluate_markets(results):

    print("\n" + "=" * 65)

    print("MARKET-LEVEL PERFORMANCE")

    print("=" * 65)

    for market, group in results.groupby("market"):

        print(f"\nMARKET: {market}")

        model_metrics = calculate_metrics(
            group["actual_volatility"],
            group["predicted_volatility"]
        )

        baseline_metrics = calculate_metrics(
            group["actual_volatility"],
            group["baseline_volatility"]
        )

        print("Observations:", model_metrics["observations"])

        print(
            "Model MAE:",
            round(model_metrics["MAE_percent"], 3), "%"
        )

        print(
            "Baseline MAE:",
            round(baseline_metrics["MAE_percent"], 3), "%"
        )

        print(
            "Model RMSE:",
            round(model_metrics["RMSE_percent"], 3), "%"
        )

        print(
            "Model R2:",
            round(model_metrics["R2"], 4)
        )

        print(
            "Model bias:",
            round(model_metrics["Bias_percent"], 3), "%"
        )


# ==================================================
# INDIVIDUAL STOCK VALIDATION
# ==================================================

def evaluate_stocks(results):

    print("\n" + "=" * 65)

    print("INDIVIDUAL STOCK PERFORMANCE")

    print("=" * 65)

    stock_results = []

    for ticker, group in results.groupby("ticker"):

        if len(group) < 20:

            continue

        model_metrics = calculate_metrics(
            group["actual_volatility"],
            group["predicted_volatility"]
        )

        baseline_metrics = calculate_metrics(
            group["actual_volatility"],
            group["baseline_volatility"]
        )

        stock_results.append({

            "ticker": ticker,

            "market": group["market"].iloc[0],

            "observations": len(group),

            "model_mae_percent": model_metrics["MAE_percent"],

            "baseline_mae_percent": baseline_metrics["MAE_percent"],

            "model_r2": model_metrics["R2"],

            "beats_baseline": (
                model_metrics["MAE_percent"]
                < baseline_metrics["MAE_percent"]
            )

        })

    stock_df = pd.DataFrame(stock_results)

    if stock_df.empty:

        print("No stocks have sufficient test observations.")

        return

    print("\nBest 10 stocks by model MAE:")

    print(
        stock_df.sort_values(
            "model_mae_percent"
        ).head(10).round(3).to_string(index=False)
    )

    print("\nWorst 10 stocks by model MAE:")

    print(
        stock_df.sort_values(
            "model_mae_percent",
            ascending=False
        ).head(10).round(3).to_string(index=False)
    )

    print("\nStock-level summary:")

    print(
        "Stocks evaluated:",
        len(stock_df)
    )

    print(
        "Stocks beating baseline:",
        int(stock_df["beats_baseline"].sum())
    )

    print(
        "Percentage beating baseline:",
        round(
            stock_df["beats_baseline"].mean() * 100,
            2
        ),
        "%"
    )

    return stock_df


# ==================================================
# HIGH-VOLATILITY VALIDATION
# ==================================================

def evaluate_high_volatility(results):

    print("\n" + "=" * 65)

    print("HIGH-VOLATILITY PERFORMANCE")

    print("=" * 65)

    threshold = results[
        "actual_volatility"
    ].quantile(0.90)

    high_volatility_df = results[
        results["actual_volatility"] >= threshold
    ].copy()

    if high_volatility_df.empty:

        print("No high-volatility observations found.")

        return

    model_metrics = calculate_metrics(
        high_volatility_df["actual_volatility"],
        high_volatility_df["predicted_volatility"]
    )

    baseline_metrics = calculate_metrics(
        high_volatility_df["actual_volatility"],
        high_volatility_df["baseline_volatility"]
    )

    print(
        "90th percentile threshold:",
        round(threshold * 100, 2),
        "%"
    )

    print(
        "High-volatility observations:",
        len(high_volatility_df)
    )

    print(
        "Model MAE:",
        round(model_metrics["MAE_percent"], 3),
        "%"
    )

    print(
        "Baseline MAE:",
        round(baseline_metrics["MAE_percent"], 3),
        "%"
    )

    print(
        "Model RMSE:",
        round(model_metrics["RMSE_percent"], 3),
        "%"
    )

    print(
        "Average actual volatility:",
        round(
            high_volatility_df["actual_volatility"].mean() * 100,
            3
        ),
        "%"
    )

    print(
        "Average predicted volatility:",
        round(
            high_volatility_df["predicted_volatility"].mean() * 100,
            3
        ),
        "%"
    )

    print(
        "Average underprediction:",
        round(
            (
                high_volatility_df["actual_volatility"]
                - high_volatility_df["predicted_volatility"]
            ).mean() * 100,
            3
        ),
        "percentage points"
    )


# ==================================================
# SAVE VALIDATION RESULTS
# ==================================================

def save_results(results, stock_results):

    output_file = (
        BASE_DIR
        / "datasets"
        / "volatility_validation_predictions.csv"
    )

    results.to_csv(
        output_file,
        index=False
    )

    print("\nSaved observation-level predictions:")

    print(output_file)

    if stock_results is not None:

        stock_output = (
            BASE_DIR
            / "datasets"
            / "volatility_stock_validation_summary.csv"
        )

        stock_results.to_csv(
            stock_output,
            index=False
        )

        print("\nSaved stock-level validation summary:")

        print(stock_output)


# ==================================================
# MAIN
# ==================================================

def main():

    df, model = load_resources()

    test_df = get_test_dataset(df)

    results = generate_predictions(
        test_df,
        model
    )

    evaluate_markets(results)

    stock_results = evaluate_stocks(results)

    evaluate_high_volatility(results)

    save_results(
        results,
        stock_results
    )

    print("\n" + "=" * 65)

    print("VOLATILITY MODEL VALIDATION COMPLETED")

    print("=" * 65)


if __name__ == "__main__":

    main()
