
from pathlib import Path

import pandas as pd


# ============================================================
# MARKETMIND AI - ROLLING CHRONOLOGICAL VALIDATION WINDOWS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_PATH = (
    BASE_DIR / "datasets" / "risk_training_features.csv"
)

OUTPUT_DIR = BASE_DIR / "datasets" / "risk_rolling_validation"

GAP_DAYS = 110

# The existing final test period starts here.
# Do not use records from this date onward.
TEST_START_DATE = pd.Timestamp("2026-02-11")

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

# Expanding training windows and chronological validation periods.
ROLLING_WINDOWS = [
    {
        "fold": 1,
        "training_end": "2023-06-30",
        "validation_start": "2023-10-18",
        "validation_end": "2024-04-17",
    },
    {
        "fold": 2,
        "training_end": "2023-12-31",
        "validation_start": "2024-04-19",
        "validation_end": "2024-10-17",
    },
    {
        "fold": 3,
        "training_end": "2024-06-30",
        "validation_start": "2024-10-18",
        "validation_end": "2025-04-17",
    },
    {
        "fold": 4,
        "training_end": "2024-12-06",
        "validation_start": "2025-03-26",
        "validation_end": "2025-10-24",
    },
]

RISK_LABELS = ["Low", "Medium", "High"]


def main():

    print("=" * 70)
    print("MARKETMIND AI - ROLLING VALIDATION WINDOW DIAGNOSTICS")
    print("=" * 70)

    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATASET_PATH}"
        )

    # --------------------------------------------------------
    # 1. Load dataset
    # --------------------------------------------------------

    print("\n1. LOADING FEATURE DATASET")
    print("-" * 70)

    df = pd.read_csv(DATASET_PATH)

    required_columns = (
        FEATURE_COLUMNS
        + ["date", "ticker", "market", "risk_label"]
    )

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    if df["date"].isna().any():
        raise ValueError("Invalid dates found in dataset.")

    if df[required_columns].isnull().any().any():
        raise ValueError(
            "Missing values found in required columns."
        )

    # Exclude the final test period entirely.
    pre_test_df = df[
        df["date"] < TEST_START_DATE
    ].copy()

    print("Original records:", len(df))
    print("Pre-test records:", len(pre_test_df))
    print("Pre-test earliest date:", pre_test_df["date"].min().date())
    print("Pre-test latest date:", pre_test_df["date"].max().date())

    # --------------------------------------------------------
    # 2. Validate rolling windows
    # --------------------------------------------------------

    print("\n2. VALIDATING CHRONOLOGICAL WINDOWS")
    print("-" * 70)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    summary = []

    for window in ROLLING_WINDOWS:

        fold = window["fold"]

        training_end = pd.Timestamp(
            window["training_end"]
        )

        validation_start = pd.Timestamp(
            window["validation_start"]
        )

        validation_end = pd.Timestamp(
            window["validation_end"]
        )

        actual_gap = (
            validation_start - training_end
        ).days

        print(f"\nFOLD {fold}")
        print("-" * 70)

        print("Training end:", training_end.date())
        print("Validation start:", validation_start.date())
        print("Validation end:", validation_end.date())
        print("Gap:", actual_gap, "calendar days")

        if actual_gap < GAP_DAYS:
            raise ValueError(
                f"Fold {fold}: Insufficient chronological gap."
            )

        if validation_start > validation_end:
            raise ValueError(
                f"Fold {fold}: Invalid validation dates."
            )

        if validation_end >= TEST_START_DATE:
            raise ValueError(
                f"Fold {fold}: Validation overlaps final test period."
            )

        # Expanding training window.
        training_df = pre_test_df[
            pre_test_df["date"] <= training_end
        ].copy()

        validation_df = pre_test_df[
            (pre_test_df["date"] >= validation_start)
            & (pre_test_df["date"] <= validation_end)
        ].copy()

        if training_df.empty or validation_df.empty:
            raise ValueError(
                f"Fold {fold}: Empty training or validation dataset."
            )

        # ----------------------------------------------------
        # 3. Dataset statistics
        # ----------------------------------------------------

        print("\nTRAINING DATA")
        print("Records:", len(training_df))
        print("Stocks:", training_df["ticker"].nunique())
        print(
            "Date range:",
            training_df["date"].min().date(),
            "to",
            training_df["date"].max().date()
        )

        print("\nVALIDATION DATA")
        print("Records:", len(validation_df))
        print("Stocks:", validation_df["ticker"].nunique())
        print(
            "Date range:",
            validation_df["date"].min().date(),
            "to",
            validation_df["date"].max().date()
        )

        # Check market coverage.
        for market in ["NSE", "USA"]:

            market_train = training_df[
                training_df["market"] == market
            ]

            market_validation = validation_df[
                validation_df["market"] == market
            ]

            print(f"\n{market} MARKET")
            print(
                "Training records:",
                len(market_train)
            )
            print(
                "Validation records:",
                len(market_validation)
            )
            print(
                "Validation stocks:",
                market_validation["ticker"].nunique()
            )

            if market_validation.empty:
                raise ValueError(
                    f"Fold {fold}: No {market} validation records."
                )

        # ----------------------------------------------------
        # 4. Risk-label distribution
        # ----------------------------------------------------

        print("\nVALIDATION RISK-LABEL DISTRIBUTION")

        distribution = (
            validation_df["risk_label"]
            .value_counts(normalize=True)
            .reindex(RISK_LABELS, fill_value=0)
            * 100
        )

        for label, percentage in distribution.items():
            print(f"{label}: {percentage:.2f}%")

        # ----------------------------------------------------
        # 5. Save separate fold datasets
        # ----------------------------------------------------

        training_path = (
            OUTPUT_DIR / f"risk_fold_{fold}_train.csv"
        )

        validation_path = (
            OUTPUT_DIR / f"risk_fold_{fold}_validation.csv"
        )

        training_df.to_csv(
            training_path,
            index=False
        )

        validation_df.to_csv(
            validation_path,
            index=False
        )

        print("\nFiles saved:")
        print(training_path)
        print(validation_path)

        summary.append({
            "fold": fold,
            "training_records": len(training_df),
            "validation_records": len(validation_df),
            "training_stocks": training_df["ticker"].nunique(),
            "validation_stocks": validation_df["ticker"].nunique(),
            "training_end": training_end.date(),
            "validation_start": validation_start.date(),
            "validation_end": validation_end.date(),
            "gap_days": actual_gap,
            "low_percentage": distribution["Low"],
            "medium_percentage": distribution["Medium"],
            "high_percentage": distribution["High"],
        })

    # --------------------------------------------------------
    # 6. Final summary
    # --------------------------------------------------------

    summary_df = pd.DataFrame(summary)

    print("\n" + "=" * 70)
    print("ROLLING VALIDATION SUMMARY")
    print("=" * 70)

    print(summary_df.to_string(index=False))

    print("\n" + "=" * 70)
    print("ROLLING WINDOW VALIDATION COMPLETED")
    print("Original datasets and trained model were not modified.")
    print("Final test-period records were excluded.")
    print("=" * 70)


if __name__ == "__main__":
    main()
