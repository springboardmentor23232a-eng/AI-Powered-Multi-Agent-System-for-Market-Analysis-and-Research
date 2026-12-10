"""Official company filings from SEC EDGAR (US-listed companies).

The PDF asks the news agent to "analyze official company announcements".
For NYSE and Nasdaq companies the official channel is the SEC's EDGAR system,
which has a free public JSON API (https://www.sec.gov/edgar/sec-api-documentation).
An 8-K filing is the form a US company must file within four days of a
material event, and its item numbers say what kind of event it was
(e.g. item 2.02 = quarterly or annual results).

For NSE and BSE there is no permitted free API for corporate announcements,
so Indian stocks get news coverage only, and the agent says so.

The SEC allows at most 10 requests per second and asks clients to identify
themselves in the User-Agent header (SEC_USER_AGENT in .env).
"""

import json
import logging
import threading
import time
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)

TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
TICKER_MAP_TTL = 24 * 3600
SUBMISSIONS_TTL = 15 * 60

# 8-K item numbers -> (event category, plain description).
EIGHT_K_ITEMS = {
    "1.01": ("deal", "Entry into a material agreement"),
    "1.02": ("deal", "Termination of a material agreement"),
    "1.03": ("legal_regulatory", "Bankruptcy or receivership"),
    "1.05": ("legal_regulatory", "Material cybersecurity incident"),
    "2.01": ("merger_acquisition", "Completion of an acquisition or disposal"),
    "2.02": ("earnings", "Results of operations and financial condition"),
    "2.03": ("capital", "Creation of a financial obligation"),
    "2.05": ("restructuring", "Costs of exit or restructuring"),
    "2.06": ("restructuring", "Material impairment"),
    "3.01": ("legal_regulatory", "Notice of delisting or listing rule failure"),
    "3.02": ("capital", "Unregistered sale of equity"),
    "4.01": ("legal_regulatory", "Change of auditor"),
    "4.02": ("legal_regulatory", "Previous financial statements should no longer be relied on"),
    "5.02": ("management", "Departure or appointment of directors or officers"),
    "5.03": ("governance", "Amendment to articles or bylaws"),
    "5.07": ("governance", "Results of a shareholder vote"),
    "7.01": ("announcement", "Regulation FD disclosure"),
    "8.01": ("announcement", "Other events"),
    "9.01": ("announcement", "Financial statements and exhibits"),
}

FORM_DESCRIPTIONS = {
    "10-K": ("earnings", "Annual report"),
    "10-Q": ("earnings", "Quarterly report"),
    "8-K": ("announcement", "Current report (material event)"),
    "6-K": ("announcement", "Report of a foreign issuer"),
    "20-F": ("earnings", "Annual report of a foreign issuer"),
    "DEF 14A": ("governance", "Proxy statement"),
    "S-3": ("capital", "Registration of securities"),
    "SC 13D": ("merger_acquisition", "Major shareholder stake (over 5%)"),
}


class FilingsUnavailableError(Exception):
    pass


@dataclass(frozen=True)
class Filing:
    form: str
    filed_on: date
    title: str
    categories: tuple[str, ...]
    url: str


class FilingsSource(Protocol):
    name: str

    def recent_filings(self, ticker: str, days: int) -> list[Filing]: ...


def describe_filing(form: str, items: str) -> tuple[str, tuple[str, ...]]:
    """Readable title and event categories for one filing."""
    if form == "8-K" and items:
        codes = [code.strip() for code in items.split(",") if code.strip()]
        known = [(code, EIGHT_K_ITEMS[code]) for code in codes if code in EIGHT_K_ITEMS and code != "9.01"]
        if known:
            title = "8-K: " + "; ".join(f"{desc} (item {code})" for code, (_cat, desc) in known)
            return title, tuple(dict.fromkeys(cat for _code, (cat, _desc) in known))
    category, description = FORM_DESCRIPTIONS.get(form, ("announcement", "Filing"))
    return f"{form}: {description}", (category,)


class SecEdgarFilings:
    name = "SEC EDGAR (official filings)"

    def __init__(self, user_agent: str):
        self.user_agent = user_agent
        self._cache: dict = {}
        self._lock = threading.Lock()
        self._last_call = 0.0

    def _get_json(self, url: str, ttl: int):
        with self._lock:
            hit = self._cache.get(url)
            if hit and hit[0] > time.monotonic():
                return hit[1]
            # Stay well under the SEC limit of 10 requests per second.
            wait = 0.15 - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
        request = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            logger.warning("SEC request failed for %s: %s", url, exc)
            raise FilingsUnavailableError("SEC EDGAR is not reachable right now") from exc
        with self._lock:
            self._cache[url] = (time.monotonic() + ttl, data)
        return data

    def _cik(self, ticker: str) -> int | None:
        table = self._get_json(TICKER_MAP_URL, TICKER_MAP_TTL)
        wanted = ticker.upper().replace(".", "-")  # BRK.B is BRK-B at the SEC
        for row in table.values():
            if str(row.get("ticker", "")).upper() == wanted:
                return int(row["cik_str"])
        return None

    def recent_filings(self, ticker: str, days: int) -> list[Filing]:
        cik = self._cik(ticker)
        if cik is None:
            return []
        data = self._get_json(SUBMISSIONS_URL.format(cik=cik), SUBMISSIONS_TTL)
        recent = (data.get("filings") or {}).get("recent") or {}
        since = datetime.now(UTC).date() - timedelta(days=days)
        filings = []
        for form, filed, accession, document, items in zip(
            recent.get("form", []), recent.get("filingDate", []), recent.get("accessionNumber", []),
            recent.get("primaryDocument", []), recent.get("items", []), strict=False,
        ):
            filed_on = date.fromisoformat(filed)
            if filed_on < since:
                break  # the list is newest first
            if form not in FORM_DESCRIPTIONS:
                continue  # skip routine forms (insider trades, prospectus supplements, ...)
            title, categories = describe_filing(form, items)
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{document}"
            filings.append(Filing(form=form, filed_on=filed_on, title=title, categories=categories, url=url))
        return filings


@lru_cache
def get_filings_source() -> FilingsSource | None:
    settings = get_settings()
    return SecEdgarFilings(settings.sec_user_agent) if settings.sec_enabled else None
