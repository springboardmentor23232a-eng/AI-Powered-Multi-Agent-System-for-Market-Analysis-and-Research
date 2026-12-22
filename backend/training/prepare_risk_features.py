
"""
MarketMind AI - Hybrid ML-Based Risk Analysis Agent

Historical Feature Engineering and Risk Label Generation

This script:
1. Loads the cleaned historical stock dataset.
2. Calculates historical price, momentum, volatility,
   RSI, moving-average and volume features.
3. Calculates future maximum peak-to-trough drawdown
   over the next 63 trading sessions.
4. Assigns Low, Medium or High risk labels.
5. Saves the resulting ML training dataset.

IMPORTANT:
- Each stock is processed independently.
- Features use historical information only.
- Future prices are used ONLY for target-label generation.
- The original and cleaned datasets are never modified.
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
    / "risk_historical_stock_data_cleaned.csv"
)

OUTPUT_FILE = (
    BASE_DIR
    / "datasets"
    / "risk_training_features.csv"
)

# Prediction target: next 63 trading sessions.
FORECAST_HORIZON = 63

# Annualization factor for daily volatility.
TRADING_DAYS_PER_YEAR = 252

# Initial risk classification thresholds.
LOW_RISK_THRESHOLD = -0.10
HIGH_RISK_THRESHOLD = -0.20


# --------------------------------------------------
# REQUIRED DATA COLUMNS
# --------------------------------------------------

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


# --------------------------------------------------
# FEATURE COLUMNS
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


# --------------------------------------------------
# RSI CALCULATION
# --------------------------------------------------

def calculate_rsi(close_prices, period=14):
    """
    Calculates the Relative Strength Index using
    exponentially weighted average gains and losses.

    RSI ranges from 0 to 100.
    """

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

    # No losses but some gains: RSI = 100.
    rsi = rsi.mask(
        (average_loss == 0) & (average_gain > 0),
        100
    )

    # No gains and no losses: neutral RSI = 50.
    rsi = rsi.mask(
        (average_loss == 0) & (average_gain == 0),
        50
    )

    return rsi


# --------------------------------------------------
# FUTURE MAXIMUM DRAWDOWN CALCULATION
# --------------------------------------------------

def calculate_future_maximum_drawdown(
    close_prices,
    horizon=FORECAST_HORIZON
):
    """
    Calculates the maximum peak-to-trough drawdown
    over the NEXT 'horizon' trading sessions.

    The current closing price is included as the
    initial reference peak.

    Future observations are used only for the target
    variable, never for historical input features.

    Example:
    If future maximum drawdown = -0.23,
    the stock experienced a 23% peak-to-trough decline.
    """

    prices = np.asarray(
        close_prices,
        dtype=float
    )

    total_records = len(prices)

    future_drawdowns = np.full(
        total_records,
        np.nan,
        dtype=float
    )

    for index in range(total_records - horizon):

        current_price = prices[index]

        future_prices = prices[
            index + 1:index + 1 + horizon
        ]

        if (
            not np.isfinite(current_price)
            or current_price <= 0
            or len(future_prices) != horizon
            or not np.all(np.isfinite(future_prices))
            or np.any(future_prices <= 0)
        ):
            continue

        # Include the current price as the initial peak.
        price_path = np.concatenate(
            ([current_price], future_prices)
        )

        # Running maximum price throughout the future path.
        running_peaks = np.maximum.accumulate(
            price_path
        )

        # Drawdown at each future session.
        drawdowns = (
            future_prices
            / running_peaks[1:]
        ) - 1

        future_drawdowns[index] = np.min(
            drawdowns
        )

    return future_drawdowns


# --------------------------------------------------
# RISK LABEL GENERATION
# --------------------------------------------------

def assign_risk_label(future_drawdown):
    """
    Assigns a risk category using future maximum drawdown.

    Low:
        Drawdown better than -10%.

    Medium:
        Drawdown between -10% and -20%.

    High:
        Drawdown of -20% or worse.
    """

    if not np.isfinite(future_drawdown):
        return None

    if future_drawdown > LOW_RISK_THRESHOLD:

        return "Low"

    elif future_drawdown > HIGH_RISK_THRESHOLD:

        return "Medium"

    else:

        return "High"


# --------------------------------------------------
# FEATURE ENGINEERING FOR ONE STOCK
# --------------------------------------------------

def prepare_single_stock_features(stock_df):
    """
    Generates features and future risk labels
    for one stock.

    Each stock is processed independently to prevent
    information from other stocks entering its calculations.
    """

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
    # 4. TWENTY-DAY ANNUALIZED VOLATILITY
    # --------------------------------------------------

    stock_df["volatility_20d"] = (
        stock_df["daily_return"]
        .rolling(window=20, min_periods=20)
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # --------------------------------------------------
    # 5. SIXTY-DAY ANNUALIZED VOLATILITY
    # --------------------------------------------------

    stock_df["volatility_60d"] = (
        stock_df["daily_return"]
        .rolling(window=60, min_periods=60)
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # --------------------------------------------------
    # 6. RELATIVE STRENGTH INDEX
    # --------------------------------------------------

    stock_df["rsi_14"] = calculate_rsi(
        close,
        period=14
    )

    # --------------------------------------------------
    # 7. TWENTY-DAY MOVING AVERAGE RATIO
    # --------------------------------------------------

    sma_20 = close.rolling(
        window=20,
        min_periods=20
    ).mean()

    stock_df["sma_20_ratio"] = (
        close / sma_20
    ) - 1

    # --------------------------------------------------
    # 8. FIFTY-DAY MOVING AVERAGE RATIO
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
        .rolling(window=20, min_periods=20)
        .mean()
    )

    stock_df["volume_ratio_20d"] = (
        volume / previous_average_volume.replace(0, np.nan)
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
    # 11. FUTURE MAXIMUM DRAWDOWN
    # --------------------------------------------------

    stock_df["future_max_drawdown_63d"] = (
        calculate_future_maximum_drawdown(
            close.values,
            horizon=FORECAST_HORIZON
        )
    )

    # --------------------------------------------------
    # 12. ASSIGN RISK LABELS
    # --------------------------------------------------

    stock_df["risk_label"] = (
        stock_df["future_max_drawdown_63d"]
        .apply(assign_risk_label)
    )

    return stock_df


# --------------------------------------------------
# COMPLETE DATASET FEATURE ENGINEERING
# --------------------------------------------------

def prepare_risk_training_dataset():

    print("=" * 65)

    print("MARKETMIND AI - RISK FEATURE ENGINEERING")

    print("=" * 65)

    # --------------------------------------------------
    # CHECK INPUT FILE
    # --------------------------------------------------

    if not INPUT_FILE.exists():

        print("\nERROR: Cleaned historical dataset not found.")

        print("Expected location:", INPUT_FILE)

        return None

    # --------------------------------------------------
    # LOAD CLEANED DATASET
    # --------------------------------------------------

    df = pd.read_csv(INPUT_FILE)

    if df.empty:

        print("\nERROR: Cleaned dataset is empty.")

        return None

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:

        print("\nERROR: Required columns missing:")

        print(missing_columns)

        return None

    print("\nLoaded cleaned records:", len(df))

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

    # Reject unusable input rows rather than silently
    # allowing invalid prices into feature calculations.
    df = df.dropna(
        subset=REQUIRED_COLUMNS
    ).copy()

    if df.empty:

        print("\nERROR: No usable records remain.")

        return None

    if (
        (df[["Open", "High", "Low", "Close"]] <= 0)
        .any(axis=1)
        .any()
    ):

        print("\nERROR: Non-positive prices found.")

        return None

    if (df["Volume"] < 0).any():

        print("\nERROR: Negative volume values found.")

        return None

    if df.duplicated(
        subset=["ticker", "date"]
    ).any():

        print("\nERROR: Duplicate stock-date records found.")

        return None

    # --------------------------------------------------
    # SORT HISTORICAL RECORDS
    # --------------------------------------------------

    df = df.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    # --------------------------------------------------
    # PROCESS EACH STOCK INDEPENDENTLY
    # --------------------------------------------------

    print("\nGenerating features for each stock...")

    stock_results = []

    total_stocks = df["ticker"].nunique()

    for stock_number, (ticker, stock_df) in enumerate(
        df.groupby("ticker", sort=True),
        start=1
    ):

        print(
            f"[{stock_number}/{total_stocks}] "
            f"Processing {ticker}"
        )

        stock_features = prepare_single_stock_features(
            stock_df
        )

        stock_results.append(
            stock_features
        )

    # --------------------------------------------------
    # COMBINE STOCK RESULTS
    # --------------------------------------------------

    features_df = pd.concat(
        stock_results,
        ignore_index=True
    )

    # --------------------------------------------------
    # REMOVE ROWS WITHOUT COMPLETE FEATURES OR LABELS
    # --------------------------------------------------

    required_training_columns = (
        FEATURE_COLUMNS
        + [
            "future_max_drawdown_63d",
            "risk_label"
        ]
    )

    before_filtering = len(features_df)

    features_df = features_df.replace(
        [np.inf, -np.inf],
        np.nan
    )

    features_df = features_df.dropna(
        subset=required_training_columns
    ).copy()

    removed_incomplete = (
        before_filtering - len(features_df)
    )

    # --------------------------------------------------
    # VALIDATE FEATURE VALUES
    # --------------------------------------------------

    if features_df.empty:

        print("\nERROR: No complete training records generated.")

        return None

    if not features_df[FEATURE_COLUMNS].apply(
        np.isfinite
    ).all().all():

        print("\nERROR: Non-finite feature values remain.")

        return None

    if not features_df["rsi_14"].between(
        0, 100
    ).all():

        print("\nERROR: RSI values outside the valid range.")

        return None

    # --------------------------------------------------
    # SAVE FEATURE DATASET
    # --------------------------------------------------

    features_df = features_df.sort_values(
        ["ticker", "date"]
    ).reset_index(drop=True)

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    features_df.to_csv(
        OUTPUT_FILE,
        index=False
    )

    # --------------------------------------------------
    # DATASET SUMMARY
    # --------------------------------------------------

    print("\n" + "=" * 65)

    print("RISK FEATURE ENGINEERING SUMMARY")

    print("=" * 65)

    print("Original cleaned records:", len(df))

    print("Records before filtering:", before_filtering)

    print("Incomplete records removed:", removed_incomplete)

    print("Final training records:", len(features_df))

    print("Unique stocks:", features_df["ticker"].nunique())

    print(
        "Indian stocks:",
        features_df[
            features_df["market"] == "NSE"
        ]["ticker"].nunique()
    )

    print(
        "US stocks:",
        features_df[
            features_df["market"] == "USA"
        ]["ticker"].nunique()
    )

    # --------------------------------------------------
    # RISK LABEL DISTRIBUTION
    # --------------------------------------------------

    print("\nRISK LABEL DISTRIBUTION")

    print("-" * 65)

    label_counts = (
        features_df["risk_label"]
        .value_counts()
        .reindex(
            ["Low", "Medium", "High"],
            fill_value=0
        )
    )

    for label, count in label_counts.items():

        percentage = (
            count / len(features_df)
        ) * 100

        print(
            f"{label:10s}: {count:7d} "
            f"({percentage:.2f}%)"
        )

    # --------------------------------------------------
    # FUTURE DRAWDOWN SUMMARY
    # --------------------------------------------------

    print("\nFUTURE MAXIMUM DRAWDOWN SUMMARY")

    print("-" * 65)

    print(
        features_df[
            "future_max_drawdown_63d"
        ].describe()
    )

    # --------------------------------------------------
    # FEATURE SUMMARY
    # --------------------------------------------------

    print("\nFEATURE COLUMNS")

    print("-" * 65)

    for column in FEATURE_COLUMNS:

        print(column)

    # --------------------------------------------------
    # FINAL OUTPUT
    # --------------------------------------------------

    print("\nTraining dataset saved to:")

    print(OUTPUT_FILE)

    print("\nFeature engineering completed successfully.")

    return features_df


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

if __name__ == "__main__":

    prepare_risk_training_dataset()
