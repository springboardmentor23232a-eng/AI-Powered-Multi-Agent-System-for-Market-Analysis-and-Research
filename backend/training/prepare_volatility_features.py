
"""
MarketMind AI - ML-Based Volatility Forecasting

Historical Feature Engineering and Future Volatility Target Generation.

This script:
1. Loads cleaned historical OHLCV data.
2. Calculates historical technical and volatility features.
3. Calculates annualized realized volatility over the NEXT
   20 trading sessions.
4. Processes every stock independently.
5. Prevents future information from entering input features.
6. Saves a separate volatility training dataset.

The existing risk prediction pipeline is not modified.
"""

from pathlib import Path

import numpy as np
import pandas as pd


# ==================================================
# CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_historical_stock_data_cleaned.csv"
)

OUTPUT_FILE = (
    BASE_DIR
    / "datasets"
    / "volatility_training_features.csv"
)

# Predict volatility over the next 20 trading sessions.
FORECAST_HORIZON = 20

TRADING_DAYS_PER_YEAR = 252

MINIMUM_REQUIRED_RECORDS = 100


# ==================================================
# REQUIRED COLUMNS
# ==================================================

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


# ==================================================
# MODEL FEATURES
# ==================================================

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


TARGET_COLUMN = "future_volatility_20d"


# ==================================================
# RSI CALCULATION
# ==================================================

def calculate_rsi(close_prices, period=14):

    price_changes = close_prices.diff()

    gains = price_changes.clip(lower=0)

    losses = -price_changes.clip(upper=0)

    average_gain = gains.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False
    ).mean()

    relative_strength = (
        average_gain
        / average_loss.replace(0, np.nan)
    )

    rsi = 100 - (
        100 / (1 + relative_strength)
    )

    rsi = rsi.mask(
        (average_loss == 0) & (average_gain > 0),
        100
    )

    rsi = rsi.mask(
        (average_loss == 0) & (average_gain == 0),
        50
    )

    return rsi


# ==================================================
# FUTURE REALIZED VOLATILITY TARGET
# ==================================================

