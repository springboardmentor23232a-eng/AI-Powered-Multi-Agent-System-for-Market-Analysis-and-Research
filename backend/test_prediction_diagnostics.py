
import numpy as np
import pandas as pd

from services.stock_data_service import collect_stock_data
from services.stock_prediction_service import (
    prepare_prediction_data,
    get_feature_columns,
    evaluate_prediction_model
)


# =========================================================
# CONFIGURATION
# =========================================================

STOCKS = [
    ("RELIANCE", "NSI"),
    ("TCS", "NSI"),
    ("INFY", "NSI"),
    ("HDFCBANK", "NSI"),
    ("ITC", "NSI"),
]

HISTORICAL_PERIOD = "5y"
CORRELATION_THRESHOLD = 0.95


# =========================================================
# DIAGNOSTIC FUNCTIONS
# =========================================================

def print_section(title):
    print("\n" + "=" * 85)
    print(title)
    print("=" * 85)


def analyze_target(df):
    """Analyze the distribution of 21-day future returns."""

    target = df["future_return_21d"].dropna()

    print_section("FUTURE RETURN TARGET ANALYSIS")

    print(f"Usable target observations: {len(target)}")
    print(f"Mean return: {target.mean() * 100:.3f}%")
    print(f"Median return: {target.median() * 100:.3f}%")
    print(f"Standard deviation: {target.std() * 100:.3f}%")
    print(f"Minimum return: {target.min() * 100:.3f}%")
    print(f"Maximum return: {target.max() * 100:.3f}%")

    print("\nReturn distribution:")

    print(
        target.describe(
            percentiles=[0.05, 0.25, 0.75, 0.95]
        ).to_string()
    )

    positive = (target > 0).mean() * 100
    negative = (target < 0).mean() * 100
    unchanged = (target == 0).mean() * 100

    print(f"\nPositive returns: {positive:.2f}%")
    print(f"Negative returns: {negative:.2f}%")
    print(f"Zero returns: {unchanged:.2f}%")


def analyze_missing_values(df, feature_columns):
    """Identify missing values in model features."""

    print_section("FEATURE MISSING-VALUE ANALYSIS")

    missing = df[feature_columns].isna().mean() * 100

    report = pd.DataFrame({
        "missing_percentage": missing,
        "missing_count": df[feature_columns].isna().sum()
    })

    report = report.sort_values(
        "missing_percentage",
        ascending=False
    )

    print(report.to_string())

    print(
        "\nFeatures with more than 50% missing values:",
        int((missing > 50).sum())
    )


def analyze_correlations(df, feature_columns):
    """Identify highly correlated feature pairs."""

    print_section("HIGHLY CORRELATED FEATURE ANALYSIS")

    features = df[feature_columns].copy()

    features = features.replace(
        [np.inf, -np.inf],
        np.nan
    )

    # Exclude features that have no usable variation.
    features = features.loc[
        :,
        features.nunique(dropna=True) > 1
    ]

    correlation = features.corr(
        method="spearman"
    ).abs()

    upper_triangle = correlation.where(
        np.triu(
            np.ones(correlation.shape),
            k=1
        ).astype(bool)
    )

    pairs = (
        upper_triangle
        .stack()
        .reset_index()
    )

    if pairs.empty:
        print("No usable feature pairs found.")
        return

    pairs.columns = [
        "feature_1",
        "feature_2",
        "correlation"
    ]

    pairs = pairs[
        pairs["correlation"] >= CORRELATION_THRESHOLD
    ].sort_values(
        "correlation",
        ascending=False
    )

    if pairs.empty:
        print("No highly correlated pairs found.")
    else:
        print(pairs.to_string(index=False))


