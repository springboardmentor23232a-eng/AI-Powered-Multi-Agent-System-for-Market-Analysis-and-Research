"""Official company announcements for the News & Sentiment agent.

auto (default): NASDAQ / NYSE -> SEC EDGAR filings (8-K, 10-K, 10-Q, 6-K ...), NSE / BSE -> BSE corporate announcements.
demo          : a few clearly-labelled SAMPLE announcements (offline demonstrations / tests).
none          : disabled.

This module only LISTS what the company filed or announced (title, form, date, link) and tags the kind of event from the
filing's own category / item codes. It does not read the filing text and does not score it as good or bad news.
A failure raises AnnouncementError and the News agent reports it as a limitation; nothing is invented.

NOTE: the SEC and BSE endpoints are public but unofficial for BSE; they could not be reached from the build sandbox, so
run `python -m app.tools.check_live` on your own machine to confirm each source works before relying on it.
"""
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx

from .analysis.sentiment import classify
from .catalog import Stock
from .config import settings
from .market_data import Fetched

SEC_TICKERS = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SEC_DOC = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
BSE_API = "https://api.bseindia.com/BseIndiaAPI/api/AnnGetData/w"
BSE_ATTACH = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/{name}"
BSE_PAGE = "https://www.bseindia.com/corporates/ann.html?scrip={code}"

MAX_ITEMS = 15
EDGAR_DAYS, BSE_DAYS = 180, 90
EDGAR_FORMS = {"8-K", "8-K/A", "6-K", "10-K", "10-Q", "20-F", "40-F", "S-1", "S-3", "DEF 14A", "SC 13D", "SC 13G", "SC TO-T"}

# Official meaning of the 8-K item numbers (SEC Form 8-K instructions) and the kind of event each one signals.
ITEM_TEXT = {
    "1.01": ("Entry into a material definitive agreement", "agreement"), "1.02": ("Termination of a material agreement", "agreement"),
    "1.03": ("Bankruptcy or receivership", "regulatory"), "2.01": ("Completion of acquisition or disposition of assets", "acquisition"),
    "2.02": ("Results of operations and financial condition", "earnings"), "2.03": ("Creation of a direct financial obligation", "debt"),
    "2.05": ("Costs of exit or disposal activities", "restructuring"), "2.06": ("Material impairments", "earnings"),
    "3.01": ("Notice of delisting or listing-standard failure", "regulatory"), "4.01": ("Change of certifying accountant", "regulatory"),
    "4.02": ("Non-reliance on previously issued financial statements", "regulatory"),
    "5.01": ("Changes in control of the company", "acquisition"), "5.02": ("Departure or appointment of directors / officers", "management"),
    "5.07": ("Shareholder vote results", "governance"), "7.01": ("Regulation FD disclosure", "disclosure"), "8.01": ("Other events", "disclosure"),
    "9.01": ("Financial statements and exhibits", None),
}
FORM_EVENT = {"10-K": "earnings", "10-Q": "earnings", "20-F": "earnings", "40-F": "earnings", "SC TO-T": "acquisition",
              "SC 13D": "ownership", "SC 13G": "ownership", "DEF 14A": "governance", "S-1": "financing", "S-3": "financing"}


class AnnouncementError(Exception):
    pass


@dataclass(frozen=True)
class RawAnnouncement:
    title: str
    url: str | None
    source: str
    published_at: datetime | None
    form: str | None = None
    category: str | None = None
    events: tuple[str, ...] = ()


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------------------------------------- SEC EDGAR
_cik_cache: dict = {"at": 0.0, "map": {}}


def _sec_headers() -> dict:
    if not settings.sec_user_agent.strip():
        raise AnnouncementError("SEC EDGAR asks every client to identify itself. Set SEC_USER_AGENT in backend/.env "
                                "(for example: SEC_USER_AGENT=Your Name your.email@example.com).")
    return {"User-Agent": settings.sec_user_agent.strip(), "Accept-Encoding": "gzip, deflate"}


def _cik_for(ticker: str) -> int:
    if time.time() - _cik_cache["at"] > 86400 or not _cik_cache["map"]:
        r = httpx.get(SEC_TICKERS, headers=_sec_headers(), timeout=15)
        r.raise_for_status()
        _cik_cache["map"] = {v["ticker"].upper(): int(v["cik_str"]) for v in r.json().values()}
        _cik_cache["at"] = time.time()
    key = ticker.upper().replace(".", "-")
    if key not in _cik_cache["map"] and ticker.upper() not in _cik_cache["map"]:
        raise AnnouncementError(f"{ticker} was not found in the SEC company list (it may not file with the SEC).")
    return _cik_cache["map"].get(key) or _cik_cache["map"][ticker.upper()]


def _edgar(stock: Stock) -> Fetched:
    try:
        cik = _cik_for(stock.ticker)
        r = httpx.get(SEC_SUBMISSIONS.format(cik=cik), headers=_sec_headers(), timeout=15)
        r.raise_for_status()
        recent = r.json()["filings"]["recent"]
        rows = zip(recent["form"], recent["filingDate"], recent["accessionNumber"], recent["primaryDocument"],
                   recent.get("items") or [""] * len(recent["form"]), recent.get("primaryDocDescription") or [""] * len(recent["form"]))
    except AnnouncementError:
        raise
    except Exception as exc:
        raise AnnouncementError(f"Could not fetch SEC EDGAR filings for {stock.ticker}: {exc}") from exc
    cutoff = (_now() - timedelta(days=EDGAR_DAYS)).date().isoformat()
    out: list[RawAnnouncement] = []
    for form, filed, acc, doc, items, desc in rows:
        if form not in EDGAR_FORMS or filed < cutoff:
            continue
        codes = [c.strip() for c in (items or "").split(",") if c.strip()]
        parts = [ITEM_TEXT[c][0] for c in codes if c in ITEM_TEXT and c != "9.01"]
        events = [ITEM_TEXT[c][1] for c in codes if c in ITEM_TEXT and ITEM_TEXT[c][1]]
        if form in FORM_EVENT:
            events.append(FORM_EVENT[form])
        title = f"{form}: " + ("; ".join(parts) if parts else (desc or "filing"))
        url = SEC_DOC.format(cik=cik, acc=acc.replace("-", ""), doc=doc) if doc else None
        out.append(RawAnnouncement(title, url, "SEC EDGAR", datetime.fromisoformat(filed).replace(tzinfo=timezone.utc), form,
                                   ", ".join(codes) and f"Items {', '.join(codes)}" or None, tuple(dict.fromkeys(events))))
        if len(out) >= MAX_ITEMS:
            break
    return Fetched(out, "SEC EDGAR filings", f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=&dateb=&owner=include&count=40",
                   False, _now())


