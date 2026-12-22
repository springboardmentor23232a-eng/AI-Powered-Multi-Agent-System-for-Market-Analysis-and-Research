
from pathlib import Path

import numpy as np
import pandas as pd

from scipy.stats import ks_2samp


# ============================================================
# MARKETMIND AI - FEATURE DISTRIBUTION DRIFT ANALYSIS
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
    / "risk_feature_drift"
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

NUMBER_OF_BINS = 10

EPSILON = 0.000001


# ------------------------------------------------------------
# 1. Calculate Population Stability Index
# ------------------------------------------------------------

def calculate_psi(training_values, validation_values):

    training_values = np.asarray(
        training_values,
        dtype=float,
    )

    validation_values = np.asarray(
        validation_values,
        dtype=float,
    )

    # Build bin boundaries using TRAINING data only.
    # Validation data must not determine the bins.

    quantiles = np.linspace(
        0,
        1,
        NUMBER_OF_BINS + 1,
    )

    bin_edges = np.unique(
        np.quantile(
            training_values,
            quantiles,
        )
    )

    # Handle features with constant or nearly constant values.
    if len(bin_edges) < 2:

        return 0.0

    # Extend outer boundaries to include all observations.
    bin_edges[0] = -np.inf
    bin_edges[-1] = np.inf

    training_counts, _ = np.histogram(
        training_values,
        bins=bin_edges,
    )

    validation_counts, _ = np.histogram(
        validation_values,
        bins=bin_edges,
    )

    training_percentages = (
        training_counts / len(training_values)
    )

    validation_percentages = (
        validation_counts / len(validation_values)
    )

    # Avoid logarithm of zero.
    training_percentages = np.clip(
        training_percentages,
        EPSILON,
        None,
    )

    validation_percentages = np.clip(
        validation_percentages,
        EPSILON,
        None,
    )

    psi = np.sum(
        (
            validation_percentages
            - training_percentages
        )
        * np.log(
            validation_percentages
            / training_percentages
        )
    )

    return float(psi)


# ------------------------------------------------------------
# 2. Interpret PSI
# ------------------------------------------------------------

def interpret_psi(psi):

    if psi < 0.10:

        return "Low drift"

    elif psi < 0.25:

        return "Moderate drift"

    else:

        return "High drift"


# ------------------------------------------------------------
# 3. Calculate feature statistics
# ------------------------------------------------------------

def calculate_feature_statistics(
    training_values,
    validation_values,
):

    return {
        "training_mean": training_values.mean(),
        "validation_mean": validation_values.mean(),

        "training_median": training_values.median(),
        "validation_median": validation_values.median(),

        "training_p25": training_values.quantile(0.25),
        "validation_p25": validation_values.quantile(0.25),

        "training_p75": training_values.quantile(0.75),
        "validation_p75": validation_values.quantile(0.75),

        "training_std": training_values.std(),
        "validation_std": validation_values.std(),
    }


# ------------------------------------------------------------
# 4. Main analysis
# ------------------------------------------------------------

