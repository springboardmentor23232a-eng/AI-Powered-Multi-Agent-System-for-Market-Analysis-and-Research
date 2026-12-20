import logging
from datetime import date, timedelta
from functools import lru_cache
from time import monotonic
from urllib.parse import quote
import re

import httpx

from ..config import settings

logger = logging.getLogger(__name__)
DISCLOSURES = {
    "NSE": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
    "BSE": "https://www.bseindia.com/corporates/ann.html",
}
SEC_SEARCH = "https://www.sec.gov/edgar/search/"
SEC_ITEMS = {
    "2.02": ("Earnings", "The company disclosed results of operations or financial condition."),
    "2.01": ("Acquisition or disposition", "The company disclosed completion of an acquisition or disposition of assets."),
    "1.01": ("Material agreement", "The company disclosed entry into a material agreement. Review the filing for its terms and status."),
    "3.01": ("Regulatory or listing development", "The filing concerns listing compliance, a delisting notice, or a transfer of listing."),
}
NEWS_EVENTS = (
    ("Earnings", r"\b(earnings|quarterly results|financial results|earnings guidance)\b"),
    ("Acquisition or disposition", r"\b(acquisitions?|acquires?|merger|takeover|divestiture|buyout)\b"),
    ("Regulatory or listing development", r"\b(regulators?|regulatory|antitrust|sec probe|sebi|delisting|export controls?)\b"),
)


UNCERTAINTY = re.compile(r"\b(rumou?rs?|unconfirmed|reportedly|may|could|considering|in talks|pending)\b|\?", re.IGNORECASE)
EVENT_OUTCOME = re.compile(
    r"^(?P<subject>.+?)\s+(?P<state>approved|blocked|denied|rejected)[.!]?$", re.IGNORECASE
)


def headline_events(items):
    events = []
    for item in items:
        types = [label for label, pattern in NEWS_EVENTS if re.search(pattern, item["title"], re.IGNORECASE)]
        if types:
            events.append({**item, "categories": types, "verification": "publisher_report",
                           "uncertain": bool(UNCERTAINTY.search(item["title"]))})
    return events


def headline_conflicts(events):
    outcomes = {}
    conflicts = []
    for item in events:
        match = EVENT_OUTCOME.match(item["title"])
        if item["uncertain"] or not match or not item["publisher"]:
            continue
        key = " ".join(match["subject"].casefold().split())
        approved = match["state"].casefold() == "approved"
        other = outcomes.get((key, not approved))
        if other and other["publisher"] != item["publisher"]:
            conflicts.append({"subject": match["subject"], "sources": [other, item]})
        outcomes[(key, approved)] = item
    return conflicts


def _sec_get(url, user_agent):
    response = httpx.get(url, headers={"User-Agent": user_agent}, timeout=5)
    response.raise_for_status()
    return response.json()


@lru_cache(maxsize=4)
def _sec_tickers(user_agent, day):
    data = _sec_get("https://www.sec.gov/files/company_tickers.json", user_agent)
    return {row["ticker"].upper(): int(row["cik_str"]) for row in data.values()}


@lru_cache(maxsize=128)
def _recent_filings(cik, user_agent, refresh_window):
    return _sec_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", user_agent)["filings"]["recent"]


def parse_disclosures(recent, cik, today):
    filings = []
    for form, filed, item_list, accession, document in zip(
        *(recent.get(key, []) for key in ("form", "filingDate", "items", "accessionNumber", "primaryDocument"))
    ):
        if form not in {"8-K", "8-K/A"} or not accession or not document:
            continue
        try:
            day = date.fromisoformat(filed)
        except (ValueError, TypeError):
            continue
        if not today - timedelta(days=90) <= day <= today:
            continue
        codes = [code.strip() for code in (item_list or "").split(",")]
        matches = [SEC_ITEMS[code] for code in codes if code in SEC_ITEMS]
        if not matches:
            continue
        filings.append({
            "title": f"Form {form} · " + ", ".join(label for label, _ in matches),
            "summary": " ".join(summary for _, summary in matches),
            "categories": [label for label, _ in matches],
            "published_at": filed,
            "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{quote(accession.replace('-', ''), safe='')}/{quote(document, safe='')}",
            "publisher": "SEC EDGAR",
            "verification": "official_filing",
        })
    return sorted(filings, key=lambda item: item["published_at"], reverse=True)[:8]


def official_disclosures(symbol, market, today):
    if market in DISCLOSURES or symbol.endswith((".NS", ".BO")):
        exchange = market if market in DISCLOSURES else ("NSE" if symbol.endswith(".NS") else "BSE")
        return {"status": "source_link", "items": [], "source_url": DISCLOSURES[exchange],
                "reason": f"Open {exchange} to review official disclosures. Automated exchange ingestion is not configured."}
    result = {"items": [], "source_url": SEC_SEARCH}
    if not settings.sec_edgar_user_agent:
        return {**result, "status": "source_link", "reason": "Configure SEC_EDGAR_USER_AGENT with your project name and contact email to retrieve official U.S. filings."}
    try:
        user_agent = settings.sec_edgar_user_agent
        cik = _sec_tickers(user_agent, today).get(symbol.replace(".", "-"))
        if cik is None:
            return {**result, "status": "empty", "reason": "No SEC company identifier matched this symbol."}
        recent = _recent_filings(cik, user_agent, int(monotonic() // 900))
        items = parse_disclosures(recent, cik, today)
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        logger.warning("Could not load SEC disclosures for %s", symbol, exc_info=True)
        return {**result, "status": "unavailable", "reason": "SEC filings could not be retrieved. Try again shortly."}
    return {**result, "status": "ready" if items else "empty", "items": items}
