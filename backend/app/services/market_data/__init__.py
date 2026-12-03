"""Stock search and market data collection (Module 2)."""

from functools import lru_cache

from app.core.config import get_settings
from app.services.market_data.provider import (
    MarketDataError,
    ProviderUnavailableError,
    SymbolNotFoundError,
    YahooFinanceProvider,
)
from app.services.market_data.service import MarketDataService


@lru_cache
def get_market_data_service() -> MarketDataService:
    """One shared service (and cache) for the whole app. Tests replace it with a fake."""
    return MarketDataService(YahooFinanceProvider(), get_settings().market_data_cache_seconds)


__all__ = [
    "MarketDataError",
    "MarketDataService",
    "ProviderUnavailableError",
    "SymbolNotFoundError",
    "get_market_data_service",
]