def analyze_feature_target_relationship(df, feature_columns):
    """Calculate individual feature-target Spearman correlations."""

    print_section("FEATURE-TARGET RELATIONSHIP ANALYSIS")

    data = df[
        feature_columns + ["future_return_21d"]
    ].copy()

    data = data.replace(
        [np.inf, -np.inf],
        np.nan
    )

    correlations = data.corr(
        method="spearman"
    )["future_return_21d"].drop(
        "future_return_21d"
    )

    correlations = correlations.dropna()

    correlations = correlations.reindex(
        correlations.abs().sort_values(
            ascending=False
        ).index
    )

    print(
        correlations.head(20).to_string()
    )

    print(
        "\nNote: These are exploratory full-history correlations, "
        "not out-of-sample feature-selection evidence."
    )


def analyze_fold_performance(df, feature_columns):
    """Inspect prediction metrics and validation configuration."""

    print_section("WALK-FORWARD MODEL PERFORMANCE")

    evaluation = evaluate_prediction_model(
        df,
        feature_columns
    )

    print("Selected model:", evaluation["selected_model"])

    print("\nModel comparison:")

    for name, metrics in evaluation["model_comparison"].items():
        print(f"\n{name}")
        print(f"MAE: {metrics['mae']:.6f}")
        print(f"RMSE: {metrics['rmse']:.6f}")
        print(
            "Directional accuracy:",
            metrics["directional_accuracy"]
        )

    print("\nBaseline comparison:")

    for name, metrics in evaluation["baseline_comparison"].items():
        print(f"\n{name}")
        print(f"MAE: {metrics['mae']:.6f}")
        print(f"RMSE: {metrics['rmse']:.6f}")

    print("\nValidation folds:", evaluation["validation_folds"])
    print("Test observations:", evaluation["test_samples"])

    return evaluation


def analyze_fold_errors(evaluation):
    """Calculate descriptive error metrics for each validation block."""

    print_section("VALIDATION FOLD ERROR ANALYSIS")

    actual = np.asarray(
        evaluation["actual_values"],
        dtype=float
    )

    predictions = np.asarray(
        evaluation["out_of_fold_predictions"],
        dtype=float
    )

    block_sizes = evaluation["validation_block_sizes"]

    if len(actual) != len(predictions):
        print("Actual and predicted observation counts differ.")
        return

    rows = []
    start = 0

    for fold_number, block_size in enumerate(
        block_sizes,
        start=1
    ):
        end = start + block_size

        fold_actual = actual[start:end]
        fold_predictions = predictions[start:end]

        mae = np.mean(
            np.abs(fold_actual - fold_predictions)
        )

        rmse = np.sqrt(
            np.mean(
                (fold_actual - fold_predictions) ** 2
            )
        )

        rows.append({
            "fold": fold_number,
            "observations": block_size,
            "mae": mae,
            "rmse": rmse
        })

        start = end

    report = pd.DataFrame(rows)

    print(report.to_string(index=False))

    print("\nImportant: Individual folds may represent different market "
          "conditions. Their errors are descriptive, not independent "
          "statistical experiments.")


# =========================================================
# MAIN DIAGNOSTIC
# =========================================================

def main():

    print_section("MARKETMIND AI - PREDICTION DIAGNOSTICS")

    for ticker, market in STOCKS:

        print_section(f"ANALYZING {ticker}")

        try:
            print("Downloading stock data...")

            stock_data = collect_stock_data(
                ticker=ticker,
                market=market,
                period=HISTORICAL_PERIOD
            )

            print("Preparing prediction features...")

            df = prepare_prediction_data(
                stock_data
            )

            feature_columns = get_feature_columns()

            print("Company:", stock_data.get("company_name"))
            print("Resolved ticker:", stock_data.get("ticker"))
            print("Historical records:", len(df))
            print("Number of features:", len(feature_columns))

            analyze_target(df)

            analyze_missing_values(
                df,
                feature_columns
            )

            analyze_correlations(
                df,
                feature_columns
            )

            analyze_feature_target_relationship(
                df,
                feature_columns
            )

            evaluation = analyze_fold_performance(
                df,
                feature_columns
            )

            analyze_fold_errors(
                evaluation
            )

        except Exception as error:

            print(
                f"\nDiagnostic failed for {ticker}: {error}"
            )

    print_section("ALL DIAGNOSTICS COMPLETED")


if __name__ == "__main__":
    main()
