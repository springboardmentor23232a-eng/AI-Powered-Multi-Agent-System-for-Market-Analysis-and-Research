
from services.news_sentiment_service import (
    run_news_sentiment_analysis
)


# --------------------------------------------------
# COMPANY CONFIGURATION
# --------------------------------------------------

TICKER = "TCS"

MARKET = "NSI"

COMPANY_NAME = "Tata Consultancy Services"

ALIASES = [
    "TCS",
    "Tata Consultancy Services Limited"
]


# --------------------------------------------------
# RUN LIVE NEWS ANALYSIS
# --------------------------------------------------

print("\n" + "=" * 90)
print("LIVE NEWS AND SENTIMENT ANALYSIS TEST")
print("=" * 90)

print("\nCompany:", COMPANY_NAME)
print("Ticker:", TICKER)
print("Market:", MARKET)

print("\nCollecting live financial news...")
print("Please wait. FinBERT may take some time to analyze the articles.")


try:

    result = run_news_sentiment_analysis(

        ticker=TICKER,

        market=MARKET,

        company_name=COMPANY_NAME,

        count=10,

        aliases=ALIASES

    )

    # ----------------------------------------------
    # COLLECTION SUMMARY
    # ----------------------------------------------

    print("\n" + "=" * 90)
    print("NEWS COLLECTION SUMMARY")
    print("=" * 90)

    print(
        "Normalized ticker:",
        result["normalized_ticker"]
    )

    print(
        "Total news collected:",
        result["total_news_collected"]
    )

    print(
        "Total articles analyzed:",
        result["total_articles_analyzed"]
    )

    print(
        "Failed articles:",
        result["failed_articles"]
    )

    print(
        "Collection status:",
        result["news_collection_status"]
    )

    # ----------------------------------------------
    # SENTIMENT DISTRIBUTION
    # ----------------------------------------------

    print("\n" + "=" * 90)
    print("SENTIMENT DISTRIBUTION")
    print("=" * 90)

    for sentiment, count in result[
        "sentiment_distribution"
    ].items():

        print(f"{sentiment}: {count}")

    # ----------------------------------------------
    # COMPANY RELEVANCE
    # ----------------------------------------------

    print("\n" + "=" * 90)
    print("COMPANY RELEVANCE DISTRIBUTION")
    print("=" * 90)

    for relevance, count in result[
        "company_relevance_distribution"
    ].items():

        print(f"{relevance}: {count}")

    # ----------------------------------------------
    # CORPORATE EVENT DISTRIBUTION
    # ----------------------------------------------

    print("\n" + "=" * 90)
    print("CORPORATE EVENT DISTRIBUTION")
    print("=" * 90)

    print(
        result["corporate_event_distribution"]
    )

    # ----------------------------------------------
    # INDIVIDUAL ARTICLE ANALYSIS
    # ----------------------------------------------

    for index, article in enumerate(
        result["articles"],
        start=1
    ):

        print("\n" + "-" * 90)

        print(f"ARTICLE {index}")

        print("-" * 90)

        print(
            "Headline:",
            article.get("headline")
        )

        print(
            "Publisher:",
            article.get("publisher")
        )

        print(
            "Published:",
            article.get("published_datetime_utc")
        )

        print(
            "Source URL:",
            article.get("source_url")
        )

        # ------------------------------------------
        # RELEVANCE
        # ------------------------------------------

        relevance = article.get(
            "company_relevance", {}
        )

        print("\nCompany relevance:")

        print(
            "Classification:",
            relevance.get("relevance")
        )

        print(
            "Matched terms:",
            relevance.get("matched_terms")
        )

        # ------------------------------------------
        # SENTIMENT
        # ------------------------------------------

        sentiment = article.get(
            "sentiment_analysis", {}
        )

        print("\nSentiment:")

        print(
            "Classification:",
            sentiment.get("sentiment")
        )

        print(
            "Confidence:",
            sentiment.get("confidence")
        )

        print(
            "Scores:",
            sentiment.get("sentiment_scores")
        )

        # ------------------------------------------
        # CORPORATE EVENTS
        # ------------------------------------------

        events = article.get(
            "corporate_events", {}
        )

        print("\nCorporate events:")

        print(
            "Detected:",
            events.get("event_detected")
        )

        print(
            "Categories:",
            events.get("event_categories")
        )

        # ------------------------------------------
        # SUMMARY
        # ------------------------------------------

        summary = article.get(
            "news_summary", {}
        )

        print("\nNews summary:")

        print(
            summary.get("summary")
        )

        # ------------------------------------------
        # SOURCE VALIDATION
        # ------------------------------------------

        source = article.get(
            "source_validation", {}
        )

        print("\nSource validation:")

        print(
            "Domain:",
            source.get("domain")
        )

        print(
            "Source type:",
            source.get("source_type")
        )

        print(
            "URL valid:",
            source.get("url_valid")
        )

        print(
            "Publication date valid:",
            source.get("date_valid")
        )

        print(
            "Independently verified:",
            source.get("independently_verified")
        )

        # ------------------------------------------
        # COMPONENT STATUS
        # ------------------------------------------

        print("\nComponent status:")

        print(
            article.get("component_status")
        )

    # ----------------------------------------------
    # FINAL RESULT
    # ----------------------------------------------

    print("\n" + "=" * 90)
    print("LIVE NEWS ANALYSIS TEST COMPLETED")
    print("=" * 90)

except Exception as error:

    print("\nLIVE NEWS ANALYSIS FAILED")

    print("Error:", str(error))

    raise
