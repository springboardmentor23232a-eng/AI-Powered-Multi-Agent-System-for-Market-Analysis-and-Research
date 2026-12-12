
import re
from typing import Optional


# ==================================================
# 1. CONFIGURATION
# ==================================================

# Short or potentially ambiguous company identifiers.
# These require additional company-specific context.

SHORT_ALIASES = {
    "TCS",
    "IBM",
    "HP",
    "ITC",
    "MRVL"
}


# Company-specific aliases indexed by normalized ticker.

COMPANY_ALIAS_REGISTRY = {

    "TCS": [
        "Tata Consultancy Services",
        "Tata Consultancy Services Limited"
    ],

    "MRVL": [
        "Marvell",
        "Marvell Technology",
        "Marvell Technology Inc"
    ]

}


# ==================================================
# 2. COMPANY CONTEXT TERMS
# ==================================================

COMPANY_CONTEXT_TERMS = {

    "TCS": [

        "tata consultancy services",
        "tcs north america",
        "tcs it services",
        "tcs consulting",
        "tcs digital",
        "tcs employees",
        "tcs workforce",
        "tcs chairman",
        "tcs ceo",
        "tcs shares",
        "tcs stock",
        "tcs nse",
        "tcs bse",
        "tcs revenue",
        "tcs quarterly results",
        "tcs corporate citizenship",
        "tcs digital transformation",
        "tcs technology services"

    ],

    "MRVL": [

        "marvell technology",
        "marvell semiconductor",
        "marvell chips",
        "marvell data center",
        "marvell ceo",
        "marvell shares",
        "marvell stock",
        "marvell revenue",
        "marvell earnings",
        "marvell investor relations",
        "marvell quarterly results"

    ]

}


# ==================================================
# 3. COMPANY CONTEXT PATTERNS
# ==================================================

COMPANY_CONTEXT_PATTERNS = {

    "TCS": [

        # TCS North America.

        r"\btcs\s+north\s+america\b",

        # TCS partnerships.

        r"\btcs[-\s]+partnered\b",

        r"\btcs\b.{0,80}\bpartner(?:ship|ed|s)?\b",

        r"\bpartner(?:ship|ed|s)?\b.{0,80}\btcs\b",

        # TCS marathon announcements.

        r"\btcs\b.{0,80}\bmarathons?\b",

        r"\bmarathons?\b.{0,80}\btcs\b",

        # TCS acquisitions.

        r"\btcs\b.{0,100}\b"
        r"(?:takeover|acquisition|acquired|bought)\b",

        # TCS business operations.

        r"\btcs\b.{0,80}\b"
        r"(?:capability\s+cent(?:er|re)|"
        r"it\s+services|consulting\s+services|"
        r"digital\s+transformation)\b",

        # TCS corporate announcements.

        r"\btcs\b.{0,80}\b"
        r"(?:corporate\s+citizenship|"
        r"annual\s+report|"
        r"quarterly\s+results|"
        r"investor\s+relations)\b",

        # TCS contracts and agreements.
        # Supports words between the company name
        # and the business announcement.

        r"\btcs\b.{0,100}\b"
        r"(?:technology|international|client|business|"
        r"it\s+services).{0,50}"
        r"(?:contract|agreement|deal)\b",

        # Reverse wording:
        # Contract announced by TCS.

        r"\b(?:technology|international|client|business|"
        r"it\s+services).{0,50}"
        r"(?:contract|agreement|deal)\b.{0,100}\btcs\b",

        # TCS financial performance.

        r"\btcs\b.{0,80}\b"
        r"(?:revenue|earnings|profit|"
        r"dividend|shares|stock|results)\b"

    ],

    "MRVL": [

        # MRVL ticker with semiconductor context.

        r"\bmrvl\b.{0,80}\b"
        r"(?:semiconductor|chip|chips|"
        r"data\s+center|earnings|revenue|"
        r"shares|stock|ceo)\b",

        r"\b(?:semiconductor|chip|chips|"
        r"data\s+center|earnings|revenue|"
        r"shares|stock|ceo)\b.{0,80}\bmrvl\b"

    ]

}


# ==================================================
# 4. TEXT NORMALIZATION
# ==================================================

def normalize_text(text: str) -> str:

    if not isinstance(text, str):
        return ""

    return re.sub(
        r"\s+",
        " ",
        text.strip().lower()
    )


# ==================================================
# 5. TICKER NORMALIZATION
# ==================================================

def normalize_company_ticker(ticker: str) -> str:

    if not isinstance(ticker, str):
        return ""

    ticker = ticker.strip().upper()

    for suffix in [".NS", ".BO"]:

        if ticker.endswith(suffix):

            ticker = ticker[:-len(suffix)]

    return ticker


