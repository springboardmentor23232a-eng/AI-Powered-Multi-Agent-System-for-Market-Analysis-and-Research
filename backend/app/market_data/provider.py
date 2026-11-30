"""Provider factory. Swap in another provider (e.g. Alpha Vantage) by adding it here."""

from functools import lru_cache

from app.config import get_settings
from app.market_data.base import MarketDataProvider


@lru_cache
def get_market_data_provider() -> MarketDataProvider:
    settings = get_settings()
    if settings.market_data_provider == "yfinance":
        from app.market_data.yfinance_provider import YFinanceProvider

        return YFinanceProvider(cache_seconds=settings.market_data_cache_seconds)
    raise RuntimeError(f"Unknown MARKET_DATA_PROVIDER: {settings.market_data_provider}")
