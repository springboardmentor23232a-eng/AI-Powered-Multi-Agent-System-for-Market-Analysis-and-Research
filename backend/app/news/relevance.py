"""Keep only news that is about the stock, and drop duplicates. Pure functions, no I/O."""

import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from app.market_data.base import NewsItem

# Yahoo tags articles with every ticker they touch (round-ups, peer stories). If an article does not name
# the company, it only counts as about this stock when few tickers are attached to it.
MAX_UNNAMED_TICKERS = 3
TITLE_SIMILARITY = 0.9

_SUFFIXES = {
    "inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "llc", "lp", "sa",
    "nv", "ag", "se", "holdings", "holding", "group", "the", "de",
}
_STOPWORDS = {"a", "an", "the", "to", "of", "in", "on", "for", "and", "as", "at", "by", "its", "is", "with"}


def base_symbol(symbol: str) -> str:
    """'INFY.NS' -> 'INFY'; 'BRK-B' stays as is."""
    s = symbol.upper().strip()
    return s[:-3] if s.endswith((".NS", ".BO")) else s


def short_company_name(name: str | None) -> str | None:
    """'Infosys Limited' -> 'Infosys'; None if too short to match safely."""
    if not name:
        return None
    words = re.findall(r"[A-Za-z0-9&'.-]+", name)
    while words and words[-1].lower().strip(".") in _SUFFIXES:
        words.pop()
    short = " ".join(words)
    return short if len(short) >= 3 else None


def _mentions(text: str, ticker: str, company: str | None) -> bool:
    if len(ticker) >= 2 and re.search(rf"(?<![A-Za-z0-9]){re.escape(ticker)}(?![A-Za-z0-9])", text):
        return True  # tickers are matched case-sensitively so "acme" the word is not a hit
    return bool(company and re.search(rf"(?<![A-Za-z0-9]){re.escape(company)}(?![A-Za-z0-9])", text, re.IGNORECASE))


def names_stock(text: str, ticker: str, company_name: str | None = None) -> bool:
    """Does this text (e.g. a headline) name the stock by ticker or company name?"""
    return _mentions(text, base_symbol(ticker), short_company_name(company_name))


def is_relevant(item: NewsItem, ticker: str, company_name: str | None = None) -> bool:
    ticker = base_symbol(ticker)
    company = short_company_name(company_name)
    text = f"{item.title} {item.summary or ''}"
    mentioned = _mentions(text, ticker, company)
    related = {base_symbol(t) for t in item.related_tickers}
    if ticker in related:
        return mentioned or len(related) <= MAX_UNNAMED_TICKERS
    return mentioned


def normalize_url(url: str | None) -> str:
    if not url:
        return ""
    parts = urlsplit(url.strip().lower())
    return f"{parts.netloc}{parts.path.rstrip('/')}"


def _title_key(title: str) -> str:
    words = re.findall(r"[a-z0-9$%.]+", title.lower())
    return " ".join(w for w in words if w not in _STOPWORDS)


def lead_sentence(text: str | None) -> str:
    """The first sentence of a summary (the whole text if Yahoo cut it off before a full stop)."""
    if not text:
        return ""
    return re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text.strip(), maxsplit=1)[0]


def is_prominent(item: NewsItem, ticker: str, company_name: str | None = None) -> bool:
    """The headline or the first sentence of the summary names the stock (by ticker or company name)."""
    ticker, company = base_symbol(ticker), short_company_name(company_name)
    return _mentions(item.title, ticker, company) or _mentions(lead_sentence(item.summary), ticker, company)


def split_by_prominence(
    items: list[NewsItem], ticker: str, company_name: str | None = None
) -> tuple[list[NewsItem], list[NewsItem]]:
    """(about the stock, mentions it only in passing). Only the first group is analysed and counted."""
    about = [i for i in items if is_prominent(i, ticker, company_name)]
    passing = [i for i in items if not is_prominent(i, ticker, company_name)]
    return about, passing


def filter_and_dedupe(
    items: list[NewsItem], ticker: str, company_name: str | None = None
) -> tuple[list[NewsItem], list[tuple[NewsItem, str]]]:
    """Return (kept, removed). `removed` carries a reason: 'not about the stock' or 'duplicate'.

    Kept items are newest first; when two items are duplicates the newest/first one is kept.
    """
    kept: list[NewsItem] = []
    removed: list[tuple[NewsItem, str]] = []
    urls: set[str] = set()
    titles: list[str] = []
    oldest = datetime.min.replace(tzinfo=timezone.utc)
    for item in sorted(items, key=lambda i: i.published_at or oldest, reverse=True):
        if not is_relevant(item, ticker, company_name):
            removed.append((item, "not about the stock"))
            continue
        url_key, title_key = normalize_url(item.url), _title_key(item.title)
        if (url_key and url_key in urls) or any(SequenceMatcher(None, title_key, t).ratio() >= TITLE_SIMILARITY for t in titles):
            removed.append((item, "duplicate"))
            continue
        if url_key:
            urls.add(url_key)
        titles.append(title_key)
        kept.append(item)
    return kept, removed
