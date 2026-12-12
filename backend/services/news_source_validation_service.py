
import re
from datetime import datetime, timezone
from urllib.parse import urlparse


# --------------------------------------------------
# 1. RECOGNIZED FINANCIAL NEWS PUBLISHERS
# --------------------------------------------------

RECOGNIZED_NEWS_DOMAINS = {

    "reuters.com",
    "bloomberg.com",
    "cnbc.com",
    "moneycontrol.com",
    "livemint.com",
    "economictimes.indiatimes.com",
    "business-standard.com",
    "financialexpress.com",
    "thehindubusinessline.com",
    "marketwatch.com",
    "ft.com",
    "wsj.com"

}


# Publisher names used to interpret publisher metadata.
#
# A publisher name supplied by a news feed is not proof
# that the article actually originated from that publisher.

RECOGNIZED_PUBLISHER_NAMES = {

    "reuters",
    "bloomberg",
    "cnbc",
    "moneycontrol",
    "livemint",
    "the economic times",
    "economic times",
    "business standard",
    "financial express",
    "the hindu businessline",
    "marketwatch",
    "financial times",
    "the wall street journal",
    "wsj",
    "business wire",
    "access newswire",
    "globenewswire",
    "pr newswire",
    "investing.com",
    "fortune",
    "marketbeat"

}


# --------------------------------------------------
# 2. HOSTING PLATFORMS
# --------------------------------------------------

HOSTING_PLATFORMS = {

    "finance.yahoo.com": "Yahoo Finance",
    "yahoo.com": "Yahoo"

}


# --------------------------------------------------
# 3. OFFICIAL EXCHANGE AND REGULATORY DOMAINS
# --------------------------------------------------

OFFICIAL_MARKET_DOMAINS = {

    "nseindia.com",
    "bseindia.com",
    "sebi.gov.in",
    "sec.gov",
    "nyse.com",
    "nasdaq.com"

}


# --------------------------------------------------
# 4. DOMAIN NORMALIZATION
# --------------------------------------------------

def normalize_domain(domain: str) -> str:

    if not isinstance(domain, str):
        return ""

    domain = domain.strip().lower()

    if domain.startswith("www."):
        domain = domain[4:]

    return domain


# --------------------------------------------------
# 5. DOMAIN MATCHING
# --------------------------------------------------

def domain_matches(
    domain: str,
    trusted_domains: set
) -> bool:

    normalized_domain = normalize_domain(domain)

    if not normalized_domain:
        return False

    for trusted_domain in trusted_domains:

        normalized_trusted = normalize_domain(
            trusted_domain
        )

        if not normalized_trusted:
            continue

        if (
            normalized_domain == normalized_trusted
            or normalized_domain.endswith(
                "." + normalized_trusted
            )
        ):

            return True

    return False


# --------------------------------------------------
# 6. HOSTING PLATFORM IDENTIFICATION
# --------------------------------------------------

def identify_hosting_platform(domain: str) -> dict:

    domain = normalize_domain(domain)

    if not domain:

        return {

            "hosting_platform": None,

            "hosting_platform_type": "unknown"

        }

    # Check specific hosting domains first.
    # For example, finance.yahoo.com must be identified
    # as Yahoo Finance rather than simply Yahoo.

    if domain_matches(
        domain,
        {"finance.yahoo.com"}
    ):

        return {

            "hosting_platform": "Yahoo Finance",

            "hosting_platform_type": "content_host"

        }

    if domain_matches(
        domain,
        {"yahoo.com"}
    ):

        return {

            "hosting_platform": "Yahoo",

            "hosting_platform_type": "content_host"

        }

    return {

        "hosting_platform": None,

        "hosting_platform_type": "direct_or_unidentified_host"

    }


# --------------------------------------------------
# 7. URL VALIDATION
# --------------------------------------------------

