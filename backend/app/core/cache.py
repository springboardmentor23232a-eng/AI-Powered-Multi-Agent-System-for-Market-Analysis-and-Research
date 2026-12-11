"""
Thread-safe in-memory TTL cache for user-independent market, company,
announcement, news, and analytical responses.

Security rule: NEVER store user-specific, personalized, or authentication-sensitive
responses in this shared cache.
"""

import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple, TypeVar

T = TypeVar("T")


class TTLCache:
    def __init__(self, max_entries: int = 512) -> None:
        self._max_entries = max_entries
        self._lock = threading.RLock()
        self._store: Dict[str, Tuple[float, Any]] = {}

    def get(self, key: str) -> Optional[Any]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if now >= expires_at:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: float) -> Any:
        if ttl_seconds <= 0:
            return value
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self._max_entries:
                # Evict expired entries first, then oldest
                expired = [k for k, (exp, _) in self._store.items() if now >= exp]
                for k in expired:
                    del self._store[k]
                if len(self._store) >= self._max_entries:
                    oldest_key = next(iter(self._store))
                    del self._store[oldest_key]
            self._store[key] = (now + ttl_seconds, value)
        return value

    def get_or_compute(self, key: str, ttl_seconds: float, fn: Callable[[], T]) -> T:
        cached = self.get(key)
        if cached is not None:
            return cached
        value = fn()
        if value is not None:
            self.set(key, value, ttl_seconds)
        return value

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


market_cache = TTLCache(max_entries=1024)
