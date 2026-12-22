
"""
MarketMind AI - Stock Data Collection Service

Collects historical stock market data and company information
using Yahoo Finance.

Supports:
- NSE / NSI
- BSE
- NASDAQ
- NYSE
- Other supported US ticker symbols

IMPORTANT:
- Historical OHLCV values retain full precision.
- Current market summary values are rounded for display.
- Historical data is returned using lowercase dictionary keys.
- Compatible with the ML Risk Prediction Service.
"""

import logging
import math

import pandas as pd
import yfinance as yf


logger = logging.getLogger(__name__)


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

ALLOWED_PERIODS = {
    "1mo",
    "3mo",
    "6mo",
    "1y",
    "5y"
}

SUPPORTED_US_MARKETS = {
    "NMS",
    "NASDAQ",
    "NYQ",
    "NYSE"
}


# --------------------------------------------------
# NORMALIZE TICKER SYMBOL
# --------------------------------------------------

def normalize_ticker(ticker: str, market: str) -> str:

    """
    Normalizes ticker symbols according to the exchange.
    """

    ticker = ticker.strip().upper()

    market = market.strip().upper()

    if market in ["NSI", "NSE"]:

        # NIFTY 50 index must not receive .NS.
        if ticker != "^NSEI" and not ticker.endswith(".NS"):
            ticker += ".NS"

    elif market == "BSE":

        if not ticker.endswith(".BO"):
            ticker += ".BO"

    elif market in SUPPORTED_US_MARKETS:

        # US tickers do not require exchange suffixes.
        pass

    else:

        raise ValueError(
            f"Unsupported stock exchange: {market}."
        )

    return ticker


# --------------------------------------------------
# VALIDATE HISTORICAL DATA
# --------------------------------------------------

def validate_market_history(history, ticker: str):

    """
    Validates Yahoo Finance historical OHLCV data.
    """

    if history is None or history.empty:

        raise ValueError(
            f"No historical market data available for {ticker}. "
            "Please verify the ticker symbol and selected market."
        )

    if "Close" not in history.columns:

        raise ValueError(
            f"Closing price data is unavailable for {ticker}."
        )

    history = history.copy()

    # Ensure the index can be interpreted as dates.
    history.index = pd.to_datetime(
        history.index,
        errors="coerce"
    )

    history = history.loc[
        ~history.index.isna()
    ]

    # Required numeric columns.
    required_columns = [
        "Close",
        "Volume"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in history.columns
    ]

    if missing_columns:

        raise ValueError(
            f"Required historical columns missing for {ticker}: "
            f"{missing_columns}"
        )

    # Convert numeric columns.
    numeric_columns = [
        "Open",
        "High",
        "Low",
        "Close",
        "Volume"
    ]

    for column in numeric_columns:

        if column in history.columns:

            history[column] = pd.to_numeric(
                history[column],
                errors="coerce"
            )

    # Remove records without closing prices.
    history = history.dropna(
        subset=["Close"]
    )

    # Sort chronologically.
    history = history.sort_index()

    # Remove duplicate dates.
    history = history[
        ~history.index.duplicated(keep="last")
    ]

    # Closing prices must be positive.
    history = history[
        history["Close"] > 0
    ]

    if history.empty:

        raise ValueError(
            f"No valid closing prices available for {ticker}."
        )

    return history


# --------------------------------------------------
# COLLECT STOCK DATA
# --------------------------------------------------