def validate_source_url(source_url: str) -> dict:

    if (
        not isinstance(source_url, str)
        or not source_url.strip()
    ):

        return {

            "url_valid": False,

            "domain": None,

            "reason": "Source URL is missing."

        }

    source_url = source_url.strip()

    try:

        parsed_url = urlparse(source_url)

        if parsed_url.scheme not in ("http", "https"):

            raise ValueError(
                "Unsupported URL scheme."
            )

        if not parsed_url.hostname:

            raise ValueError(
                "URL hostname is missing."
            )

        if parsed_url.username or parsed_url.password:

            raise ValueError(
                "URLs containing credentials are not accepted."
            )

        # Accessing port also detects malformed port values.

        if parsed_url.port is not None:

            if not 1 <= parsed_url.port <= 65535:

                raise ValueError(
                    "URL contains an invalid port."
                )

        domain = normalize_domain(
            parsed_url.hostname
        )

        if not re.fullmatch(
            r"[a-z0-9.-]+",
            domain
        ):

            raise ValueError(
                "Invalid hostname."
            )

        if (
            ".." in domain
            or domain.startswith(".")
            or domain.endswith(".")
            or "-" in domain.split(".")[0]
            and domain.split(".")[0].startswith("-")
        ):

            raise ValueError(
                "Invalid hostname."
            )

        return {

            "url_valid": True,

            "domain": domain,

            "reason": (
                "URL has a valid HTTP or HTTPS structure."
            )

        }

    except ValueError as error:

        return {

            "url_valid": False,

            "domain": None,

            "reason": str(error)

        }


# --------------------------------------------------
# 8. PUBLICATION DATE VALIDATION
# --------------------------------------------------

def validate_publication_date(
    published_datetime: str
) -> dict:

    if (
        not isinstance(published_datetime, str)
        or not published_datetime.strip()
    ):

        return {

            "date_valid": False,

            "published_datetime_utc": None,

            "reason": "Publication date is missing."

        }

    try:

        normalized_date = published_datetime.strip()

        if normalized_date.endswith("Z"):

            normalized_date = (
                normalized_date[:-1] + "+00:00"
            )

        parsed_date = datetime.fromisoformat(
            normalized_date
        )

        if parsed_date.tzinfo is None:

            return {

                "date_valid": False,

                "published_datetime_utc": None,

                "reason": (
                    "Publication date has no timezone information."
                )

            }

        utc_date = parsed_date.astimezone(
            timezone.utc
        )

        if utc_date > datetime.now(timezone.utc):

            return {

                "date_valid": False,

                "published_datetime_utc": utc_date.isoformat(),

                "reason": "Publication date is in the future."

            }

        return {

            "date_valid": True,

            "published_datetime_utc": utc_date.isoformat(),

            "reason": "Publication date is valid."

        }

    except (ValueError, OverflowError, TypeError):

        return {

            "date_valid": False,

            "published_datetime_utc": None,

            "reason": "Publication date could not be parsed."

        }


# --------------------------------------------------
# 9. PUBLISHER NAME NORMALIZATION
# --------------------------------------------------

def normalize_publisher_name(publisher: str) -> str:

    if not isinstance(publisher, str):
        return ""

    publisher = publisher.strip().lower()

    publisher = re.sub(
        r"[^\w\s.]",
        " ",
        publisher
    )

    publisher = re.sub(
        r"\s+",
        " ",
        publisher
    )

    return publisher.strip()


# --------------------------------------------------
# 10. SOURCE CLASSIFICATION
# --------------------------------------------------

