"""Analysis of official company announcements (Yahoo press releases)."""

import re
from datetime import datetime, timezone

from app.market_data.base import NewsItem
from app.news.relevance import base_symbol, short_company_name
from app.news.summary import WHY_IT_MATTERS, first_sentence, link_for
from app.news.types import Announcement, AnalyzedNewsItem

# Verbs that make a company the one doing the announcing ("Apple announces", "Infosys reports", "Acme and X sign")
_VERBS = (
    r"(?:announc\w*|report\w*|unveil\w*|launch\w*|releas\w+|appoint\w*|nam(?:e|es|ed)|declar\w+|complet\w+|"
    r"enter\w*|sign\w*|acquir\w+|partner\w*|expand\w*|introduc\w+|achiev\w+|becom\w+|collaborat\w+|"
    r"select\w*|award\w*|open\w*|invest\w*|extend\w*|present\w*|publish\w*|file[sd]?|confirm\w*|"
    r"complete[sd]?|set[s]? date|to (?:acquire|buy|release|report|announce|host|present))"
)
_ENTITY_TAIL = r"(?:\s+(?:Inc|Corp|Corporation|Ltd|Limited|plc|Group|Co|Company)\.?)?"
_PARTNERS = r"(?:\s+and\s+[A-Z][\w&.-]*(?:\s+[A-Z][\w&.-]*){0,2})?"


def _subjects(company: str | None, ticker: str) -> list[str]:
    names = [re.escape(company)] if company else []
    return names + [re.escape(ticker)] if len(ticker) >= 2 else names


def is_official_release(item: NewsItem, ticker: str, company_name: str | None = None) -> bool:
    """Is this press release issued BY the company itself?

    Yes if the publisher is the company, or the company is the one announcing: the headline starts with it
    or says "<company> announces/reports/...", or the summary's dateline starts with it
    ("CITY, Date--Infosys (NSE: INFY) today announced"). This holds for wire services such as Business Wire,
    PR Newswire and GlobeNewswire, which carry releases written by companies and by third parties alike.
    A release that only mentions the company ("Market Forecast ... Profiling Apple, Google") is not official.
    """
    ticker, company = base_symbol(ticker), short_company_name(company_name)
    if company and re.search(rf"(?<![A-Za-z0-9]){re.escape(company)}(?![A-Za-z0-9])", item.publisher or "", re.IGNORECASE):
        return True
    for name in _subjects(company, ticker):
        flag = re.IGNORECASE if name == re.escape(company or "") else 0
        title, summary = item.title, item.summary or ""
        if re.match(rf"\s*(?:the\s+)?{name}(?![A-Za-z0-9])", title, flag):
            return True
        if re.search(rf"(?<![A-Za-z0-9]){name}{_ENTITY_TAIL}{_PARTNERS}\s+{_VERBS}\b", title, flag):
            return True
        # dateline: "..., December 08, 2026--Infosys (NSE...)" or "(GLOBE NEWSWIRE) -- Apple Inc."
        if re.search(rf"(?:--|\u2014|\u2013|\)\s*-)\s*(?:the\s+)?{name}(?![A-Za-z0-9])", summary[:400], flag):
            return True
        if re.search(rf"(?<![A-Za-z0-9]){name}(?![A-Za-z0-9])[^.]{{0,200}}?\btoday\s+(?:announced|reported|released)\b", summary, flag):
            return True
    return False


GENERIC_WHY = (
    "This is the company's own statement, so it shows what management chooses to say. "
    "Check it against independent coverage."
)


def analyze_announcements(items: list[AnalyzedNewsItem]) -> list[Announcement]:
    """One entry per press release, newest first. Everything comes from the release itself."""
    releases = [i for i in items if i.content_type == "press_release"]
    releases.sort(key=lambda i: i.published_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    out = []
    for i in releases:
        event = i.events[0] if i.events else None
        out.append(
            Announcement(
                item=link_for(i),
                event=event,
                sentiment=i.sentiment,
                figures=i.figures,
                summary=first_sentence(i.summary) or i.title,
                why_it_matters=WHY_IT_MATTERS[event] if event else GENERIC_WHY,
                uncertain=i.uncertain,
            )
        )
    return out
