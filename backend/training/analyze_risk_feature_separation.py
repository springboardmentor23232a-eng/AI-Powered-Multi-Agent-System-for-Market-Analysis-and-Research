
from pathlib import Path

import pandas as pd

from sklearn.metrics import roc_auc_score


# ============================================================
# MARKETMIND AI - FEATURE-LEVEL HIGH-RISK SEPARATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FOLD_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_rolling_validation"
)

OUTPUT_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_feature_separation"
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

MARKETS = ["NSE", "USA"]

FOLDS = [1, 2, 3, 4]


# ------------------------------------------------------------
# 1. Calculate univariate feature separation
# ------------------------------------------------------------

def analyze_feature(feature_values, actual_high):

    if actual_high.nunique() < 2:
        return None

    auc = roc_auc_score(
        actual_high,
        feature_values,
    )

    # An AUC below 0.5 can indicate that lower values
    # are associated with the High-risk class.
    if auc >= 0.5:

        directional_auc = auc
        direction = "Higher values associated with High"

    else:

        directional_auc = 1 - auc
        direction = "Lower values associated with High"

    return {
        "raw_auc": auc,
        "directional_auc": directional_auc,
        "direction": direction,
    }


# ------------------------------------------------------------
# 2. Main analysis
# ------------------------------------------------------------

def main():

    print("=" * 75)
    print("MARKETMIND AI - FEATURE-LEVEL HIGH-RISK SEPARATION")
    print("=" * 75)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    all_results = []
    all_distributions = []

    # --------------------------------------------------------
    # Process each fold
    # --------------------------------------------------------

    for fold in FOLDS:

        print("\n" + "=" * 75)
        print(f"FOLD {fold}")
        print("=" * 75)

        validation_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_validation.csv"
        )

        if not validation_path.exists():

            raise FileNotFoundError(validation_path)

        df = pd.read_csv(validation_path)

        required_columns = (
            FEATURE_COLUMNS
            + ["ticker", "market", "risk_label"]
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

        print("Validation records:", len(df))

        # ----------------------------------------------------
        # Market-specific analysis
        # ----------------------------------------------------

        for market in MARKETS:

            market_df = df[
                df["market"] == market
            ].copy()

            if market_df.empty:
                continue

            actual_high = (
                market_df["risk_label"] == "High"
            ).astype(int)

            high_count = int(actual_high.sum())

            non_high_count = (
                len(market_df) - high_count
            )

            print("\n" + "-" * 75)
            print(f"MARKET: {market}")
            print("-" * 75)

            print("Records:", len(market_df))
            print("Actual High:", high_count)
            print("Non-High:", non_high_count)

            # ------------------------------------------------
            # Individual feature analysis
            # ------------------------------------------------

            for feature in FEATURE_COLUMNS:

                result = analyze_feature(
                    market_df[feature],
                    actual_high,
                )

                if result is None:
                    continue

                high_values = market_df.loc[
                    actual_high == 1,
                    feature,
                ]

                non_high_values = market_df.loc[
                    actual_high == 0,
                    feature,
                ]

                row = {
                    "fold": fold,
                    "market": market,
                    "feature": feature,
                    "actual_high": high_count,
                    "non_high": non_high_count,
                    **result,
                    "high_median": high_values.median(),
                    "non_high_median": non_high_values.median(),
                    "high_mean": high_values.mean(),
                    "non_high_mean": non_high_values.mean(),
                }

                all_results.append(row)

            # ------------------------------------------------
            # Print feature ranking
            # ------------------------------------------------

            fold_results = [
                row
                for row in all_results
                if row["fold"] == fold
                and row["market"] == market
            ]

            fold_results = sorted(
                fold_results,
                key=lambda item: item["directional_auc"],
                reverse=True,
            )

            print("\nFEATURE RANKING")

            ranking_df = pd.DataFrame(fold_results)

            print(
                ranking_df[
                    [
                        "feature",
                        "raw_auc",
                        "directional_auc",
                        "direction",
                    ]
                ].round(4).to_string(index=False)
            )

            # ------------------------------------------------
            # Class-wise feature distributions
            # ------------------------------------------------

            for feature in FEATURE_COLUMNS:

                for label in ["Low", "Medium", "High"]:

                    values = market_df.loc[
                        market_df["risk_label"] == label,
                        feature,
                    ]

                    if values.empty:
                        continue

                    all_distributions.append({
                        "fold": fold,
                        "market": market,
                        "feature": feature,
                        "risk_label": label,
                        "records": len(values),
                        "mean": values.mean(),
                        "median": values.median(),
                        "p75": values.quantile(0.75),
                    })

    # --------------------------------------------------------
    # Combine results
    # --------------------------------------------------------

    results_df = pd.DataFrame(all_results)

    distributions_df = pd.DataFrame(
        all_distributions
    )

    # --------------------------------------------------------
    # Average feature separation across folds
    # --------------------------------------------------------

    print("\n" + "=" * 75)
    print("AVERAGE FEATURE SEPARATION ACROSS FOLDS")
    print("=" * 75)

    average_df = (
        results_df.groupby(
            ["market", "feature"]
        )
        .agg(
            average_auc=("directional_auc", "mean"),
            minimum_auc=("directional_auc", "min"),
            maximum_auc=("directional_auc", "max"),
            average_high_median=("high_median", "mean"),
            average_non_high_median=("non_high_median", "mean"),
        )
        .reset_index()
        .sort_values(
            ["market", "average_auc"],
            ascending=[True, False],
        )
    )

    print(
        average_df.round(4).to_string(index=False)
    )

    # --------------------------------------------------------
    # Save outputs
    # --------------------------------------------------------

    results_df.to_csv(
        OUTPUT_DIR
        / "risk_feature_separation_by_fold.csv",
        index=False,
    )

    average_df.to_csv(
        OUTPUT_DIR
        / "risk_feature_separation_average.csv",
        index=False,
    )

    distributions_df.to_csv(
        OUTPUT_DIR
        / "risk_feature_class_distributions.csv",
        index=False,
    )

    print("\n" + "=" * 75)
    print("FEATURE SEPARATION ANALYSIS COMPLETED")
    print("=" * 75)

    print("Saved results in:")
    print(OUTPUT_DIR)

    print("\nNo model was modified.")
    print("Final test dataset was not used.")


if __name__ == "__main__":
    main()
