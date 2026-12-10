"""Tag news with corporate event types and flag uncertain language. Keyword rules only."""

import re

from app.news.types import EventType

EVENT_LABELS: dict[str, str] = {
    "earnings": "Earnings",
    "acquisition": "Acquisition / merger",
    "regulatory": "Regulatory / legal",
    "dividend_buyback": "Dividend / buyback",
    "management_change": "Management change",
    "deal_partnership": "Deal / partnership",
    "guidance": "Guidance / outlook",
}

_EVENT_PATTERNS: dict[str, str] = {
    "earnings": r"\b(earnings|results|quarterly (?:profit|loss|revenue|net income)|q[1-4]\b|fy ?\d{2,4}|eps|"
                r"net income|net profit|revenue|beats? (?:estimates|expectations|forecasts)|"
                r"misses? (?:estimates|expectations|forecasts)|profit (?:rises?|jumps?|falls?|slumps?|climbs?|drops?))",
    "acquisition": r"\b(acquir\w*|acquisitions?|merg\w+|takeover|buys|(?:agrees?|agreed|plans?|talks?|set|offers?|moves?|seeks?) to buy|buyout|bid for|"
                   r"stake in|divest\w*|spin-?off|demerger)\b",
    "regulatory": r"\b(regulat\w+|sebi|sec\b|fda|ftc|doj|antitrust|probe|investigat\w+|lawsuit|sued?|fine[ds]?|"
                  r"penalt\w+|compliance|approval|approves?|approved|ban(?:s|ned)?|sanctions?|court|tribunal|"
                  r"violations?|settlement|subpoena|competition commission)",
    "dividend_buyback": r"\b(dividends?|buy-?backs?|share repurchase|stock split|bonus shares?|special payout)\b",
    "management_change": r"\b(ceo|cfo|cto|coo|chair(?:man|woman|person)?|chief \w+ officer|managing director|"
                         r"steps? down|resign\w*|appoint\w*|names? (?:new )?(?:ceo|cfo|chief|president)|succession)\b",
    "deal_partnership": r"\b(partnership|partners? with|collaborat\w+|contracts?|wins? (?:a |an )?(?:deal|order|contract)|"
                        r"signs? (?:a |an )?(?:deal|agreement|mou|pact)|agreement|joint venture|alliance|"
                        r"order win|strategic (?:deal|collaboration))\b",
    "guidance": r"\b(guidance|outlook|forecasts?|raises? (?:its |full-year |annual )*(?:outlook|forecast|guidance)|"
                r"cuts? (?:its |full-year |annual )*(?:outlook|forecast|guidance)|expects?|projects?|targets?)\b",
}
_EVENTS = {k: re.compile(v, re.IGNORECASE) for k, v in _EVENT_PATTERNS.items()}

# "may" is matched in lower case only and not before a number, so the month "May 5" is not a hit
_UNCERTAIN_CI = re.compile(
    r"\b(reportedly|sources? said|people familiar|according to sources|rumou?rs?|rumou?red|unconfirmed|"
    r"in talks|could|might|likely|allegedly|is said to|are said to|considering|exploring)\b", re.IGNORECASE
)
_MAY = re.compile(r"\bmay\b(?!\s*\d)")  # case-sensitive on purpose


def tag_events(title: str) -> list[EventType]:
    """Event types named in the headline. Summaries are not used: Yahoo's one-line leads often
    mention unrelated companies and would tag events the article is not about."""
    return [e for e, rx in _EVENTS.items() if rx.search(title)]  # type: ignore[misc]


def find_uncertainty(title: str, summary: str | None = None) -> list[str]:
    """Phrases that signal unconfirmed information, in order of appearance, without repeats."""
    text = f"{title}. {summary or ''}"
    found = [m.group(0).lower() for m in _UNCERTAIN_CI.finditer(text)] + [m.group(0) for m in _MAY.finditer(text)]
    return list(dict.fromkeys(found))
