import pandas as pd
import numpy as np

def identify_conditions(row):

    conditions = {}
    votes = []

    comparisons = {
        "SMA": ("SMA_20", "SMA_50"),
        "EMA": ("EMA_12", "EMA_26"),
        "MACD": ("MACD", "MACD_Signal")
    }

    for name, (first, second) in comparisons.items():

        a = row[first]
        b = row[second]

        if pd.isna(a) or pd.isna(b):
            conditions[name] = "Unavailable"

        elif a > b:
            conditions[name] = "Upward"
            votes.append(1)

        elif a < b:
            conditions[name] = "Downward"
            votes.append(-1)

        else:
            conditions[name] = "Neutral"
            votes.append(0)

    rsi = row["RSI_14"]

    if pd.isna(rsi):
        conditions["RSI"] = "Unavailable"

    elif rsi >= 70:
        conditions["RSI"] = "Overbought"

    elif rsi <= 30:
        conditions["RSI"] = "Oversold"

    else:
        conditions["RSI"] = "Neutral"

    growth = row["Return_21"]

    if pd.isna(growth):
        conditions["Historical_Trend"] = "Unavailable"

    elif growth > 0:
        conditions["Historical_Trend"] = "Upward"
        votes.append(1)

    elif growth < 0:
        conditions["Historical_Trend"] = "Downward"
        votes.append(-1)

    else:
        conditions["Historical_Trend"] = "Neutral"
        votes.append(0)

    if len(votes) < 3:
        overall = "Insufficient Data"

    elif votes.count(1) > len(votes) / 2:
        overall = "Upward Trend"

    elif votes.count(-1) > len(votes) / 2:
        overall = "Downward Trend"

    else:
        overall = "Mixed Signals"

    conditions["Overall_Trend"] = overall

    return conditions
