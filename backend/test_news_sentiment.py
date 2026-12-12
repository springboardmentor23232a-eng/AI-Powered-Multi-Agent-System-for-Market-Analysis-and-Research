
from services.news_sentiment_service import analyze_company_news


# ==================================================
# 1. TEST CONFIGURATION
# ==================================================

TICKER = "TCS.NS"
MARKET = "NSI"

COMPANY_NAME = "Tata Consultancy Services"

ALIASES = [
    "TCS",
    "Tata Consultancy Services Limited"
]

NEWS_COUNT = 10


# ==================================================
# 2. HELPER FUNCTIONS
# ==================================================

def print_section(title: str):

    print("\n" + "=" * 75)
    print(title)
    print("=" * 75)


def safe_value(value, default="Not available"):

    if value is None or value == "":
        return default

    return value


def print_article(article: dict):

    print_section(
        f"ARTICLE {article.get('article_index', 'N/A') + 1}"
        if isinstance(article.get("article_index"), int)
        else "ARTICLE"
    )

    # ----------------------------------------------
    # BASIC ARTICLE INFORMATION
    # ----------------------------------------------

    print("\n[ARTICLE INFORMATION]")

    print(
        "Headline:",
        safe_value(article.get("headline"))
    )

    print(
        "Publisher:",
        safe_value(article.get("publisher"))
    )

    print(
        "Publication Date:",
        safe_value(
            article.get("published_date")
            or article.get("published")
            or article.get("providerPublishTime")
        )
    )

    print(
        "Article URL:",
        safe_value(
            article.get("source_url")
            or article.get("url")
            or article.get("link")
        )
    )

    # ----------------------------------------------
    # COMPANY RELEVANCE
    # ----------------------------------------------

    relevance = article.get(
        "company_relevance",
        {}
    )

    print("\n[COMPANY RELEVANCE]")

    print(
        "Classification:",
        safe_value(relevance.get("relevance"))
    )

    print(
        "Matching Method:",
        safe_value(relevance.get("matching_method"))
    )

    print(
        "Matched Terms:",
        safe_value(relevance.get("matched_terms"))
    )

    print(
        "Reason:",
        safe_value(relevance.get("reason"))
    )

    # ----------------------------------------------
    # FINBERT SENTIMENT
    # ----------------------------------------------

    sentiment = article.get(
        "sentiment_analysis",
        {}
    )

    print("\n[FINBERT SENTIMENT]")

    print(
        "Sentiment:",
        safe_value(sentiment.get("sentiment"))
    )

    print(
        "Confidence:",
        safe_value(sentiment.get("confidence"))
    )

    print(
        "Sentiment Scores:",
        safe_value(sentiment.get("sentiment_scores"))
    )

    print(
        "Model:",
        safe_value(sentiment.get("model_name"))
    )

    # ----------------------------------------------
    # CORPORATE EVENTS
    # ----------------------------------------------

    events = article.get(
        "corporate_events",
        {}
    )

    print("\n[CORPORATE EVENTS]")

    print(
        "Event Detected:",
        safe_value(events.get("event_detected"))
    )

    print(
        "Event Categories:",
        safe_value(events.get("event_categories"))
    )

    print(
        "Primary Event:",
        safe_value(events.get("primary_event"))
    )

    print(
        "Matched Keywords:",
        safe_value(events.get("matched_keywords"))
    )

    # ----------------------------------------------
    # NEWS SUMMARY
    # ----------------------------------------------

    summary = article.get(
        "news_summary",
        {}
    )

    print("\n[NEWS SUMMARY]")

    print(
        "Summary:",
        safe_value(summary.get("summary"))
    )

    print(
        "Summary Available:",
        safe_value(summary.get("summary_available"))
    )

    print(
        "Summary Method:",
        safe_value(summary.get("summary_method"))
    )

    # ----------------------------------------------
    # SOURCE VALIDATION
    # ----------------------------------------------

    source = article.get(
        "source_validation",
        {}
    )

    print("\n[SOURCE VALIDATION]")

    print(
        "Source Type:",
        safe_value(source.get("source_type"))
    )

    print(
        "Verification Status:",
        safe_value(source.get("verification_status"))
    )

    print(
        "Metadata Status:",
        safe_value(source.get("metadata_status"))
    )

    print(
        "Independently Verified:",
        safe_value(source.get("independently_verified"))
    )

    print(
        "Source Domain:",
        safe_value(source.get("source_domain"))
    )

    # ----------------------------------------------
    # OFFICIAL ANNOUNCEMENT ANALYSIS
    # ----------------------------------------------

    announcement = article.get(
        "official_announcement_analysis",
        {}
    )

    print("\n[OFFICIAL ANNOUNCEMENT ANALYSIS]")

    print(
        "Official Announcement Source:",
        safe_value(
            announcement.get(
                "is_official_announcement_source"
            )
        )
    )

    print(
        "Source Classification:",
        safe_value(
            announcement.get("source_classification")
        )
    )

    print(
        "Announcement Status:",
        safe_value(
            announcement.get("announcement_status")
        )
    )

    print(
        "Source Domain:",
        safe_value(
            announcement.get("source_domain")
        )
    )

    print(
        "Matched Domain:",
        safe_value(
            announcement.get("matched_domain")
        )
    )

    print(
        "Content Independently Verified:",
        safe_value(
            announcement.get(
                "content_independently_verified"
            )
        )
    )

    print(
        "Reason:",
        safe_value(
            announcement.get("reason")
        )
    )

    # ----------------------------------------------
    # COMPONENT EXECUTION STATUS
    # ----------------------------------------------

    print("\n[COMPONENT EXECUTION STATUS]")

    component_status = article.get(
        "component_status",
        {}
    )

    for component, status in component_status.items():

        print(
            f"{component}:",
            "SUCCESS" if status else "FAILED"
        )

    print(
        "\nOverall Analysis Status:",
        article.get("analysis_status")
    )


