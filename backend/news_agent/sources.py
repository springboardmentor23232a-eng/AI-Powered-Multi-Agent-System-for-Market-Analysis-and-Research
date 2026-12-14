import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from html import unescape
from urllib.parse import parse_qs, urlsplit

import requests
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError

YAHOO = "Yahoo Finance RSS"
BING = "Bing News RSS"
ECONOMIC_TIMES = "Economic Times Markets RSS"
NSE = "NSE corporate announcements"
APPLE = "Apple Newsroom"
OFFICIAL = {NSE, APPLE}
SOURCE_ERRORS = (requests.RequestException, ParseError, DefusedXmlException, ValueError)
NEWS_WINDOW = timedelta(days=30)


def plain(text):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def publication_date(value):
    if not value:
        return None
    value = re.sub(r"\sIST$", " +0530", value.strip())
    try:
        date = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            date = datetime.fromisoformat(value)
        except ValueError:
            return None
    return date.astimezone(timezone.utc) if date.tzinfo else None


@lru_cache(maxsize=256)
def feed(url, params, cache_bucket):
    deadline = time.monotonic() + 12
    with requests.get(url, params=dict(params), timeout=(3, 5), stream=True) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_content(65536):
            if time.monotonic() > deadline:
                raise requests.Timeout("Feed download deadline exceeded")
            body.extend(chunk)
            if len(body) > 3_000_000:
                raise ValueError("Feed exceeded size limit")
    root = ElementTree.fromstring(body)
    for node in root.iter():
        node.tag = node.tag.rsplit("}", 1)[-1]
    if root.tag not in {"rss", "feed"}:
        raise ValueError("Unexpected feed format")
    return root.findall(".//item") if root.tag == "rss" else root.findall("entry")


def get_items(stock, source):
    ticker = stock["ticker"]
    company = re.sub(r"\s+(?:incorporated|limited|ltd|inc|corporation|corp)\.?$", "", stock["name"], flags=re.I)
    params = ()
    if source == YAHOO:
        url = "https://feeds.finance.yahoo.com/rss/2.0/headline"
        params = (("s", ticker), ("region", "US"), ("lang", "en-US"))
    elif source == BING:
        url = "https://www.bing.com/news/search"
        query = f'"{company}" stock'
        params = (("q", query), ("format", "rss"), ("mkt", "en-IN" if ticker.endswith(".NS") else "en-US"))
    elif source == ECONOMIC_TIMES:
        url = "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"
    elif source == NSE:
        url = "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml"
    else:
        url = "https://www.apple.com/newsroom/rss-feed.rss"

    symbol = ticker.split(".")[0]
    names = [company, symbol]
    if ticker == "TCS.NS":
        names.extend(["Tata Consultancy", "TCS"])
    relevant = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)", re.I)
    now = datetime.now(timezone.utc)
    items = []
    for item in feed(url, params, int(time.time() // 300)):
        title = plain(item.findtext("title"))
        excerpt = plain(item.findtext("description") or item.findtext("summary") or item.findtext("content"))
        if source != APPLE and not relevant.search(f"{title} {excerpt}"):
            continue
        link = item.findtext("link") or next(
            (entry.get("href", "") for entry in item.findall("link") if entry.get("rel", "alternate") == "alternate"),
            "",
        )
        link = link.strip()
        try:
            parsed = urlsplit(link)
            if source == BING and parsed.path == "/news/apiclick.aspx" and parsed.hostname in {"bing.com", "www.bing.com"}:
                link = parse_qs(parsed.query).get("url", [""])[0]
                parsed = urlsplit(link)
            if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username:
                continue
        except ValueError:
            continue
        date = publication_date(item.findtext("pubDate") or item.findtext("published") or item.findtext("date"))
        updated = publication_date(item.findtext("updated")) if not date else None
        latest = date or updated
        if not title or (latest and not now - NEWS_WINDOW <= latest <= now + timedelta(days=1)):
            continue
        items.append({
            "title": title, "excerpt": excerpt, "url": link,
            "source": plain(item.findtext("source")) or (source if source in OFFICIAL else parsed.hostname),
            "provider": source, "official": source in OFFICIAL,
            "published_at": date.isoformat() if date else None,
            "updated_at": updated.isoformat() if updated else None,
        })
    return sorted(items, key=lambda item: item["published_at"] or item["updated_at"] or "", reverse=True)[:40]


def official_source(ticker):
    if ticker.endswith(".NS"):
        return NSE
    if ticker == "AAPL":
        return APPLE
    return None
