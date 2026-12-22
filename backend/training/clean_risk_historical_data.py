
"""
MarketMind AI - Risk Prediction Model

Historical Dataset Cleaning

Creates a cleaned historical stock-market dataset
while preserving the original collected dataset.
"""

from pathlib import Path

import pandas as pd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_historical_stock_data.csv"
)

OUTPUT_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_historical_stock_data_cleaned.csv"
)

REQUIRED_COLUMNS = [
    "date",
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
    "ticker",
    "market",
    "country"
]

PRICE_COLUMNS = [
    "Open",
    "High",
    "Low",
    "Close"
]

NUMERIC_COLUMNS = [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume"
]


# --------------------------------------------------
# CLEANING FUNCTION
# --------------------------------------------------

def clean_historical_dataset():

    print("=" * 60)
    print("MARKETMIND AI - HISTORICAL DATA CLEANING")
    print("=" * 60)

    # --------------------------------------------------
    # CHECK INPUT FILE
    # --------------------------------------------------

    if not INPUT_FILE.exists():

        print("\nERROR: Original historical dataset not found.")
        print("Expected location:", INPUT_FILE)

        return None

    # --------------------------------------------------
    # LOAD ORIGINAL DATA
    # --------------------------------------------------

    df = pd.read_csv(INPUT_FILE)

    if df.empty:

        print("\nERROR: Original dataset is empty.")

        return None

    original_count = len(df)

    print("\nOriginal records:", original_count)

    # --------------------------------------------------
    # CHECK REQUIRED COLUMNS
    # --------------------------------------------------

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:

        print("\nERROR: Required columns are missing:")
        print(missing_columns)

        return None

    # --------------------------------------------------
    # CONVERT DATA TYPES
    # --------------------------------------------------

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    for column in NUMERIC_COLUMNS:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    # --------------------------------------------------
    # REMOVE MISSING REQUIRED VALUES
    # --------------------------------------------------

    missing_mask = df[REQUIRED_COLUMNS].isna().any(axis=1)

    missing_count = int(missing_mask.sum())

    df = df.loc[~missing_mask].copy()

    # --------------------------------------------------
    # REMOVE DUPLICATE STOCK-DATE RECORDS
    # --------------------------------------------------

    duplicate_mask = df.duplicated(
        subset=["ticker", "date"],
        keep="first"
    )

    duplicate_count = int(duplicate_mask.sum())

    df = df.loc[~duplicate_mask].copy()

    # --------------------------------------------------
    # REMOVE INVALID PRICES
    # --------------------------------------------------

    invalid_price_mask = (
        df[PRICE_COLUMNS].le(0).any(axis=1)
    )

    invalid_price_count = int(invalid_price_mask.sum())

    df = df.loc[~invalid_price_mask].copy()

    # --------------------------------------------------
    # REMOVE INVALID OHLC RELATIONSHIPS
    # --------------------------------------------------

    high_below_open_or_close = (
        df["High"]
        < df[["Open", "Close"]].max(axis=1)
    )

    low_above_open_or_close = (
        df["Low"]
        > df[["Open", "Close"]].min(axis=1)
    )

    high_below_low = (
        df["High"] < df["Low"]
    )

    invalid_ohlc_mask = (
        high_below_open_or_close
        | low_above_open_or_close
        | high_below_low
    )

    invalid_ohlc_count = int(invalid_ohlc_mask.sum())

    # Display invalid records before removing them.
    if invalid_ohlc_count > 0:

        print("\nINVALID OHLC RECORDS BEING EXCLUDED")

        print("-" * 60)

        print(
            df.loc[
                invalid_ohlc_mask,
                [
                    "date",
                    "ticker",
                    "market",
                    "Open",
                    "High",
                    "Low",
                    "Close"
                ]
            ].to_string(index=False)
        )

    df = df.loc[~invalid_ohlc_mask].copy()

    # --------------------------------------------------
    # REMOVE NEGATIVE VOLUME RECORDS
    # --------------------------------------------------

    negative_volume_mask = df["Volume"] < 0

    negative_volume_count = int(
        negative_volume_mask.sum()
    )

    df = df.loc[~negative_volume_mask].copy()

    # --------------------------------------------------
    # SORT CLEANED DATA
    # --------------------------------------------------

    df = (
        df.sort_values(
            ["ticker", "date"]
        )
        .reset_index(drop=True)
    )

    # --------------------------------------------------
    # SAVE CLEANED DATASET
    # --------------------------------------------------

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        OUTPUT_FILE,
        index=False
    )

    cleaned_count = len(df)

    removed_count = original_count - cleaned_count

    # --------------------------------------------------
    # CLEANING SUMMARY
    # --------------------------------------------------

    print("\n" + "=" * 60)

    print("HISTORICAL DATA CLEANING SUMMARY")

    print("=" * 60)

    print("Original records:", original_count)

    print("Records with missing required values:", missing_count)

    print("Duplicate records removed:", duplicate_count)

    print("Invalid price records removed:", invalid_price_count)

    print("Invalid OHLC records removed:", invalid_ohlc_count)

    print("Negative volume records removed:", negative_volume_count)

    print("-" * 60)

    print("Total records removed:", removed_count)

    print("Final cleaned records:", cleaned_count)

    print(
        "Unique stocks remaining:",
        df["ticker"].nunique()
    )

    print(
        "Indian stocks remaining:",
        df[df["market"] == "NSE"]["ticker"].nunique()
    )

    print(
        "US stocks remaining:",
        df[df["market"] == "USA"]["ticker"].nunique()
    )

    print("-" * 60)

    print("Original dataset preserved:", INPUT_FILE)

    print("Cleaned dataset saved:", OUTPUT_FILE)

    print("\nCleaning completed successfully.")

    return df


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

if __name__ == "__main__":

    clean_historical_dataset()
