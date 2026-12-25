"""Where Module 5 gets its news. Three public sources, each optional and reported separately:

* SEC EDGAR   (official filings: 8-K, 10-Q, 10-K, ...)  US-listed companies only. https://www.sec.gov/edgar
* Yahoo Finance news (through yfinance, the same library Module 1 uses)
* Google News RSS (the public RSS feed)

Set NEWS_SOURCES (comma list of sec,yahoo,google) to switch sources off. SEC asks every client to identify itself, so set
SEC_USER_AGENT to something like "Your Name your.email@example.com".
Parsers are separate pure functions so they can be tested without internet. Nothing here invents an item: if a source is
unreachable the result says so, and the report is built only from what was really retrieved.
"""
import os
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus
import re

try:                      # httpx is in requirements.txt; the parsers below also work without it
    import httpx
except ImportError:       # pragma: no cover
    httpx = None

from .news_rules import FORM_INFO, OFFICIAL_FORMS, SEC_ITEMS, mentions_company

ORIGIN_LABEL = {"sec_edgar": "SEC EDGAR", "yahoo_finance": "Yahoo Finance", "google_news": "Google News"}
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
GOOGLE_RSS = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={gl}:{lang}"
MAX_PER_SOURCE = {"sec": 15, "yahoo": 15, "google": 20}
_tickers_cache = {"at": 0.0, "data": None}
_lock = threading.Lock()


def enabled_sources() -> List[str]:
    raw = os.getenv("NEWS_SOURCES", "sec,yahoo,google")
    return [s.strip().lower() for s in raw.split(",") if s.strip().lower() in ("sec", "yahoo", "google")]


def sec_user_agent() -> str:
    return os.getenv("SEC_USER_AGENT", "StockResearchAnalyst/1.0 (student project; set SEC_USER_AGENT to your name and email)")


# ------------------------------------------------------------------ small helpers
def parse_dt(value) -> Optional[datetime]:
    """Epoch seconds, ISO-8601 ('2026-12-01T10:00:00Z', '2026-12-01') or RFC-822 -> aware UTC datetime, else None."""
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        s = str(value).strip()
        if re.fullmatch(r"\d{9,11}", s):
            return datetime.fromtimestamp(int(s), tz=timezone.utc)
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            dt = parsedate_to_datetime(s)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def strip_html(text: Optional[str]) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def _item(origin, title, summary, url, published_at, source_name, source_type, direct=True, form=None, item_codes=None):
    return {"title": title.strip(), "summary": summary or "", "url": url or None, "published_at": published_at,
            "source_name": source_name or ORIGIN_LABEL[origin], "source_type": source_type, "origin": origin,
            "origin_label": ORIGIN_LABEL[origin], "form": form, "item_codes": item_codes or [], "direct": direct}


# ------------------------------------------------------------------ SEC EDGAR
def sec_find_company(tickers_json: Dict, symbol: str) -> Optional[Tuple[int, str]]:
    """company_tickers.json -> (cik, registered name) for the ticker, or None."""
    want = symbol.upper().replace(".", "-")
    for row in (tickers_json or {}).values():
        if str(row.get("ticker", "")).upper() == want:
            return int(row["cik_str"]), row.get("title") or symbol
    return None


def parse_sec_submissions(sub: Dict, company: str, limit: int = 15) -> List[Dict]:
    """data.sec.gov submissions JSON -> official-announcement items (newest first)."""
    rec = ((sub or {}).get("filings") or {}).get("recent") or {}
    cik = int(sub.get("cik", 0) or 0)
    forms = rec.get("form") or []
    out = []
    for i, form in enumerate(forms):
        if form not in OFFICIAL_FORMS:
            continue
        def get(k, i=i):
            arr = rec.get(k) or []
            return arr[i] if i < len(arr) else None
        acc, doc, fdate = get("accessionNumber"), get("primaryDocument"), get("filingDate")
        codes = [c.strip() for c in (get("items") or "").split(",") if c.strip()]
        if form.startswith("8-K") and codes:
            names = [SEC_ITEMS[c][0] for c in codes if c in SEC_ITEMS and c != "9.01"] or [SEC_ITEMS["9.01"][0]]
            title = f"Form {form}: " + "; ".join(names)
        else:
            title = f"Form {form}: {FORM_INFO[form][0]}"
        summary = f"{company} filed {FORM_INFO[form][2]} (Form {form}) with the U.S. Securities and Exchange Commission on {fdate}."
        if codes:
            summary += " Items reported: " + "; ".join(f"{c} {SEC_ITEMS[c][0]}" for c in codes if c in SEC_ITEMS) + "."
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}" if acc and doc and cik else None
        out.append(_item("sec_edgar", title, summary, url, parse_dt(get("acceptanceDateTime")) or parse_dt(fdate),
                         "SEC EDGAR", "official", True, form, codes))
        if len(out) >= limit:
            break
    return out


def _sec_tickers(client) -> Dict:
    with _lock:
        if _tickers_cache["data"] and time.time() - _tickers_cache["at"] < 86400:
            return _tickers_cache["data"]
    r = client.get(SEC_TICKERS_URL, headers={"User-Agent": sec_user_agent()})
    r.raise_for_status()
    data = r.json()
    with _lock:
        _tickers_cache.update(at=time.time(), data=data)
    return data


