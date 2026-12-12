
from urllib.parse import urlparse


# --------------------------------------------------
# 1. OFFICIAL EXCHANGE AND REGULATORY DOMAINS
# --------------------------------------------------

OFFICIAL_MARKET_DOMAINS = {
    "nseindia.com": "stock_exchange",
    "bseindia.com": "stock_exchange",
    "sebi.gov.in": "regulatory_authority",
    "sec.gov": "regulatory_authority",
}


# --------------------------------------------------
# 2. DOMAIN NORMALIZATION
# --------------------------------------------------

def normalize_domain(domain: str) -> str:

    if not isinstance(domain, str):
        return ""

    domain = domain.strip().lower()

    if not domain:
        return ""

    # Handle complete URLs
    if "://" in domain:
        domain = urlparse(domain).hostname or ""

    domain = domain.split("/")[0].split(":")[0]

    if domain.startswith("www."):
        domain = domain[4:]

    return domain.strip(".")


# --------------------------------------------------
# 3. SAFE DOMAIN MATCHING
# --------------------------------------------------

def domain_matches(
    article_domain: str,
    trusted_domain: str
) -> bool:

    article_domain = normalize_domain(article_domain)
    trusted_domain = normalize_domain(trusted_domain)

    if not article_domain or not trusted_domain:
        return False

    return (
        article_domain == trusted_domain
        or article_domain.endswith("." + trusted_domain)
    )


# --------------------------------------------------
# 4. STANDARD SOURCE RESULT
# --------------------------------------------------

def create_source_result(
    source_classification="unknown",
    is_official_company_source=False,
    is_official_market_source=False,
    announcement_status="unverified",
    source_domain=None,
    matched_domain=None,
    reason="Source could not be classified."
):

    return {
        "source_classification": source_classification,
        "is_official_company_source": is_official_company_source,
        "is_official_market_source": is_official_market_source,
        "announcement_status": announcement_status,
        "source_domain": source_domain,
        "matched_domain": matched_domain,
        "reason": reason,
        "content_independently_verified": False
    }


# --------------------------------------------------
# 5. CLASSIFY ANNOUNCEMENT SOURCE
# --------------------------------------------------

def classify_announcement_source(
    article: dict,
    official_company_domains: list[str] | None = None
) -> dict:

    if not isinstance(article, dict):

        return create_source_result(
            reason="Invalid article format."
        )

    official_company_domains = (
        official_company_domains or []
    )

    if not isinstance(official_company_domains, list):
        official_company_domains = []

    # --------------------------------------------------
    # IMPORTANT:
    # Check source_url first because this is the field
    # used by the existing news collection pipeline.
    # --------------------------------------------------

    url = (
        article.get("source_url")
        or article.get("url")
        or article.get("link")
    )

    if not isinstance(url, str) or not url.strip():

        return create_source_result(
            reason="Article URL is missing."
        )

    # --------------------------------------------------
    # VALIDATE URL
    # --------------------------------------------------

    try:

        parsed_url = urlparse(url.strip())

        if parsed_url.scheme not in ("http", "https"):
            raise ValueError("Invalid URL scheme.")

        if not parsed_url.hostname:
            raise ValueError("Missing hostname.")

        if parsed_url.username or parsed_url.password:
            raise ValueError("URL credentials are not allowed.")

        article_domain = normalize_domain(
            parsed_url.hostname
        )

        if not article_domain:
            raise ValueError("Invalid hostname.")

    except Exception:

        return create_source_result(
            reason="Article URL is invalid."
        )

    # --------------------------------------------------
    # A. CHECK OFFICIAL COMPANY DOMAIN
    # --------------------------------------------------

    for trusted_domain in official_company_domains:

        normalized_trusted_domain = normalize_domain(
            trusted_domain
        )

        if not normalized_trusted_domain:
            continue

        if domain_matches(
            article_domain,
            normalized_trusted_domain
        ):

            return create_source_result(
                source_classification="official_company",
                is_official_company_source=True,
                is_official_market_source=False,
                announcement_status="official_domain_match",
                source_domain=article_domain,
                matched_domain=normalized_trusted_domain,
                reason=(
                    "Article URL matches a configured "
                    "official company domain."
                )
            )

    # --------------------------------------------------
    # B. CHECK OFFICIAL EXCHANGE AND REGULATORY DOMAINS
    # --------------------------------------------------

    for trusted_domain, source_type in (
        OFFICIAL_MARKET_DOMAINS.items()
    ):

        if domain_matches(
            article_domain,
            trusted_domain
        ):

            return create_source_result(
                source_classification=source_type,
                is_official_company_source=False,
                is_official_market_source=True,
                announcement_status="official_domain_match",
                source_domain=article_domain,
                matched_domain=trusted_domain,
                reason=(
                    "Article URL matches an official "
                    "stock exchange or regulatory domain."
                )
            )

    # --------------------------------------------------
    # C. THIRD-PARTY NEWS SOURCE
    # --------------------------------------------------

    return create_source_result(
        source_classification="third_party",
        is_official_company_source=False,
        is_official_market_source=False,
        announcement_status="not_official",
        source_domain=article_domain,
        matched_domain=None,
        reason=(
            "The article does not match a configured "
            "official company, exchange, or regulatory domain."
        )
    )


# --------------------------------------------------
# 6. ANALYZE OFFICIAL ANNOUNCEMENT
# --------------------------------------------------

def analyze_official_announcement(
    article: dict,
    official_company_domains: list[str] | None = None
) -> dict:

    source_result = classify_announcement_source(
        article=article,
        official_company_domains=official_company_domains
    )

    is_official = (
        source_result.get("is_official_company_source")
        or source_result.get("is_official_market_source")
    )

    headline = (
        article.get("headline", "")
        if isinstance(article, dict)
        else ""
    )

    return {
        "is_official_announcement_source": bool(is_official),

        "announcement_type": (
            source_result.get("source_classification")
        ),

        "source_classification": (
            source_result.get("source_classification")
        ),

        "announcement_status": (
            source_result.get("announcement_status")
        ),

        "source_domain": (
            source_result.get("source_domain")
        ),

        "matched_domain": (
            source_result.get("matched_domain")
        ),

        "headline": (
            headline if isinstance(headline, str) else ""
        ),

        "content_independently_verified": False,

        "reason": source_result.get("reason")
    }