def main():

    print("=" * 80)
    print("MARKETMIND AI - FEATURE DISTRIBUTION DRIFT ANALYSIS")
    print("=" * 80)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    all_results = []

    # --------------------------------------------------------
    # Process all four folds
    # --------------------------------------------------------

    for fold in FOLDS:

        print("\n" + "=" * 80)
        print(f"FOLD {fold}")
        print("=" * 80)

        training_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_train.csv"
        )

        validation_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_validation.csv"
        )

        if not training_path.exists():

            raise FileNotFoundError(training_path)

        if not validation_path.exists():

            raise FileNotFoundError(validation_path)

        training_df = pd.read_csv(
            training_path
        )

        validation_df = pd.read_csv(
            validation_path
        )

        print(
            "Training records:",
            len(training_df),
        )

        print(
            "Validation records:",
            len(validation_df),
        )

        # ----------------------------------------------------
        # Analyze each market separately
        # ----------------------------------------------------

        for market in MARKETS:

            training_market = training_df[
                training_df["market"] == market
            ]

            validation_market = validation_df[
                validation_df["market"] == market
            ]

            if (
                training_market.empty
                or validation_market.empty
            ):

                print(
                    f"Skipping {market}: insufficient records."
                )

                continue

            print("\n" + "-" * 80)
            print(f"MARKET: {market}")
            print("-" * 80)

            print(
                "Training market records:",
                len(training_market),
            )

            print(
                "Validation market records:",
                len(validation_market),
            )

            # ------------------------------------------------
            # Analyze every feature
            # ------------------------------------------------

            for feature in FEATURE_COLUMNS:

                train_values = (
                    training_market[feature]
                    .dropna()
                    .astype(float)
                )

                validation_values = (
                    validation_market[feature]
                    .dropna()
                    .astype(float)
                )

                if (
                    len(train_values) < 2
                    or len(validation_values) < 2
                ):

                    continue

                psi = calculate_psi(
                    train_values,
                    validation_values,
                )

                ks_result = ks_2samp(
                    train_values,
                    validation_values,
                )

                statistics = calculate_feature_statistics(
                    train_values,
                    validation_values,
                )

                result = {
                    "fold": fold,
                    "market": market,
                    "feature": feature,
                    "training_records": len(train_values),
                    "validation_records": len(validation_values),
                    "psi": psi,
                    "psi_interpretation": interpret_psi(psi),
                    "ks_statistic": ks_result.statistic,
                    "ks_p_value": ks_result.pvalue,
                    **statistics,
                }

                all_results.append(result)

            # ------------------------------------------------
            # Display fold results
            # ------------------------------------------------

            fold_results = [
                row
                for row in all_results
                if row["fold"] == fold
                and row["market"] == market
            ]

            fold_results_df = pd.DataFrame(
                fold_results
            )

            fold_results_df = fold_results_df.sort_values(
                "psi",
                ascending=False,
            )

            print("\nFEATURE DRIFT RANKING")

            print(
                fold_results_df[
                    [
                        "feature",
                        "psi",
                        "psi_interpretation",
                        "ks_statistic",
                        "ks_p_value",
                    ]
                ].round(5).to_string(index=False)
            )

    # --------------------------------------------------------
    # Combine all results
    # --------------------------------------------------------

    results_df = pd.DataFrame(
        all_results
    )

    # --------------------------------------------------------
    # Average PSI across folds
    # --------------------------------------------------------

    print("\n" + "=" * 80)
    print("AVERAGE FEATURE DRIFT ACROSS FOLDS")
    print("=" * 80)

    average_df = (
        results_df.groupby(
            ["market", "feature"]
        )
        .agg(
            average_psi=("psi", "mean"),
            minimum_psi=("psi", "min"),
            maximum_psi=("psi", "max"),
            average_ks=("ks_statistic", "mean"),
            folds_with_high_drift=(
                "psi_interpretation",
                lambda values: (
                    values == "High drift"
                ).sum(),
            ),
        )
        .reset_index()
        .sort_values(
            ["market", "average_psi"],
            ascending=[True, False],
        )
    )

    print(
        average_df.round(5).to_string(index=False)
    )

    # --------------------------------------------------------
    # Save outputs
    # --------------------------------------------------------

    results_df.to_csv(
        OUTPUT_DIR
        / "risk_feature_drift_by_fold.csv",
        index=False,
    )

    average_df.to_csv(
        OUTPUT_DIR
        / "risk_feature_drift_average.csv",
        index=False,
    )

    print("\n" + "=" * 80)
    print("FEATURE DRIFT ANALYSIS COMPLETED")
    print("=" * 80)

    print("Saved results:")

    print(
        OUTPUT_DIR
        / "risk_feature_drift_by_fold.csv"
    )

    print(
        OUTPUT_DIR
        / "risk_feature_drift_average.csv"
    )

    print("\nNo model was modified.")
    print("No training or validation data was modified.")
    print("Final test dataset was not used.")


if __name__ == "__main__":
    main()
