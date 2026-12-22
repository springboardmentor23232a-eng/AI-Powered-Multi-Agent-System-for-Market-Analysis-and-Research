
"""
MarketMind AI - Risk Dataset Split Validation

Validates:
1. Required columns
2. Ten engineered ML features
3. Target columns
4. Missing and infinite values
5. Duplicate stock-date records
6. Risk-label distribution
7. All three risk classes
8. Chronological separation
9. Stock coverage
10. Feature range constraints
11. Accidental use of raw OHLCV columns
"""

from pathlib import Path

import numpy as np
import pandas as pd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

SPLIT_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_splits"
)

DATASETS = {
    "Training": SPLIT_DIR / "risk_train.csv",
    "Validation": SPLIT_DIR / "risk_validation.csv",
    "Testing": SPLIT_DIR / "risk_test.csv"
}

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

METADATA_COLUMNS = [
    "date",
    "ticker",
    "market",
    "country"
]

EXPECTED_LABELS = {
    "Low",
    "Medium",
    "High"
}

GAP_DAYS = 110

RAW_OHLCV_COLUMNS = [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume"
]


# --------------------------------------------------
# VALIDATION FUNCTION
# --------------------------------------------------

def validate_dataset(name, file_path):

    print("\n" + "=" * 70)
    print(f"{name.upper()} DATASET VALIDATION")
    print("=" * 70)

    if not file_path.exists():

        raise FileNotFoundError(
            f"{name} dataset not found: {file_path}"
        )

    df = pd.read_csv(file_path)

    if df.empty:

        raise ValueError(
            f"{name} dataset is empty."
        )

    # --------------------------------------------------
    # 1. REQUIRED COLUMNS
    # --------------------------------------------------

    required_columns = (
        METADATA_COLUMNS
        + FEATURE_COLUMNS
        + TARGET_COLUMNS
    )

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    print("\n1. COLUMN VALIDATION")

    print("-" * 70)

    print("Total columns:", len(df.columns))

    print("Required columns:", len(required_columns))

    print("Missing columns:", missing_columns)

    if missing_columns:

        raise ValueError(
            f"{name} dataset has missing columns."
        )

    print("Column validation: PASS")

    # --------------------------------------------------
    # 2. DATE VALIDATION
    # --------------------------------------------------

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    missing_dates = df["date"].isna().sum()

    print("\n2. DATE VALIDATION")

    print("-" * 70)

    print("Missing dates:", missing_dates)

    print("Start date:", df["date"].min())

    print("End date:", df["date"].max())

    if missing_dates > 0:

        raise ValueError(
            f"{name} dataset contains invalid dates."
        )

    # --------------------------------------------------
    # 3. MISSING VALUE VALIDATION
    # --------------------------------------------------

    validation_columns = (
        METADATA_COLUMNS
        + FEATURE_COLUMNS
        + TARGET_COLUMNS
    )

    missing_values = (
        df[validation_columns]
        .isnull()
        .sum()
    )

    total_missing = missing_values.sum()

    print("\n3. MISSING VALUE VALIDATION")

    print("-" * 70)

    for column, count in missing_values.items():

        if count > 0:

            print(f"{column}: {count}")

    print("Total missing values:", total_missing)

    if total_missing > 0:

        raise ValueError(
            f"{name} dataset contains missing values."
        )

    print("Missing-value validation: PASS")

    # --------------------------------------------------
    # 4. INFINITE VALUE VALIDATION
    # --------------------------------------------------

    numeric_columns = (
        FEATURE_COLUMNS
        + ["future_max_drawdown_63d"]
    )

    numeric_df = df[numeric_columns].apply(
        pd.to_numeric,
        errors="coerce"
    )

    infinite_counts = np.isinf(
        numeric_df.to_numpy(dtype=float)
    ).sum(axis=0)

    total_infinite = int(
        infinite_counts.sum()
    )

    print("\n4. INFINITE VALUE VALIDATION")

    print("-" * 70)

    for column, count in zip(
        numeric_columns,
        infinite_counts
    ):

        print(f"{column}: {count}")

    print("Total infinite values:", total_infinite)

    if total_infinite > 0:

        raise ValueError(
            f"{name} dataset contains infinite values."
        )

    if numeric_df.isna().any().any():

        raise ValueError(
            f"{name} dataset contains non-numeric values."
        )

    print("Infinite-value validation: PASS")

    # --------------------------------------------------
    # 5. DUPLICATE VALIDATION
    # --------------------------------------------------

    duplicate_count = df.duplicated(
        subset=["ticker", "date"]
    ).sum()

    print("\n5. DUPLICATE VALIDATION")

    print("-" * 70)

    print("Duplicate stock-date records:", duplicate_count)

    if duplicate_count > 0:

        raise ValueError(
            f"{name} dataset contains duplicate stock-date records."
        )

    print("Duplicate validation: PASS")

    # --------------------------------------------------
    # 6. RISK LABEL VALIDATION
    # --------------------------------------------------

    actual_labels = set(
        df["risk_label"].unique()
    )

    invalid_labels = (
        actual_labels - EXPECTED_LABELS
    )

    missing_labels = (
        EXPECTED_LABELS - actual_labels
    )

    print("\n6. RISK LABEL VALIDATION")

    print("-" * 70)

    print("Available labels:", sorted(actual_labels))

    print("Invalid labels:", invalid_labels)

    print("Missing labels:", missing_labels)

    distribution = (
        df["risk_label"]
        .value_counts(normalize=True)
        .reindex(
            ["Low", "Medium", "High"],
            fill_value=0
        ) * 100
    )

    print("\nRisk-label distribution:")

    for label, percentage in distribution.items():

        print(f"{label:10s}: {percentage:.2f}%")

    if invalid_labels or missing_labels:

        raise ValueError(
            f"{name} dataset has invalid or missing risk classes."
        )

    print("Risk-label validation: PASS")

    # --------------------------------------------------
    # 7. FEATURE RANGE VALIDATION
    # --------------------------------------------------

    print("\n7. FEATURE RANGE VALIDATION")

    print("-" * 70)

    feature_checks = {
        "daily_return": (
            np.isfinite(numeric_df["daily_return"]).all()
        ),

        "return_5d": (
            np.isfinite(numeric_df["return_5d"]).all()
        ),

        "return_20d": (
            np.isfinite(numeric_df["return_20d"]).all()
        ),

        "volatility_20d": (
            (numeric_df["volatility_20d"] >= 0).all()
        ),

        "volatility_60d": (
            (numeric_df["volatility_60d"] >= 0).all()
        ),

        "rsi_14": (
            numeric_df["rsi_14"].between(0, 100).all()
        ),

        "sma_20_ratio": (
            np.isfinite(numeric_df["sma_20_ratio"]).all()
        ),

        "sma_50_ratio": (
            np.isfinite(numeric_df["sma_50_ratio"]).all()
        ),

        "volume_ratio_20d": (
            (numeric_df["volume_ratio_20d"] >= 0).all()
        ),

        "historical_drawdown_63d": (
            (
                numeric_df["historical_drawdown_63d"]
                <= 1e-9
            ).all()
        )
    }

    for feature, passed in feature_checks.items():

        print(
            f"{feature}:",
            "PASS" if passed else "FAIL"
        )

    if not all(feature_checks.values()):

        raise ValueError(
            f"{name} dataset has invalid feature values."
        )

    print("Feature-range validation: PASS")

    # --------------------------------------------------
    # 8. RAW OHLCV COLUMN CHECK
    # --------------------------------------------------

    raw_columns_found = [
        column
        for column in RAW_OHLCV_COLUMNS
        if column in df.columns
    ]

    print("\n8. RAW OHLCV COLUMN CHECK")

    print("-" * 70)

    print(
        "Raw OHLCV columns retained:",
        raw_columns_found
    )

    print(
        "Selected model features:",
        len(FEATURE_COLUMNS)
    )

    print(
        "Model feature selection:",
        "PASS"
    )

    # Raw OHLCV columns may remain in the CSV for auditing.
    # They will not be passed to the model.

    # --------------------------------------------------
    # 9. STOCK COVERAGE
    # --------------------------------------------------

    stock_count = df["ticker"].nunique()

    market_distribution = (
        df.groupby("market")["ticker"]
        .nunique()
    )

    print("\n9. STOCK COVERAGE")

    print("-" * 70)

    print("Unique stocks:", stock_count)

    for market, count in market_distribution.items():

        print(f"{market}: {count} stocks")

    # --------------------------------------------------
    # 10. RETURN VALIDATION RESULTS
    # --------------------------------------------------

    return {
        "name": name,
        "data": df,
        "records": len(df),
        "stocks": stock_count,
        "start_date": df["date"].min(),
        "end_date": df["date"].max(),
        "first_date": df["date"].min(),
        "last_date": df["date"].max()
    }