# ==================================================
# 6. EXACT PHRASE MATCHING
# ==================================================

def contains_phrase(
    text: str,
    phrase: str
) -> bool:

    if not text or not phrase:
        return False

    pattern = (
        r"(?<!\w)"
        + re.escape(phrase.strip())
        + r"(?!\w)"
    )

    return bool(
        re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )
    )


# ==================================================
# 7. EXPLICIT TICKER MATCHING
# ==================================================

def contains_explicit_ticker(
    text: str,
    ticker: str
) -> bool:

    if not text or not ticker:
        return False

    escaped_ticker = re.escape(ticker)

    patterns = [

        # Example: $MRVL or $TCS

        rf"(?<!\w)\${escaped_ticker}(?!\w)",

        # Example: TCS.NS or MRVL.BO

        rf"(?<!\w){escaped_ticker}\.(?:NS|BO)(?!\w)",

        # Example: NSE:TCS or NASDAQ:MRVL

        rf"\b(?:NSE|BSE|NASDAQ|NYSE)\s*:\s*"
        rf"{escaped_ticker}\b"

    ]

    return any(

        re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        for pattern in patterns

    )


# ==================================================
# 8. ALIAS MATCHING
# ==================================================

def contains_short_alias(
    text: str,
    alias: str
) -> bool:

    if not text or not alias:
        return False

    return contains_phrase(
        text,
        alias
    )


# ==================================================
# 9. GET CONFIGURED COMPANY ALIASES
# ==================================================

def get_company_aliases(
    ticker: str,
    aliases: Optional[list[str]] = None
) -> list[str]:

    """
    Combine configured company aliases and
    user-provided aliases without duplicates.
    """

    normalized_ticker = normalize_company_ticker(
        ticker
    )

    configured_aliases = COMPANY_ALIAS_REGISTRY.get(
        normalized_ticker,
        []
    )

    candidate_aliases = (
        list(configured_aliases)
        + list(aliases or [])
    )

    unique_aliases = []

    seen = set()

    for alias in candidate_aliases:

        if not isinstance(alias, str):
            continue

        alias = alias.strip()

        if not alias:
            continue

        normalized_alias = alias.lower()

        if normalized_alias not in seen:

            unique_aliases.append(alias)

            seen.add(normalized_alias)

    return unique_aliases


# ==================================================
# 10. COMPANY-SPECIFIC CONTEXT DETECTION
# ==================================================

def find_company_context(
    text: str,
    ticker: str
) -> list[str]:

    if not text or not ticker:
        return []

    normalized_ticker = normalize_company_ticker(
        ticker
    )

    matched_context = []

    # Check configured contextual phrases.

    contextual_terms = COMPANY_CONTEXT_TERMS.get(
        normalized_ticker,
        []
    )

    for term in contextual_terms:

        if contains_phrase(text, term):

            matched_context.append(term)

    # Check contextual regular expressions.

    contextual_patterns = COMPANY_CONTEXT_PATTERNS.get(
        normalized_ticker,
        []
    )

    for pattern in contextual_patterns:

        if re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        ):

            matched_context.append(
                f"Context pattern: {pattern}"
            )

    return matched_context


# ==================================================
# 11. STANDARD RELEVANCE RESULT
# ==================================================

def create_relevance_result(
    relevance: str,
    company_mentioned: bool,
    company_specific: bool,
    matched_terms: Optional[list[str]] = None,
    matched_context: Optional[list[str]] = None,
    reason: str = "",
    matching_method: str = "unknown"
) -> dict:

    return {

        "relevance": relevance,

        "company_mentioned": company_mentioned,

        "company_specific": company_specific,

        "matched_terms": matched_terms or [],

        "matched_context": matched_context or [],

        "reason": reason,

        "matching_method": matching_method

    }


# ==================================================
# 12. COMPANY RELEVANCE ANALYSIS
# ==================================================

