
import math
from typing import Any


def extract_closing_prices(stock_data: dict) -> list[float]:
    """
    Extract valid closing prices from stock data.
    """

    if not isinstance(stock_data, dict):
        return []

    historical_data = stock_data.get("historical_data", [])

    if not isinstance(historical_data, list):
        return []

    closing_prices = []

    for record in historical_data:

        if not isinstance(record, dict):
            continue

        try:
            close_price = float(record.get("close"))

            if math.isfinite(close_price) and close_price > 0:
                closing_prices.append(close_price)

        except (TypeError, ValueError):
            continue

    return closing_prices


def extract_historical_data(stock_data: dict) -> list[dict]:
    """
    Return historical OHLCV records.
    """

    if not isinstance(stock_data, dict):
        return []

    historical_data = stock_data.get("historical_data", [])

    if not isinstance(historical_data, list):
        return []

    return [
        record
        for record in historical_data
        if isinstance(record, dict)
    ]


def extract_company_sector(*reports: Any) -> str | None:
    """
    Find sector or industry information in available reports.
    """

    possible_keys = ("sector", "industry")

    def search_dictionary(data: Any) -> str | None:

        if isinstance(data, dict):

            for key in possible_keys:

                value = data.get(key)

                if isinstance(value, str) and value.strip():
                    return value.strip()

            for value in data.values():

                result = search_dictionary(value)

                if result:
                    return result

        elif isinstance(data, list):

            for item in data:

                result = search_dictionary(item)

                if result:
                    return result

        return None

    for report in reports:

        result = search_dictionary(report)

        if result:
            return result

    return None