def classify_source(
    publisher: str,
    domain: str,
    official_company_domains: list = None
) -> dict:

    publisher = (
        publisher.strip()
        if isinstance(publisher, str)
        else ""
    )

    normalized_publisher = normalize_publisher_name(
        publisher
    )

    domain = normalize_domain(domain)

    company_domains = set()

    if official_company_domains:

        for company_domain in official_company_domains:

            if isinstance(company_domain, str):

                normalized = normalize_domain(
                    company_domain
                )

                if normalized:

                    company_domains.add(normalized)

    hosting_info = identify_hosting_platform(
        domain
    )

    hosting_platform = hosting_info[
        "hosting_platform"
    ]

    recognized_publisher_claim = (
        normalized_publisher
        in RECOGNIZED_PUBLISHER_NAMES
    )

    # ----------------------------------------------
    # Missing domain
    # ----------------------------------------------

    if not domain:

        return {

            "source_type": "unknown",

            "source_classification": "unidentified",

            "hosting_platform": None,

            "publisher_metadata_status": (
                "unverifiable"
                if publisher
                else "missing"
            ),

            "reason": "Source domain is unavailable."

        }

    # ----------------------------------------------
    # Official company domain
    # ----------------------------------------------

    if domain_matches(
        domain,
        company_domains
    ):

        return {

            "source_type": "official_company_source",

            "source_classification": "official_domain_match",

            "hosting_platform": hosting_platform,

            "publisher_metadata_status": (
                "provided"
                if publisher
                else "missing"
            ),

            "reason": (
                "Source domain matches a company domain "
                "provided for this validation."
            )

        }

    # ----------------------------------------------
    # Official market or regulatory domain
    # ----------------------------------------------

    if domain_matches(
        domain,
        OFFICIAL_MARKET_DOMAINS
    ):

        return {

            "source_type": (
                "official_market_or_regulatory_source"
            ),

            "source_classification": (
                "recognized_official_domain"
            ),

            "hosting_platform": hosting_platform,

            "publisher_metadata_status": (
                "provided"
                if publisher
                else "missing"
            ),

            "reason": (
                "Source domain matches a recognized exchange "
                "or regulatory domain."
            )

        }

    # ----------------------------------------------
    # Recognized publisher's own domain
    # ----------------------------------------------

    if domain_matches(
        domain,
        RECOGNIZED_NEWS_DOMAINS
    ):

        return {

            "source_type": "recognized_news_publisher",

            "source_classification": (
                "recognized_publisher_domain"
            ),

            "hosting_platform": hosting_platform,

            "publisher_metadata_status": (
                "provided_but_not_independently_verified"
                if publisher
                else "missing"
            ),

            "reason": (
                "The article URL uses a domain included "
                "in the configured financial news publisher list."
            )

        }

    # ----------------------------------------------
    # Recognized hosting platform
    # ----------------------------------------------

    if hosting_platform:

        if recognized_publisher_claim:

            return {

                "source_type": "syndicated_content_host",

                "source_classification": (
                    "hosting_platform_with_publisher_metadata"
                ),

                "hosting_platform": hosting_platform,

                "publisher_metadata_status": (
                    "recognized_publisher_claim_unverified"
                ),

                "reason": (
                    "The URL uses a recognized hosting platform. "
                    "The publisher field identifies a recognized "
                    "publisher, but the publisher's original "
                    "publication domain has not been verified."
                )

            }

        if publisher:

            return {

                "source_type": "content_host_with_publisher_metadata",

                "source_classification": (
                    "hosting_platform_with_unverified_publisher"
                ),

                "hosting_platform": hosting_platform,

                "publisher_metadata_status": (
                    "unrecognized_publisher_claim"
                ),

                "reason": (
                    "The URL uses a recognized hosting platform, "
                    "but the supplied publisher metadata has "
                    "not been independently verified."
                )

            }

        return {

            "source_type": "recognized_content_host",

            "source_classification": (
                "recognized_hosting_platform"
            ),

            "hosting_platform": hosting_platform,

            "publisher_metadata_status": "missing",

            "reason": (
                "The hosting platform is recognized, "
                "but the original publisher is unavailable."
            )

        }

    # ----------------------------------------------
    # Other sources
    # ----------------------------------------------

    return {

        "source_type": "other_source",

        "source_classification": "unclassified_domain",

        "hosting_platform": hosting_platform,

        "publisher_metadata_status": (
            "recognized_publisher_claim_unverified"
            if recognized_publisher_claim
            else (
                "provided_unverified"
                if publisher
                else "missing"
            )
        ),

        "reason": (
            "The source domain is not included in the "
            "configured publisher or official-domain lists. "
            "Publisher metadata alone does not establish "
            "the original publication domain."
        )

    }