# ---------------------------------------------------------------------------------------------------- BSE India
# BSE scrip codes of the built-in Indian stocks. They are verified against the company name BSE returns (see _bse), so a wrong
# code is rejected instead of showing another company's announcements. A numeric ticker is treated as a scrip code itself.
BSE_CODES = {
    "RELIANCE": "500325", "TCS": "532540", "INFY": "500209", "HDFCBANK": "500180", "ICICIBANK": "532174", "SBIN": "500112",
    "ITC": "500875", "LT": "500510", "WIPRO": "507685", "BHARTIARTL": "532454", "HINDUNILVR": "500696", "AXISBANK": "532215",
    "KOTAKBANK": "500247", "MARUTI": "532500", "TATAMOTORS": "500570", "SUNPHARMA": "524715", "ASIANPAINT": "500820",
    "BAJFINANCE": "500034", "HCLTECH": "532281", "TITAN": "500114",
}
_STOP = {"ltd", "limited", "india", "the", "of", "and", "co", "company", "corporation", "inc", "bank"}


def _name_tokens(name: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", name.lower()) if t not in _STOP and len(t) > 1}


def _bse_date(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        d = datetime.fromisoformat(text[:19])
    except ValueError:
        return None
    return d.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))


def _bse(stock: Stock) -> Fetched:
    code = stock.ticker if stock.ticker.isdigit() else BSE_CODES.get(stock.ticker)
    if not code:
        raise AnnouncementError(f"No BSE scrip code is known for {stock.ticker}, so its BSE announcements cannot be looked up. "
                                "Search it by its numeric BSE code instead.")
    today = _now().astimezone(timezone(timedelta(hours=5, minutes=30))).date()
    params = {"strCat": "-1", "strPrevDate": (today - timedelta(days=BSE_DAYS)).strftime("%Y%m%d"), "strScrip": code,
              "strSearch": "P", "strToDate": today.strftime("%Y%m%d"), "strType": "C", "subcategory": "-1"}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
               "Referer": "https://www.bseindia.com/corporates/ann.html", "Origin": "https://www.bseindia.com",
               "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9"}
    try:
        r = httpx.get(BSE_API, params=params, headers=headers, timeout=15)
        r.raise_for_status()
        rows = r.json().get("Table") or []
    except Exception as exc:
        raise AnnouncementError(f"Could not fetch BSE announcements for {stock.ticker} (scrip {code}): {exc}") from exc
    names = [str(x.get("SLONGNAME") or "").strip() for x in rows if x.get("SLONGNAME")]
    if names and not (_name_tokens(stock.name) & _name_tokens(names[0])):
        raise AnnouncementError(f"BSE returned announcements for '{names[0]}', which does not match {stock.name}; "
                                f"scrip code {code} was rejected rather than showing another company's filings.")
    out: list[RawAnnouncement] = []
    for x in rows[:MAX_ITEMS]:
        title = str(x.get("NEWSSUB") or x.get("HEADLINE") or "").strip()
        if not title:
            continue
        cat = " / ".join(p for p in (x.get("CATEGORYNAME"), x.get("SUBCATNAME")) if p) or None
        att = x.get("ATTACHMENTNAME")
        url = BSE_ATTACH.format(name=att) if att else (x.get("NSURL") or BSE_PAGE.format(code=code))
        out.append(RawAnnouncement(title, url, "BSE India", _bse_date(x.get("NEWS_DT")), None, cat,
                                   tuple(classify(f"{title}. {cat or ''}")["events"])))
    return Fetched(out, "BSE India corporate announcements" + ("" if names else " (scrip code not cross-checked)"),
                   BSE_PAGE.format(code=code), False, _now())


# ------------------------------------------------------------------------------------------------------- demo
def _demo(stock: Stock) -> Fetched:
    now = _now()
    items = [(f"[SAMPLE] Outcome of board meeting: quarterly financial results of {stock.name}", 3, "earnings"),
             (f"[SAMPLE] {stock.name} announces acquisition of a controlling stake in a subsidiary", 14, "acquisition"),
             (f"[SAMPLE] Intimation of regulatory approval received by {stock.name}", 30, "regulatory")]
    out = [RawAnnouncement(t, None, "Sample data (not a real filing)", now - timedelta(days=d), None, "Sample", (e,)) for t, d, e in items]
    return Fetched(out, "Demo announcements (SAMPLE - not real filings)", None, True, now)


def fetch_announcements(stock: Stock) -> Fetched:
    mode = settings.announcements_provider
    if mode == "none":
        raise AnnouncementError("Official announcements are switched off (ANNOUNCEMENTS_PROVIDER=none).")
    if mode == "demo":
        return _demo(stock)
    return _edgar(stock) if stock.market in ("NASDAQ", "NYSE") else _bse(stock)