def analyze_company_relevance(
    article: dict,
    company_name: str,
    ticker: str,
    aliases: Optional[list[str]] = None
) -> dict:

    # --------------------------------------------------
    # A. INPUT VALIDATION
    # --------------------------------------------------

    if not isinstance(article, dict):

        raise TypeError(
            "Article must be a dictionary."
        )

    if (
        not isinstance(company_name, str)
        or not company_name.strip()
    ):

        raise ValueError(
            "Company name cannot be empty."
        )

    if (
        not isinstance(ticker, str)
        or not ticker.strip()
    ):

        raise ValueError(
            "Ticker cannot be empty."
        )

    if aliases is not None:

        if not isinstance(aliases, list):

            raise TypeError(
                "Aliases must be a list of strings."
            )

        if not all(
            isinstance(alias, str)
            for alias in aliases
        ):

            raise TypeError(
                "Every alias must be a string."
            )

    # --------------------------------------------------
    # B. EXTRACT ARTICLE TEXT
    # --------------------------------------------------

    headline = article.get("headline") or ""

    summary = article.get("summary") or ""

    if not isinstance(headline, str):
        headline = ""

    if not isinstance(summary, str):
        summary = ""

    headline_text = normalize_text(headline)

    summary_text = normalize_text(summary)

    combined_text = normalize_text(
        f"{headline_text} {summary_text}"
    )

    # --------------------------------------------------
    # C. EMPTY ARTICLE
    # --------------------------------------------------

    if not combined_text:

        return create_relevance_result(

            relevance="uncertain",

            company_mentioned=False,

            company_specific=False,

            reason=(
                "Article does not contain enough text."
            ),

            matching_method="insufficient_text"

        )

    normalized_ticker = normalize_company_ticker(
        ticker
    )

    # --------------------------------------------------
    # D. FULL COMPANY NAME MATCH
    # --------------------------------------------------

    if contains_phrase(
        combined_text,
        company_name
    ):

        return create_relevance_result(

            relevance="relevant",

            company_mentioned=True,

            company_specific=True,

            matched_terms=[
                company_name
            ],

            reason=(
                "The article contains the full company name."
            ),

            matching_method="full_company_name"

        )

    # --------------------------------------------------
    # E. EXPLICIT TICKER MATCH
    # --------------------------------------------------

    if contains_explicit_ticker(
        combined_text,
        normalized_ticker
    ):

        return create_relevance_result(

            relevance="relevant",

            company_mentioned=True,

            company_specific=True,

            matched_terms=[
                f"Explicit ticker: {normalized_ticker}"
            ],

            reason=(
                "The article contains an explicitly formatted "
                "stock ticker or exchange identifier."
            ),

            matching_method="explicit_ticker"

        )

    # --------------------------------------------------
    # F. COLLECT COMPANY ALIASES
    # --------------------------------------------------

    candidate_aliases = get_company_aliases(
        ticker=normalized_ticker,
        aliases=aliases
    )

    # Include ticker itself as a candidate.

    candidate_aliases.append(
        normalized_ticker
    )

    matched_aliases = []

    for alias in candidate_aliases:

        if contains_short_alias(
            combined_text,
            alias
        ):

            if alias.lower() not in [
                item.lower()
                for item in matched_aliases
            ]:

                matched_aliases.append(alias)

    # --------------------------------------------------
    # G. SEPARATE SHORT AND LONG ALIASES
    # --------------------------------------------------

    short_alias_matches = [

        alias

        for alias in matched_aliases

        if alias.upper() in SHORT_ALIASES

    ]

    long_alias_matches = [

        alias

        for alias in matched_aliases

        if alias.upper() not in SHORT_ALIASES

    ]

    # --------------------------------------------------
    # H. LONG COMPANY-SPECIFIC ALIAS
    # --------------------------------------------------

    if long_alias_matches:

        return create_relevance_result(

            relevance="relevant",

            company_mentioned=True,

            company_specific=True,

            matched_terms=long_alias_matches,

            reason=(
                "A configured company-specific alias "
                "was found in the article."
            ),

            matching_method="company_alias"

        )

    # --------------------------------------------------
    # I. NO ALIAS MATCH
    # --------------------------------------------------

    if not matched_aliases:

        return create_relevance_result(

            relevance="uncertain",

            company_mentioned=False,

            company_specific=False,

            reason=(
                "No reliable company identifier was found. "
                "Further verification is required."
            ),

            matching_method="no_reliable_match"

        )

    # --------------------------------------------------
    # J. FIND COMPANY-SPECIFIC CONTEXT
    # --------------------------------------------------

    matched_context = find_company_context(
        combined_text,
        normalized_ticker
    )

    # --------------------------------------------------
    # K. SHORT ALIAS WITH STRONG CONTEXT
    # --------------------------------------------------

    if short_alias_matches and matched_context:

        return create_relevance_result(

            relevance="relevant",

            company_mentioned=True,

            company_specific=True,

            matched_terms=short_alias_matches,

            matched_context=matched_context,

            reason=(
                "The ambiguous company ticker appears "
                "alongside company-specific business context."
            ),

            matching_method="alias_with_context"

        )

    # --------------------------------------------------
    # L. AMBIGUOUS SHORT ALIAS
    # --------------------------------------------------

    return create_relevance_result(

        relevance="uncertain",

        company_mentioned=True,

        company_specific=False,

        matched_terms=short_alias_matches,

        reason=(
            "A short or ambiguous company alias was found, "
            "but sufficient company-specific context "
            "could not be established."
        ),

        matching_method="ambiguous_short_alias"

    )
