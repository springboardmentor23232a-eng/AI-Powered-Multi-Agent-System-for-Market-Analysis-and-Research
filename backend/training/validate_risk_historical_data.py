
"""
MarketMind AI - Risk Prediction Model

Historical Dataset Validation

Checks the quality and completeness of the
collected Indian and US stock-market data.
"""

from pathlib import Path

import pandas as pd


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_historical_stock_data.csv"
)


# --------------------------------------------------
# VALIDATION FUNCTION
# --------------------------------------------------

def validate_historical_dataset():

    print("=" * 60)
    print("MARKETMIND AI - HISTORICAL DATA VALIDATION")
    print("=" * 60)

    # --------------------------------------------------
    # CHECK DATASET EXISTENCE
    # --------------------------------------------------

    if not DATASET_FILE.exists():

        print("\nERROR: Historical dataset not found.")
        print("Expected location:", DATASET_FILE)

        return None

    df = pd.read_csv(DATASET_FILE)

    if df.empty:

        print("\nERROR: Historical dataset is empty.")

        return None

    required_columns = [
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

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:

        print("\nERROR: Required columns are missing:")
        print(missing_columns)

        return None

    # --------------------------------------------------
    # DATA TYPE CONVERSION
    # --------------------------------------------------

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    numerical_columns = [
        "Open",
        "High",
        "Low",
        "Close",
        "Volume"
    ]

    for column in numerical_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    # --------------------------------------------------
    # 1. DATASET OVERVIEW
    # --------------------------------------------------

    print("\n1. DATASET OVERVIEW")

    print("-" * 60)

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

    print(
        "Indian records:",
        len(df[df["market"] == "NSE"])
    )

    print(
        "US records:",
        len(df[df["market"] == "USA"])
    )

    # --------------------------------------------------
    # 2. DATE VALIDATION
    # --------------------------------------------------

    print("\n2. DATE VALIDATION")

    print("-" * 60)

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

    print("-" * 60)

    missing_values = df[required_columns].isna().sum()

    print(missing_values.to_string())

    total_missing_values = missing_values.sum()

    print("\nTotal missing required values:", total_missing_values)

    # --------------------------------------------------
    # 4. DUPLICATE VALIDATION
    # --------------------------------------------------

    print("\n4. DUPLICATE VALIDATION")

    print("-" * 60)

    duplicate_count = df.duplicated(
        subset=["ticker", "date"],
        keep=False
    ).sum()

    print("Duplicate stock-date records:", duplicate_count)

    if duplicate_count > 0:

        print("\nDUPLICATE RECORD DETAILS")

        duplicate_records = df.loc[
            df.duplicated(
                subset=["ticker", "date"],
                keep=False
            ),
            ["date", "ticker", "market", "Open", "High", "Low", "Close"]
        ]

        print(
            duplicate_records
            .sort_values(["ticker", "date"])
            .to_string(index=False)
        )

    # --------------------------------------------------
    # 5. PRICE VALIDATION
    # --------------------------------------------------

    print("\n5. PRICE VALIDATION")

    print("-" * 60)

    price_columns = [
        "Open",
        "High",
        "Low",
        "Close"
    ]

    # Identify rows with missing or non-numeric prices.
    missing_price_values = df[price_columns].isna().any(axis=1)

    # Identify zero or negative prices.
    non_positive_prices = (
        df[price_columns].le(0).any(axis=1)
        & ~missing_price_values
    )

    invalid_prices = (
        missing_price_values
        | non_positive_prices
    )

    print("Invalid price records:", invalid_prices.sum())

    # --------------------------------------------------
    # OHLC RELATIONSHIP VALIDATION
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

    # Do not count rows with missing or non-positive prices
    # as OHLC relationship violations.
    valid_price_rows = ~invalid_prices

    invalid_ohlc = (
        (
            high_below_open_or_close
            | low_above_open_or_close
            | high_below_low
        )
        & valid_price_rows
    )

    print(
        "Invalid OHLC relationships:",
        invalid_ohlc.sum()
    )

    # --------------------------------------------------
    # DISPLAY INVALID OHLC RECORDS
    # --------------------------------------------------

    if invalid_ohlc.any():

        print("\nINVALID OHLC RECORD DETAILS")

        print("-" * 60)

        invalid_records = df.loc[
            invalid_ohlc,
            [
                "date",
                "ticker",
                "market",
                "Open",
                "High",
                "Low",
                "Close"
            ]
        ].copy()

        invalid_records["high_below_open_or_close"] = (
            invalid_records["High"]
            < invalid_records[["Open", "Close"]].max(axis=1)
        )

        invalid_records["low_above_open_or_close"] = (
            invalid_records["Low"]
            > invalid_records[["Open", "Close"]].min(axis=1)
        )

        invalid_records["high_below_low"] = (
            invalid_records["High"]
            < invalid_records["Low"]
        )

        print(
            invalid_records.to_string(index=False)
        )

        print("\nOHLC VALIDATION EXPLANATION")

        print("-" * 60)

        print(
            "high_below_open_or_close = High is below Open or Close."
        )

        print(
            "low_above_open_or_close = Low is above Open or Close."
        )

        print(
            "high_below_low = High is below Low."
        )

    else:

        print("\nNo invalid OHLC records found.")

    # --------------------------------------------------
    # VOLUME VALIDATION
    # --------------------------------------------------

    missing_volume = df["Volume"].isna()

    negative_volume = (
        df["Volume"] < 0
    ) & ~missing_volume

    invalid_volume = (
        missing_volume | negative_volume
    )

    print("\nNegative volume records:", negative_volume.sum())

    print("Missing volume records:", missing_volume.sum())

    # --------------------------------------------------
    # 6. RECORDS PER STOCK
    # --------------------------------------------------

    print("\n6. RECORDS PER STOCK")

    print("-" * 60)

    stock_counts = (
        df.groupby(["market", "ticker"])
        .size()
        .reset_index(name="records")
        .sort_values(["market", "ticker"])
    )

    print(stock_counts.to_string(index=False))

    if not stock_counts.empty:

        print(
            "\nMinimum records per stock:",
            stock_counts["records"].min()
        )

        print(
            "Maximum records per stock:",
            stock_counts["records"].max()
        )

    # --------------------------------------------------
    # 7. VALIDATION SUMMARY
    # --------------------------------------------------

    print("\n7. VALIDATION SUMMARY")

    print("-" * 60)

    checks = {
        "Missing dates": missing_dates,
        "Missing required values": total_missing_values,
        "Duplicate records": duplicate_count,
        "Invalid prices": invalid_prices.sum(),
        "Invalid OHLC relationships": invalid_ohlc.sum(),
        "Negative volumes": negative_volume.sum(),
        "Missing volumes": missing_volume.sum()
    }

    for check, count in checks.items():

        status = "PASS" if count == 0 else "WARNING"

        print(f"{check}: {count} [{status}]")

    print("\nValidation completed.")

    # Return the inspected dataset.
    return df


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

if __name__ == "__main__":

    validate_historical_dataset()
