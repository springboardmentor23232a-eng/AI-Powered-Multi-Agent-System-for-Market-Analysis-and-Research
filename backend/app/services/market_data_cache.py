import logging
import threading
import time
from typing import Callable, Dict, Optional, Tuple
from app.schemas.market_data import StockMarketData

logger = logging.getLogger("fincrew.cache")


class MarketDataCache:
    """
    Thread-safe, in-memory TTL (Time-To-Live) cache for stock market data.
    Protects upstream market data providers (e.g. yfinance) against IP rate limits,
    especially during rapid re-queries and multi-stock peer comparisons.

    Guarantees:
    - Thread-safe reads and writes using threading.RLock.
    - Automatic eviction of expired entries based on TTL.
    - Never caches failed, incomplete, or invalid data.
    """

    def __init__(self, default_ttl_seconds: int = 600):
        self._cache: Dict[str, Tuple[StockMarketData, float]] = {}
        self._lock = threading.RLock()
        self._default_ttl = max(1, default_ttl_seconds)

    @staticmethod
    def _build_key(ticker: str, period: str = "1y") -> str:
        clean_ticker = ticker.strip().upper()
        clean_period = (period or "1y").strip().lower()
        return f"{clean_ticker}:{clean_period}" if clean_period != "1y" else clean_ticker

    def get(self, ticker: str, period: str = "1y") -> Optional[StockMarketData]:
        """Retrieves cached market data for ticker+period if present and not expired."""
        if not ticker:
            return None

        cache_key = self._build_key(ticker, period)
        now = time.time()

        with self._lock:
            entry = self._cache.get(cache_key)
            if entry is None:
                return None

            data, expiry = entry
            if now >= expiry:
                # Expired: evict immediately
                del self._cache[cache_key]
                logger.debug("Evicted expired market data cache for '%s'", cache_key)
                return None

            logger.debug("Market data cache HIT for '%s'", cache_key)
            return data

    def set(
        self,
        ticker: str,
        data: StockMarketData,
        ttl_seconds: Optional[int] = None,
        period: Optional[str] = None,
    ) -> None:
        """
        Stores validated StockMarketData in the cache.
        Rejects invalid or incomplete data.
        """
        if not ticker or not isinstance(data, StockMarketData):
            return

        # Defensive check: do not cache empty or invalid market data
        if not data.price or data.price.current_price is None:
            logger.warning("Refusing to cache incomplete market data without current_price for '%s'", ticker)
            return

        resolved_period = period or getattr(data, "analysis_period", "1y") or "1y"
        cache_key = self._build_key(ticker, resolved_period)
        ttl = max(1, ttl_seconds if ttl_seconds is not None else self._default_ttl)
        expiry = time.time() + ttl

        with self._lock:
            self._cache[cache_key] = (data, expiry)
            logger.debug("Market data cached for '%s' (TTL: %ds)", cache_key, ttl)

    def invalidate(self, ticker: str, period: Optional[str] = None) -> bool:
        """Removes a specific ticker (or ticker+period) from the cache."""
        clean_ticker = ticker.strip().upper()
        removed = False
        with self._lock:
            if period is not None:
                cache_key = self._build_key(clean_ticker, period)
                if cache_key in self._cache:
                    del self._cache[cache_key]
                    removed = True
            else:
                matching = [
                    k for k in list(self._cache.keys())
                    if k == clean_ticker or k.startswith(f"{clean_ticker}:")
                ]
                for k in matching:
                    del self._cache[k]
                    removed = True
        return removed

    def clear(self) -> None:
        """Purges all entries from the cache."""
        with self._lock:
            self._cache.clear()

    def size(self) -> int:
        """Returns the number of active, unexpired cached entries."""
        now = time.time()
        with self._lock:
            # Clean expired on inspect
            expired_keys = [k for k, (_, exp) in self._cache.items() if now >= exp]
            for k in expired_keys:
                del self._cache[k]
            return len(self._cache)


# Global singleton cache instance with 10-minute default TTL
market_data_cache = MarketDataCache(default_ttl_seconds=600)


def get_cached_stock_market_data(
    ticker: str,
    fetcher: Optional[Callable[..., StockMarketData]] = None,
    ttl_seconds: Optional[int] = None,
    period: str = "1y",
) -> StockMarketData:
    """
    Helper function that returns cached data if available;
    otherwise executes fetcher, caches valid results, and returns.
    """
    cached = market_data_cache.get(ticker, period=period)
    if cached is not None:
        return cached

    if fetcher is None:
        from app.services.market_data import fetch_stock_market_data
        fetcher = fetch_stock_market_data

    # Execute fetcher (raises exception on failure without caching)
    try:
        data = fetcher(ticker, period=period)
    except TypeError:
        # Backward compatibility for 1-arg mock fetchers in unit tests
        data = fetcher(ticker)

    # Only cache successful, complete responses
    market_data_cache.set(ticker, data, ttl_seconds=ttl_seconds, period=period)
    return data
