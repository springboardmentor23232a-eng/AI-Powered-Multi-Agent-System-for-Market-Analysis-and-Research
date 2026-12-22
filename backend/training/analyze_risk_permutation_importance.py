
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sklearn.metrics import f1_score


# ============================================================
# MARKETMIND AI - MARKET-SPECIFIC PERMUTATION IMPORTANCE
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_PATH = BASE_DIR / "models" / "risk_random_forest.joblib"
METADATA_PATH = BASE_DIR / "models" / "risk_random_forest_metadata.json"

VALIDATION_PATH = (
    BASE_DIR / "datasets" / "risk_splits" / "risk_validation.csv"
)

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
    "historical_drawdown_63d",
]

TARGET_COLUMN = "risk_label"

MARKETS = ["NSE", "USA"]

REPEATS = 10
RANDOM_STATE = 42


def calculate_permutation_importance(model, X, y, market):

    print("\n" + "=" * 70)
    print(f"MARKET: {market}")
    print("=" * 70)

    # Baseline predictions
    baseline_predictions = model.predict(X)

    baseline_macro_f1 = f1_score(
        y,
        baseline_predictions,
        labels=["Low", "Medium", "High"],
        average="macro",
        zero_division=0
    )

    print("\nBASELINE PERFORMANCE")
    print("-" * 70)
    print(f"Records: {len(X)}")
    print(f"Macro F1: {baseline_macro_f1:.4f}")

    results = []

    rng = np.random.default_rng(RANDOM_STATE)

    # Shuffle one feature at a time
    for feature in FEATURE_COLUMNS:

        importance_scores = []

        for repeat in range(REPEATS):

            X_permuted = X.copy()

            shuffled_values = X_permuted[feature].to_numpy().copy()

            rng.shuffle(shuffled_values)

            X_permuted[feature] = shuffled_values

            predictions = model.predict(X_permuted)

            permuted_macro_f1 = f1_score(
                y,
                predictions,
                labels=["Low", "Medium", "High"],
                average="macro",
                zero_division=0
            )

            importance = baseline_macro_f1 - permuted_macro_f1

            importance_scores.append(importance)

        mean_importance = float(np.mean(importance_scores))
        std_importance = float(np.std(importance_scores))

        results.append({
            "market": market,
            "feature": feature,
            "baseline_macro_f1": baseline_macro_f1,
            "importance_mean": mean_importance,
            "importance_std": std_importance,
        })

    results_df = pd.DataFrame(results)

    results_df = results_df.sort_values(
        by="importance_mean",
        ascending=False
    )

    print("\nPERMUTATION IMPORTANCE RANKING")
    print("-" * 70)

    print(
        results_df[
            ["feature", "importance_mean", "importance_std"]
        ].to_string(
            index=False,
            formatters={
                "importance_mean": "{:.5f}".format,
                "importance_std": "{:.5f}".format,
            }
        )
    )

    print("\nTOP 5 FEATURES")
    print("-" * 70)

    for rank, (_, row) in enumerate(
        results_df.head(5).iterrows(),
        start=1
    ):
        print(
            f"{rank}. {row['feature']}: "
            f"{row['importance_mean']:.5f}"
        )

    return results_df


def main():

    print("=" * 70)
    print("MARKETMIND AI - PERMUTATION IMPORTANCE ANALYSIS")
    print("=" * 70)

    # --------------------------------------------------------
    # 1. Verify files
    # --------------------------------------------------------

    for path in [
        MODEL_PATH,
        METADATA_PATH,
        VALIDATION_PATH
    ]:

        if not path.exists():
            raise FileNotFoundError(
                f"Required file not found: {path}"
            )

    # --------------------------------------------------------
    # 2. Load model
    # --------------------------------------------------------

    print("\n1. LOADING TRAINED MODEL")
    print("-" * 70)

    model = joblib.load(MODEL_PATH)

    with open(METADATA_PATH, "r") as file:
        metadata = json.load(file)

    print("Model loaded successfully.")
    print(
        "Selected model:",
        metadata.get("selected_model", "Not specified")
    )

    # --------------------------------------------------------
    # 3. Load validation dataset
    # --------------------------------------------------------

    print("\n2. LOADING VALIDATION DATASET")
    print("-" * 70)

    df = pd.read_csv(VALIDATION_PATH)

    required_columns = (
        FEATURE_COLUMNS + [TARGET_COLUMN, "market"]
    )

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing columns: {missing_columns}"
        )

    if df[required_columns].isnull().any().any():
        raise ValueError(
            "Missing values detected in required columns."
        )

    print("Validation records:", len(df))

    # --------------------------------------------------------
    # 4. Validate feature order
    # --------------------------------------------------------

    model_features = getattr(model, "feature_names_in_", None)

    if model_features is not None:

        if list(model_features) != FEATURE_COLUMNS:
            raise ValueError(
                "Model feature order does not match "
                "the expected feature order."
            )

    # --------------------------------------------------------
    # 5. Run market-specific analysis
    # --------------------------------------------------------

    all_results = []

    print("\n3. RUNNING MARKET-SPECIFIC ANALYSIS")
    print("-" * 70)

    for market in MARKETS:

        market_df = df[
            df["market"] == market
        ].copy()

        if market_df.empty:
            print(f"No validation records for {market}.")
            continue

        X_market = market_df[FEATURE_COLUMNS].copy()
        y_market = market_df[TARGET_COLUMN].copy()

        market_results = calculate_permutation_importance(
            model,
            X_market,
            y_market,
            market
        )

        all_results.append(market_results)

    # --------------------------------------------------------
    # 6. Compare both markets
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("NSE VS USA PERMUTATION IMPORTANCE COMPARISON")
    print("=" * 70)

    if len(all_results) == 2:

        combined_results = pd.concat(
            all_results,
            ignore_index=True
        )

        comparison = combined_results.pivot(
            index="feature",
            columns="market",
            values="importance_mean"
        )

        print(comparison.round(5).to_string())

        print("\nINTERPRETATION GUIDE")
        print("-" * 70)
        print(
            "Positive importance: shuffling the feature "
            "reduced macro F1."
        )
        print(
            "Near-zero importance: shuffling had little "
            "measurable effect."
        )
        print(
            "Negative importance: shuffling improved macro F1; "
            "the feature may be noisy or harmful on this sample."
        )

    print("\n" + "=" * 70)
    print("PERMUTATION IMPORTANCE ANALYSIS COMPLETED")
    print("No model or dataset was modified.")
    print("=" * 70)


if __name__ == "__main__":
    main()