def collect_stock_data(
    ticker: str,
    market: str,
    period: str
):

    """
    Collects historical stock market data for research.

    Parameters:
        ticker:
            Stock ticker symbol.

        market:
            NSI, NSE, BSE, NASDAQ, NYSE, etc.

        period:
            1mo, 3mo, 6mo, 1y or 5y.

    Returns:
        Dictionary containing company information,
        current market information and historical OHLCV data.
    """

    # --------------------------------------------------
    # STEP 1: VALIDATE INPUT
    # --------------------------------------------------

    if not isinstance(ticker, str) or not ticker.strip():

        raise ValueError(
            "Ticker symbol cannot be empty."
        )

    if not isinstance(market, str) or not market.strip():

        raise ValueError(
            "Stock exchange cannot be empty."
        )

    if not isinstance(period, str) or not period.strip():

        raise ValueError(
            "Analysis period cannot be empty."
        )

    ticker = ticker.strip().upper()

    market = market.strip().upper()

    period = period.strip().lower()

    # --------------------------------------------------
    # STEP 2: VALIDATE ANALYSIS PERIOD
    # --------------------------------------------------

    if period not in ALLOWED_PERIODS:

        raise ValueError(
            f"Unsupported analysis period: {period}. "
            f"Choose from {sorted(ALLOWED_PERIODS)}."
        )

    # --------------------------------------------------
    # STEP 3: NORMALIZE TICKER
    # --------------------------------------------------

    ticker = normalize_ticker(
        ticker,
        market
    )

    # --------------------------------------------------
    # STEP 4: FETCH HISTORICAL MARKET DATA
    # --------------------------------------------------

    try:

        stock = yf.Ticker(ticker)

        history = stock.history(
            period=period,
            interval="1d",
            auto_adjust=True
        )

    except Exception as error:

        logger.exception(
            "Yahoo Finance data collection failed for %s.",
            ticker
        )

        raise ValueError(
            f"Unable to retrieve market data for {ticker}. "
            f"Yahoo Finance error: {str(error)}"
        ) from error

    # --------------------------------------------------
    # STEP 5: VALIDATE HISTORICAL DATA
    # --------------------------------------------------

    history = validate_market_history(
        history,
        ticker
    )

    # --------------------------------------------------
    # STEP 6: COLLECT COMPANY INFORMATION
    # --------------------------------------------------

    try:

        stock_info = stock.info or {}

    except Exception as error:

        logger.warning(
            "Unable to retrieve company information for %s: %s",
            ticker,
            str(error)
        )

        stock_info = {}

    # --------------------------------------------------
    # STEP 7: CALCULATE CURRENT MARKET INFORMATION
    # --------------------------------------------------

    latest_price = float(
        history["Close"].iloc[-1]
    )

    previous_close = (

        float(history["Close"].iloc[-2])

        if len(history) >= 2

        else None
    )

    percentage_change = None

    if (
        previous_close is not None
        and previous_close != 0
    ):

        percentage_change = (

            (latest_price - previous_close)
            / previous_close

        ) * 100

    # --------------------------------------------------
    # STEP 8: PREPARE HISTORICAL OHLCV DATA
    # --------------------------------------------------

    historical_data = []

    for date, row in history.iterrows():

        # Preserve full precision for ML feature calculations.
        # Display rounding is applied only to summary values.

        historical_data.append({

            "date": date.strftime(
                "%Y-%m-%d"
            ),

            "open": (
                float(row["Open"])
                if pd.notna(row.get("Open"))
                else None
            ),

            "high": (
                float(row["High"])
                if pd.notna(row.get("High"))
                else None
            ),

            "low": (
                float(row["Low"])
                if pd.notna(row.get("Low"))
                else None
            ),

            "close": float(
                row["Close"]
            ),

            "volume": (

                int(row["Volume"])

                if pd.notna(row.get("Volume"))

                else None
            )

        })

    # --------------------------------------------------
    # STEP 9: PREPARE FINAL RESPONSE
    # --------------------------------------------------

    return {

        "ticker": ticker,

        "company_name": stock_info.get(
            "longName",
            ticker
        ),

        "currency": stock_info.get(
            "currency"
        ),

        "current_price": round(
            latest_price,
            2
        ),

        "previous_close": (

            round(previous_close, 2)

            if previous_close is not None

            else None
        ),

        "percentage_change": (

            round(percentage_change, 2)

            if percentage_change is not None

            else None
        ),

        "historical_data": historical_data

    }



# --------------------------------------------------
# BENCHMARK CONFIGURATION
# --------------------------------------------------

MARKET_BENCHMARKS = {
    "NSI": "^NSEI",
    "NSE": "^NSEI",
    "BSE": "^BSESN",
    "NMS": "^IXIC",
    "NASDAQ": "^IXIC",
    "NYQ": "^GSPC",
    "NYSE": "^GSPC",
}


# --------------------------------------------------
# COLLECT BENCHMARK HISTORICAL DATA
# --------------------------------------------------

def collect_benchmark_data(market: str, period: str) -> dict:
    """
    Collect daily benchmark closing prices.

    Returns dated benchmark records so the risk service
    can align them with the stock's trading dates.
    """

    if not isinstance(market, str) or not market.strip():
        raise ValueError("Market cannot be empty.")

    if not isinstance(period, str) or not period.strip():
        raise ValueError("Period cannot be empty.")

    market = market.strip().upper()
    period = period.strip().lower()

    if period not in ALLOWED_PERIODS:
        raise ValueError(f"Unsupported benchmark period: {period}.")

    benchmark_ticker = MARKET_BENCHMARKS.get(market)

    if benchmark_ticker is None:
        raise ValueError(
            f"No benchmark configured for market: {market}."
        )

    try:
        benchmark = yf.Ticker(benchmark_ticker)

        history = benchmark.history(
            period=period,
            interval="1d",
            auto_adjust=True
        )

        if history is None or history.empty:
            raise ValueError("Benchmark history is empty.")

        if "Close" not in history.columns:
            raise ValueError("Benchmark closing prices are unavailable.")

        records = []

        for timestamp, row in history.iterrows():

            close_price = row.get("Close")

            if pd.isna(close_price):
                continue

            close_price = float(close_price)

            if not math.isfinite(close_price) or close_price <= 0:
                continue

            records.append({
                "date": pd.Timestamp(timestamp).date().isoformat(),
                "close": close_price
            })

        if len(records) < 3:
            raise ValueError(
                "Insufficient benchmark observations."
            )

        return {
            "benchmark_ticker": benchmark_ticker,
            "historical_data": records
        }

    except Exception as error:

        logger.exception(
            "Benchmark data collection failed for %s.",
            benchmark_ticker
        )

        raise ValueError(
            f"Unable to retrieve benchmark {benchmark_ticker}: {error}"
        ) from error
