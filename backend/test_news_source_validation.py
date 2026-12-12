
from services.news_source_validation_service import (
    validate_news_source
)


# --------------------------------------------------
# TEST ARTICLES
# --------------------------------------------------

test_articles = [

    {
        "headline": "Company reports strong quarterly earnings.",

        "publisher": "Reuters",

        "source_url": "https://www.reuters.com/markets/example-article",

        "published_datetime_utc": "2026-12-09T10:30:00Z"
    },

    {
        "headline": "Company announces a new regulatory filing.",

        "publisher": "NSE India",

        "source_url": "https://www.nseindia.com/companies-listing/corporate-filings",

        "published_datetime_utc": "2026-12-09T11:00:00+00:00"
    },

    {
        "headline": "Company announces a new acquisition.",

        "publisher": "Company Investor Relations",

        "source_url": "https://investor.example.com/news/acquisition",

        "published_datetime_utc": "2026-12-09T12:00:00Z"
    },

    {
        "headline": "Company announces quarterly results.",

        "publisher": "Yahoo Finance",

        "source_url": "https://finance.yahoo.com/news/example-article",

        "published_datetime_utc": "2026-12-09T13:00:00Z"
    },

    {
        "headline": "Company announces a business expansion.",

        "publisher": "Unknown Publisher",

        "source_url": "https://example-news-site.com/article",

        "published_datetime_utc": "2026-12-09T14:00:00Z"
    },

    {
        "headline": "Company reports quarterly earnings.",

        "publisher": "Unknown Publisher",

        "source_url": "",

        "published_datetime_utc": "2026-12-09T15:00:00Z"
    },

    {
        "headline": "Company announces a new partnership.",

        "publisher": "Reuters",

        "source_url": "https://www.reuters.com/example",

        "published_datetime_utc": "invalid-date"
    },

    {
        "headline": "Company reports financial results.",

        "publisher": "",

        "source_url": "https://www.reuters.com/example",

        "published_datetime_utc": "2026-12-09T16:00:00Z"
    }
]


# --------------------------------------------------
# COMPANY OFFICIAL DOMAIN EXAMPLE
# --------------------------------------------------

COMPANY_DOMAINS = [
    "example.com"
]


# --------------------------------------------------
# RUN TESTS
# --------------------------------------------------

print("\n" + "=" * 80)

print("NEWS SOURCE VALIDATION TEST")

print("=" * 80)


for index, article in enumerate(
    test_articles,
    start=1
):

    result = validate_news_source(
        article,
        official_company_domains=COMPANY_DOMAINS
    )

    print(f"\nARTICLE {index}")

    print("Headline:", article["headline"])

    print("Publisher:", result["publisher"])

    print("Domain:", result["domain"])

    print("URL Valid:", result["url_valid"])

    print("Date Valid:", result["date_valid"])

    print("Source Type:", result["source_type"])

    print(
        "Verification Status:",
        result["verification_status"]
    )

    print(
        "Metadata Status:",
        result["metadata_status"]
    )

    print(
        "Independently Verified:",
        result["independently_verified"]
    )

    print("-" * 80)


# --------------------------------------------------
# EMPTY ARTICLE TEST
# --------------------------------------------------

print("\nEMPTY ARTICLE TEST")

empty_result = validate_news_source({})

print("Result:", empty_result)


# --------------------------------------------------
# COMPLETION
# --------------------------------------------------

print("\nTOTAL ARTICLES:", len(test_articles))

print("\nNEWS SOURCE VALIDATION TEST COMPLETED")
