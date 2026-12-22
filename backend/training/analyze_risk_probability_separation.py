
from pathlib import Path

import pandas as pd

from sklearn.metrics import (
    roc_auc_score,
    average_precision_score,
)


# ============================================================
# MARKETMIND AI - HIGH-RISK PROBABILITY SEPARATION ANALYSIS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_probability_analysis"
    / "risk_high_probability_observations.csv"
)

OUTPUT_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_probability_analysis"
)

CLASS_LABELS = ["Low", "Medium", "High"]


def calculate_metrics(group):

    actual = (
        group["risk_label"] == "High"
    ).astype(int)

    scores = group["high_probability"]

    if actual.nunique() < 2:

        return {
            "roc_auc": None,
            "pr_auc": None,
        }

    return {
        "roc_auc": roc_auc_score(
            actual,
            scores,
        ),

        "pr_auc": average_precision_score(
            actual,
            scores,
        ),
    }


def main():

    print("=" * 75)
    print("MARKETMIND AI - HIGH-RISK PROBABILITY SEPARATION")
    print("=" * 75)

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Probability dataset not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    required_columns = [
        "fold",
        "date",
        "ticker",
        "market",
        "risk_label",
        "high_probability",
    ]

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
            "Missing values found in required columns."
        )

    if not df["risk_label"].isin(CLASS_LABELS).all():

        raise ValueError(
            "Unexpected risk labels found."
        )

    if not df["market"].isin(["NSE", "USA"]).all():

        raise ValueError(
            "Unexpected market values found."
        )

    if not df["high_probability"].between(0, 1).all():

        raise ValueError(
            "High-risk probabilities must be between 0 and 1."
        )

    print("\nTotal probability records:", len(df))

    print(
        "Unique tickers:",
        df["ticker"].nunique(),
    )

    print(
        "Folds:",
        sorted(df["fold"].unique()),
    )

    # --------------------------------------------------------
    # 1. Probability distributions by market and actual class
    # --------------------------------------------------------

    print("\n" + "=" * 75)
    print("PROBABILITY DISTRIBUTION BY MARKET AND ACTUAL CLASS")
    print("=" * 75)

    distribution = (
        df.groupby(
            ["market", "risk_label"]
        )["high_probability"]
        .agg(
            records="count",
            mean="mean",
            median="median",
            percentile_75=lambda x: x.quantile(0.75),
            percentile_90=lambda x: x.quantile(0.90),
            maximum="max",
        )
        .reset_index()
    )

    print(
        distribution.round(4).to_string(index=False)
    )

    # --------------------------------------------------------
    # 2. ROC-AUC and PR-AUC by fold and market
    # --------------------------------------------------------

    print("\n" + "=" * 75)
    print("PROBABILITY SEPARATION BY FOLD AND MARKET")
    print("=" * 75)

    results = []

    for (fold, market), group in df.groupby(
        ["fold", "market"]
    ):

        metrics = calculate_metrics(group)

        actual_high = (
            group["risk_label"] == "High"
        ).sum()

        total_records = len(group)

        prevalence = (
            actual_high / total_records
            if total_records
            else 0
        )

        results.append({
            "fold": fold,
            "market": market,
            "records": total_records,
            "actual_high": actual_high,
            "high_prevalence": prevalence,
            **metrics,
        })

    results_df = pd.DataFrame(results)

    print(
        results_df.round(4).to_string(index=False)
    )

    # --------------------------------------------------------
    # 3. Overall results by market
    # --------------------------------------------------------

    print("\n" + "=" * 75)
    print("OVERALL PROBABILITY SEPARATION BY MARKET")
    print("=" * 75)

    overall_results = []

    for market, group in df.groupby("market"):

        metrics = calculate_metrics(group)

        actual_high = (
            group["risk_label"] == "High"
        ).sum()

        prevalence = (
            actual_high / len(group)
        )

        overall_results.append({
            "market": market,
            "records": len(group),
            "actual_high": actual_high,
            "high_prevalence": prevalence,
            **metrics,
        })

    overall_df = pd.DataFrame(overall_results)

    print(
        overall_df.round(4).to_string(index=False)
    )

    # --------------------------------------------------------
    # 4. Probability overlap by market
    # --------------------------------------------------------

    print("\n" + "=" * 75)
    print("PROBABILITY OVERLAP BY MARKET")
    print("=" * 75)

    for market in ["NSE", "USA"]:

        market_df = df[
            df["market"] == market
        ]

        print(f"\nMARKET: {market}")

        for label in CLASS_LABELS:

            values = market_df.loc[
                market_df["risk_label"] == label,
                "high_probability",
            ]

            if values.empty:
                continue

            print(
                f"{label:8s} "
                f"Count={len(values):6d} "
                f"Mean={values.mean():.4f} "
                f"Median={values.median():.4f} "
                f"P75={values.quantile(0.75):.4f}"
            )

    # --------------------------------------------------------
    # 5. Save outputs
    # --------------------------------------------------------

    distribution.to_csv(
        OUTPUT_DIR
        / "risk_probability_market_distribution.csv",
        index=False,
    )

    results_df.to_csv(
        OUTPUT_DIR
        / "risk_probability_fold_separation.csv",
        index=False,
    )

    overall_df.to_csv(
        OUTPUT_DIR
        / "risk_probability_market_separation.csv",
        index=False,
    )

    print("\n" + "=" * 75)
    print("PROBABILITY SEPARATION ANALYSIS COMPLETED")
    print("=" * 75)

    print("Saved results in:")
    print(OUTPUT_DIR)

    print("\nNo model was retrained or modified.")
    print("Final test dataset was not used.")


if __name__ == "__main__":
    main()
