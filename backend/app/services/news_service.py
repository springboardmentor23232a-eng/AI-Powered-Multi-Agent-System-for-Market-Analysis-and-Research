"""Financial news retrieval service using NewsAPI (when configured), yfinance, and Yahoo Finance RSS."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
import logging
import re
import threading
import time
from typing import Any
import xml.etree.ElementTree as ET
import httpx
import yfinance as yf

from app.config import get_settings
from app.services.stock_service import normalize_ticker, utc_now_iso
from app.utils.security import redact_sensitive_text

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_OFFICIAL_SOURCE_HINTS = (
    "sec",
    "edgar",
    "pr newswire",
    "prnewswire",
    "business wire",
    "globenewswire",
    "accesswire",
    "nse",
    "bse",
    "investor relations",
    "press release",
)
_SOCIAL_NOISE_SOURCES = {"facebook", "instagram", "tiktok", "reddit", "x", "twitter"}


def _is_official_announcement(title: str, source: str) -> bool:
    src_l = source.lower()
    title_l = title.lower()
    if any(hint in src_l for hint in _OFFICIAL_SOURCE_HINTS):
        return True
    return any(
        kw in title_l
        for kw in (
            "announces",
            "announced",
            "press release",
            "form 8-k",
            "form 10-q",
            "form 10-k",
            "board approves",
            "quarterly results",
            "dividend declared",
        )
    )


def _parse_sort_timestamp(published_at: str | None) -> float:
    if not published_at:
        return 0.0
    try:
        dt = datetime.fromisoformat(str(published_at).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return 0.0


_SEC_USER_AGENT = "MultiAgentStockAnalyst/1.0 (research-platform@localhost)"
_SEC_SUBMISSIONS_HEADERS = {
    "User-Agent": _SEC_USER_AGENT,
    "Accept": "application/json",
    "Accept-Encoding": "gzip, deflate",
    "Host": "data.sec.gov",
}
_SEC_TICKERS_HEADERS = {
    "User-Agent": _SEC_USER_AGENT,
    "Accept": "application/json",
    "Accept-Encoding": "gzip, deflate",
    "Host": "www.sec.gov",
}
_SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_SEC_CIK_CACHE_TTL_SECONDS = 6 * 3600
_SEC_CACHE_LOCK = threading.Lock()
_SEC_COMPANY_TICKERS_CACHE: dict[str, Any] = {"expires_at": 0.0, "mapping": {}}
_SEC_SYMBOL_CIK_CACHE: dict[str, tuple[float, str]] = {}


def reset_sec_cik_cache() -> None:
    """Clear in-memory SEC CIK caches (used by tests)."""
    with _SEC_CACHE_LOCK:
        _SEC_COMPANY_TICKERS_CACHE["expires_at"] = 0.0
        _SEC_COMPANY_TICKERS_CACHE["mapping"] = {}
        _SEC_SYMBOL_CIK_CACHE.clear()


def _normalize_us_ticker_candidates(symbol: str) -> list[str]:
    """Build normalized US ticker lookup variants (e.g. BRK.B -> BRK.B, BRK-B)."""
    cleaned = symbol.strip().upper()
    if not cleaned:
        return []
    candidates = [cleaned]
    if "." in cleaned:
        dash_variant = cleaned.replace(".", "-")
        if dash_variant not in candidates:
            candidates.append(dash_variant)
    if "-" in cleaned:
        dot_variant = cleaned.replace("-", ".")
        if dot_variant not in candidates:
            candidates.append(dot_variant)
    return candidates


def _clean_cik_value(raw_cik: Any) -> str | None:
    if raw_cik is None or isinstance(raw_cik, bool):
        return None
    text = str(raw_cik).split(".")[0].strip().lstrip("0")
    if not text or not text.isdigit():
        return None
    return text


def _load_sec_company_tickers_map() -> dict[str, str]:
    """Fetch and cache the official SEC ticker-to-CIK mapping JSON with timeout and retry."""
    now = time.monotonic()
    with _SEC_CACHE_LOCK:
        cached_map = _SEC_COMPANY_TICKERS_CACHE.get("mapping") or {}
        if cached_map and now < float(_SEC_COMPANY_TICKERS_CACHE.get("expires_at", 0.0)):
            return dict(cached_map)

    last_exc: Exception | None = None
    for attempt in range(2):
        try:
            with httpx.Client(
                timeout=8.0,
                headers=_SEC_TICKERS_HEADERS,
                follow_redirects=True,
            ) as client:
                resp = client.get(_SEC_COMPANY_TICKERS_URL)
                resp.raise_for_status()
                payload = resp.json()

            mapping: dict[str, str] = {}
            if isinstance(payload, dict):
                for entry in payload.values():
                    if not isinstance(entry, dict):
                        continue
                    tkr = str(entry.get("ticker") or "").strip().upper()
                    cik = _clean_cik_value(entry.get("cik_str"))
                    if tkr and cik:
                        mapping[tkr] = cik

            if mapping:
                with _SEC_CACHE_LOCK:
                    _SEC_COMPANY_TICKERS_CACHE["mapping"] = mapping
                    _SEC_COMPANY_TICKERS_CACHE["expires_at"] = time.monotonic() + _SEC_CIK_CACHE_TTL_SECONDS
            return mapping
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.3)

    if last_exc is not None:
        logger.warning("Official SEC company_tickers.json lookup failed: %s", type(last_exc).__name__)
    return {}


def _resolve_sec_cik(symbol: str) -> str | None:
    """Resolve a US ticker to its zero-free SEC CIK using Yahoo metadata and official SEC mapping."""
    cleaned_symbol = symbol.strip().upper()
    if not cleaned_symbol or cleaned_symbol.endswith(".NS") or cleaned_symbol.endswith(".BO"):
        return None

    now = time.monotonic()
    with _SEC_CACHE_LOCK:
        cached = _SEC_SYMBOL_CIK_CACHE.get(cleaned_symbol)
        if cached and now < cached[0]:
            return cached[1]

    # 1. Check yfinance profile metadata first when available
    try:
        info = yf.Ticker(cleaned_symbol).info
        if isinstance(info, dict):
            cik_from_info = _clean_cik_value(info.get("cik"))
            if cik_from_info:
                with _SEC_CACHE_LOCK:
                    _SEC_SYMBOL_CIK_CACHE[cleaned_symbol] = (now + _SEC_CIK_CACHE_TTL_SECONDS, cik_from_info)
                return cik_from_info
    except Exception as exc:
        logger.debug("yfinance SEC CIK lookup failed for %s: %s", cleaned_symbol, exc)

    # 2. Fallback to official SEC EDGAR company_tickers.json mapping
    mapping = _load_sec_company_tickers_map()
    if not mapping:
        return None

    for candidate in _normalize_us_ticker_candidates(cleaned_symbol):
        matched_cik = mapping.get(candidate)
        if matched_cik:
            with _SEC_CACHE_LOCK:
                _SEC_SYMBOL_CIK_CACHE[cleaned_symbol] = (now + _SEC_CIK_CACHE_TTL_SECONDS, matched_cik)
            return matched_cik
    return None


_SEC_FORM_METADATA: dict[str, dict[str, str]] = {
    # Insider transaction forms — not enforcement actions
    "4": {
        "category": "official_filing",
        "investor_explanation": (
            "Form 4 reports changes in beneficial ownership by company insiders "
            "(directors, officers, 10%+ shareholders). It is a routine disclosure required "
            "by SEC rules and does not constitute a regulatory enforcement action."
        ),
    },
    "4/A": {
        "category": "official_filing",
        "investor_explanation": (
            "Form 4/A is an amendment to a previously filed Form 4 insider-ownership "
            "disclosure. No enforcement action is implied."
        ),
    },
    "144": {
        "category": "official_filing",
        "investor_explanation": (
            "Form 144 gives advance notice of a proposed sale of restricted or control "
            "securities by an affiliate. It signals planned insider selling but is not "
            "a regulatory enforcement action."
        ),
    },
    "13F": {
        "category": "official_filing",
        "investor_explanation": (
            "Form 13F reports equity holdings of institutional investment managers "
            "with over $100 M in qualifying assets. Used by investors to track "
            "institutional positioning — not an enforcement action."
        ),
    },
    "10-K": {
        "category": "earnings",
        "investor_explanation": (
            "Form 10-K is the annual audited financial report. It is the primary "
            "source of verified full-year revenue, earnings, balance sheet, and "
            "management discussion."
        ),
    },
    "10-Q": {
        "category": "earnings",
        "investor_explanation": (
            "Form 10-Q is the unaudited quarterly financial report covering revenue, "
            "earnings, and management discussion for one fiscal quarter."
        ),
    },
    "8-K": {
        "category": "official_filing",
        "investor_explanation": (
            "Form 8-K reports material current events such as earnings releases, M&A "
            "announcements, leadership changes, or other significant corporate developments."
        ),
    },
    "S-1": {
        "category": "capital_allocation",
        "investor_explanation": (
            "Form S-1 is the IPO registration statement. It signals an upcoming public "
            "offering and contains detailed business and financial disclosures."
        ),
    },
    "SC 13G": {
        "category": "official_filing",
        "investor_explanation": (
            "Schedule 13G discloses passive ownership stakes of 5%+ by institutional "
            "investors. Signals significant institutional accumulation."
        ),
    },
    "SC 13D": {
        "category": "official_filing",
        "investor_explanation": (
            "Schedule 13D discloses ownership stakes of 5%+ and must be filed when "
            "the holder intends to influence control. Can signal activist positioning."
        ),
    },
    "DEF 14A": {
        "category": "official_filing",
        "investor_explanation": (
            "DEF 14A is the proxy statement providing shareholder-vote information on "
            "director elections, executive compensation, and other governance matters."
        ),
    },
}

_DEFAULT_SEC_METADATA = {
    "category": "official_filing",
    "investor_explanation": (
        "Official SEC regulatory filing. See the SEC EDGAR link for full disclosure details."
    ),
}


def _sec_form_metadata(form_type: str) -> dict[str, str]:
    """Return category and investor_explanation for a given SEC form type."""
    base = str(form_type or "").strip().upper()
    return _SEC_FORM_METADATA.get(base, _SEC_FORM_METADATA.get(form_type, _DEFAULT_SEC_METADATA))


def _fetch_sec_filings(symbol: str, limit: int = 6) -> tuple[list[dict[str, Any]], list[str]]:
    """Fetch official SEC EDGAR filings for US-listed tickers.

    Returns (announcements, limitations); any failure is reported as an explicit
    limitation instead of fabricating filings.
    """
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return [], []

    cik = _resolve_sec_cik(symbol)
    if not cik:
        return [], [
            f"SEC filings unavailable for {symbol}: company CIK could not be resolved."
        ]

    try:
        submissions_url = f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"
        with httpx.Client(timeout=8.0, headers=_SEC_SUBMISSIONS_HEADERS, follow_redirects=True) as client:
            resp = client.get(submissions_url)
            resp.raise_for_status()
            data = resp.json()
        recent = (data.get("filings") or {}).get("recent") or {}
        forms = recent.get("form") or []
        filing_dates = recent.get("filingDate") or []
        accession_numbers = recent.get("accessionNumber") or []
        primary_documents = recent.get("primaryDocument") or []

        filings_out: list[dict[str, Any]] = []
        for form_type, filed_at, accession, document in zip(
            forms, filing_dates, accession_numbers, primary_documents
        ):
            form_type = str(form_type or "Filing").strip()
            published_at = f"{filed_at}T00:00:00+00:00" if filed_at else None
            accession_no_dashes = str(accession or "").replace("-", "")
            doc_path = str(document or "index.json")
            meta = _sec_form_metadata(form_type)
            filings_out.append(
                {
                    "title": f"[{form_type}] {symbol} {form_type} filing ({filed_at})",
                    "source": "SEC EDGAR",
                    "published_at": published_at,
                    "url": (
                        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_no_dashes}/{doc_path}"
                        if accession_no_dashes
                        else None
                    ),
                    "summary": (
                        f"Official SEC Form {form_type} filing for {symbol} filed on {filed_at}. "
                        + meta["investor_explanation"]
                    ),
                    "is_official_announcement": True,
                    "filing_type": form_type,
                    "news_category": meta["category"],
                    "investor_explanation": meta["investor_explanation"],
                }
            )
        filings_out.sort(key=lambda f: f.get("published_at") or "", reverse=True)
        return filings_out[:limit], []
    except Exception as exc:
        logger.warning("SEC EDGAR filings unavailable for %s: %s", symbol, exc)
        return [], [f"SEC filings unavailable for {symbol}: EDGAR request failed ({type(exc).__name__})."]


def _parse_yfinance_news_item(item: dict[str, Any]) -> dict[str, Any] | None:
    """Support both legacy yfinance news dict and newer nested `content` schema."""
    if not isinstance(item, dict):
        return None

    content = item.get("content") if isinstance(item.get("content"), dict) else item
    title = content.get("title") or item.get("title")
    if not title:
        return None

    url = None
    canonical = content.get("canonicalUrl")
    if isinstance(canonical, dict):
        url = canonical.get("url")
    if not url:
        click_through = content.get("clickThroughUrl")
        if isinstance(click_through, dict):
            url = click_through.get("url")
    if not url:
        url = item.get("link") or content.get("link")

    provider_info = content.get("provider")
    if isinstance(provider_info, dict):
        source = provider_info.get("displayName") or "Yahoo Finance"
    else:
        source = item.get("publisher") or "Yahoo Finance"

    published_at = content.get("pubDate") or content.get("displayTime")
    if not published_at and isinstance(item.get("providerPublishTime"), (int, float)):
        published_at = datetime.fromtimestamp(
            item["providerPublishTime"], tz=timezone.utc
        ).isoformat()

    summary = content.get("summary") or content.get("description") or ""
    return {
        "title": str(title).strip(),
        "source": str(source).strip(),
        "published_at": str(published_at) if published_at else None,
        "url": str(url) if url else None,
        "summary": str(summary).strip(),
    }


def _fetch_yahoo_rss_news(symbol: str, limit: int = 12) -> list[dict[str, Any]]:
    """Fetch verifiable headlines from Yahoo Finance public RSS feed for a ticker."""
    rss_url = "https://feeds.finance.yahoo.com/rss/2.0/headline"
    is_indian = symbol.endswith(".NS") or symbol.endswith(".BO")
    region = "IN" if is_indian else "US"
    lang = "en-IN" if is_indian else "en-US"
    with httpx.Client(
        timeout=8.0,
        headers={"User-Agent": "Mozilla/5.0 (compatible; StockAnalyst/1.0)"},
        follow_redirects=True,
    ) as client:
        resp = client.get(
            rss_url,
            params={"s": symbol, "region": region, "lang": lang},
        )
        resp.raise_for_status()

    return _parse_rss_xml(resp.text, default_source="Yahoo Finance RSS", limit=limit)


def _fetch_google_news_rss(
    symbol: str,
    company_name: str | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Fetch verifiable news headlines via Google News RSS when ticker feeds return empty."""
    is_indian = symbol.endswith(".NS") or symbol.endswith(".BO")
    base_name = company_name.strip() if company_name else symbol.split(".")[0]
    query = f'"{base_name}" stock'
    params = {
        "q": query,
        "hl": "en-IN" if is_indian else "en-US",
        "gl": "IN" if is_indian else "US",
        "ceid": "IN:en" if is_indian else "US:en",
    }
    with httpx.Client(
        timeout=8.0,
        headers={"User-Agent": "Mozilla/5.0 (compatible; StockAnalyst/1.0)"},
        follow_redirects=True,
    ) as client:
        resp = client.get("https://news.google.com/rss/search", params=params)
        resp.raise_for_status()

    return _parse_rss_xml(resp.text, default_source="Google News RSS", limit=limit)


