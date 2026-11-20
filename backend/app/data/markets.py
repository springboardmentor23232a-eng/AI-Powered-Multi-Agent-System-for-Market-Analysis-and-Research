"""Market registry for supported and planned stock exchanges.

Defines exchange properties, trading hours, and support status.
"""
from typing import Any

MARKET_REGISTRY: dict[str, dict[str, Any]] = {
    "NSE": {
        "code": "NSE",
        "name": "National Stock Exchange of India",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "close_time": "15:30",
        "close_buffer_minutes": 30,
        "yahoo_suffix": ".NS",
        "status": "supported",
        "tickers_count": 20,
        "reason": None,
    },
    "BSE": {
        "code": "BSE",
        "name": "Bombay Stock Exchange",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "close_time": "15:30",
        "close_buffer_minutes": 30,
        "yahoo_suffix": ".BO",
        "status": "supported",
        "tickers_count": 20,
        "reason": None,
    },
    "NASDAQ": {
        "code": "NASDAQ",
        "name": "Nasdaq Stock Market",
        "currency": "USD",
        "timezone": "America/New_York",
        "close_time": "16:00",
        "close_buffer_minutes": 30,
        "yahoo_suffix": "",
        "status": "not_supported",
        "tickers_count": 0,
        "reason": "Not in this version",
    },
    "NYSE": {
        "code": "NYSE",
        "name": "New York Stock Exchange",
        "currency": "USD",
        "timezone": "America/New_York",
        "close_time": "16:00",
        "close_buffer_minutes": 30,
        "yahoo_suffix": "",
        "status": "not_supported",
        "tickers_count": 0,
        "reason": "Not in this version",
    },
}


def get_all_markets() -> list[dict[str, Any]]:
    return list(MARKET_REGISTRY.values())


def get_market(code: str) -> dict[str, Any] | None:
    return MARKET_REGISTRY.get(code.upper())

