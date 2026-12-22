
import math
from datetime import datetime, timedelta


def _validate_closing_prices(closing_prices):
    """
    Validate and normalize closing prices.
    """

    if not isinstance(closing_prices, (list, tuple)) or len(closing_prices) < 2:
        return None, {
            "status": "insufficient_data",
            "message": "At least 2 closing prices are required."
        }

    try:
        prices = [float(price) for price in closing_prices]
    except (ValueError, TypeError):
        return None, {
            "status": "invalid_data",
            "message": "Closing prices must be valid numbers."
        }

    if any(not math.isfinite(price) or price <= 0 for price in prices):
        return None, {
            "status": "invalid_data",
            "message": "All closing prices must be positive and finite."
        }

    return prices, None


def analyze_maximum_drawdown(closing_prices):
    """
    Calculate maximum drawdown using historical closing prices.

    Maximum drawdown measures the largest percentage
    decline from a previous peak to a later trough.
    """

    prices, error = _validate_closing_prices(closing_prices)

    if error:
        return {
            **error,
            "maximum_drawdown": None
        }

    peak_price = prices[0]

    maximum_drawdown = 0.0
    maximum_peak = prices[0]
    maximum_trough = prices[0]

    for price in prices:

        if price > peak_price:
            peak_price = price

        drawdown = (price - peak_price) / peak_price

        if drawdown < maximum_drawdown:
            maximum_drawdown = drawdown
            maximum_peak = peak_price
            maximum_trough = price

    return {
        "status": "success",
        "number_of_closing_prices": len(prices),
        "maximum_drawdown": round(maximum_drawdown * 100, 2),
        "peak_price": round(maximum_peak, 2),
        "trough_price": round(maximum_trough, 2),
        "interpretation": (
            "Maximum drawdown represents the largest "
            "historical decline from a previous peak."
        )
    }


def calculate_maximum_profit_runup(closing_prices):
    """
    Calculate the maximum trough-to-subsequent-peak
    percentage increase.

    Unlike simply comparing the minimum and maximum
    prices, this calculation respects chronological order.
    """

    prices, error = _validate_closing_prices(closing_prices)

    if error:
        return {
            **error,
            "maximum_profit_runup": None
        }

    trough_price = prices[0]
    maximum_runup = 0.0

    runup_trough = prices[0]
    runup_peak = prices[0]

    for price in prices:

        if price < trough_price:
            trough_price = price

        runup = (price - trough_price) / trough_price

        if runup > maximum_runup:
            maximum_runup = runup
            runup_trough = trough_price
            runup_peak = price

    return {
        "status": "success",
        "maximum_profit_runup": round(maximum_runup * 100, 2),
        "trough_price": round(runup_trough, 2),
        "peak_price": round(runup_peak, 2),
        "interpretation": (
            "Maximum profit run-up represents the largest "
            "historical increase from a previous trough "
            "to a later peak."
        )
    }


def calculate_maximum_single_day_gain_loss(closing_prices):
    """
    Calculate the largest single-day percentage gain
    and loss using consecutive closing prices.

    These are close-to-close returns, not intraday
    high-to-low price movements.
    """

    prices, error = _validate_closing_prices(closing_prices)

    if error:
        return {
            **error,
            "maximum_single_day_gain": None,
            "maximum_single_day_loss": None
        }

    maximum_gain = 0.0
    maximum_loss = 0.0

    gain_day = None
    loss_day = None

    for index in range(1, len(prices)):

        daily_return = (
            (prices[index] - prices[index - 1])
            / prices[index - 1]
        ) * 100

        if daily_return > maximum_gain:
            maximum_gain = daily_return
            gain_day = index

        if daily_return < maximum_loss:
            maximum_loss = daily_return
            loss_day = index

    return {
        "status": "success",
        "maximum_single_day_gain": round(maximum_gain, 2),
        "maximum_single_day_loss": round(maximum_loss, 2),
        "maximum_gain_index": gain_day,
        "maximum_loss_index": loss_day,
        "interpretation": (
            "Single-day gain and loss are calculated "
            "from consecutive closing prices."
        )
    }


