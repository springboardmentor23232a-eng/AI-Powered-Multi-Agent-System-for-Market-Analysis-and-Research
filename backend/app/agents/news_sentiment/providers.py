"""
Module 5 — Task 1: Modular Financial News Providers

Supports:
1. FinnhubNewsProvider (permitted API via FINNHUB_API_KEY environment variable)
2. YFinanceNewsProvider (fallback using installed yfinance package, no key required)
"""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
import logging
import os
import httpx
import yfinance as yf

logger = logging.getLogger("uvicorn.error")


class NewsProviderError(Exception):
    """Raised when a news provider fails due to network, rate limit, or timeout."""
    pass


class BaseNewsProvider(ABC):
    name: str = "base"

    @abstractmethod
    def fetch_news(
        self,
        ticker: str,
        company_name: str,
        days: int = 7,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Retrieves raw normalized-ready article dicts with keys:
        title, summary, source, url, published_at (ISO UTC str or None).
        """
        raise NotImplementedError


class FinnhubNewsProvider(BaseNewsProvider):
    """
    Permitted financial news provider using Finnhub Company News API.
    Requires FINNHUB_API_KEY in environment variables.
    """
    name = "finnhub"
    BASE_URL = "https://finnhub.io/api/v1/company-news"

    def __init__(self, api_key: Optional[str] = None, timeout: float = 10.0):
        self.api_key = api_key if api_key is not None else os.getenv("FINNHUB_API_KEY", "").strip()
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def fetch_news(
        self,
        ticker: str,
        company_name: str,
        days: int = 7,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        if not self.is_configured():
            raise NewsProviderError("FINNHUB_API_KEY is not configured.")

        end_dt = datetime.now(timezone.utc).date()
        start_dt = end_dt - timedelta(days=days)

        # Finnhub uses base symbol without .NS/.BO for some feeds, but pass clean ticker
        params = {
            "symbol": ticker.upper(),
            "from": start_dt.isoformat(),
            "to": end_dt.isoformat(),
            "token": self.api_key,
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.get(self.BASE_URL, params=params)
        except httpx.TimeoutException as exc:
            raise NewsProviderError(f"Finnhub request timed out after {self.timeout}s.") from exc
        except httpx.RequestError as exc:
            raise NewsProviderError(f"Finnhub network error: {exc}") from exc

        if resp.status_code == 429:
            raise NewsProviderError("Finnhub API rate limit exceeded (HTTP 429).")
        if resp.status_code in (401, 403):
            raise NewsProviderError("Finnhub API authentication failed (invalid FINNHUB_API_KEY).")
        if resp.status_code != 200:
            raise NewsProviderError(f"Finnhub API returned HTTP {resp.status_code}.")

        raw_items = resp.json()
        if not isinstance(raw_items, list):
            return []

        articles: List[Dict[str, Any]] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            title = (item.get("headline") or "").strip()
            url = (item.get("url") or "").strip()
            if not title or not url:
                continue

            ts = item.get("datetime")
            pub_iso = None
            if isinstance(ts, (int, float)) and ts > 0:
                pub_iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z")

            articles.append({
                "title": title,
                "summary": (item.get("summary") or "").strip() or None,
                "source": (item.get("source") or "Finnhub").strip(),
                "url": url,
                "published_at": pub_iso,
            })

        return articles[: max(limit * 2, limit)]


class YFinanceNewsProvider(BaseNewsProvider):
    """
    Permitted fallback financial news provider using yfinance Ticker.news.
    Works without an external API key for US and international equities.
    """
    name = "yfinance"

    def fetch_news(
        self,
        ticker: str,
        company_name: str,
        days: int = 7,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        try:
            t = yf.Ticker(ticker.upper())
            raw_news = getattr(t, "news", None) or []
        except Exception as exc:
            raise NewsProviderError(f"yfinance news retrieval failed: {exc}") from exc

        if not isinstance(raw_news, list):
            return []

        articles: List[Dict[str, Any]] = []
        for item in raw_news:
            if not isinstance(item, dict):
                continue

            # Support both legacy yfinance format and newer nested 'content' format
            content = item.get("content") if isinstance(item.get("content"), dict) else item
            title = (content.get("title") or item.get("title") or "").strip()

            url = ""
            if isinstance(content.get("canonicalUrl"), dict):
                url = (content["canonicalUrl"].get("url") or "").strip()
            if not url and isinstance(content.get("clickThroughUrl"), dict):
                url = (content["clickThroughUrl"].get("url") or "").strip()
            if not url:
                url = (item.get("link") or content.get("url") or "").strip()

            if not title or not url:
                continue

            summary = (content.get("summary") or content.get("description") or "").strip() or None

            source = "Yahoo Finance"
            if isinstance(content.get("provider"), dict):
                source = (content["provider"].get("displayName") or source).strip()
            elif item.get("publisher"):
                source = str(item["publisher"]).strip()

            pub_iso = None
            pub_raw = content.get("pubDate") or item.get("providerPublishTime")
            if isinstance(pub_raw, (int, float)) and pub_raw > 0:
                pub_iso = datetime.fromtimestamp(pub_raw, tz=timezone.utc).isoformat().replace("+00:00", "Z")
            elif isinstance(pub_raw, str) and pub_raw.strip():
                pub_iso = pub_raw.strip()

            articles.append({
                "title": title,
                "summary": summary,
                "source": source,
                "url": url,
                "published_at": pub_iso,
            })

        return articles


class NewsProviderRegistry:
    """
    Selects Finnhub when FINNHUB_API_KEY is configured and falls back to yfinance.
    """

    def __init__(
        self,
        primary: Optional[FinnhubNewsProvider] = None,
        fallback: Optional[BaseNewsProvider] = None,
    ):
        self.primary = primary or FinnhubNewsProvider()
        self.fallback = fallback or YFinanceNewsProvider()

    def retrieve(
        self,
        ticker: str,
        company_name: str,
        days: int = 7,
        limit: int = 20,
    ) -> tuple[List[Dict[str, Any]], str]:
        if isinstance(self.primary, FinnhubNewsProvider) and self.primary.is_configured():
            try:
                items = self.primary.fetch_news(ticker, company_name, days=days, limit=limit)
                if items:
                    return items, self.primary.name
            except NewsProviderError as exc:
                logger.warning(f"Primary news provider '{self.primary.name}' failed for {ticker}: {exc}")

        items = self.fallback.fetch_news(ticker, company_name, days=days, limit=limit)
        return items, self.fallback.name