def fetch_sec(client, symbol: str, company: str) -> List[Dict]:
    found = sec_find_company(_sec_tickers(client), symbol)
    if not found:
        raise LookupError(f"{symbol} was not found in the SEC company list (EDGAR covers US-registered companies).")
    cik, name = found
    r = client.get(SEC_SUBMISSIONS_URL.format(cik=cik), headers={"User-Agent": sec_user_agent()})
    r.raise_for_status()
    return parse_sec_submissions(r.json(), company or name, MAX_PER_SOURCE["sec"])


# ------------------------------------------------------------------ Yahoo Finance news
def parse_yahoo_items(raw: List[Dict], company: str, symbol: str, limit: int = 15) -> List[Dict]:
    """yfinance .news -> media items. Handles both the new ('content' wrapper) and the older flat layout."""
    out = []
    for n in raw or []:
        c = n.get("content") if isinstance(n.get("content"), dict) else n
        title = (c.get("title") or "").strip()
        if not title:
            continue
        url = None
        for k in ("canonicalUrl", "clickThroughUrl"):
            if isinstance(c.get(k), dict) and c[k].get("url"):
                url = c[k]["url"]
                break
        url = url or c.get("link") or c.get("url")
        prov = c.get("provider") if isinstance(c.get("provider"), dict) else {}
        publisher = prov.get("displayName") or c.get("publisher") or "Yahoo Finance"
        summary = strip_html(c.get("summary") or c.get("description"))
        when = parse_dt(c.get("pubDate") or c.get("displayTime") or c.get("providerPublishTime"))
        direct = mentions_company(f"{title}. {summary}", company, symbol)
        out.append(_item("yahoo_finance", title, summary, url, when, publisher, "media", direct))
        if len(out) >= limit:
            break
    return out


def fetch_yahoo(symbol: str, company: str) -> List[Dict]:
    import yfinance as yf
    return parse_yahoo_items(yf.Ticker(symbol).news, company, symbol, MAX_PER_SOURCE["yahoo"])


# ------------------------------------------------------------------ Google News RSS
def parse_google_rss(xml_text: str, company: str, symbol: str, limit: int = 20) -> List[Dict]:
    """Google News RSS -> media items that really name the company (the feed also returns loosely related stories)."""
    if len(xml_text) > 3_000_000:
        raise ValueError("RSS response too large")
    root = ET.fromstring(xml_text)
    out = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        src_el = it.find("source")
        publisher = (src_el.text or "").strip() if src_el is not None and src_el.text else None
        if publisher and title.endswith(" - " + publisher):
            title = title[: -len(publisher) - 3].strip()
        if not title or not mentions_company(title, company, symbol):
            continue
        out.append(_item("google_news", title, "", (it.findtext("link") or "").strip() or None,
                         parse_dt(it.findtext("pubDate")), publisher or "Google News", "media", True))
        if len(out) >= limit:
            break
    return out


def fetch_google(client, symbol: str, company: str, market: str, days: int) -> List[Dict]:
    india = market in ("NSE", "BSE")
    base = re.sub(r"\.(NS|BO)$", "", symbol)
    name = company or base
    q = quote_plus(f'"{name}" {base} stock when:{min(days, 30)}d' if not india else f'"{name}" share when:{min(days, 30)}d')
    url = GOOGLE_RSS.format(q=q, hl="en-IN" if india else "en-US", gl="IN" if india else "US", lang="en")
    r = client.get(url)
    r.raise_for_status()
    return parse_google_rss(r.text, company or base, symbol, MAX_PER_SOURCE["google"])


# ------------------------------------------------------------------ everything together
def collect(symbol: str, market: str, company: str, days: int, sources: Optional[List[str]] = None,
            client: Optional["httpx.Client"] = None) -> Tuple[List[Dict], List[Dict]]:
    """-> (raw_items, source_status). One failing source never stops the others."""
    sources = sources if sources is not None else enabled_sources()
    own = client is None
    if client is None and httpx is None:
        raise RuntimeError("The 'httpx' package is not installed (pip install httpx).")
    client = client or httpx.Client(timeout=12.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 StockResearchAnalyst"})
    items: List[Dict] = []
    status: List[Dict] = []
    us = market in ("NYSE", "NASDAQ")

    def run(key, label, url, fn, applicable=True, note=None):
        if key not in sources:
            status.append({"id": key, "name": label, "status": "disabled", "count": 0, "error": None, "url": url,
                           "note": "Switched off with NEWS_SOURCES."})
            return
        if not applicable:
            status.append({"id": key, "name": label, "status": "not_applicable", "count": 0, "error": None, "url": url, "note": note})
            return
        try:
            got = fn()
            items.extend(got)
            status.append({"id": key, "name": label, "status": "ok", "count": len(got), "error": None, "url": url, "note": None})
        except Exception as exc:
            msg = f"{type(exc).__name__}: {str(exc)[:160]}"
            if httpx is not None and isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (403, 429):
                msg += " (the source refused the request; for SEC set SEC_USER_AGENT to your name and email)"
            status.append({"id": key, "name": label, "status": "failed", "count": 0, "error": msg, "url": url, "note": None})

    try:
        run("sec", "SEC EDGAR (official filings)", "https://www.sec.gov/edgar/search/", lambda: fetch_sec(client, symbol, company),
            applicable=us, note="Official announcements are available for US-listed companies only (SEC EDGAR). No permitted public "
                                "feed for NSE/BSE company announcements is connected, so none are shown for this market.")
        run("yahoo", "Yahoo Finance news", f"https://finance.yahoo.com/quote/{symbol}/news", lambda: fetch_yahoo(symbol, company))
        run("google", "Google News (RSS)", "https://news.google.com/", lambda: fetch_google(client, symbol, company, market, days))
    finally:
        if own:
            client.close()
    return items, status