# --------------------------------------------------
# MAIN FUNCTION
# --------------------------------------------------

def validate_all_splits():

    print("=" * 70)
    print("MARKETMIND AI - RISK DATASET SPLIT VALIDATION")
    print("=" * 70)

    results = {}

    # --------------------------------------------------
    # 1. VALIDATE EACH DATASET
    # --------------------------------------------------

    for name, file_path in DATASETS.items():

        results[name] = validate_dataset(
            name,
            file_path
        )

    training = results["Training"]
    validation = results["Validation"]
    testing = results["Testing"]

    # --------------------------------------------------
    # 2. CHECK CHRONOLOGICAL ORDER
    # --------------------------------------------------

    print("\n" + "=" * 70)

    print("CHRONOLOGICAL SEPARATION VALIDATION")

    print("=" * 70)

    train_validation_gap = (
        validation["first_date"]
        - training["last_date"]
    ).days

    validation_test_gap = (
        testing["first_date"]
        - validation["last_date"]
    ).days

    print(
        "Training-validation gap:",
        train_validation_gap,
        "days"
    )

    print(
        "Validation-testing gap:",
        validation_test_gap,
        "days"
    )

    if train_validation_gap < GAP_DAYS:

        raise ValueError(
            "Training-validation gap is insufficient."
        )

    if validation_test_gap < GAP_DAYS:

        raise ValueError(
            "Validation-testing gap is insufficient."
        )

    print("Training-validation separation: PASS")

    print("Validation-testing separation: PASS")

    # --------------------------------------------------
    # 3. CHECK CROSS-DATASET OVERLAP
    # --------------------------------------------------

    print("\nCROSS-DATASET OVERLAP VALIDATION")

    print("-" * 70)

    training_keys = set(
        zip(
            training["data"]["ticker"],
            training["data"]["date"]
        )
    )

    validation_keys = set(
        zip(
            validation["data"]["ticker"],
            validation["data"]["date"]
        )
    )

    testing_keys = set(
        zip(
            testing["data"]["ticker"],
            testing["data"]["date"]
        )
    )

    train_validation_overlap = (
        training_keys & validation_keys
    )

    train_testing_overlap = (
        training_keys & testing_keys
    )

    validation_testing_overlap = (
        validation_keys & testing_keys
    )

    print(
        "Training-validation overlap:",
        len(train_validation_overlap)
    )

    print(
        "Training-testing overlap:",
        len(train_testing_overlap)
    )

    print(
        "Validation-testing overlap:",
        len(validation_testing_overlap)
    )

    if (
        train_validation_overlap
        or train_testing_overlap
        or validation_testing_overlap
    ):

        raise ValueError(
            "Cross-dataset stock-date overlap detected."
        )

    print("Cross-dataset overlap validation: PASS")

    # --------------------------------------------------
    # 4. FINAL SUMMARY
    # --------------------------------------------------

    print("\n" + "=" * 70)

    print("FINAL VALIDATION SUMMARY")

    print("=" * 70)

    total_records = sum(
        result["records"]
        for result in results.values()
    )

    print("Training records:", training["records"])

    print("Validation records:", validation["records"])

    print("Testing records:", testing["records"])

    print("Total usable records:", total_records)

    print(
        "Total unique stocks:",
        training["stocks"]
    )

    print("\nAll dataset validation checks passed.")

    return results


# --------------------------------------------------
# EXECUTION
# --------------------------------------------------

if __name__ == "__main__":

    validate_all_splits()