# --------------------------------------------------
# 11. COMPLETE NEWS SOURCE VALIDATION
# --------------------------------------------------

def validate_news_source(
    article: dict,
    official_company_domains: list = None
) -> dict:

    if not isinstance(article, dict):

        raise TypeError(
            "Article must be a dictionary."
        )

    publisher = article.get("publisher") or ""

    if not isinstance(publisher, str):
        publisher = ""

    source_url = article.get("source_url") or ""

    if not isinstance(source_url, str):
        source_url = ""

    published_datetime = (
        article.get("published_datetime_utc") or ""
    )

    if not isinstance(published_datetime, str):
        published_datetime = ""

    # ----------------------------------------------
    # Validate URL
    # ----------------------------------------------

    url_result = validate_source_url(
        source_url
    )

    # ----------------------------------------------
    # Validate publication date
    # ----------------------------------------------

    date_result = validate_publication_date(
        published_datetime
    )

    # ----------------------------------------------
    # Classify source
    # ----------------------------------------------

    source_result = classify_source(
        publisher=publisher,
        domain=url_result["domain"],
        official_company_domains=official_company_domains
    )

    # ----------------------------------------------
    # Hosting platform
    # ----------------------------------------------

    hosting_platform = source_result.get(
        "hosting_platform"
    )

    # ----------------------------------------------
    # Verification status
    # ----------------------------------------------

    if not url_result["url_valid"]:

        verification_status = "unverified"

    elif source_result["source_type"] in [
        "official_company_source",
        "official_market_or_regulatory_source"
    ]:

        verification_status = "official_domain_match"

    elif source_result["source_type"] == (
        "recognized_news_publisher"
    ):

        verification_status = (
            "recognized_publisher_domain"
        )

    elif source_result["source_type"] == (
        "syndicated_content_host"
    ):

        verification_status = (
            "hosting_platform_recognized_publisher_unverified"
        )

    elif hosting_platform:

        verification_status = (
            "recognized_hosting_platform"
        )

    else:

        verification_status = "unclassified_source"

    # ----------------------------------------------
    # Metadata completeness
    # ----------------------------------------------

    if (
        url_result["url_valid"]
        and date_result["date_valid"]
        and publisher
    ):

        metadata_status = "complete"

    else:

        metadata_status = "incomplete"

    # ----------------------------------------------
    # Return complete validation result
    # ----------------------------------------------

    return {

        # Publisher credited by the news feed.
        "publisher": publisher or None,

        # Explicitly clarify that the publisher field
        # is supplied metadata, not independent proof.
        "original_publisher": publisher or None,

        "publisher_metadata_status": (
            source_result.get(
                "publisher_metadata_status"
            )
        ),

        # Hosting platform and source domain.
        "hosting_platform": hosting_platform,

        "hosting_platform_type": (
            identify_hosting_platform(
                url_result["domain"]
            )["hosting_platform_type"]
            if url_result["domain"]
            else "unknown"
        ),

        "source_url": source_url or None,

        "domain": url_result["domain"],

        "source_domain": url_result["domain"],

        # URL validation.
        "url_valid": url_result["url_valid"],

        "url_validation_reason": url_result["reason"],

        # Publication date validation.
        "date_valid": date_result["date_valid"],

        "published_datetime_utc": (
            date_result["published_datetime_utc"]
        ),

        "date_validation_reason": date_result["reason"],

        # Source classification.
        "source_type": source_result["source_type"],

        "source_classification": (
            source_result["source_classification"]
        ),

        "source_classification_reason": (
            source_result["reason"]
        ),

        # Overall statuses.
        "verification_status": verification_status,

        "metadata_status": metadata_status,

        # This remains false because structural and
        # domain checks do not independently verify
        # the article's content or claims.
        "independently_verified": False,

        "verification_note": (
            "URL structure, publication date, hosting domain, "
            "and publisher metadata were checked. These checks "
            "do not independently verify the original publisher, "
            "article content, or its claims."
        )

    }
