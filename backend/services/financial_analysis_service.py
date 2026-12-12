
import pandas as pd


def analyze_stock_data(stock_data: dict):
    """
    Perform technical analysis using historical Yahoo Finance data.

    Indicators:
    - SMA 20 and SMA 50
    - EMA 20 and EMA 50
    - RSI 14
    - MACD (12, 26, 9)
    - Historical volatility

    All calculations use historical closing prices.
    """

    historical_data = stock_data.get("historical_data", [])

    if not historical_data:
        raise ValueError("Historical data is empty.")

    # Prepare historical data in chronological order.
    history = pd.DataFrame(historical_data)

    history["date"] = pd.to_datetime(history["date"])
    history = history.sort_values("date").reset_index(drop=True)

    history["close"] = pd.to_numeric(
        history["close"], errors="coerce"
    )

    history["volume"] = pd.to_numeric(
        history["volume"], errors="coerce"
    )

    history = history.dropna(subset=["close"])
    history = history[history["close"] > 0].reset_index(drop=True)

    if history.empty:
        raise ValueError("No valid closing prices available.")

    closing_prices = history["close"]

    # --------------------------------------------------
    # 1. DAILY RETURNS AND PERIOD RETURN
    # --------------------------------------------------

    daily_returns = closing_prices.pct_change().dropna() * 100

    first_price = float(closing_prices.iloc[0])
    latest_price = float(closing_prices.iloc[-1])

    period_return = (
        ((latest_price - first_price) / first_price) * 100
        if first_price != 0 else 0
    )

    volatility = (
        float(daily_returns.std(ddof=1))
        if len(daily_returns) >= 2 else None
    )

    # --------------------------------------------------
    # 2. SIMPLE MOVING AVERAGES
    # --------------------------------------------------

    sma_20_series = closing_prices.rolling(window=20).mean()
    sma_50_series = closing_prices.rolling(window=50).mean()

    sma_20 = (
        float(sma_20_series.iloc[-1])
        if len(closing_prices) >= 20 else None
    )

    sma_50 = (
        float(sma_50_series.iloc[-1])
        if len(closing_prices) >= 50 else None
    )

    # --------------------------------------------------
    # 3. EXPONENTIAL MOVING AVERAGES
    # --------------------------------------------------

    ema_20_series = closing_prices.ewm(
        span=20, adjust=False, min_periods=20
    ).mean()

    ema_50_series = closing_prices.ewm(
        span=50, adjust=False, min_periods=50
    ).mean()

    ema_20 = (
        float(ema_20_series.iloc[-1])
        if pd.notna(ema_20_series.iloc[-1]) else None
    )

    ema_50 = (
        float(ema_50_series.iloc[-1])
        if pd.notna(ema_50_series.iloc[-1]) else None
    )

    # --------------------------------------------------
    # 4. RELATIVE STRENGTH INDEX (RSI 14)
    # --------------------------------------------------

    price_changes = closing_prices.diff()

    gains = price_changes.clip(lower=0)
    losses = -price_changes.clip(upper=0)

    average_gain = gains.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    relative_strength = average_gain / average_loss

    rsi_series = 100 - (100 / (1 + relative_strength))

    rsi_series = rsi_series.mask(
        (average_loss == 0) & (average_gain > 0), 100
    )

    rsi_series = rsi_series.mask(
        (average_loss == 0) & (average_gain == 0), 50
    )

    rsi_14 = (
        float(rsi_series.iloc[-1])
        if pd.notna(rsi_series.iloc[-1]) else None
    )

    # --------------------------------------------------
    # 5. MACD (12, 26, 9)
    # --------------------------------------------------

    ema_12_series = closing_prices.ewm(
        span=12, adjust=False, min_periods=12
    ).mean()

    ema_26_series = closing_prices.ewm(
        span=26, adjust=False, min_periods=26
    ).mean()

    macd_series = ema_12_series - ema_26_series

    macd_signal_series = macd_series.ewm(
        span=9, adjust=False, min_periods=9
    ).mean()

    macd_histogram_series = (
        macd_series - macd_signal_series
    )

    macd = (
        float(macd_series.iloc[-1])
        if pd.notna(macd_series.iloc[-1]) else None
    )

    macd_signal = (
        float(macd_signal_series.iloc[-1])
        if pd.notna(macd_signal_series.iloc[-1]) else None
    )

    macd_histogram = (
        float(macd_histogram_series.iloc[-1])
        if pd.notna(macd_histogram_series.iloc[-1]) else None
    )

    # --------------------------------------------------
    # 6. TREND CLASSIFICATION
    # --------------------------------------------------

    if sma_20 is None or sma_50 is None:
        trend = "Insufficient Data"

    elif sma_20 > sma_50:
        trend = "Bullish"

    elif sma_20 < sma_50:
        trend = "Bearish"

    else:
        trend = "Neutral"

    # --------------------------------------------------
    # 7. HISTORICAL VOLATILITY / RISK
    # --------------------------------------------------

    if volatility is None:
        risk_level = "Insufficient Data"

    elif volatility < 1:
        risk_level = "Low"

    elif volatility <= 3:
        risk_level = "Medium"

    else:
        risk_level = "High"

    # --------------------------------------------------
    # 8. PREDEFINED TECHNICAL CONDITIONS
    # --------------------------------------------------

    conditions = []

    # SMA condition
    if sma_20 is not None and sma_50 is not None:

        if sma_20 > sma_50:
            conditions.append({
                "condition": "SMA 20 above SMA 50",
                "status": "Bullish",
                "description": (
                    "Short-term average is above the medium-term average."
                )
            })

        elif sma_20 < sma_50:
            conditions.append({
                "condition": "SMA 20 below SMA 50",
                "status": "Bearish",
                "description": (
                    "Short-term average is below the medium-term average."
                )
            })

    # EMA condition
    if ema_20 is not None and ema_50 is not None:

        if ema_20 > ema_50:
            conditions.append({
                "condition": "EMA 20 above EMA 50",
                "status": "Bullish",
                "description": (
                    "Recent prices show stronger short-term momentum."
                )
            })

        elif ema_20 < ema_50:
            conditions.append({
                "condition": "EMA 20 below EMA 50",
                "status": "Bearish",
                "description": (
                    "Recent prices show weaker short-term momentum."
                )
            })

    # RSI condition
    if rsi_14 is not None:

        if rsi_14 > 70:
            conditions.append({
                "condition": "RSI above 70",
                "status": "Overbought",
                "description": (
                    "RSI indicates relatively strong recent buying momentum."
                )
            })

        elif rsi_14 < 30:
            conditions.append({
                "condition": "RSI below 30",
                "status": "Oversold",
                "description": (
                    "RSI indicates relatively strong recent selling momentum."
                )
            })

        else:
            conditions.append({
                "condition": "RSI between 30 and 70",
                "status": "Neutral",
                "description": (
                    "RSI is within its commonly used middle range."
                )
            })

    # MACD condition
    if macd is not None and macd_signal is not None:

        if macd > macd_signal:
            conditions.append({
                "condition": "MACD above Signal Line",
                "status": "Bullish",
                "description": (
                    "MACD indicates stronger momentum than its signal line."
                )
            })

        elif macd < macd_signal:
            conditions.append({
                "condition": "MACD below Signal Line",
                "status": "Bearish",
                "description": (
                    "MACD indicates weaker momentum than its signal line."
                )
            })

        else:
            conditions.append({
                "condition": "MACD equals Signal Line",
                "status": "Neutral",
                "description": (
                    "MACD and its signal line are at the same level."
                )
            })

    # --------------------------------------------------
    # 9. OVERALL TECHNICAL INTERPRETATION
    # --------------------------------------------------

    bullish_count = sum(
        1 for item in conditions
        if item["status"] == "Bullish"
    )

    bearish_count = sum(
        1 for item in conditions
        if item["status"] == "Bearish"
    )

    if bullish_count > bearish_count:
        interpretation = "Upward"

    elif bearish_count > bullish_count:
        interpretation = "Downward"

    else:
        interpretation = "Mixed"

    # --------------------------------------------------
    # 9.1 FRONTEND-COMPATIBLE ANALYTICAL SIGNAL
    # --------------------------------------------------

    # Preserve the existing Buy / Sell / Hold values
    # expected by ResearchHistory.jsx and its CSS.

    if sma_20 is None or sma_50 is None:
        signal = "Insufficient Data"

    elif sma_20 > sma_50 and risk_level != "High":
        signal = "Buy"

    elif sma_20 < sma_50 and risk_level == "High":
        signal = "Sell"

    else:
        signal = "Hold"

    # --------------------------------------------------
    # 10. PREPARE CHART DATA
    # --------------------------------------------------

    chart_data = []

    def safe_value(series, index):
        value = series.iloc[index]

        if pd.isna(value):
            return None

        return round(float(value), 4)

    for index, row in history.iterrows():

        chart_data.append({
            "date": row["date"].strftime("%Y-%m-%d"),
            "close": round(float(row["close"]), 2),
            "sma_20": safe_value(sma_20_series, index),
            "sma_50": safe_value(sma_50_series, index),
            "ema_20": safe_value(ema_20_series, index),
            "ema_50": safe_value(ema_50_series, index),
            "rsi_14": safe_value(rsi_series, index),
            "macd": safe_value(macd_series, index),
            "macd_signal": safe_value(macd_signal_series, index),
            "macd_histogram": safe_value(
                macd_histogram_series, index
            )
        })

    # --------------------------------------------------
    # 11. FINAL ANALYSIS RESULT
    # --------------------------------------------------

    valid_volumes = history["volume"].dropna()

    average_volume = (
        round(float(valid_volumes.mean()))
        if not valid_volumes.empty else 0
    )

    return {
        # Existing fields - preserve compatibility.
        "ticker": stock_data["ticker"],
        "company_name": stock_data["company_name"],
        "currency": stock_data["currency"],
        "current_price": stock_data["current_price"],
        "period_return": round(float(period_return), 2),
        "average_price": round(float(closing_prices.mean()), 2),
        "highest_price": round(float(closing_prices.max()), 2),
        "lowest_price": round(float(closing_prices.min()), 2),
        "volatility": (
            round(volatility, 2) if volatility is not None else None
        ),
        "sma_20": round(sma_20, 2) if sma_20 is not None else None,
        "sma_50": round(sma_50, 2) if sma_50 is not None else None,
        "trend": trend,
        "risk_level": risk_level,
        "signal": signal,
        "average_volume": average_volume,
        "total_records": len(history),

        # New technical indicators.
        "ema_20": round(ema_20, 2) if ema_20 is not None else None,
        "ema_50": round(ema_50, 2) if ema_50 is not None else None,
        "rsi_14": round(rsi_14, 2) if rsi_14 is not None else None,
        "macd": round(macd, 4) if macd is not None else None,
        "macd_signal": (
            round(macd_signal, 4) if macd_signal is not None else None
        ),
        "macd_histogram": (
            round(macd_histogram, 4)
            if macd_histogram is not None else None
        ),

        # Technical interpretation.
        "interpretation": interpretation,
        "bullish_conditions": bullish_count,
        "bearish_conditions": bearish_count,
        "technical_conditions": conditions,

        # Data for frontend charts.
        "chart_data": chart_data
    }


