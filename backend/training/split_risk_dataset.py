
"""
MarketMind AI - Hybrid ML-Based Risk Analysis Agent

Optimized chronological dataset splitting.

Target allocation:
- Training: 70%
- Validation: 15%
- Testing: 15%

A minimum 110-calendar-day gap is maintained
between datasets to reduce overlapping target windows.

The original feature dataset is never modified.
"""

from pathlib import Path

import numpy as np
import pandas as pd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_training_features.csv"
)

OUTPUT_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_splits"
)

TRAIN_RATIO = 0.70
VALIDATION_RATIO = 0.15
TEST_RATIO = 0.15

GAP_DAYS = 110

EXPECTED_LABELS = {
    "Low",
    "Medium",
    "High"
}


# --------------------------------------------------
# MAIN FUNCTION
# --------------------------------------------------

def split_risk_dataset():

    print("=" * 70)
    print("MARKETMIND AI - OPTIMIZED CHRONOLOGICAL DATASET SPLITTING")
    print("=" * 70)

    # --------------------------------------------------
    # 1. LOAD DATASET
    # --------------------------------------------------

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Dataset not found: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    if df.empty:

        raise ValueError("Dataset is empty.")

    required_columns = [
        "date",
        "ticker",
        "risk_label"
    ]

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
        errors="raise"
    )

    df = df.sort_values(
        ["date", "ticker"]
    ).reset_index(drop=True)

    unique_dates = pd.DatetimeIndex(
        sorted(df["date"].unique())
    )

    total_dates = len(unique_dates)
    total_records = len(df)

    print("\n1. DATASET OVERVIEW")

    print("-" * 70)

    print("Total records:", total_records)
    print("Unique dates:", total_dates)
    print("Unique stocks:", df["ticker"].nunique())
    print("Earliest date:", unique_dates.min())
    print("Latest date:", unique_dates.max())

    # --------------------------------------------------
    # 2. VALIDATE CONFIGURATION
    # --------------------------------------------------

    if not np.isclose(
        TRAIN_RATIO + VALIDATION_RATIO + TEST_RATIO,
        1.0
    ):

        raise ValueError(
            "Split ratios must add up to 1.0."
        )

    if total_dates < 500:

        raise ValueError(
            "Insufficient dates for chronological splitting."
        )

    # --------------------------------------------------
    # 3. COUNT RECORDS FOR EACH DATE
    # --------------------------------------------------

    records_per_date = (
        df.groupby("date")
        .size()
        .reindex(unique_dates, fill_value=0)
        .to_numpy()
    )

    cumulative_records = np.concatenate([
        [0],
        np.cumsum(records_per_date)
    ])

    # --------------------------------------------------
    # 4. FIND OPTIMAL TWO BOUNDARIES
    # --------------------------------------------------

    # We search for both boundaries together.
    #
    # The objective is to minimize the squared difference
    # between actual and target record proportions.
    #
    # Date groups remain intact.

    best_split = None
    best_score = float("inf")

    gap = pd.Timedelta(days=GAP_DAYS)

    # Candidate first boundary: last training date.
    for train_end_index in range(total_dates):

        train_end_date = unique_dates[train_end_index]

        validation_start_date = train_end_date + gap

        validation_start_index = unique_dates.searchsorted(
            validation_start_date,
            side="left"
        )

        if validation_start_index >= total_dates - 2:

            continue

        training_records = cumulative_records[
            train_end_index + 1
        ]

        if training_records == 0:

            continue

        # Candidate second boundary: last validation date.
        for validation_end_index in range(
            validation_start_index,
            total_dates - 1
        ):

            validation_end_date = unique_dates[
                validation_end_index
            ]

            testing_start_date = (
                validation_end_date + gap
            )

            testing_start_index = unique_dates.searchsorted(
                testing_start_date,
                side="left"
            )

            if testing_start_index >= total_dates:

                continue

            validation_records = (
                cumulative_records[validation_end_index + 1]
                - cumulative_records[validation_start_index]
            )

            testing_records = (
                cumulative_records[total_dates]
                - cumulative_records[testing_start_index]
            )

            if (
                validation_records == 0
                or testing_records == 0
            ):

                continue

            usable_records = (
                training_records
                + validation_records
                + testing_records
            )

            actual_train = (
                training_records / usable_records
            )

            actual_validation = (
                validation_records / usable_records
            )

            actual_test = (
                testing_records / usable_records
            )

            score = (
                (actual_train - TRAIN_RATIO) ** 2
                + (actual_validation - VALIDATION_RATIO) ** 2
                + (actual_test - TEST_RATIO) ** 2
            )

            if score < best_score:

                best_score = score

                best_split = {
                    "train_end_index": train_end_index,
                    "validation_start_index": validation_start_index,
                    "validation_end_index": validation_end_index,
                    "test_start_index": testing_start_index,
                    "train_end_date": train_end_date,
                    "validation_start_date": unique_dates[
                        validation_start_index
                    ],
                    "validation_end_date": validation_end_date,
                    "test_start_date": unique_dates[
                        testing_start_index
                    ],
                    "training_records": training_records,
                    "validation_records": validation_records,
                    "testing_records": testing_records,
                    "usable_records": usable_records
                }

    if best_split is None:

        raise ValueError(
            "No valid chronological split could be found."
        )

    # --------------------------------------------------
    # 5. EXTRACT SELECTED BOUNDARIES
    # --------------------------------------------------

    train_end_date = best_split["train_end_date"]

    validation_start_date = best_split[
        "validation_start_date"
    ]

    validation_end_date = best_split[
        "validation_end_date"
    ]

    test_start_date = best_split["test_start_date"]

    print("\n2. OPTIMIZED CHRONOLOGICAL BOUNDARIES")

    print("-" * 70)

    print("Training end:", train_end_date)

    print("Validation start:", validation_start_date)

    print("Validation end:", validation_end_date)

    print("Testing start:", test_start_date)

    print("Testing end:", unique_dates.max())

    print("Required gap:", GAP_DAYS, "calendar days")

    # --------------------------------------------------
    # 6. CREATE DATASETS
    # --------------------------------------------------

    training_df = df[
        df["date"] <= train_end_date
    ].copy()

    validation_df = df[
        (df["date"] >= validation_start_date)
        & (df["date"] <= validation_end_date)
    ].copy()

    testing_df = df[
        df["date"] >= test_start_date
    ].copy()

    datasets = [
        ("Training", training_df),
        ("Validation", validation_df),
        ("Testing", testing_df)
    ]

    # --------------------------------------------------
    # 7. VALIDATE DATASETS
    # --------------------------------------------------

    for name, dataset in datasets:

        if dataset.empty:

            raise ValueError(
                f"{name} dataset is empty."
            )

        actual_labels = set(
            dataset["risk_label"].dropna().unique()
        )

        missing_labels = (
            EXPECTED_LABELS - actual_labels
        )

        if missing_labels:

            raise ValueError(
                f"{name} dataset is missing classes: "
                f"{missing_labels}"
            )

    # --------------------------------------------------
    # 8. VALIDATE CHRONOLOGICAL GAPS
    # --------------------------------------------------

    train_last_date = training_df["date"].max()

    validation_first_date = validation_df["date"].min()

    validation_last_date = validation_df["date"].max()

    test_first_date = testing_df["date"].min()

    train_validation_gap = (
        validation_first_date - train_last_date
    ).days

    validation_test_gap = (
        test_first_date - validation_last_date
    ).days

    if train_validation_gap < GAP_DAYS:

        raise ValueError(
            "Training-validation gap validation failed."
        )

    if validation_test_gap < GAP_DAYS:

        raise ValueError(
            "Validation-testing gap validation failed."
        )

    # --------------------------------------------------
    # 9. VALIDATE STOCK COVERAGE
    # --------------------------------------------------

    original_stocks = set(
        df["ticker"].unique()
    )

    for name, dataset in datasets:

        dataset_stocks = set(
            dataset["ticker"].unique()
        )

        if dataset_stocks != original_stocks:

            raise ValueError(
                f"{name} dataset has incomplete stock coverage."
            )

    # --------------------------------------------------
    # 10. DISPLAY FINAL DISTRIBUTION
    # --------------------------------------------------

    usable_records = sum(
        len(dataset)
        for _, dataset in datasets
    )

    print("\n3. FINAL DATASET DISTRIBUTION")

    print("-" * 70)

    for name, dataset in datasets:

        percentage = (
            len(dataset) / usable_records
        ) * 100

        print(f"\n{name.upper()}")

        print("Records:", len(dataset))

        print(
            f"Usable-data percentage: {percentage:.2f}%"
        )

        print(
            "Unique stocks:",
            dataset["ticker"].nunique()
        )

        print("Start date:", dataset["date"].min())

        print("End date:", dataset["date"].max())

        print("\nRisk-label distribution:")

        distribution = (
            dataset["risk_label"]
            .value_counts(normalize=True)
            .reindex(
                ["Low", "Medium", "High"],
                fill_value=0
            ) * 100
        )

        for label, value in distribution.items():

            print(f"{label:10s}: {value:.2f}%")

    # --------------------------------------------------
    # 11. GAP VALIDATION SUMMARY
    # --------------------------------------------------

    print("\n4. GAP VALIDATION")

    print("-" * 70)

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

    print("Training-validation: PASS")

    print("Validation-testing: PASS")

    # --------------------------------------------------
    # 12. SAVE OUTPUTS
    # --------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    output_files = {
        "training": OUTPUT_DIR / "risk_train.csv",
        "validation": OUTPUT_DIR / "risk_validation.csv",
        "testing": OUTPUT_DIR / "risk_test.csv"
    }

    # Save only after all validation checks pass.

    training_df.to_csv(
        output_files["training"],
        index=False
    )

    validation_df.to_csv(
        output_files["validation"],
        index=False
    )

    testing_df.to_csv(
        output_files["testing"],
        index=False
    )

    print("\n5. OUTPUT FILES")

    print("-" * 70)

    for name, path in output_files.items():

        print(f"{name.capitalize()}: {path}")

    print("\nOptimized chronological splitting completed.")

    return {
        "training": training_df,
        "validation": validation_df,
        "testing": testing_df
    }


# --------------------------------------------------
# EXECUTION
# --------------------------------------------------

if __name__ == "__main__":

    split_risk_dataset()
