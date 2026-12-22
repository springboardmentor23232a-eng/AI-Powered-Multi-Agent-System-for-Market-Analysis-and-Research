
"""
Analyze Risk Label Distribution by Market and Year.

Purpose:
1. Analyze Training, Validation and Testing datasets.
2. Compare Low, Medium and High risk distributions.
3. Examine risk-label distribution separately for NSE and USA.
4. Identify changes in risk distribution across calendar years.

This is a diagnostic script only.
It does not train models or modify any datasets.
"""

from pathlib import Path

import pandas as pd


# ============================================================
# 1. PATH CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

SPLIT_DIR = BASE_DIR / "datasets" / "risk_splits"

FILES = {
    "Training": SPLIT_DIR / "risk_train.csv",
    "Validation": SPLIT_DIR / "risk_validation.csv",
    "Testing": SPLIT_DIR / "risk_test.csv",
}

RISK_CLASSES = ["Low", "Medium", "High"]

REQUIRED_COLUMNS = [
    "date",
    "ticker",
    "market",
    "risk_label",
]


# ============================================================
# 2. DATASET ANALYSIS
# ============================================================

def analyze_dataset(name: str, path: Path) -> None:

    print("\n" + "=" * 75)
    print(f"{name.upper()} DATASET")
    print("=" * 75)

    # Load dataset
    df = pd.read_csv(path)

    # Validate required columns
    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns in {name}: "
            f"{missing_columns}"
        )

    # Convert date column
    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    # Remove records with invalid dates for this analysis
    invalid_dates = df["date"].isna().sum()

    if invalid_dates > 0:
        print(
            f"Warning: {invalid_dates} records have invalid dates."
        )

    df = df.dropna(
        subset=["date", "market", "risk_label"]
    ).copy()

    # Extract calendar year
    df["year"] = df["date"].dt.year

    print("\nDATASET OVERVIEW")
    print("-" * 75)

    print("Total records:", len(df))
    print("Unique stocks:", df["ticker"].nunique())
    print("Unique markets:", df["market"].nunique())

    print(
        "Date range:",
        df["date"].min().date(),
        "to",
        df["date"].max().date()
    )

    # Validate risk labels
    unexpected_labels = sorted(
        set(df["risk_label"].dropna().unique())
        - set(RISK_CLASSES)
    )

    if unexpected_labels:
        print(
            "\nWarning: Unexpected risk labels:",
            unexpected_labels
        )

    # ========================================================
    # 3. MARKET-WISE ANALYSIS
    # ========================================================

    for market in sorted(df["market"].unique()):

        market_df = df[
            df["market"] == market
        ].copy()

        print("\n" + "-" * 75)
        print(f"MARKET: {market}")
        print("-" * 75)

        print("Total records:", len(market_df))
        print("Unique stocks:", market_df["ticker"].nunique())

        # ----------------------------------------------------
        # Overall risk distribution
        # ----------------------------------------------------

        print("\nOVERALL RISK DISTRIBUTION")

        overall_counts = (
            market_df["risk_label"]
            .value_counts()
            .reindex(RISK_CLASSES, fill_value=0)
        )

        overall_percentages = (
            market_df["risk_label"]
            .value_counts(normalize=True)
            .reindex(RISK_CLASSES, fill_value=0)
            .mul(100)
            .round(2)
        )

        overall_summary = pd.DataFrame({
            "Record_Count": overall_counts,
            "Percentage": overall_percentages,
        })

        print(overall_summary.to_string())

        # ----------------------------------------------------
        # Year-wise risk distribution
        # ----------------------------------------------------

        print("\nRISK DISTRIBUTION BY YEAR (%)")

        yearly_percentages = pd.crosstab(
            market_df["year"],
            market_df["risk_label"],
            normalize="index"
        ).mul(100)

        yearly_percentages = yearly_percentages.reindex(
            columns=RISK_CLASSES,
            fill_value=0
        ).round(2)

        print(yearly_percentages.to_string())

        # ----------------------------------------------------
        # Year-wise risk record counts
        # ----------------------------------------------------

        print("\nRISK RECORD COUNTS BY YEAR")

        yearly_counts = pd.crosstab(
            market_df["year"],
            market_df["risk_label"]
        )

        yearly_counts = yearly_counts.reindex(
            columns=RISK_CLASSES,
            fill_value=0
        )

        print(yearly_counts.to_string())


# ============================================================
# 4. MAIN EXECUTION
# ============================================================

def main():

    print("=" * 75)
    print("MARKETMIND AI - RISK DISTRIBUTION DIAGNOSTICS")
    print("=" * 75)

    for name, path in FILES.items():

        if not path.exists():

            raise FileNotFoundError(
                f"Dataset not found: {path}"
            )

        analyze_dataset(name, path)

    print("\n" + "=" * 75)
    print("RISK DISTRIBUTION ANALYSIS COMPLETED")
    print("No datasets or models were modified.")
    print("=" * 75)


if __name__ == "__main__":
    main()
