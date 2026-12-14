import pandas as pd
import numpy as np

def calculate_indicators(data):

    data = data.sort_values("Date").copy()

    close = data["Close"]

    # Daily returns
    data["Return_1"] = close.pct_change(
        fill_method=None
    )

    # Historical growth
    for period in [5, 21, 63, 126, 252]:
        data[f"Return_{period}"] = close.pct_change(
            periods=period,
            fill_method=None
        )

    # Simple Moving Average
    for period in [20, 50, 200]:
        data[f"SMA_{period}"] = close.rolling(
            window=period
        ).mean()

    # Exponential Moving Average
    for period in [12, 26]:
        data[f"EMA_{period}"] = close.ewm(
            span=period,
            adjust=False,
            min_periods=period
        ).mean()

    # RSI using Wilder's smoothing
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    def wilder_average(series, period=14):

        result = pd.Series(
            np.nan,
            index=series.index,
            dtype=float
        )

        values = series.to_numpy(dtype=float)

        if len(values) <= period:
            return result

        seed = np.mean(values[1:period + 1])

        result.iloc[period] = seed

        previous = seed

        for i in range(period + 1, len(values)):
            previous = (
                previous * (period - 1) + values[i]
            ) / period

            result.iloc[i] = previous

        return result

    avg_gain = wilder_average(gain)
    avg_loss = wilder_average(loss)

    rs = avg_gain / avg_loss.replace(0, np.nan)

    rsi = 100 - (100 / (1 + rs))

    rsi = rsi.mask(
        (avg_loss == 0) & (avg_gain > 0), 100
    )

    rsi = rsi.mask(
        (avg_gain == 0) & (avg_loss > 0), 0
    )

    rsi = rsi.mask(
        (avg_gain == 0) & (avg_loss == 0), 50
    )

    data["RSI_14"] = rsi

    # MACD
    data["MACD"] = (
        data["EMA_12"] - data["EMA_26"]
    )

    data["MACD_Signal"] = data["MACD"].ewm(
        span=9,
        adjust=False,
        min_periods=9
    ).mean()

    data["MACD_Histogram"] = (
        data["MACD"] - data["MACD_Signal"]
    )

    # Annualized historical volatility
    data["Volatility_21"] = (
        data["Return_1"]
        .rolling(21)
        .std()
        * np.sqrt(252)
        * 100
    )

    data["Volatility_63"] = (
        data["Return_1"]
        .rolling(63)
        .std()
        * np.sqrt(252)
        * 100
    )

    return data
