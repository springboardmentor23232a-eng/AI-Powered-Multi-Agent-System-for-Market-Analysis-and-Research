import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Protocol
from urllib.parse import parse_qs, quote_plus, urlparse
from xml.etree import ElementTree

import httpx
from pydantic import BaseModel

from app.services.market_data import ProviderError

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml, */*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}


class Article(BaseModel):
    title: str
    url: str
    published_at: datetime | None = None
    snippet: str = ""
    publisher: str | None = None


class NewsProvider(Protocol):
    name: str

    def fetch(self, query: str, limit: int = 15) -> list[Article]: ...


def _unwrap_link(link: str) -> str:
    """Extract target article URL from Bing News redirect links when present."""
    if "bing.com/news/apiclick.aspx" in link:
        qs = parse_qs(urlparse(link).query)
        target = (qs.get("url") or [""])[0].strip()
        if target.startswith(("http://", "https://")):
            return target
    return link


def _extract_publisher(item: ElementTree.Element) -> str | None:
    src = item.find("source")
    if src is not None and src.text:
        return src.text.strip()
    for child in item:
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag == "source" and child.text:
            return child.text.strip()
    return None


def _parse_rss_items(root: ElementTree.Element, limit: int) -> list[Article]:
    out: list[Article] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = _unwrap_link((item.findtext("link") or "").strip())
        if not title or not link:
            continue
        published = None
        pub_raw = item.findtext("pubDate")
        if pub_raw:
            try:
                published = parsedate_to_datetime(pub_raw)
            except (TypeError, ValueError):
                published = None
        snippet = re.sub(r"<[^>]+>", " ", item.findtext("description") or "").strip()
        out.append(
            Article(
                title=title,
                url=link,
                published_at=published,
                snippet=snippet[:300],
                publisher=_extract_publisher(item),
            )
        )
        if len(out) >= limit:
            break
    return out


class GoogleNewsRssProvider:
    """Public RSS search feed with browser headers and Bing News RSS fallback."""

    name = "google-news-rss"

    def fetch(self, query: str, limit: int = 15, hl: str = "en-IN", gl: str = "IN", ceid: str = "IN:en") -> list[Article]:
        urls = [
            f"https://news.google.com/rss/search?q={quote_plus(query)}&hl={hl}&gl={gl}&ceid={ceid}",
            f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss",
        ]
        last_exc: Exception | None = None
        for url in urls:
            try:
                r = httpx.get(url, headers=_BROWSER_HEADERS, timeout=20, follow_redirects=True)
                r.raise_for_status()
                root = ElementTree.fromstring(r.content)
                items = _parse_rss_items(root, limit)
                if items:
                    return items
            except (httpx.HTTPError, ElementTree.ParseError) as exc:
                last_exc = exc
                continue
        if last_exc is not None:
            raise ProviderError(f"news fetch failed: {last_exc}") from last_exc
        return []


def build_news_provider() -> NewsProvider:
    return GoogleNewsRssProvider()
