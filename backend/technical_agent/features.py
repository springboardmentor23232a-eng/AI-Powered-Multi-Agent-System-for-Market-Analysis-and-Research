import pandas as pd
import numpy as np

def create_features(data):

    data = data.copy()

    close = data["Close"]

    # Moving average distances
    for period in [20, 50, 200]:
        data[f"SMA_Distance_{period}"] = (
            close / data[f"SMA_{period}"] - 1
        )

    for period in [12, 26]:
        data[f"EMA_Distance_{period}"] = (
            close / data[f"EMA_{period}"] - 1
        )

    # Normalized MACD
    data["MACD_Normalized"] = (
        data["MACD"] / close
    )

    data["Signal_Normalized"] = (
        data["MACD_Signal"] / close
    )

    data["Histogram_Normalized"] = (
        data["MACD_Histogram"] / close
    )

    # Lagged daily returns
    for lag in [1, 2, 3, 5, 10]:
        data[f"Lag_Return_{lag}"] = (
            data["Return_1"].shift(lag)
        )

    # Volume features
    volume_average = data["Volume"].rolling(20).mean()

    data["Volume_Ratio"] = (
        data["Volume"] /
        volume_average.replace(0, np.nan)
    )

    # Daily price range
    data["Price_Range"] = (
        (data["High"] - data["Low"]) / close
    )

    data["Open_Close_Change"] = (
        close / data["Open"] - 1
    )

    return data

FEATURES = [
    "Return_1",
    "Return_5",
    "Return_21",
    "Return_63",
    "Return_126",
    "SMA_Distance_20",
    "SMA_Distance_50",
    "SMA_Distance_200",
    "EMA_Distance_12",
    "EMA_Distance_26",
    "RSI_14",
    "MACD_Normalized",
    "Signal_Normalized",
    "Histogram_Normalized",
    "Volatility_21",
    "Volatility_63",
    "Lag_Return_1",
    "Lag_Return_2",
    "Lag_Return_3",
    "Lag_Return_5",
    "Lag_Return_10",
    "Volume_Ratio",
    "Price_Range",
    "Open_Close_Change"
]

MARKET_FEATURES = [
    "Market_Return_1",
    "Market_Return_5",
    "Market_Return_21",
    "Market_Return_63",
    "Market_Volatility_21"
]

FEATURES += MARKET_FEATURES + [
    "Relative_Return_1",
    "Relative_Return_5",
    "Relative_Return_21",
    "Relative_Return_63",
    "Relative_Volatility"
]

def add_market_features(data, market):
    df = data.merge(market[['Date'] + MARKET_FEATURES], on='Date', how='left', validate='many_to_one')
    for period in [1, 5, 21, 63]:
        df[f'Relative_Return_{period}'] = df[f'Return_{period}'] - df[f'Market_Return_{period}']
    df['Relative_Volatility'] = df['Volatility_21'] / df['Market_Volatility_21'].replace(0, np.nan)
    return df.replace([np.inf, -np.inf], np.nan)
