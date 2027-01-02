import logging
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from urllib.parse import urlsplit

import joblib
import yfinance as yf

from .corporate_events import headline_conflicts, headline_events, official_disclosures
from .fundamentals import DATA_DIR
from .yahoo_finance import yahoo_finance_service

logger = logging.getLogger(__name__)
SOURCE = "Yahoo Finance via yfinance"
NEWS_LIMIT = 10


@lru_cache(maxsize=1)
def load_sentiment_model():
    return joblib.load(DATA_DIR / "module5_best_model.joblib")


def _article_url(article):
    for key in ("canonicalUrl", "clickThroughUrl", "link"):
        value = article.get(key)
        url = value.get("url") if isinstance(value, dict) else value
        if not isinstance(url, str):
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username:
                return url
        except ValueError:
            continue
    return None


def _published(article):
    value = article.get("pubDate") or article.get("providerPublishTime")
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, timezone.utc)
        stamp = datetime.fromisoformat(value)
        return stamp.astimezone(timezone.utc) if stamp.tzinfo is not None else None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _normalize_news(records, now):
    items = []
    for record in records:
        if not isinstance(record, dict):
            continue
        article = record.get("content", record)
        if not isinstance(article, dict):
            continue
        title = article.get("title")
        published = _published(article)
        url = _article_url(article)
        if not isinstance(title, str) or not title.strip() or not url or not published:
            continue
        if not now - timedelta(days=30) <= published <= now:
            continue
        provider = article.get("provider")
        publisher = provider.get("displayName") if isinstance(provider, dict) else article.get("publisher")
        items.append({
            "title": title.strip(),
            "url": url,
            "publisher": publisher.strip() if isinstance(publisher, str) and publisher.strip() else None,
            "published_at": published.isoformat(),
            "sentiment": None,
        })
    unique, urls, titles = [], set(), set()
    for item in sorted(items, key=lambda item: item["published_at"], reverse=True):
        title_key = " ".join(item["title"].casefold().split())
        if item["url"] in urls or title_key in titles:
            continue
        urls.add(item["url"])
        titles.add(title_key)
        unique.append(item)
        if len(unique) == NEWS_LIMIT:
            break
    return unique


def fetch_news(symbol):
    return yf.Ticker(symbol).get_news(count=30, tab="news")


def analyze_news(ticker, market, *, include_official=True):
    symbol = yahoo_finance_service.normalize_ticker(ticker, market)
    result = {"ticker": symbol, "market": market, "source": SOURCE, "items": [], "model": None}
    now = datetime.now(timezone.utc)
    if include_official:
        result["official_announcements"] = official_disclosures(symbol, market, now.date())
        if result["official_announcements"].get("status") == "ready":
            result["official_announcements"]["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    result["events"] = []
    try:
        records = fetch_news(symbol)
    except Exception:
        logger.warning("Could not retrieve news for %s", symbol, exc_info=True)
        return {**result, "status": "unavailable", "reason": "Yahoo Finance could not retrieve news. Try again shortly."}
    now = datetime.now(timezone.utc)
    items = _normalize_news(records, now)
    events = headline_events(items)
    result.update(items=items, events=events, conflicting_reports=headline_conflicts(events), retrieved_at=now.isoformat())
    if not items:
        return {**result, "status": "empty", "reason": "No recent items with a headline, source link and publication date were returned."}
    try:
        model = load_sentiment_model()
        labels = model["estimator"].predict([item["title"] for item in items])
    except Exception:
        logger.exception("Could not classify news for %s", symbol)
        return {**result, "status": "partial", "reason": "Headlines retrieved. Sentiment classification is unavailable."}
    for item, label in zip(items, labels):
        item["sentiment"] = str(label)
    return {**result, "status": "ready", "model": model["model_name"]}
