
"""
MarketMind AI - Hybrid ML-Based Risk Analysis Agent

Risk Training Feature Dataset Validation

Validates the generated ML features and future risk labels
before model training.
"""

from pathlib import Path

import numpy as np
import pandas as pd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_training_features.csv"
)


# --------------------------------------------------
# EXPECTED COLUMNS
# --------------------------------------------------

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

TARGET_COLUMNS = [
    "future_max_drawdown_63d",
    "risk_label"
]

REQUIRED_COLUMNS = [
    "date",
    "ticker",
    "market",
    "country"
] + FEATURE_COLUMNS + TARGET_COLUMNS

ALLOWED_RISK_LABELS = [
    "Low",
    "Medium",
    "High"
]

LOW_RISK_THRESHOLD = -0.10
HIGH_RISK_THRESHOLD = -0.20


# --------------------------------------------------
# VALIDATION FUNCTION
# --------------------------------------------------

def validate_risk_training_features():

    print("=" * 70)
    print("MARKETMIND AI - RISK TRAINING FEATURE VALIDATION")
    print("=" * 70)

    # --------------------------------------------------
    # CHECK FILE
    # --------------------------------------------------

    if not DATASET_FILE.exists():

        print("\nERROR: Risk training dataset not found.")

        print("Expected location:", DATASET_FILE)

        return None

    df = pd.read_csv(DATASET_FILE)

    if df.empty:

        print("\nERROR: Dataset is empty.")

        return None

    # --------------------------------------------------
    # CHECK REQUIRED COLUMNS
    # --------------------------------------------------

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    unexpected_columns = [
        column
        for column in df.columns
        if column not in REQUIRED_COLUMNS
    ]

    if missing_columns:

        print("\nERROR: Missing required columns:")

        print(missing_columns)

        return None

    # --------------------------------------------------
    # DATA TYPE CONVERSION
    # --------------------------------------------------

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    numerical_columns = (
        FEATURE_COLUMNS
        + ["future_max_drawdown_63d"]
    )

    for column in numerical_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    # --------------------------------------------------
    # 1. DATASET OVERVIEW
    # --------------------------------------------------

    print("\n1. DATASET OVERVIEW")

    print("-" * 70)

    print("Total records:", len(df))

    print("Unique stocks:", df["ticker"].nunique())

    print(
        "Indian stocks:",
        df[df["market"] == "NSE"]["ticker"].nunique()
    )

    print(
        "US stocks:",
        df[df["market"] == "USA"]["ticker"].nunique()
    )

    print("Total features:", len(FEATURE_COLUMNS))

    print("Total target columns:", len(TARGET_COLUMNS))

    # --------------------------------------------------
    # 2. DATE VALIDATION
    # --------------------------------------------------

    print("\n2. DATE VALIDATION")

    print("-" * 70)

    missing_dates = df["date"].isna().sum()

    print("Missing dates:", missing_dates)

    valid_dates = df["date"].dropna()

    if not valid_dates.empty:

        print("Earliest date:", valid_dates.min())

        print("Latest date:", valid_dates.max())

    # --------------------------------------------------
    # 3. MISSING VALUE VALIDATION
    # --------------------------------------------------

    print("\n3. MISSING VALUE VALIDATION")

    print("-" * 70)

    missing_values = df[REQUIRED_COLUMNS].isna().sum()

    print(missing_values.to_string())

    total_missing = int(missing_values.sum())

    print("\nTotal missing values:", total_missing)

    # --------------------------------------------------
    # 4. INFINITE VALUE VALIDATION
    # --------------------------------------------------

    print("\n4. INFINITE VALUE VALIDATION")

    print("-" * 70)

    infinite_counts = {}

    for column in numerical_columns:

        infinite_counts[column] = int(
            np.isinf(df[column]).sum()
        )

    for column, count in infinite_counts.items():

        print(f"{column}: {count}")

    total_infinite = sum(infinite_counts.values())

    print("\nTotal infinite values:", total_infinite)

    # --------------------------------------------------
    # 5. DUPLICATE VALIDATION
    # --------------------------------------------------

    print("\n5. DUPLICATE VALIDATION")

    print("-" * 70)

    duplicate_count = int(
        df.duplicated(
            subset=["ticker", "date"]
        ).sum()
    )

    print("Duplicate stock-date records:", duplicate_count)

    # --------------------------------------------------
    # 6. RISK LABEL VALIDATION
    # --------------------------------------------------

    print("\n6. RISK LABEL VALIDATION")

    print("-" * 70)

    print("\nOverall risk-label distribution:")

    label_distribution = (
        df["risk_label"]
        .value_counts()
        .reindex(
            ALLOWED_RISK_LABELS,
            fill_value=0
        )
    )

    for label, count in label_distribution.items():

        percentage = (
            count / len(df)
        ) * 100

        print(
            f"{label:10s}: {count:7d} "
            f"({percentage:.2f}%)"
        )

    invalid_labels = (
        ~df["risk_label"].isin(
            ALLOWED_RISK_LABELS
        )
    )

    invalid_label_count = int(invalid_labels.sum())

    print("\nInvalid risk labels:", invalid_label_count)

    # --------------------------------------------------
    # 7. MARKET-WISE LABEL DISTRIBUTION
    # --------------------------------------------------

    print("\n7. MARKET-WISE RISK DISTRIBUTION")

    print("-" * 70)

    market_distribution = pd.crosstab(
        df["market"],
        df["risk_label"],
        normalize="index"
    ) * 100

    print(
        market_distribution.round(2).to_string()
    )

    # --------------------------------------------------
    # 8. STOCK-WISE LABEL DISTRIBUTION
    # --------------------------------------------------

    print("\n8. STOCK-WISE RISK DISTRIBUTION")

    print("-" * 70)

    stock_distribution = pd.crosstab(
        df["ticker"],
        df["risk_label"]
    )

    stock_distribution = stock_distribution.reindex(
        columns=ALLOWED_RISK_LABELS,
        fill_value=0
    )

    stock_distribution["Total"] = (
        stock_distribution.sum(axis=1)
    )

    print(stock_distribution.to_string())

    # --------------------------------------------------
    # 9. FUTURE DRAWDOWN VALIDATION
    # --------------------------------------------------

    print("\n9. FUTURE DRAWDOWN VALIDATION")

    print("-" * 70)

    expected_labels = pd.Series(
        np.select(
            [
                df["future_max_drawdown_63d"]
                > LOW_RISK_THRESHOLD,

                df["future_max_drawdown_63d"]
                > HIGH_RISK_THRESHOLD
            ],
            [
                "Low",
                "Medium"
            ],
            default="High"
        ),
        index=df.index
    )

    label_mismatch = (
        df["risk_label"] != expected_labels
    )

    mismatch_count = int(label_mismatch.sum())

    print("Label-threshold mismatches:", mismatch_count)

    print("\nFuture maximum drawdown statistics:")

    print(
        df["future_max_drawdown_63d"].describe()
    )

    if mismatch_count > 0:

        print("\nMISMATCHED RECORD DETAILS")

        print("-" * 70)

        print(
            df.loc[
                label_mismatch,
                [
                    "date",
                    "ticker",
                    "future_max_drawdown_63d",
                    "risk_label"
                ]
            ].head(20).to_string(index=False)
        )

    # --------------------------------------------------
    # 10. FEATURE VALUE VALIDATION
    # --------------------------------------------------

    print("\n10. FEATURE VALUE VALIDATION")

    print("-" * 70)

    feature_checks = {}

    for column in FEATURE_COLUMNS:

        if column == "rsi_14":

            feature_checks[column] = bool(
                df[column].between(0, 100).all()
            )

        elif column in [
            "volatility_20d",
            "volatility_60d"
        ]:

            feature_checks[column] = bool(
                (df[column] >= 0).all()
            )

        else:

            feature_checks[column] = bool(
                np.isfinite(df[column]).all()
            )

    for column, passed in feature_checks.items():

        status = "PASS" if passed else "FAIL"

        print(f"{column}: {status}")

    # --------------------------------------------------
    # 11. CHRONOLOGICAL ORDER VALIDATION
    # --------------------------------------------------

    print("\n11. CHRONOLOGICAL ORDER VALIDATION")

    print("-" * 70)

    sorted_df = df.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    chronological_order_valid = (
        df.reset_index(drop=True)[
            ["ticker", "date"]
        ].equals(
            sorted_df[
                ["ticker", "date"]
            ]
        )
    )

    print(
        "Dataset sorted by ticker and date:",
        chronological_order_valid
    )

    # Check for repeated or decreasing dates within stocks.
    date_differences = (
        sorted_df.groupby("ticker")["date"]
        .diff()
    )

    invalid_date_order_count = int(
        (date_differences <= pd.Timedelta(0))
        .sum()
    )

    print(
        "Non-increasing stock dates:",
        invalid_date_order_count
    )

    # --------------------------------------------------
    # 12. UNEXPECTED COLUMN VALIDATION
    # --------------------------------------------------

    print("\n12. COLUMN VALIDATION")

    print("-" * 70)

    print("Expected columns:", len(REQUIRED_COLUMNS))

    print("Actual columns:", len(df.columns))

    print("Unexpected columns:", unexpected_columns)

    # --------------------------------------------------
    # 13. FINAL VALIDATION SUMMARY
    # --------------------------------------------------

    print("\n13. FINAL VALIDATION SUMMARY")

    print("-" * 70)

    checks = {
        "Missing required values": total_missing,
        "Infinite numerical values": total_infinite,
        "Duplicate stock-date records": duplicate_count,
        "Invalid risk labels": invalid_label_count,
        "Risk-label threshold mismatches": mismatch_count,
        "Non-increasing stock dates": invalid_date_order_count,
        "Missing dates": int(missing_dates)
    }

    for check, count in checks.items():

        status = "PASS" if count == 0 else "WARNING"

        print(f"{check}: {count} [{status}]")

    feature_validation_passed = all(
        feature_checks.values()
    )

    print(
        "Feature range validation:",
        "PASS" if feature_validation_passed else "WARNING"
    )

    print(
        "Chronological ordering:",
        "PASS" if chronological_order_valid else "WARNING"
    )

    print("\nValidation completed.")

    return df


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

if __name__ == "__main__":

    validate_risk_training_features()
