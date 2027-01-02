"""News (Google News RSS) and official US filings (SEC EDGAR)."""
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

import feedparser
import httpx

from ..config import settings
from .market_data import utcnow

REGION = {"NSE": "hl=en-IN&gl=IN&ceid=IN:en", "BSE": "hl=en-IN&gl=IN&ceid=IN:en", "US": "hl=en-US&gl=US&ceid=US:en"}


def fetch_news(company: str, market: str, limit: int = 15) -> list[dict]:
    """Raises on retrieval failure so the supervisor can retry."""
    if settings.data_provider == "sample":
        now = datetime.now(timezone.utc)
        titles = ["Demo Industries quarterly results: profit falls on weak demand",
                  "Demo Industries wins record contract, shares surge",
                  "Demo Industries may acquire smaller rival, sources say"]
        return [{"title": f"[SYNTHETIC] {t}", "url": f"https://example.com/synthetic/news/{i}",
                 "published_at": (now - timedelta(days=i + 1)).isoformat(timespec="seconds"),
                 "publisher": "Synthetic", "type": "news", "retrieved_at": utcnow()} for i, t in enumerate(titles)]
    url = f"https://news.google.com/rss/search?q={quote_plus(company + ' stock when:30d')}&{REGION[market]}"
    r = httpx.get(url, timeout=20, follow_redirects=True)
    r.raise_for_status()
    items = []
    for e in feedparser.parse(r.content).entries[:limit]:
        p = e.get("published_parsed")
        items.append({"title": e.title, "url": e.link,
                      "published_at": datetime(*p[:6], tzinfo=timezone.utc).isoformat() if p else None,
                      "publisher": e.get("source", {}).get("title", ""), "type": "news", "retrieved_at": utcnow()})
    return items


def fetch_announcements(ticker: str, market: str, limit: int = 5) -> list[dict]:
    """Recent 8-K / 10-Q / 10-K filings. US only, needs SEC_USER_AGENT."""
    if market != "US" or not settings.sec_user_agent:
        return []
    h = {"User-Agent": settings.sec_user_agent}
    table = httpx.get("https://www.sec.gov/files/company_tickers.json", headers=h, timeout=20)
    table.raise_for_status()
    cik = next((v["cik_str"] for v in table.json().values() if v["ticker"] == ticker.upper()), None)
    if cik is None:
        return []
    r = httpx.get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=h, timeout=20)
    r.raise_for_status()
    f = r.json()["filings"]["recent"]
    out = []
    for form, date, acc, doc in zip(f["form"], f["filingDate"], f["accessionNumber"], f["primaryDocument"]):
        if form in ("8-K", "10-Q", "10-K"):
            out.append({"title": f"{ticker.upper()} {form} filing", "published_at": date, "publisher": "SEC EDGAR",
                        "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}",
                        "type": "announcement", "retrieved_at": utcnow()})
        if len(out) == limit:
            break
    return out
