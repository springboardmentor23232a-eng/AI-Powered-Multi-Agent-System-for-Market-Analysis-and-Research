"""What a news story is about, how sure it sounds, and whether it is about our company.

All three are simple keyword rules, written out here so they can be checked
and explained: no hidden model decides which stories count.
"""

import re

# Event categories in priority order (the first match is the main category).
EVENT_RULES: dict[str, tuple[str, list[str]]] = {
    "earnings": ("Earnings / results", [
        r"\bresults?\b", r"\bearnings\b", r"\bquarter(ly)?\b", r"\bq[1-4]\b", r"\bfy\s?\d{2,4}\b",
        r"\bprofit\b", r"\brevenue\b", r"\beps\b", r"\bbeats?\b", r"\bmiss(es|ed)?\b", r"\bebitda\b",
        r"\bannual report\b", r"\bnet income\b",
    ]),
    "merger_acquisition": ("Merger / acquisition", [
        r"\bacquir\w*", r"\bacquisition\b", r"\bmerg\w*", r"\btakeover\b", r"\bbuyout\b",
        r"\bstake\b", r"\bdivest\w*", r"\bspin[- ]?off\b", r"\bjoint venture\b",
    ]),
    "legal_regulatory": ("Legal / regulatory", [
        r"\bsebi\b", r"\brbi\b", r"\bsec\b", r"\bfda\b", r"\bftc\b", r"\bdoj\b", r"\bregulat\w*",
        r"\bprobe\b", r"\binvestigat\w*", r"\blawsuit\b", r"\bsued\b", r"\bcourt\b", r"\bfined?\b",
        r"\bpenalt\w*", r"\bantitrust\b", r"\bban(ned)?\b", r"\bcompliance\b", r"\btribunal\b",
        r"\bsanction\w*", r"\btariffs?\b", r"\blicen[cs]e\b",
    ]),
    "guidance": ("Guidance / outlook", [
        r"\bguidance\b", r"\boutlook\b", r"\bforecast\w*", r"\bexpects?\b", r"\btargets?\b",
    ]),
    "analyst_rating": ("Analyst rating", [
        r"\bupgrade\w*", r"\bdowngrade\w*", r"\bprice target\b", r"\btarget price\b", r"\boverweight\b",
        r"\bunderweight\b", r"\boutperform\b", r"\bunderperform\b", r"\banalysts?\b", r"\brating\b",
    ]),
    "management": ("Management change", [
        r"\bceo\b", r"\bcfo\b", r"\bchairman\b", r"\bchairperson\b", r"\bappoint\w*", r"\bresign\w*",
        r"\bsteps? down\b", r"\bsuccessor\b", r"\bboard of directors\b",
    ]),
    "capital": ("Dividend / buyback / capital", [
        r"\bdividend\w*", r"\bbuy-?back\b", r"\brepurchase\w*", r"\bbonus issue\b", r"\bstock split\b",
        r"\bipo\b", r"\brights issue\b", r"\bfund ?rais\w*", r"\bbonds?\b", r"\bdebt offering\b",
    ]),
    "deal": ("Contract / partnership", [
        r"\bcontract\b", r"\bpartnership\b", r"\bpartners?\b", r"\bagreement\b", r"\bdeal\b", r"\border\b",
        r"\bventure\b", r"\bcollaborat\w*",
    ]),
    "business": ("Business / product", [
        r"\blaunch\w*", r"\bexpan\w*", r"\binvest\w*", r"\bplant\b", r"\bfactory\b", r"\bnew product\b",
        r"\bcapacity\b",
    ]),
}

EVENT_LABELS = {key: label for key, (label, _patterns) in EVENT_RULES.items()}
EVENT_LABELS.update({
    "restructuring": "Restructuring / impairment",
    "governance": "Governance",
    "announcement": "Company announcement",
})

_COMPILED = {key: [re.compile(p, re.IGNORECASE) for p in patterns] for key, (_label, patterns) in EVENT_RULES.items()}

# Words that show a story is not confirmed.
HEDGES = [
    "reportedly", "report says", "reports say", "sources said", "sources say", "people familiar",
    "according to sources", "rumour", "rumor", "speculation", "speculat", "unconfirmed", "may ",
    "might ", "could ", "considering", "mulls", "weighs", "weighing", "in talks", "exploring",
    "plans to", "likely to", "expected to", "said to be", "is said to", "no decision",
]


def classify_events(text: str) -> list[str]:
    """All event categories whose keywords appear, most important first."""
    return [key for key, patterns in _COMPILED.items() if any(p.search(text) for p in patterns)]


def uncertainty_terms(text: str) -> list[str]:
    lowered = f" {text.lower()} "
    return [hedge.strip() for hedge in HEDGES if hedge in lowered]


# ---------- relevance ----------

LEGAL_SUFFIXES = {
    "limited", "ltd", "ltd.", "inc", "inc.", "corporation", "corp", "corp.", "co", "co.", "plc", "llc",
    "company", "holdings", "group", "industries", "(the)", "&",
}
# First words that are shared by many companies, so on their own they prove nothing.
AMBIGUOUS_FIRST_WORDS = {
    "tata", "bajaj", "adani", "hdfc", "icici", "state", "bank", "indian", "india", "general", "american",
    "united", "first", "national", "the", "international", "global", "new", "royal", "bharat", "hindustan",
}
# Common short names that the company's legal name does not contain.
KNOWN_ALIASES = {
    "RELIANCE": ["RIL", "Jio"],
    "TCS": ["Tata Consultancy"],
    "INFY": ["Infosys"],
    "HDFCBANK": ["HDFC Bank"],
    "ICICIBANK": ["ICICI Bank"],
    "SBIN": ["SBI", "State Bank of India"],
    "HINDUNILVR": ["HUL", "Hindustan Unilever"],
    "M&M": ["Mahindra"],
    "AAPL": ["Apple", "iPhone"],
    "MSFT": ["Microsoft"],
    "GOOGL": ["Alphabet", "Google"],
    "GOOG": ["Alphabet", "Google"],
    "AMZN": ["Amazon", "AWS"],
    "META": ["Meta Platforms", "Facebook", "Instagram"],
    "NVDA": ["Nvidia"],
    "JPM": ["JPMorgan", "JP Morgan"],
    "TSLA": ["Tesla"],
}


def company_aliases(ticker: str, company_name: str | None) -> list[str]:
    """Words that, when they appear in a story, show it is about this company."""
    aliases = list(KNOWN_ALIASES.get(ticker.upper(), []))
    if len(ticker) >= 3 and ticker.isalpha():
        aliases.append(ticker.upper())
    if company_name:
        words = [w for w in company_name.replace(",", " ").split() if w.lower() not in LEGAL_SUFFIXES]
        if words:
            aliases.append(" ".join(words))
            if len(words[0]) >= 4 and words[0].lower() not in AMBIGUOUS_FIRST_WORDS:
                aliases.append(words[0])
    return list(dict.fromkeys(aliases))


def mentions(text: str, aliases: list[str]) -> bool:
    for alias in aliases:
        flags = 0 if alias.isupper() else re.IGNORECASE  # tickers must match in capitals
        if re.search(rf"(?<![A-Za-z]){re.escape(alias)}(?![A-Za-z])", text, flags):
            return True
    return False