def generate_research_report(analysis: dict):
    """
    Generate a readable stock research report.
    """

    currency = analysis["currency"] or ""

    report = f"""
STOCK RESEARCH REPORT
=====================

Company: {analysis["company_name"]}
Ticker: {analysis["ticker"]}
Currency: {currency}

1. CURRENT MARKET OVERVIEW
--------------------------
Current Price: {currency} {analysis["current_price"]}
Period Return: {analysis["period_return"]}%

2. PRICE ANALYSIS
-----------------
Average Closing Price: {currency} {analysis["average_price"]}
Highest Closing Price: {currency} {analysis["highest_price"]}
Lowest Closing Price: {currency} {analysis["lowest_price"]}

SMA 20 (Short-term): {currency} {analysis["sma_20"]}
SMA 50 (Medium-term): {currency} {analysis["sma_50"]}
EMA 20: {currency} {analysis["ema_20"]}
EMA 50: {currency} {analysis["ema_50"]}

Trend Classification: {analysis["trend"]}

3. MOMENTUM ANALYSIS
--------------------
RSI (14): {analysis["rsi_14"]}
MACD: {analysis["macd"]}
MACD Signal: {analysis["macd_signal"]}
MACD Histogram: {analysis["macd_histogram"]}

4. TRADING ACTIVITY
-------------------
Average Trading Volume: {analysis["average_volume"]}

5. RISK ANALYSIS
----------------
Daily Return Volatility: {analysis["volatility"]}%
Risk Classification: {analysis["risk_level"]}

6. TECHNICAL CONDITIONS
-----------------------
Overall Interpretation: {analysis["interpretation"]}
Bullish Conditions: {analysis["bullish_conditions"]}
Bearish Conditions: {analysis["bearish_conditions"]}
Analytical Signal: {analysis["signal"]}

"""

    for condition in analysis["technical_conditions"]:
        report += (
            f"\n{condition['condition']}: {condition['status']}"
            f"\n{condition['description']}\n"
        )

    report += f"""

7. DATA SUMMARY
---------------
Historical Records Analyzed: {analysis["total_records"]}

Note: This report describes historical market conditions
using statistical and technical indicators. It is not a
guaranteed prediction or personalized investment recommendation.
"""

    return report.strip()
