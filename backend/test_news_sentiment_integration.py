
from services.news_sentiment_service import (
    analyze_news_articles
)


# --------------------------------------------------
# TEST ARTICLES
# --------------------------------------------------

test_articles = [

    {
        "ticker": "TCS.NS",

        "headline": (
            "Tata Consultancy Services reports strong quarterly earnings."
        ),

        "publisher": "Reuters",

        "published_datetime_utc": "2026-12-09T10:30:00Z",

        "source_url": (
            "https://www.reuters.com/markets/example-tcs-article"
        ),

        "summary": (
            "Tata Consultancy Services reported record revenue "
            "and strong quarterly profits. Net profit increased "
            "compared with the previous year. The company also "
            "reported growth in international markets."
        ),

        "news_type": "news",

        "news_id": "test_tcs_001"
    },

    {
        "ticker": "TCS.NS",

        "headline": (
            "Tata Consultancy Services announces a strategic partnership."
        ),

        "publisher": "Yahoo Finance",

        "published_datetime_utc": "2026-12-09T11:30:00Z",

        "source_url": (
            "https://finance.yahoo.com/news/example-tcs-partnership"
        ),

        "summary": (
            "Tata Consultancy Services announced a strategic "
            "partnership to expand its international technology "
            "operations. The agreement will support future "
            "business development."
        ),

        "news_type": "news",

        "news_id": "test_tcs_002"
    }

]


# --------------------------------------------------
# COMPANY INFORMATION
# --------------------------------------------------

COMPANY_NAME = "Tata Consultancy Services"

TICKER = "TCS.NS"

ALIASES = [
    "TCS",
    "Tata Consultancy Services Limited"
]


# --------------------------------------------------
# RUN COMPLETE ANALYSIS
# --------------------------------------------------

print("\n" + "=" * 90)

print("NEWS AND SENTIMENT ANALYSIS INTEGRATION TEST")

print("=" * 90)


result = analyze_news_articles(

    articles=test_articles,

    company_name=COMPANY_NAME,

    ticker=TICKER,

    aliases=ALIASES,

    max_summary_sentences=2

)


# --------------------------------------------------
# DISPLAY OVERALL RESULTS
# --------------------------------------------------

print("\nCOMPANY:", result["company_name"])

print("TICKER:", result["ticker"])

print(
    "Total articles received:",
    result["total_articles_received"]
)

print(
    "Total articles analyzed:",
    result["total_articles_analyzed"]
)

print(
    "Failed articles:",
    result["failed_articles"]
)


# --------------------------------------------------
# SENTIMENT DISTRIBUTION
# --------------------------------------------------

print("\nSENTIMENT DISTRIBUTION")

for sentiment, count in result["sentiment_distribution"].items():

    print(f"{sentiment}: {count}")


# --------------------------------------------------
# COMPANY RELEVANCE
# --------------------------------------------------

print("\nCOMPANY RELEVANCE DISTRIBUTION")

for relevance, count in result[
    "company_relevance_distribution"
].items():

    print(f"{relevance}: {count}")


# --------------------------------------------------
# CORPORATE EVENT DISTRIBUTION
# --------------------------------------------------

print("\nCORPORATE EVENT DISTRIBUTION")

print(
    result["corporate_event_distribution"]
)


# --------------------------------------------------
# INDIVIDUAL ARTICLE RESULTS
# --------------------------------------------------

for article in result["articles"]:

    print("\n" + "-" * 90)

    print(
        "ARTICLE:",
        article.get("news_id")
    )

    print(
        "HEADLINE:",
        article.get("headline")
    )

    print(
        "ANALYSIS STATUS:",
        article.get("analysis_status")
    )

    print("\nCOMPANY RELEVANCE:")

    print(
        article["company_relevance"]
    )

    print("\nSENTIMENT ANALYSIS:")

    print(
        article["sentiment_analysis"]
    )

    print("\nCORPORATE EVENTS:")

    print(
        article["corporate_events"]
    )

    print("\nNEWS SUMMARY:")

    print(
        article["news_summary"]
    )

    print("\nSOURCE VALIDATION:")

    print(
        article["source_validation"]
    )

    print("\nCOMPONENT STATUS:")

    print(
        article["component_status"]
    )


# --------------------------------------------------
# BASIC INTEGRATION ASSERTIONS
# --------------------------------------------------

assert result["total_articles_received"] == 2

assert result["total_articles_analyzed"] == 2

assert result["failed_articles"] == 0

for article in result["articles"]:

    assert article["analysis_status"] == "completed"

    assert article["company_relevance"]["relevance"] == "relevant"

    assert article["sentiment_analysis"]["sentiment"] in [
        "positive",
        "negative",
        "neutral"
    ]

    assert article["news_summary"]["summary_available"] is True

    assert article["source_validation"]["url_valid"] is True


print("\n" + "=" * 90)

print("ALL INTEGRATION ASSERTIONS PASSED")

print("=" * 90)