def _parse_rss_xml(
    xml_text: str,
    default_source: str,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Parse standard RSS 2.0 XML into verifiable article dicts."""
    root = ET.fromstring(xml_text)
    items: list[dict[str, Any]] = []
    for item_el in root.findall("./channel/item"):
        title = (item_el.findtext("title") or "").strip()
        if not title:
            continue
        link = (item_el.findtext("link") or "").strip() or None
        source_el = item_el.find("source")
        source_name = (
            (source_el.text or "").strip()
            if source_el is not None and source_el.text
            else default_source
        )
        raw_desc = item_el.findtext("description") or ""
        clean_desc = html.unescape(_HTML_TAG_RE.sub(" ", raw_desc)).strip()
        raw_pub = (item_el.findtext("pubDate") or "").strip()
        published_at: str | None = None
        if raw_pub:
            try:
                dt = parsedate_to_datetime(raw_pub)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                published_at = dt.astimezone(timezone.utc).isoformat()
            except Exception:
                published_at = raw_pub

        items.append(
            {
                "title": html.unescape(title),
                "source": source_name,
                "published_at": published_at,
                "url": link,
                "summary": clean_desc,
            }
        )
        if len(items) >= limit:
            break
    return items


def fetch_company_news(
    ticker: str,
    company_name: str | None = None,
    market: str | None = None,
    limit: int = 12,
) -> dict[str, Any]:
    """Fetch verifiable news articles without fabricating headlines or timestamps."""
    settings = get_settings()
    symbol = normalize_ticker(ticker, market)
    retrieved_at = utc_now_iso()
    articles: list[dict[str, Any]] = []
    limitations: list[str] = []
    seen_titles: set[str] = set()

    # 1. Optional NewsAPI query if key is configured
    if settings.has_news_api_key:
        query_term = f'"{company_name}" OR "{symbol.split(".")[0]}"' if company_name else symbol.split(".")[0]
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(
                    f"{settings.news_api_base_url.rstrip('/')}/everything",
                    params={
                        "q": query_term,
                        "language": "en",
                        "sortBy": "publishedAt",
                        "pageSize": min(limit, 15),
                        "apiKey": settings.effective_news_api_key,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    for art in data.get("articles", []):
                        title = (art.get("title") or "").strip()
                        if not title or title == "[Removed]" or title.lower() in seen_titles:
                            continue
                        seen_titles.add(title.lower())
                        src_name = (art.get("source") or {}).get("name") or "NewsAPI"
                        articles.append(
                            {
                                "title": title,
                                "source": src_name,
                                "published_at": art.get("publishedAt"),
                                "url": art.get("url"),
                                "summary": (art.get("description") or "").strip(),
                            }
                        )
                else:
                    limitations.append(
                        f"NewsAPI returned HTTP {resp.status_code}; relying on Yahoo Finance RSS and available market feeds (limited coverage)."
                    )
        except Exception as exc:
            logger.warning("NewsAPI request failed for %s: %s", symbol, redact_sensitive_text(str(exc)))
            limitations.append(
                "NewsAPI request failed due to network or provider error; using Yahoo Finance RSS and available feeds."
            )
    elif settings.is_placeholder_news_api_key:
        limitations.append(
            "NEWS_API_KEY is set to a placeholder value; news coverage is limited to Yahoo Finance RSS and other public RSS feeds."
        )
    else:
        limitations.append(
            "NEWS_API_KEY is not configured; news coverage is limited to Yahoo Finance ticker and RSS feeds."
        )

    # 2. yfinance ticker news feed
    yf_failed = False
    try:
        yf_news = yf.Ticker(symbol).news or []
        for raw_item in yf_news:
            parsed = _parse_yfinance_news_item(raw_item)
            if not parsed:
                continue
            key = parsed["title"].lower()
            if key in seen_titles:
                continue
            seen_titles.add(key)
            articles.append(parsed)
    except Exception as exc:
        yf_failed = True
        logger.warning("yfinance news retrieval failed for %s: %s", symbol, exc)

    # 3. Yahoo Finance RSS fallback when yfinance feed returned nothing or failed
    if len(articles) < limit:
        try:
            rss_items = _fetch_yahoo_rss_news(symbol, limit=limit)
            for item in rss_items:
                key = item["title"].lower()
                if key in seen_titles:
                    continue
                seen_titles.add(key)
                articles.append(item)
        except Exception as exc:
            logger.warning("Yahoo Finance RSS retrieval failed for %s: %s", symbol, exc)

    # 4. Google News RSS fallback when ticker-specific Yahoo feeds returned no articles (common for NSE/BSE)
    if not articles:
        try:
            g_items = _fetch_google_news_rss(symbol, company_name=company_name, limit=limit * 2)
            for item in g_items:
                if item.get("source", "").strip().lower() in _SOCIAL_NOISE_SOURCES:
                    continue
                key = item["title"].lower()
                if key in seen_titles:
                    continue
                seen_titles.add(key)
                articles.append(item)
        except Exception as exc:
            logger.warning("Google News RSS retrieval failed for %s: %s", symbol, exc)

    # 5. Official company announcements / SEC filings (failures surface as limitations)
    announcements, sec_limitations = _fetch_sec_filings(symbol, limit=6)
    limitations.extend(sec_limitations)
    for art in articles:
        is_official = _is_official_announcement(art.get("title", ""), art.get("source", ""))
        art["is_official_announcement"] = is_official
        if is_official and len(announcements) < 8:
            announcements.append(art)

    # Sort articles newest-first by publication date
    articles.sort(key=lambda a: _parse_sort_timestamp(a.get("published_at")), reverse=True)

    if yf_failed and not articles:
        limitations.append("Yahoo Finance news feed was unavailable during retrieval.")

    if not articles and not announcements:
        limitations.append(
            f"No verifiable news articles were returned for {symbol} at retrieval time."
        )

    return {
        "ticker": symbol,
        "company_name": company_name,
        "articles": articles[:limit],
        "announcements": announcements[:8],
        "retrieved_at": retrieved_at,
        "limitations": limitations,
    }