def calculate_future_realized_volatility(
    daily_returns,
    horizon=FORECAST_HORIZON
):
    """
    Calculates annualized realized volatility over the
    NEXT `horizon` daily returns.

    At forecast origin t, the target uses:

        Returns: t+1 through t+horizon

    The current day's return is deliberately excluded.

    Formula:

        std(future_daily_returns) * sqrt(252)

    Output is a decimal annualized volatility.

    Example:
        0.30 = 30% annualized volatility.
    """

    returns = pd.Series(
        daily_returns
    ).reset_index(drop=True)

    # Reverse the return series so that each row's
    # rolling window contains future observations.
    future_returns = returns.shift(-1)

    reversed_returns = future_returns.iloc[::-1]

    future_volatility = (
        reversed_returns
        .rolling(
            window=horizon,
            min_periods=horizon
        )
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    return future_volatility.iloc[::-1].reset_index(
        drop=True
    ).to_numpy()


# ==================================================
# PREPARE FEATURES FOR ONE STOCK
# ==================================================

def prepare_single_stock_features(stock_df):

    stock_df = (
        stock_df
        .sort_values("date")
        .copy()
        .reset_index(drop=True)
    )

    close = stock_df["Close"]

    volume = stock_df["Volume"]

    # --------------------------------------------------
    # 1. DAILY RETURN
    # --------------------------------------------------

    stock_df["daily_return"] = close.pct_change()

    # --------------------------------------------------
    # 2. FIVE-DAY RETURN
    # --------------------------------------------------

    stock_df["return_5d"] = (
        close / close.shift(5)
    ) - 1

    # --------------------------------------------------
    # 3. TWENTY-DAY RETURN
    # --------------------------------------------------

    stock_df["return_20d"] = (
        close / close.shift(20)
    ) - 1

    # --------------------------------------------------
    # 4. TWENTY-DAY ANNUALIZED HISTORICAL VOLATILITY
    # --------------------------------------------------

    stock_df["volatility_20d"] = (
        stock_df["daily_return"]
        .rolling(
            window=20,
            min_periods=20
        )
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # --------------------------------------------------
    # 5. SIXTY-DAY ANNUALIZED HISTORICAL VOLATILITY
    # --------------------------------------------------

    stock_df["volatility_60d"] = (
        stock_df["daily_return"]
        .rolling(
            window=60,
            min_periods=60
        )
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # --------------------------------------------------
    # 6. RSI
    # --------------------------------------------------

    stock_df["rsi_14"] = calculate_rsi(
        close,
        period=14
    )

    # --------------------------------------------------
    # 7. TWENTY-DAY SMA RATIO
    # --------------------------------------------------

    sma_20 = close.rolling(
        window=20,
        min_periods=20
    ).mean()

    stock_df["sma_20_ratio"] = (
        close / sma_20
    ) - 1

    # --------------------------------------------------
    # 8. FIFTY-DAY SMA RATIO
    # --------------------------------------------------

    sma_50 = close.rolling(
        window=50,
        min_periods=50
    ).mean()

    stock_df["sma_50_ratio"] = (
        close / sma_50
    ) - 1

    # --------------------------------------------------
    # 9. TWENTY-DAY VOLUME RATIO
    # --------------------------------------------------

    previous_average_volume = (
        volume.shift(1)
        .rolling(
            window=20,
            min_periods=20
        )
        .mean()
    )

    stock_df["volume_ratio_20d"] = (
        volume
        / previous_average_volume.replace(0, np.nan)
    )

    # --------------------------------------------------
    # 10. HISTORICAL SIXTY-THREE-DAY DRAWDOWN
    # --------------------------------------------------

    historical_peak = close.rolling(
        window=63,
        min_periods=63
    ).max()

    stock_df["historical_drawdown_63d"] = (
        close / historical_peak
    ) - 1

    # --------------------------------------------------
    # 11. FUTURE TWENTY-DAY REALIZED VOLATILITY
    # --------------------------------------------------

    stock_df[TARGET_COLUMN] = (
        calculate_future_realized_volatility(
            stock_df["daily_return"],
            horizon=FORECAST_HORIZON
        )
    )

    return stock_df


# ==================================================
# COMPLETE DATASET PREPARATION
# ==================================================

def prepare_volatility_training_dataset():

    print("=" * 65)

    print("MARKETMIND AI - VOLATILITY FEATURE ENGINEERING")

    print("=" * 65)

    # --------------------------------------------------
    # CHECK INPUT FILE
    # --------------------------------------------------

    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Historical dataset not found: {INPUT_FILE}"
        )

    # --------------------------------------------------
    # LOAD DATASET
    # --------------------------------------------------

    df = pd.read_csv(INPUT_FILE)

    if df.empty:

        raise ValueError(
            "Historical dataset is empty."
        )

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:

        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    print("\nOriginal records:", len(df))

    print("Unique stocks:", df["ticker"].nunique())

    # --------------------------------------------------
    # DATA TYPE VALIDATION
    # --------------------------------------------------

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    numeric_columns = [
        "Open",
        "High",
        "Low",
        "Close",
        "Volume"
    ]

    for column in numeric_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    df = df.dropna(
        subset=REQUIRED_COLUMNS
    ).copy()

    if df.empty:

        raise ValueError(
            "No valid historical records remain."
        )

    if (
        (df[["Open", "High", "Low", "Close"]] <= 0)
        .any(axis=1)
        .any()
    ):

        raise ValueError(
            "Non-positive stock prices detected."
        )

    if (df["Volume"] < 0).any():

        raise ValueError(
            "Negative trading volume detected."
        )

    # --------------------------------------------------
    # DUPLICATE VALIDATION
    # --------------------------------------------------

    if df.duplicated(
        subset=["ticker", "date"]
    ).any():

        raise ValueError(
            "Duplicate ticker-date records detected."
        )

    # --------------------------------------------------
    # CHRONOLOGICAL SORTING
    # --------------------------------------------------

    df = df.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    # --------------------------------------------------
    # PROCESS EACH STOCK INDEPENDENTLY
    # --------------------------------------------------

    stock_results = []

    total_stocks = df["ticker"].nunique()

    print("\nGenerating stock features...")

    for stock_number, (ticker, stock_df) in enumerate(
        df.groupby("ticker", sort=True),
        start=1
    ):

        print(
            f"[{stock_number}/{total_stocks}] "
            f"Processing {ticker}"
        )

        if len(stock_df) < MINIMUM_REQUIRED_RECORDS:

            print(
                f"Skipping {ticker}: insufficient records."
            )

            continue

        stock_features = prepare_single_stock_features(
            stock_df
        )

        stock_results.append(
            stock_features
        )

    if not stock_results:

        raise ValueError(
            "No stocks produced usable features."
        )

    # --------------------------------------------------
    # COMBINE STOCK RESULTS
    # --------------------------------------------------

    features_df = pd.concat(
        stock_results,
        ignore_index=True
    )

    # --------------------------------------------------
    # REMOVE INCOMPLETE FEATURES AND TARGETS
    # --------------------------------------------------

    required_columns = (
        FEATURE_COLUMNS
        + [TARGET_COLUMN]
    )

    before_filtering = len(features_df)

    features_df = features_df.replace(
        [np.inf, -np.inf],
        np.nan
    )

    features_df = features_df.dropna(
        subset=required_columns
    ).copy()

    removed_records = (
        before_filtering - len(features_df)
    )

    if features_df.empty:

        raise ValueError(
            "No complete training records generated."
        )

    # --------------------------------------------------
    # VALIDATE FEATURE VALUES
    # --------------------------------------------------

    if not np.isfinite(
        features_df[FEATURE_COLUMNS].to_numpy()
    ).all():

        raise ValueError(
            "Non-finite feature values remain."
        )

    if not np.isfinite(
        features_df[TARGET_COLUMN].to_numpy()
    ).all():

        raise ValueError(
            "Non-finite target values remain."
        )

    if not features_df["rsi_14"].between(
        0,
        100
    ).all():

        raise ValueError(
            "RSI values outside the valid range."
        )

    if (features_df[TARGET_COLUMN] < 0).any():

        raise ValueError(
            "Negative volatility targets detected."
        )

    # --------------------------------------------------
    # FINAL SORTING
    # --------------------------------------------------

    features_df = features_df.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    # --------------------------------------------------
    # SAVE DATASET
    # --------------------------------------------------

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    features_df.to_csv(
        OUTPUT_FILE,
        index=False
    )

    # --------------------------------------------------
    # SUMMARY
    # --------------------------------------------------

    print("\n" + "=" * 65)

    print("VOLATILITY FEATURE ENGINEERING SUMMARY")

    print("=" * 65)

    print("Original cleaned records:", len(df))

    print("Records before filtering:", before_filtering)

    print("Incomplete records removed:", removed_records)

    print("Final training records:", len(features_df))

    print("Unique stocks:", features_df["ticker"].nunique())

    print("\nFuture 20-Day Annualized Volatility:")

    print(
        (
            features_df[TARGET_COLUMN] * 100
        ).describe()
    )

    print("\nFeature columns:")

    for column in FEATURE_COLUMNS:

        print("-", column)

    print("\nTarget column:", TARGET_COLUMN)

    print("\nSaved dataset:", OUTPUT_FILE)

    print("\nFeature engineering completed successfully.")

    return features_df


# ==================================================
# MAIN EXECUTION
# ==================================================

if __name__ == "__main__":

    prepare_volatility_training_dataset()