# ==================================================
# 3. MAIN TEST FUNCTION
# ==================================================

def test_news_sentiment():

    print_section(
        "MARKETMIND AI - NEWS AND SENTIMENT AGENT"
    )

    print("Company:", COMPANY_NAME)
    print("Ticker:", TICKER)
    print("Market:", MARKET)
    print("Requested Articles:", NEWS_COUNT)

    # ----------------------------------------------
    # RUN NEWS ANALYSIS
    # ----------------------------------------------

    try:

        report = analyze_company_news(

            ticker=TICKER,

            market=MARKET,

            company_name=COMPANY_NAME,

            count=NEWS_COUNT,

            aliases=ALIASES

        )

    except Exception as error:

        print("\nNEWS AGENT EXECUTION FAILED")

        print("Error:", str(error))

        raise

    # ----------------------------------------------
    # PRINT AGGREGATE RESULTS
    # ----------------------------------------------

    print_section(
        "AGGREGATE NEWS ANALYSIS"
    )

    print(
        "Company:",
        report.get("company_name")
    )

    print(
        "Ticker:",
        report.get("normalized_ticker")
    )

    print(
        "Official Company Domains:",
        report.get("official_company_domains")
    )

    print(
        "Collection Status:",
        report.get("news_collection_status")
    )

    print(
        "Total Articles Collected:",
        report.get("total_news_collected")
    )

    print(
        "Total Articles Analyzed:",
        report.get("total_articles_analyzed")
    )

    print(
        "Failed Articles:",
        report.get("failed_articles")
    )

    print(
        "Relevant Articles:",
        report.get("relevant_articles_count")
    )

    print(
        "Uncertain Articles:",
        report.get("uncertain_articles_count")
    )

    print(
        "Not Relevant Articles:",
        report.get("not_relevant_articles_count")
    )

    # ----------------------------------------------
    # SENTIMENT DISTRIBUTION
    # ----------------------------------------------

    print_section(
        "COMPANY-LEVEL SENTIMENT DISTRIBUTION"
    )

    print(
        report.get("sentiment_distribution")
    )

    print(
        "Scope:",
        report.get("sentiment_distribution_scope")
    )

    # ----------------------------------------------
    # RELEVANCE DISTRIBUTION
    # ----------------------------------------------

    print_section(
        "COMPANY RELEVANCE DISTRIBUTION"
    )

    print(
        report.get("company_relevance_distribution")
    )

    # ----------------------------------------------
    # CORPORATE EVENT DISTRIBUTION
    # ----------------------------------------------

    print_section(
        "CORPORATE EVENT DISTRIBUTION"
    )

    print(
        report.get("corporate_event_distribution")
    )

    # ----------------------------------------------
    # ARTICLE-LEVEL ANALYSIS
    # ----------------------------------------------

    articles = report.get("articles", [])

    print_section(
        "INDIVIDUAL ARTICLE ANALYSIS"
    )

    for article in articles:

        print_article(article)

    # ----------------------------------------------
    # FINAL TEST SUMMARY
    # ----------------------------------------------

    print_section(
        "NEWS AGENT TEST SUMMARY"
    )

    print(
        "Articles Received:",
        report.get("total_articles_received")
    )

    print(
        "Articles Successfully Analyzed:",
        report.get("total_articles_analyzed")
    )

    print(
        "Articles Failed:",
        report.get("failed_articles")
    )

    print(
        "Company Sentiment:",
        report.get("sentiment_distribution")
    )

    print(
        "Detected Events:",
        report.get("corporate_event_distribution")
    )

    print("\nNews Sentiment Agent test completed.")


# ==================================================
# 4. EXECUTE TEST
# ==================================================

if __name__ == "__main__":

    test_news_sentiment()
