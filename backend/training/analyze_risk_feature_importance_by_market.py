
import json
from pathlib import Path

import joblib
import pandas as pd


# ============================================================
# MARKETMIND AI - MARKET-WISE RISK MODEL FEATURE IMPORTANCE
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


def main():

    print("=" * 70)
    print("MARKETMIND AI - MARKET-WISE FEATURE IMPORTANCE")
    print("=" * 70)

    # --------------------------------------------------------
    # 1. Check required files
    # --------------------------------------------------------

    for path in [MODEL_PATH, METADATA_PATH, VALIDATION_PATH]:

        if not path.exists():
            raise FileNotFoundError(
                f"Required file not found: {path}"
            )

    # --------------------------------------------------------
    # 2. Load model and metadata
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

    required_columns = FEATURE_COLUMNS + ["market", "risk_label"]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    print("Validation records:", len(df))

    # --------------------------------------------------------
    # 4. Verify model feature compatibility
    # --------------------------------------------------------

    model_features = getattr(model, "feature_names_in_", None)

    if model_features is not None:
        if list(model_features) != FEATURE_COLUMNS:
            raise ValueError(
                "Model feature order does not match "
                "the expected feature order."
            )

    # --------------------------------------------------------
    # 5. Separate markets
    # --------------------------------------------------------

    print("\n3. SEPARATING MARKETS")
    print("-" * 70)

    markets = ["NSE", "USA"]

    market_datasets = {}

    for market in markets:

        market_df = df[df["market"] == market].copy()

        if market_df.empty:
            print(f"WARNING: No validation records for {market}.")
            continue

        market_datasets[market] = market_df

        print(
            f"{market}: {len(market_df)} records, "
            f"{market_df['ticker'].nunique()} stocks"
        )

    # --------------------------------------------------------
    # 6. Calculate market-wise impurity importance
    # --------------------------------------------------------

    print("\n4. CALCULATING MARKET-WISE FEATURE IMPORTANCE")
    print("-" * 70)

    results = []

    for market, market_df in market_datasets.items():

        X_market = market_df[FEATURE_COLUMNS]

        # This is the same global model for both markets.
        # Feature importance itself is a model-level quantity,
        # so these values will be identical across markets.
        importance_values = model.feature_importances_

        for feature, importance in zip(
            FEATURE_COLUMNS,
            importance_values
        ):

            results.append({
                "market": market,
                "feature": feature,
                "importance": float(importance),
                "importance_percentage": float(
                    importance * 100
                ),
            })

    results_df = pd.DataFrame(results)

    # --------------------------------------------------------
    # 7. Display results
    # --------------------------------------------------------

    print("\n5. FEATURE IMPORTANCE RESULTS")
    print("-" * 70)

    for market in markets:

        market_results = results_df[
            results_df["market"] == market
        ].sort_values(
            by="importance",
            ascending=False
        )

        if market_results.empty:
            continue

        print(f"\nMARKET: {market}")
        print("-" * 70)

        print(
            market_results[
                ["feature", "importance_percentage"]
            ].to_string(
                index=False,
                formatters={
                    "importance_percentage": "{:.2f}%".format
                }
            )
        )

    # --------------------------------------------------------
    # 8. Compare results
    # --------------------------------------------------------

    print("\n6. NSE VS USA COMPARISON")
    print("-" * 70)

    if len(market_datasets) == 2:

        comparison = results_df.pivot(
            index="feature",
            columns="market",
            values="importance_percentage"
        )

        print(comparison.round(2).to_string())

        print(
            "\nNOTE: These are global model importances, "
            "not market-specific importances."
        )

    # --------------------------------------------------------
    # 9. Completion
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("MARKET-WISE FEATURE IMPORTANCE ANALYSIS COMPLETED")
    print("No model or dataset was modified.")
    print("=" * 70)


if __name__ == "__main__":
    main()
