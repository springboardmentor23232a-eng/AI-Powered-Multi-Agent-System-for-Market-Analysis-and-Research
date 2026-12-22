
import math
import statistics


TRADING_DAYS_PER_YEAR = 252

VOLATILITY_WINDOWS = {
    "20_day": 20,
    "60_day": 60,
    "1_year": 252,
}

RISK_THRESHOLDS = {
    "low": 15.0,
    "moderate": 30.0,
}


def _validate_prices(prices):
    """Convert prices into positive, finite floats."""

    if not isinstance(prices, (list, tuple)):
        return None

    try:
        converted = [float(price) for price in prices]
    except (ValueError, TypeError):
        return None

    if any(
        not math.isfinite(price) or price <= 0
        for price in converted
    ):
        return None

    return converted


def _calculate_returns(prices):
    """Calculate daily percentage returns."""

    if len(prices) < 2:
        return []

    return [
        (prices[i] - prices[i - 1]) / prices[i - 1]
        for i in range(1, len(prices))
    ]


def _annualized_volatility(returns):
    """Calculate annualized volatility as a percentage."""

    if len(returns) < 2:
        return None

    daily_volatility = statistics.stdev(returns)

    annualized = (
        daily_volatility * math.sqrt(TRADING_DAYS_PER_YEAR)
    )

    return round(annualized * 100, 2)


def _calculate_beta(stock_returns, benchmark_returns):
    """
    Calculate Beta from already date-aligned daily returns.
    """

    if len(stock_returns) != len(benchmark_returns):
        return None

    if len(stock_returns) < 2:
        return None

    benchmark_variance = statistics.variance(
        benchmark_returns
    )

    if benchmark_variance == 0:
        return None

    covariance = statistics.covariance(
        stock_returns,
        benchmark_returns
    )

    beta = covariance / benchmark_variance

    if not math.isfinite(beta):
        return None

    return round(beta, 2)


def _classify_risk(annualized_volatility):
    """Classify historical volatility."""

    if annualized_volatility is None:
        return {
            "risk_level": None,
            "classification_basis": (
                "Insufficient data for classification."
            ),
        }

    if annualized_volatility < RISK_THRESHOLDS["low"]:
        level = "Low"

    elif annualized_volatility < RISK_THRESHOLDS["moderate"]:
        level = "Moderate"

    else:
        level = "Elevated"

    return {
        "risk_level": level,
        "classification_basis": (
            "Annualized historical volatility."
        ),
        "thresholds": {
            "low_below_percent": RISK_THRESHOLDS["low"],
            "moderate_below_percent": RISK_THRESHOLDS["moderate"],
        },
    }


def analyze_historical_volatility(
    closing_prices,
    benchmark_closing_prices=None,
):
    """
    Calculate historical volatility and optional Beta.

    Benchmark prices must already be aligned with stock
    prices by trading date.
    """

    prices = _validate_prices(closing_prices)

    if prices is None:
        return {
            "status": "invalid_data",
            "message": (
                "Closing prices must be positive, finite numbers."
            ),
            "daily_volatility": None,
            "annualized_volatility": None,
            "volatility_windows": {},
            "beta": None,
            "beta_status": "unavailable",
            "risk_classification": None,
        }

    if len(prices) < 3:
        return {
            "status": "insufficient_data",
            "message": "At least 3 closing prices are required.",
            "daily_volatility": None,
            "annualized_volatility": None,
            "volatility_windows": {},
            "beta": None,
            "beta_status": "unavailable",
            "risk_classification": None,
        }

    daily_returns = _calculate_returns(prices)

    if len(daily_returns) < 2:
        return {
            "status": "insufficient_data",
            "message": "At least 2 daily returns are required.",
            "daily_volatility": None,
            "annualized_volatility": None,
            "volatility_windows": {},
            "beta": None,
            "beta_status": "unavailable",
            "risk_classification": None,
        }

    daily_volatility = statistics.stdev(daily_returns)

    annualized_volatility = (
        daily_volatility * math.sqrt(TRADING_DAYS_PER_YEAR)
    )

    daily_volatility_percent = round(
        daily_volatility * 100, 2
    )

    annualized_volatility_percent = round(
        annualized_volatility * 100, 2
    )

    # -------------------------------------------------
    # ROLLING VOLATILITY WINDOWS
    # -------------------------------------------------

    volatility_windows = {}

    for window_name, required_returns in VOLATILITY_WINDOWS.items():

        if len(daily_returns) >= required_returns:

            window_returns = daily_returns[-required_returns:]

            volatility_windows[window_name] = {
                "status": "success",
                "observations": len(window_returns),
                "annualized_volatility": (
                    _annualized_volatility(window_returns)
                ),
            }

        else:

            volatility_windows[window_name] = {
                "status": "insufficient_data",
                "observations": len(daily_returns),
                "required_observations": required_returns,
                "annualized_volatility": None,
            }

    # -------------------------------------------------
    # BETA
    # -------------------------------------------------

    beta = None
    beta_status = "benchmark_data_unavailable"

    if benchmark_closing_prices is not None:

        benchmark_prices = _validate_prices(
            benchmark_closing_prices
        )

        if benchmark_prices is None:

            beta_status = "invalid_benchmark_data"

        elif len(benchmark_prices) != len(prices):

            beta_status = "unaligned_benchmark_data"

        else:

            benchmark_returns = _calculate_returns(
                benchmark_prices
            )

            beta = _calculate_beta(
                daily_returns,
                benchmark_returns,
            )

            beta_status = (
                "success"
                if beta is not None
                else "insufficient_benchmark_variance"
            )

    # -------------------------------------------------
    # RISK CLASSIFICATION
    # -------------------------------------------------

    risk_classification = _classify_risk(
        annualized_volatility_percent
    )

    return {
        "status": "success",
        "number_of_closing_prices": len(prices),
        "number_of_daily_returns": len(daily_returns),
        "daily_volatility": daily_volatility_percent,
        "annualized_volatility": annualized_volatility_percent,
        "volatility_windows": volatility_windows,
        "beta": beta,
        "beta_status": beta_status,
        "risk_classification": risk_classification,
        "interpretation": (
            "Higher historical volatility indicates larger "
            "fluctuations in stock returns. Beta measures the "
            "stock's sensitivity to movements in its benchmark."
        ),
    }
