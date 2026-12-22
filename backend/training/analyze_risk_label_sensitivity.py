
from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# MARKETMIND AI - RISK LABEL SENSITIVITY ANALYSIS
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
    / "risk_label_sensitivity"
)

FOLDS = [1, 2, 3, 4]
MARKETS = ["NSE", "USA"]

TARGET = "future_max_drawdown_63d"

# Fixed absolute drawdown thresholds
SCHEMES = {
    "Current": (-0.10, -0.20),
    "Alternative_A": (-0.08, -0.18),
    "Alternative_B": (-0.12, -0.22),
}

# Quantile-based thresholds are calculated from
# each fold's training data separately.


def assign_fixed_labels(values, thresholds):

    low_threshold, high_threshold = thresholds

    return np.select(
        [
            values > low_threshold,
            (values <= low_threshold)
            & (values > high_threshold),
            values <= high_threshold,
        ],
        [
            "Low",
            "Medium",
            "High",
        ],
        default=None,
    )


def calculate_distribution(labels):

    counts = labels.value_counts()

    total = len(labels)

    result = {}

    for label in ["Low", "Medium", "High"]:

        count = int(counts.get(label, 0))

        result[f"{label.lower()}_count"] = count

        result[f"{label.lower()}_percentage"] = (
            count / total * 100
            if total else 0
        )

    return result


def calculate_quantile_thresholds(
    training_target,
):

    # Estimate thresholds using training data only.
    # The 70th and 90th percentiles of drawdown
    # produce relative downside-risk categories.

    low_threshold = training_target.quantile(0.30)

    high_threshold = training_target.quantile(0.10)

    return (
        float(low_threshold),
        float(high_threshold),
    )


def analyze_dataset(
    dataframe,
    fold,
    market,
    period,
    scheme,
    thresholds,
):

    labels = assign_fixed_labels(
        dataframe[TARGET],
        thresholds,
    )

    distribution = calculate_distribution(
        pd.Series(labels)
    )

    return {
        "fold": fold,
        "market": market,
        "period": period,
        "scheme": scheme,
        "low_threshold": thresholds[0],
        "high_threshold": thresholds[1],
        "records": len(dataframe),
        **distribution,
    }


def main():

    print("=" * 80)
    print("MARKETMIND AI - RISK LABEL SENSITIVITY ANALYSIS")
    print("=" * 80)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = []
    stock_results = []
    threshold_results = []

    for fold in FOLDS:

        print("\n" + "=" * 80)
        print(f"FOLD {fold}")
        print("=" * 80)

        train_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_train.csv"
        )

        validation_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_validation.csv"
        )

        if not train_path.exists():
            raise FileNotFoundError(train_path)

        if not validation_path.exists():
            raise FileNotFoundError(validation_path)

        train_df = pd.read_csv(train_path)
        validation_df = pd.read_csv(validation_path)

        for market in MARKETS:

            train_market = train_df[
                train_df["market"] == market
            ].copy()

            validation_market = validation_df[
                validation_df["market"] == market
            ].copy()

            if train_market.empty or validation_market.empty:
                continue

            # Remove invalid target values.
            train_market = train_market[
                np.isfinite(train_market[TARGET])
            ].copy()

            validation_market = validation_market[
                np.isfinite(validation_market[TARGET])
            ].copy()

            print("\n" + "-" * 80)
            print(f"MARKET: {market}")
            print("-" * 80)

            # ------------------------------------------------
            # A. Existing and alternative fixed thresholds
            # ------------------------------------------------

            all_schemes = dict(SCHEMES)

            # ------------------------------------------------
            # B. Training-only quantile thresholds
            # ------------------------------------------------

            quantile_thresholds = (
                calculate_quantile_thresholds(
                    train_market[TARGET]
                )
            )

            all_schemes["Training_Quantiles"] = (
                quantile_thresholds
            )

            for scheme, thresholds in all_schemes.items():

                train_result = analyze_dataset(
                    train_market,
                    fold,
                    market,
                    "Training",
                    scheme,
                    thresholds,
                )

                validation_result = analyze_dataset(
                    validation_market,
                    fold,
                    market,
                    "Validation",
                    scheme,
                    thresholds,
                )

                results.extend([
                    train_result,
                    validation_result,
                ])

                threshold_results.append({
                    "fold": fold,
                    "market": market,
                    "scheme": scheme,
                    "low_threshold": thresholds[0],
                    "high_threshold": thresholds[1],
                })

                print(f"\nSCHEME: {scheme}")

                print(
                    f"Thresholds: "
                    f"Low above {thresholds[0]:.4f}, "
                    f"High at or below {thresholds[1]:.4f}"
                )

                print(
                    "Training:",
                    train_result["low_percentage"],
                    train_result["medium_percentage"],
                    train_result["high_percentage"],
                )

                print(
                    "Validation:",
                    validation_result["low_percentage"],
                    validation_result["medium_percentage"],
                    validation_result["high_percentage"],
                )

                # --------------------------------------------
                # Stock-wise validation distribution
                # --------------------------------------------

                validation_market = validation_market.copy()

                validation_market["sensitivity_label"] = (
                    assign_fixed_labels(
                        validation_market[TARGET],
                        thresholds,
                    )
                )

                for ticker, group in validation_market.groupby(
                    "ticker"
                ):

                    stock_distribution = (
                        calculate_distribution(
                            group["sensitivity_label"]
                        )
                    )

                    stock_results.append({
                        "fold": fold,
                        "market": market,
                        "scheme": scheme,
                        "ticker": ticker,
                        "records": len(group),
                        **stock_distribution,
                    })

    # --------------------------------------------------------
    # Save outputs
    # --------------------------------------------------------

    results_df = pd.DataFrame(results)

    stock_df = pd.DataFrame(stock_results)

    thresholds_df = pd.DataFrame(threshold_results)

    results_df.to_csv(
        OUTPUT_DIR / "risk_label_distributions.csv",
        index=False,
    )

    stock_df.to_csv(
        OUTPUT_DIR / "risk_label_stock_distribution.csv",
        index=False,
    )

    thresholds_df.to_csv(
        OUTPUT_DIR / "risk_label_thresholds.csv",
        index=False,
    )

    # --------------------------------------------------------
    # Compare validation High prevalence
    # --------------------------------------------------------

    validation_summary = results_df[
        results_df["period"] == "Validation"
    ].copy()

    print("\n" + "=" * 80)
    print("VALIDATION HIGH-RISK PREVALENCE COMPARISON")
    print("=" * 80)

    summary = (
        validation_summary.groupby(
            ["market", "scheme"]
        )
        .agg(
            average_high_percentage=(
                "high_percentage",
                "mean",
            ),
            minimum_high_percentage=(
                "high_percentage",
                "min",
            ),
            maximum_high_percentage=(
                "high_percentage",
                "max",
            ),
            average_medium_percentage=(
                "medium_percentage",
                "mean",
            ),
            average_low_percentage=(
                "low_percentage",
                "mean",
            ),
        )
        .reset_index()
    )

    print(
        summary.round(3).to_string(index=False)
    )

    summary.to_csv(
        OUTPUT_DIR / "risk_label_validation_summary.csv",
        index=False,
    )

    print("\n" + "=" * 80)
    print("ANALYSIS COMPLETED")
    print("=" * 80)

    print("Output directory:", OUTPUT_DIR)
    print("Original datasets were not modified.")
    print("No model was trained or modified.")
    print("Final test dataset was not used.")


if __name__ == "__main__":
    main()
