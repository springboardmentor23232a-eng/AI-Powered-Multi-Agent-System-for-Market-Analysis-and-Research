"""Where news comes from. Only public, permitted sources are used:
  - SEC EDGAR 8-K filings (official company announcements, US-listed companies)
  - Yahoo Finance headline RSS
  - Google News RSS (many publishers, links to the original article)
  - a local CSV (NEWS_SOURCE=file) for offline use
No scraping of paywalled or login pages."""
import csv
import html
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote_plus

import requests

TIMEOUT = 12
UA = os.getenv("SEC_USER_AGENT", "OrionNex research project (student) contact@example.com")
WIRES = ("business wire", "pr newswire", "globenewswire", "globe newswire", "accesswire", "company press release", "prnewswire")
EDGAR_ITEMS = {"1.01": "Entry into a material agreement", "1.02": "Termination of a material agreement", "2.01": "Completion of acquisition or disposition",
               "2.02": "Results of operations (earnings release)", "2.03": "New financial obligation", "2.05": "Restructuring costs", "2.06": "Material impairment",
               "3.01": "Delisting or listing notice", "4.02": "Non-reliance on previously issued financial statements", "5.01": "Change in control",
               "5.02": "Director or officer departure or appointment", "5.07": "Shareholder vote results", "7.01": "Regulation FD disclosure", "8.01": "Other events"}


@dataclass
class Article:
    title: str
    url: str
    source: str
    published: datetime
    text: str = ""
    kind: str = "news"          # official | press release | news
    provider: str = ""
    extra: dict = field(default_factory=dict)


class SourceStatus(dict):
    pass


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _dt(s: str) -> datetime | None:
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def _get(url: str, headers=None) -> bytes:
    r = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": headers or "Mozilla/5.0 (OrionNex research)"})
    r.raise_for_status()
    return r.content


def _kind(source: str) -> str:
    return "press release" if any(w in source.lower() for w in WIRES) else "news"


def google_news(company: str, ticker: str, market: str, days: int) -> list[Article]:
    q = quote_plus(f'"{company}" {ticker} stock when:{days}d' if company and company != ticker else f"{ticker} stock when:{days}d")
    loc = "hl=en-IN&gl=IN&ceid=IN:en" if market in ("NSE", "BSE") else "hl=en-US&gl=US&ceid=US:en"
    root = ET.fromstring(_get(f"https://news.google.com/rss/search?q={q}&{loc}"))
    out = []
    for it in root.iter("item"):
        title, link, pub = clean(it.findtext("title")), it.findtext("link") or "", _dt(it.findtext("pubDate"))
        src_el = it.find("source")
        src = clean(src_el.text) if src_el is not None and src_el.text else "Google News"
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        desc = clean(it.findtext("description"))
        if desc.startswith(title):
            desc = desc[len(title):].strip(" -")
        if title and pub:
            out.append(Article(title, link, src, pub, "" if desc.endswith(src) and len(desc) < len(src) + 4 else desc, _kind(src), "Google News"))
    return out


def yahoo_news(ticker: str, market: str, provider=None) -> list[Article]:
    if provider is not None and hasattr(provider, "news"):  # yfinance library: richer than the RSS feed
        sym = ticker + (".NS" if market == "NSE" and not ticker.endswith(".NS") else ".BO" if market == "BSE" and not ticker.endswith(".BO") else "")
        out = []
        for n in provider.news(sym):
            pub = _dt(n["published"])
            if pub:
                out.append(Article(clean(n["title"]), n["url"], n["source"], pub, clean(n["text"]), _kind(n["source"]), "Yahoo Finance (yfinance)"))
        if out:
            return out
    sym = ticker + (".NS" if market == "NSE" else ".BO" if market == "BSE" else "")
    root = ET.fromstring(_get(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote_plus(sym)}&region=US&lang=en-US"))
    out = []
    for it in root.iter("item"):
        title, link, pub = clean(it.findtext("title")), it.findtext("link") or "", _dt(it.findtext("pubDate"))
        if title and pub:
            out.append(Article(title, link, "Yahoo Finance", pub, clean(it.findtext("description")), "news", "Yahoo Finance"))
    return out


def sec_filings(ticker: str, company: str) -> list[Article]:
    url = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={quote_plus(ticker)}&type=8-K&dateb=&owner=include&count=20&output=atom"
    root = ET.fromstring(_get(url, UA))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for e in root.findall("a:entry", ns):
        link = e.find("a:link", ns)
        pub = _dt(e.findtext("a:updated", default="", namespaces=ns))
        summary = clean(e.findtext("a:summary", default="", namespaces=ns))
        items = re.findall(r"\b(\d\.\d{2})\b", summary.split("Item")[-1] if "Item" in summary else "")
        labels = [EDGAR_ITEMS[i] for i in dict.fromkeys(items) if i in EDGAR_ITEMS]
        what = "; ".join(labels) or "Current report"
        if pub:
            out.append(Article(f"{company or ticker} files Form 8-K: {what}", link.get("href") if link is not None else "", "SEC EDGAR", pub,
                               f"Official filing with the U.S. Securities and Exchange Commission. {what}.", "official", "SEC EDGAR"))
    return out


def from_file(ticker: str, folder: Path) -> list[Article]:
    out = []
    for f in sorted(folder.glob("*.csv")):
        if f.name.startswith("sentiment_"):
            continue
        with open(f, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if (r.get("ticker") or "").upper() != ticker.upper():
                    continue
                raw = (r.get("published") or "").strip()
                m = re.fullmatch(r"-(\d+(?:\.\d+)?)d", raw)  # "-3d" means three days ago, so a hand-made file never goes stale
                pub = datetime.now(timezone.utc) - timedelta(days=float(m.group(1))) if m else _dt(raw)
                if pub and r.get("title"):
                    out.append(Article(r["title"], r.get("url", ""), r.get("source", "File"), pub, r.get("text", ""), r.get("kind") or "news", "File: " + f.name))
    return out


def collect(ticker: str, company: str, market: str, days: int, mode: str, folder: Path, provider=None) -> tuple[list[Article], list[dict]]:
    """Returns (articles, status per source). A failing source never stops the others."""
    steps = []
    if mode == "file":
        steps = [("Local file", lambda: from_file(ticker, folder))]
    else:
        if market in ("NASDAQ", "NYSE"):
            steps.append(("SEC EDGAR (official filings)", lambda: sec_filings(ticker, company)))
        steps += [("Yahoo Finance", lambda: yahoo_news(ticker, market, provider)), ("Google News", lambda: google_news(company, ticker, market, days))]
    arts, status = [], []
    for name, fn in steps:
        try:
            got = fn()
            arts += got
            status.append({"source": name, "ok": True, "articles": len(got)})
        except Exception as e:
            status.append({"source": name, "ok": False, "articles": 0, "error": f"{type(e).__name__}: {str(e)[:120]}"})
    return arts, status
