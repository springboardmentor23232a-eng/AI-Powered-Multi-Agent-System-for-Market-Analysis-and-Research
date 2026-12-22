
"""
MarketMind AI - Risk Prediction Model

Historical Stock Data Collection

Downloads five years of daily historical OHLCV
data for the configured Indian and US stocks.
"""

import logging
from pathlib import Path

import pandas as pd
import yfinance as yf

from risk_stock_universe import get_risk_stock_universe


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

DATASET_DIR = BASE_DIR / "datasets"

OUTPUT_FILE = DATASET_DIR / "risk_historical_stock_data.csv"

HISTORICAL_PERIOD = "5y"

DATA_INTERVAL = "1d"


# --------------------------------------------------
# LOGGING CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# DOWNLOAD HISTORICAL DATA
# --------------------------------------------------

def download_stock_data(stock):

    ticker = stock["ticker"]
    market = stock["market"]
    country = stock["country"]

    logger.info("Downloading %s (%s)", ticker, market)

    try:

        stock_object = yf.Ticker(ticker)

        historical_data = stock_object.history(
            period=HISTORICAL_PERIOD,
            interval=DATA_INTERVAL,
            auto_adjust=True
        )

        if historical_data.empty:

            logger.warning(
                "No historical data available for %s",
                ticker
            )

            return None

        # Remove timezone information for consistent CSV dates.
        historical_data.index = (
            pd.to_datetime(historical_data.index)
            .tz_localize(None)
        )

        historical_data = historical_data.reset_index()

        # Normalize the date column name.
        historical_data.rename(
            columns={
                "Date": "date",
                "Datetime": "date"
            },
            inplace=True
        )

        required_columns = [
            "date",
            "Open",
            "High",
            "Low",
            "Close",
            "Volume"
        ]

        missing_columns = [
            column
            for column in required_columns
            if column not in historical_data.columns
        ]

        if missing_columns:

            logger.warning(
                "%s is missing columns: %s",
                ticker,
                missing_columns
            )

            return None

        historical_data = historical_data[
            required_columns
        ].copy()

        # Convert numerical columns safely.
        numerical_columns = [
            "Open",
            "High",
            "Low",
            "Close",
            "Volume"
        ]

        for column in numerical_columns:

            historical_data[column] = pd.to_numeric(
                historical_data[column],
                errors="coerce"
            )

        # Remove invalid records.
        historical_data.dropna(
            subset=[
                "date",
                "Open",
                "High",
                "Low",
                "Close",
                "Volume"
            ],
            inplace=True
        )

        historical_data = historical_data[
            (historical_data["Open"] > 0)
            & (historical_data["High"] > 0)
            & (historical_data["Low"] > 0)
            & (historical_data["Close"] > 0)
            & (historical_data["Volume"] >= 0)
        ]

        if historical_data.empty:

            logger.warning(
                "No valid records for %s",
                ticker
            )

            return None

        # Add stock identification information.
        historical_data["ticker"] = ticker

        historical_data["market"] = market

        historical_data["country"] = country

        logger.info(
            "Collected %s records for %s",
            len(historical_data),
            ticker
        )

        return historical_data

    except Exception as error:

        logger.error(
            "Failed to download %s: %s",
            ticker,
            error
        )

        return None


# --------------------------------------------------
# COLLECT ALL STOCKS
# --------------------------------------------------

def collect_all_stock_data():

    DATASET_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    stock_universe = get_risk_stock_universe()

    collected_data = []

    successful_stocks = []

    failed_stocks = []

    logger.info("=" * 60)

    logger.info(
        "MARKETMIND AI - RISK HISTORICAL DATA COLLECTION"
    )

    logger.info("=" * 60)

    logger.info(
        "Total stocks configured: %s",
        len(stock_universe)
    )

    for stock in stock_universe:

        ticker = stock["ticker"]

        historical_data = download_stock_data(stock)

        if historical_data is not None:

            collected_data.append(historical_data)

            successful_stocks.append(ticker)

        else:

            failed_stocks.append(ticker)

    if not collected_data:

        logger.error(
            "No stock data was collected."
        )

        return None

    # Combine all stocks into one dataset.
    combined_data = pd.concat(
        collected_data,
        ignore_index=True
    )

    # Sort records by ticker and date.
    combined_data.sort_values(
        by=["ticker", "date"],
        inplace=True
    )

    combined_data.reset_index(
        drop=True,
        inplace=True
    )

    # Remove duplicate stock-date records.
    combined_data.drop_duplicates(
        subset=["ticker", "date"],
        keep="last",
        inplace=True
    )

    # Save the dataset.
    combined_data.to_csv(
        OUTPUT_FILE,
        index=False
    )

    # --------------------------------------------------
    # COLLECTION SUMMARY
    # --------------------------------------------------

    print("\n" + "=" * 60)

    print("RISK HISTORICAL DATA COLLECTION SUMMARY")

    print("=" * 60)

    print(
        f"Configured stocks: {len(stock_universe)}"
    )

    print(
        f"Successful stocks: {len(successful_stocks)}"
    )

    print(
        f"Failed stocks: {len(failed_stocks)}"
    )

    print(
        f"Total historical records: {len(combined_data)}"
    )

    print(
        f"Unique tickers collected: "
        f"{combined_data['ticker'].nunique()}"
    )

    print(
        f"Indian records: "
        f"{len(combined_data[combined_data['market'] == 'NSE'])}"
    )

    print(
        f"US records: "
        f"{len(combined_data[combined_data['market'] == 'USA'])}"
    )

    print(
        f"Dataset saved to: {OUTPUT_FILE}"
    )

    if failed_stocks:

        print("\nFailed tickers:")

        for ticker in failed_stocks:

            print(f"- {ticker}")

    print("\nCollection completed.")

    return combined_data


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

if __name__ == "__main__":

    collect_all_stock_data()