def calculate_one_year_drawdown_runup(
    closing_prices,
    dates=None
):
    """
    Calculate one-year maximum drawdown, maximum profit
    run-up and maximum single-day gain/loss.

    If dates are provided, retain observations within
    the latest 365 calendar days relative to the latest
    observation. Otherwise, use the last 252 observations
    as an approximate one-year trading window.
    """

    prices, error = _validate_closing_prices(closing_prices)

    if error:
        return {
            **error,
            "maximum_drawdown": None,
            "maximum_profit_runup": None
        }

    if dates is not None:

        if not isinstance(dates, (list, tuple)) or len(dates) != len(prices):
            return {
                "status": "invalid_data",
                "message": (
                    "Dates must contain one entry "
                    "for every closing price."
                ),
                "maximum_drawdown": None,
                "maximum_profit_runup": None
            }

        try:
            parsed_dates = [
                datetime.fromisoformat(str(date).replace("Z", "+00:00"))
                for date in dates
            ]
        except (ValueError, TypeError):
            return {
                "status": "invalid_data",
                "message": "Dates must be valid ISO-format dates.",
                "maximum_drawdown": None,
                "maximum_profit_runup": None
            }

        if any(
            parsed_dates[i] >= parsed_dates[i + 1]
            for i in range(len(parsed_dates) - 1)
        ):
            return {
                "status": "invalid_data",
                "message": "Dates must be in strictly increasing order.",
                "maximum_drawdown": None,
                "maximum_profit_runup": None
            }

        cutoff = parsed_dates[-1] - timedelta(days=365)

        filtered = [
            (date, price)
            for date, price in zip(parsed_dates, prices)
            if date >= cutoff
        ]

        if len(filtered) < 2:
            return {
                "status": "insufficient_data",
                "message": "At least 2 observations are required within one year.",
                "maximum_drawdown": None,
                "maximum_profit_runup": None
            }

        one_year_prices = [item[1] for item in filtered]
        one_year_dates = [
            item[0].date().isoformat()
            for item in filtered
        ]

    else:
        one_year_prices = prices[-252:]
        one_year_dates = None

        if len(one_year_prices) < 2:
            return {
                "status": "insufficient_data",
                "message": "At least 2 observations are required.",
                "maximum_drawdown": None,
                "maximum_profit_runup": None
            }

    drawdown = analyze_maximum_drawdown(one_year_prices)
    runup = calculate_maximum_profit_runup(one_year_prices)
    daily_moves = calculate_maximum_single_day_gain_loss(
        one_year_prices
    )

    return {
        "status": "success",
        "period": "1_year",
        "number_of_observations": len(one_year_prices),
        "start_date": (
            one_year_dates[0] if one_year_dates else None
        ),
        "end_date": (
            one_year_dates[-1] if one_year_dates else None
        ),
        "maximum_drawdown": drawdown["maximum_drawdown"],
        "drawdown_peak_price": drawdown["peak_price"],
        "drawdown_trough_price": drawdown["trough_price"],
        "maximum_profit_runup": runup["maximum_profit_runup"],
        "runup_trough_price": runup["trough_price"],
        "runup_peak_price": runup["peak_price"],
        "maximum_single_day_gain": daily_moves[
            "maximum_single_day_gain"
        ],
        "maximum_single_day_loss": daily_moves[
            "maximum_single_day_loss"
        ],
        "maximum_gain_index": daily_moves["maximum_gain_index"],
        "maximum_loss_index": daily_moves["maximum_loss_index"]
    }


def prepare_cumulative_profit_drawdown_chart(
    closing_prices,
    dates=None
):
    """
    Prepare one-year cumulative profit and drawdown data.

    Cumulative profit is measured relative to the first
    closing price in the selected period.

    Drawdown is measured relative to the running peak.

    Returns JSON-serializable chart data for React/SVG.
    """

    prices, error = _validate_closing_prices(closing_prices)

    if error:
        return {
            **error,
            "chart_data": []
        }

    if dates is not None:

        if not isinstance(dates, (list, tuple)) or len(dates) != len(prices):
            return {
                "status": "invalid_data",
                "message": "Dates and prices must have matching lengths.",
                "chart_data": []
            }

        try:
            parsed_dates = [
                datetime.fromisoformat(str(date).replace("Z", "+00:00"))
                for date in dates
            ]
        except (ValueError, TypeError):
            return {
                "status": "invalid_data",
                "message": "Dates must be valid ISO-format dates.",
                "chart_data": []
            }

        if any(
            parsed_dates[i] >= parsed_dates[i + 1]
            for i in range(len(parsed_dates) - 1)
        ):
            return {
                "status": "invalid_data",
                "message": "Dates must be in strictly increasing order.",
                "chart_data": []
            }

        cutoff = parsed_dates[-1] - timedelta(days=365)

        filtered = [
            (date, price)
            for date, price in zip(parsed_dates, prices)
            if date >= cutoff
        ]

        if len(filtered) < 2:
            return {
                "status": "insufficient_data",
                "message": "At least 2 observations are required within one year.",
                "chart_data": []
            }

        chart_prices = [item[1] for item in filtered]
        chart_dates = [
            item[0].date().isoformat()
            for item in filtered
        ]

    else:
        chart_prices = prices[-252:]

        if len(chart_prices) < 2:
            return {
                "status": "insufficient_data",
                "message": "At least 2 observations are required.",
                "chart_data": []
            }

        chart_dates = [
            str(index + 1)
            for index in range(len(chart_prices))
        ]

    initial_price = chart_prices[0]
    running_peak = initial_price

    chart_data = []

    for index, price in enumerate(chart_prices):

        if price > running_peak:
            running_peak = price

        cumulative_profit = (
            (price - initial_price) / initial_price
        ) * 100

        drawdown = (
            (price - running_peak) / running_peak
        ) * 100

        chart_data.append({
            "date": chart_dates[index],
            "closing_price": round(price, 4),
            "cumulative_profit_percent": round(
                cumulative_profit, 3
            ),
            "drawdown_percent": round(drawdown, 3)
        })

    return {
        "status": "success",
        "period": "1_year",
        "number_of_observations": len(chart_data),
        "chart_data": chart_data,
        "interpretation": (
            "Cumulative profit is relative to the first "
            "closing price. Drawdown is relative to the "
            "running historical peak."
        )
    }


def analyze_one_year_profit_and_loss(
    closing_prices,
    dates=None
):
    """
    Main entry point for the complete one-year analysis.
    """

    metrics = calculate_one_year_drawdown_runup(
        closing_prices,
        dates
    )

    if metrics["status"] != "success":
        return metrics

    chart = prepare_cumulative_profit_drawdown_chart(
        closing_prices,
        dates
    )

    if chart["status"] != "success":
        return {
            "status": chart["status"],
            "message": chart.get("message", "Chart data unavailable."),
            "metrics": metrics,
            "chart_data": []
        }

    return {
        "status": "success",
        "analysis": metrics,
        "chart": chart,
        "limitations": [
            "One year is defined as the latest 365 calendar days when dates are supplied.",
            "Without dates, the last 252 observations are used as an approximate trading year.",
            "Single-day gain and loss are close-to-close percentage changes.",
            "Cumulative profit is based on price changes and excludes dividends, fees and taxes."
        ]
    }
