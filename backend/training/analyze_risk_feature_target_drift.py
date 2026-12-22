
from pathlib import Path

import numpy as np
import pandas as pd

from scipy.stats import spearmanr


# ============================================================
# MARKETMIND AI - FEATURE-TARGET RELATIONSHIP DRIFT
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
    / "risk_feature_target_drift"
)

FEATURES = [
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


# ------------------------------------------------------------
# 1. Create feature bins using training data only
# ------------------------------------------------------------

def create_training_bins(training_values):

    edges = np.unique(
        np.quantile(
            training_values,
            np.linspace(0, 1, NUMBER_OF_BINS + 1),
        )
    )

    if len(edges) < 2:
        return None

    # Extend boundaries so validation observations
    # outside the training range remain included.

    edges[0] = -np.inf
    edges[-1] = np.inf

    return edges


# ------------------------------------------------------------
# 2. Calculate High-risk frequency by feature bin
# ------------------------------------------------------------

def calculate_bin_statistics(
    dataframe,
    feature,
    bin_edges,
):

    working = dataframe[
        [feature, "risk_label"]
    ].dropna().copy()

    working["feature_bin"] = pd.cut(
        working[feature],
        bins=bin_edges,
        labels=False,
        include_lowest=True,
    )

    working["is_high"] = (
        working["risk_label"] == "High"
    ).astype(int)

    result = (
        working.groupby(
            "feature_bin",
            observed=True,
        )
        .agg(
            records=("is_high", "size"),
            high_records=("is_high", "sum"),
            high_rate=("is_high", "mean"),
            feature_mean=(feature, "mean"),
        )
        .reset_index()
    )

    return result


# ------------------------------------------------------------
# 3. Spearman correlation
# ------------------------------------------------------------

def calculate_spearman(dataframe, feature):

    values = dataframe[
        [feature, "future_max_drawdown_63d"]
    ].dropna()

    if (
        len(values) < 3
        or values[feature].nunique() < 2
        or values["future_max_drawdown_63d"].nunique() < 2
    ):
        return np.nan, np.nan

    result = spearmanr(
        values[feature],
        values["future_max_drawdown_63d"],
    )

    return (
        float(result.statistic),
        float(result.pvalue),
    )


# ------------------------------------------------------------
# 4. Relationship interpretation
# ------------------------------------------------------------

def interpret_relationship(
    training_correlation,
    validation_correlation,
):

    if (
        pd.isna(training_correlation)
        or pd.isna(validation_correlation)
    ):
        return "Insufficient data"

    if (
        abs(training_correlation) < 0.05
        or abs(validation_correlation) < 0.05
    ):
        return "Weak relationship in at least one period"

    if (
        np.sign(training_correlation)
        != np.sign(validation_correlation)
    ):
        return "Relationship reversed"

    difference = abs(
        training_correlation
        - validation_correlation
    )

    if difference >= 0.20:
        return "Relationship changed substantially"

    return "Relationship relatively stable"


# ------------------------------------------------------------
# 5. Main analysis
# ------------------------------------------------------------

def main():

    print("=" * 80)
    print("MARKETMIND AI - FEATURE-TARGET RELATIONSHIP DRIFT")
    print("=" * 80)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    relationship_results = []
    bin_results = []
    prevalence_results = []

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

            train_prevalence = (
                train_market["risk_label"] == "High"
            ).mean()

            validation_prevalence = (
                validation_market["risk_label"] == "High"
            ).mean()

            prevalence_results.append({
                "fold": fold,
                "market": market,
                "training_records": len(train_market),
                "validation_records": len(validation_market),
                "training_high_prevalence": train_prevalence,
                "validation_high_prevalence": validation_prevalence,
                "prevalence_difference": (
                    validation_prevalence - train_prevalence
                ),
            })

            print("\n" + "-" * 80)
            print(f"MARKET: {market}")
            print("-" * 80)

            print(
                f"Training High prevalence: "
                f"{train_prevalence:.4%}"
            )

            print(
                f"Validation High prevalence: "
                f"{validation_prevalence:.4%}"
            )

            for feature in FEATURES:

                train_values = (
                    train_market[feature]
                    .dropna()
                )

                validation_values = (
                    validation_market[feature]
                    .dropna()
                )

                if (
                    len(train_values) < 3
                    or len(validation_values) < 3
                ):
                    continue

                bin_edges = create_training_bins(
                    train_values
                )

                if bin_edges is None:
                    continue

                # Bin both periods using identical
                # training-derived boundaries.

                train_bins = calculate_bin_statistics(
                    train_market,
                    feature,
                    bin_edges,
                )

                validation_bins = calculate_bin_statistics(
                    validation_market,
                    feature,
                    bin_edges,
                )

                merged = train_bins.merge(
                    validation_bins,
                    on="feature_bin",
                    how="outer",
                    suffixes=("_train", "_validation"),
                )

                for _, row in merged.iterrows():

                    bin_number = row["feature_bin"]

                    train_rate = row.get("high_rate_train")
                    validation_rate = row.get(
                        "high_rate_validation"
                    )

                    difference = np.nan

                    if (
                        pd.notna(train_rate)
                        and pd.notna(validation_rate)
                    ):
                        difference = (
                            validation_rate - train_rate
                        )

                    bin_results.append({
                        "fold": fold,
                        "market": market,
                        "feature": feature,
                        "feature_bin": bin_number,
                        "training_records": row.get(
                            "records_train"
                        ),
                        "validation_records": row.get(
                            "records_validation"
                        ),
                        "training_high_rate": train_rate,
                        "validation_high_rate": validation_rate,
                        "high_rate_difference": difference,
                    })

                train_corr, train_p = calculate_spearman(
                    train_market,
                    feature,
                )

                validation_corr, validation_p = (
                    calculate_spearman(
                        validation_market,
                        feature,
                    )
                )

                relationship = interpret_relationship(
                    train_corr,
                    validation_corr,
                )

                relationship_results.append({
                    "fold": fold,
                    "market": market,
                    "feature": feature,
                    "training_spearman": train_corr,
                    "validation_spearman": validation_corr,
                    "training_p_value": train_p,
                    "validation_p_value": validation_p,
                    "correlation_difference": (
                        validation_corr - train_corr
                        if pd.notna(train_corr)
                        and pd.notna(validation_corr)
                        else np.nan
                    ),
                    "relationship_status": relationship,
                })

            fold_relationships = pd.DataFrame([
                row for row in relationship_results
                if row["fold"] == fold
                and row["market"] == market
            ])

            if not fold_relationships.empty:

                print("\nFEATURE-TARGET RELATIONSHIP")

                print(
                    fold_relationships[
                        [
                            "feature",
                            "training_spearman",
                            "validation_spearman",
                            "relationship_status",
                        ]
                    ].round(4).to_string(index=False)
                )

    # --------------------------------------------------------
    # Save detailed outputs
    # --------------------------------------------------------

    relationship_df = pd.DataFrame(
        relationship_results
    )

    bins_df = pd.DataFrame(
        bin_results
    )

    prevalence_df = pd.DataFrame(
        prevalence_results
    )

    relationship_df.to_csv(
        OUTPUT_DIR / "risk_relationship_by_fold.csv",
        index=False,
    )

    bins_df.to_csv(
        OUTPUT_DIR / "risk_high_rate_by_feature_bin.csv",
        index=False,
    )

    prevalence_df.to_csv(
        OUTPUT_DIR / "risk_high_prevalence_by_fold.csv",
        index=False,
    )

    # --------------------------------------------------------
    # Average relationship changes
    # --------------------------------------------------------

    average_df = (
        relationship_df.groupby(
            ["market", "feature"]
        )
        .agg(
            average_training_correlation=(
                "training_spearman", "mean"
            ),
            average_validation_correlation=(
                "validation_spearman", "mean"
            ),
            average_correlation_change=(
                "correlation_difference", "mean"
            ),
            reversed_folds=(
                "relationship_status",
                lambda x: (
                    x == "Relationship reversed"
                ).sum(),
            ),
            substantial_change_folds=(
                "relationship_status",
                lambda x: (
                    x == "Relationship changed substantially"
                ).sum(),
            ),
        )
        .reset_index()
    )

    average_df.to_csv(
        OUTPUT_DIR / "risk_relationship_average.csv",
        index=False,
    )

    print("\n" + "=" * 80)
    print("AVERAGE FEATURE-TARGET RELATIONSHIP")
    print("=" * 80)

    print(
        average_df.round(4).to_string(index=False)
    )

    print("\n" + "=" * 80)
    print("FEATURE-TARGET RELATIONSHIP ANALYSIS COMPLETED")
    print("=" * 80)

    print("Output directory:", OUTPUT_DIR)

    print("No model was modified.")
    print("Final test dataset was not used.")


if __name__ == "__main__":
    main()
