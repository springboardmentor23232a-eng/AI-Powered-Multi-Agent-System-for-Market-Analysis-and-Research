
from typing import Optional

from services.company_domain_service import (
    get_official_company_domains
)

from services.news_data_service import (
    collect_financial_news
)

from services.finbert_service import (
    analyze_financial_sentiment_batch
)

from services.news_relevance_service import (
    analyze_company_relevance
)

from services.news_event_service import (
    detect_corporate_events
)

from services.news_summarization_service import (
    summarize_financial_news
)

from services.news_source_validation_service import (
    validate_news_source
)

from services.official_announcement_service import (
    analyze_official_announcement
)


# ==================================================
# 1. PREPARE ARTICLE TEXT FOR FINBERT
# ==================================================

def prepare_sentiment_text(article: dict) -> str:

    if not isinstance(article, dict):
        return ""

    headline = article.get("headline") or ""
    summary = article.get("summary") or ""

    if not isinstance(headline, str):
        headline = ""

    if not isinstance(summary, str):
        summary = ""

    headline = headline.strip()
    summary = summary.strip()

    if headline and summary:
        return f"{headline}. {summary}"

    return headline or summary


# ==================================================
# 2. NORMALIZE ARTICLE URL
# ==================================================

def normalize_article_url(article: dict) -> dict:
    """
    Create a safe article copy and preserve its URL.

    URL priority:
        1. source_url
        2. url
        3. link

    The original article is not modified.
    """

    if not isinstance(article, dict):
        return {}

    normalized_article = dict(article)

    source_url = (
        normalized_article.get("source_url")
        or normalized_article.get("url")
        or normalized_article.get("link")
    )

    if isinstance(source_url, str):

        source_url = source_url.strip()

        normalized_article["source_url"] = (
            source_url if source_url else None
        )

    else:

        normalized_article["source_url"] = None

    return normalized_article


# ==================================================
# 3. OPTIONAL URL DIAGNOSTICS
# ==================================================

def debug_article_url(article: dict) -> None:

    if not isinstance(article, dict):

        print("Invalid article format.")
        return

    print("\n========== ARTICLE URL DEBUG ==========")

    print("Headline:", article.get("headline"))
    print("Source URL:", article.get("source_url"))
    print("URL:", article.get("url"))
    print("Link:", article.get("link"))

    print("=======================================\n")


# ==================================================
# 4. RESOLVE OFFICIAL COMPANY DOMAINS
# ==================================================

def resolve_official_company_domains(
    ticker: str,
    official_company_domains: Optional[list[str]] = None
) -> list[str]:
    """
    Resolve official company domains.

    Explicitly supplied domains take priority.

    If no domains are supplied, load the configured
    domains from company_domain_service.py.
    """

    if official_company_domains is not None:

        return list(official_company_domains)

    configured_domains = get_official_company_domains(
        ticker
    )

    if not isinstance(configured_domains, list):
        return []

    return configured_domains


# ==================================================
# 5. SAFE COMPONENT EXECUTION
# ==================================================

def run_component(
    component_function,
    *args,
    **kwargs
) -> dict:

    try:

        result = component_function(
            *args,
            **kwargs
        )

        return {
            "success": True,
            "data": result,
            "error": None
        }

    except Exception as error:

        return {
            "success": False,
            "data": None,
            "error": str(error)
        }


# ==================================================
# 6. INITIALIZE SENTIMENT COUNTERS
# ==================================================

def initialize_sentiment_counts() -> dict:

    return {
        "positive": 0,
        "negative": 0,
        "neutral": 0,
        "unavailable": 0
    }


# ==================================================
# 7. INPUT VALIDATION
# ==================================================

def validate_analysis_inputs(
    articles: list,
    company_name: str,
    ticker: str,
    aliases: Optional[list[str]],
    official_company_domains: Optional[list[str]],
    max_summary_sentences: int
) -> None:

    if not isinstance(articles, list):

        raise TypeError(
            "Articles must be provided as a list."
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
                "Aliases must be provided as a list."
            )

        if not all(
            isinstance(alias, str)
            for alias in aliases
        ):

            raise TypeError(
                "Every alias must be a string."
            )

    if official_company_domains is not None:

        if not isinstance(
            official_company_domains,
            list
        ):

            raise TypeError(
                "Official company domains must be a list."
            )

        if not all(
            isinstance(domain, str)
            for domain in official_company_domains
        ):

            raise TypeError(
                "Every official company domain must be a string."
            )

    if (
        not isinstance(max_summary_sentences, int)
        or isinstance(max_summary_sentences, bool)
        or max_summary_sentences < 1
    ):

        raise ValueError(
            "max_summary_sentences must be a positive integer."
        )


# ==================================================
# 8. ANALYZE A COLLECTION OF NEWS ARTICLES
# ==================================================

def analyze_news_articles(
    articles: list[dict],
    company_name: str,
    ticker: str,
    aliases: Optional[list[str]] = None,
    official_company_domains: Optional[list[str]] = None,
    max_summary_sentences: int = 2
) -> dict:

    # --------------------------------------------------
    # INPUT VALIDATION
    # --------------------------------------------------

    validate_analysis_inputs(
        articles=articles,
        company_name=company_name,
        ticker=ticker,
        aliases=aliases,
        official_company_domains=official_company_domains,
        max_summary_sentences=max_summary_sentences
    )

    # --------------------------------------------------
    # STEP 1: RESOLVE OFFICIAL COMPANY DOMAINS
    # --------------------------------------------------

    effective_domains = resolve_official_company_domains(
        ticker=ticker,
        official_company_domains=official_company_domains
    )

    # --------------------------------------------------
    # STEP 2: NORMALIZE ARTICLES
    # --------------------------------------------------

    normalized_articles = []

    for article in articles:

        if not isinstance(article, dict):

            normalized_articles.append(article)
            continue

        normalized_article = normalize_article_url(
            article
        )

        normalized_articles.append(
            normalized_article
        )

    # --------------------------------------------------
    # STEP 3: PREPARE SENTIMENT TEXTS
    # --------------------------------------------------

    sentiment_texts = []
    sentiment_article_indices = []

    for index, article in enumerate(normalized_articles):

        if not isinstance(article, dict):
            continue

        text = prepare_sentiment_text(article)

        if text:

            sentiment_texts.append(text)

            sentiment_article_indices.append(index)

    # --------------------------------------------------
    # STEP 4: RUN FINBERT BATCH ANALYSIS
    # --------------------------------------------------

    sentiment_results = {}

    if sentiment_texts:

        batch_result = run_component(
            analyze_financial_sentiment_batch,
            sentiment_texts
        )

        if batch_result["success"]:

            predictions = batch_result["data"]

            if (
                isinstance(predictions, list)
                and len(predictions) == len(sentiment_article_indices)
            ):

                for index, prediction in zip(
                    sentiment_article_indices,
                    predictions
                ):

                    if isinstance(prediction, dict):

                        sentiment_results[index] = {
                            "success": True,
                            "data": prediction,
                            "error": None
                        }

                    else:

                        sentiment_results[index] = {
                            "success": False,
                            "data": None,
                            "error": (
                                "FinBERT returned an invalid prediction."
                            )
                        }

            else:

                for index in sentiment_article_indices:

                    sentiment_results[index] = {
                        "success": False,
                        "data": None,
                        "error": (
                            "FinBERT returned an unexpected "
                            "number or format of predictions."
                        )
                    }

        else:

            for index in sentiment_article_indices:

                sentiment_results[index] = {
                    "success": False,
                    "data": None,
                    "error": batch_result["error"]
                }

    # --------------------------------------------------
    # STEP 5: ANALYZE EACH ARTICLE
    # --------------------------------------------------

    analyzed_articles = []

    for index, article in enumerate(normalized_articles):

        # ----------------------------------------------
        # INVALID ARTICLE
        # ----------------------------------------------

        if not isinstance(article, dict):

            analyzed_articles.append({

                "article_index": index,

                "analysis_status": "failed",

                "error": "Article must be a dictionary."

            })

            continue

        article_result = dict(article)

        # ----------------------------------------------
        # A. COMPANY RELEVANCE
        # ----------------------------------------------

        relevance_result = run_component(
            analyze_company_relevance,
            article=article,
            company_name=company_name,
            ticker=ticker,
            aliases=aliases
        )

        if relevance_result["success"]:

            relevance_data = relevance_result["data"]

            if not isinstance(relevance_data, dict):

                relevance_result["success"] = False

                relevance_result["error"] = (
                    "Company relevance returned an invalid result."
                )

                relevance_data = {}

        else:

            relevance_data = {}

        if not relevance_result["success"]:

            relevance_data = {

                "relevance": "uncertain",

                "company_mentioned": False,

                "company_specific": False,

                "matched_terms": [],

                "matched_context": [],

                "reason": (
                    "Company relevance analysis failed."
                ),

                "matching_method": "analysis_error"

            }

        relevance = relevance_data.get(
            "relevance",
            "uncertain"
        )

        if relevance not in [
            "relevant",
            "uncertain",
            "not_relevant"
        ]:

            relevance = "uncertain"

            relevance_data["relevance"] = relevance

            relevance_data["reason"] = (
                "Invalid relevance classification. "
                "Conservatively marked as uncertain."
            )

        # ----------------------------------------------
        # B. FINBERT SENTIMENT
        # ----------------------------------------------

        sentiment_result = sentiment_results.get(
            index,
            {
                "success": False,
                "data": None,
                "error": (
                    "No usable article text was available."
                )
            }
        )

        if sentiment_result["success"]:

            sentiment_data = sentiment_result["data"]

        else:

            sentiment_data = {

                "sentiment": "unavailable",

                "confidence": None,

                "sentiment_scores": None,

                "model_name": "ProsusAI/finbert",

                "error": sentiment_result["error"]

            }

        # ----------------------------------------------
        # C. CORPORATE EVENT DETECTION
        # ----------------------------------------------

        event_result = run_component(
            detect_corporate_events,
            article
        )

        if event_result["success"]:

            event_data = event_result["data"]

            if not isinstance(event_data, dict):

                event_result["success"] = False

                event_result["error"] = (
                    "Event detection returned an invalid result."
                )

                event_data = {}

        else:

            event_data = {}

        if not event_result["success"]:

            event_data = {

                "event_detected": False,

                "event_categories": [],

                "matched_keywords": {},

                "primary_event": "unavailable",

                "detection_method": "rule_based",

                "error": event_result["error"]

            }

        # ----------------------------------------------
        # D. NEWS SUMMARIZATION
        # ----------------------------------------------

        summary_result = run_component(
            summarize_financial_news,
            article,
            max_sentences=max_summary_sentences
        )

        if summary_result["success"]:

            summary_data = summary_result["data"]

            if not isinstance(summary_data, dict):

                summary_result["success"] = False

                summary_result["error"] = (
                    "Summarization returned an invalid result."
                )

                summary_data = {}

        else:

            summary_data = {}

        if not summary_result["success"]:

            summary_data = {

                "summary": None,

                "summary_available": False,

                "summary_method": "extractive",

                "error": summary_result["error"]

            }

        # ----------------------------------------------
        # E. SOURCE VALIDATION
        # ----------------------------------------------

        source_result = run_component(
            validate_news_source,
            article,
            official_company_domains=effective_domains
        )

        if source_result["success"]:

            source_data = source_result["data"]

            if not isinstance(source_data, dict):

                source_result["success"] = False

                source_result["error"] = (
                    "Source validation returned an invalid result."
                )

                source_data = {}

        else:

            source_data = {}

        if not source_result["success"]:

            source_data = {

                "source_type": "unknown",

                "verification_status": "unverified",

                "metadata_status": "incomplete",

                "independently_verified": False,

                "error": source_result["error"]

            }

        # ----------------------------------------------
        # F. OFFICIAL ANNOUNCEMENT ANALYSIS
        # ----------------------------------------------

        announcement_result = run_component(
            analyze_official_announcement,
            article_result,
            official_company_domains=effective_domains
        )

        if announcement_result["success"]:

            announcement_data = announcement_result["data"]

            if not isinstance(announcement_data, dict):

                announcement_result["success"] = False

                announcement_result["error"] = (
                    "Official announcement analysis "
                    "returned an invalid result."
                )

                announcement_data = {}

        else:

            announcement_data = {}

        if not announcement_result["success"]:

            announcement_data = {

                "is_official_announcement_source": False,

                "announcement_type": "unknown",

                "source_classification": "unknown",

                "announcement_status": "unverified",

                "source_domain": None,

                "matched_domain": None,

                "content_independently_verified": False,

                "reason": (
                    "Official announcement analysis failed."
                ),

                "error": announcement_result["error"]

            }

        # ----------------------------------------------
        # G. COMPONENT EXECUTION STATUS
        # ----------------------------------------------

        component_status = {

            "company_relevance": relevance_result["success"],

            "sentiment_analysis": sentiment_result["success"],

            "event_detection": event_result["success"],

            "summarization": summary_result["success"],

            "source_validation": source_result["success"],

            "official_announcement_analysis": (
                announcement_result["success"]
            )

        }

        successful_components = sum(
            component_status.values()
        )

        analysis_status = (

            "completed"

            if successful_components == 6

            else "partially_completed"

        )

        # ----------------------------------------------
        # H. COMBINE ARTICLE ANALYSIS
        # ----------------------------------------------

        article_result.update({

            "article_index": index,

            "analysis_status": analysis_status,

            "company_relevance": relevance_data,

            "sentiment_analysis": sentiment_data,

            "corporate_events": event_data,

            "news_summary": summary_data,

            "source_validation": source_data,

            "official_announcement_analysis": announcement_data,

            "component_status": component_status

        })

        analyzed_articles.append(article_result)

    # --------------------------------------------------
    # STEP 6: INITIALIZE AGGREGATE STATISTICS
    # --------------------------------------------------

    company_sentiment_counts = (
        initialize_sentiment_counts()
    )

    all_articles_sentiment_counts = (
        initialize_sentiment_counts()
    )

    relevance_counts = {

        "relevant": 0,

        "uncertain": 0,

        "not_relevant": 0

    }

    corporate_event_counts = {}

    # --------------------------------------------------
    # STEP 7: CALCULATE AGGREGATE STATISTICS
    # --------------------------------------------------

    valid_results = [

        article

        for article in analyzed_articles

        if article.get("analysis_status") != "failed"

    ]

    relevant_articles_count = 0
    uncertain_articles_count = 0
    not_relevant_articles_count = 0

    for article in valid_results:

        relevance = (

            article.get("company_relevance", {})
            .get("relevance", "uncertain")

        )

        if relevance not in relevance_counts:
            relevance = "uncertain"

        relevance_counts[relevance] += 1

        sentiment = (

            article.get("sentiment_analysis", {})
            .get("sentiment", "unavailable")

        )

        if not isinstance(sentiment, str):
            sentiment = "unavailable"

        sentiment = sentiment.strip().lower()

        if sentiment not in [
            "positive",
            "negative",
            "neutral"
        ]:

            sentiment = "unavailable"

        all_articles_sentiment_counts[sentiment] += 1

        # ----------------------------------------------
        # COMPANY-LEVEL SENTIMENT
        # ----------------------------------------------

        if relevance == "relevant":

            relevant_articles_count += 1

            company_sentiment_counts[sentiment] += 1

        elif relevance == "uncertain":

            uncertain_articles_count += 1

        elif relevance == "not_relevant":

            not_relevant_articles_count += 1

        # ----------------------------------------------
        # CORPORATE EVENT AGGREGATION
        # ----------------------------------------------

        if relevance != "relevant":
            continue

        categories = (

            article.get("corporate_events", {})
            .get("event_categories", [])

        )

        if not isinstance(categories, list):
            continue

        # Count each category once per article.

        unique_categories = {

            category.strip().lower()

            for category in categories

            if isinstance(category, str) and category.strip()

        }

        for category in unique_categories:

            corporate_event_counts[category] = (

                corporate_event_counts.get(category, 0) + 1

            )

    # --------------------------------------------------
    # STEP 8: FINAL COUNTS
    # --------------------------------------------------

    failed_articles = (
        len(analyzed_articles) - len(valid_results)
    )

    # --------------------------------------------------
    # STEP 9: RETURN UNIFIED ANALYSIS
    # --------------------------------------------------

    return {

        "company_name": company_name,

        "ticker": ticker,

        "official_company_domains": effective_domains,

        "total_articles_received": len(articles),

        "total_articles_analyzed": len(valid_results),

        "failed_articles": failed_articles,

        "relevant_articles_count": relevant_articles_count,

        "uncertain_articles_count": uncertain_articles_count,

        "not_relevant_articles_count": not_relevant_articles_count,

        "sentiment_distribution": company_sentiment_counts,

        "sentiment_distribution_scope": (
            "confirmed_relevant_articles_only"
        ),

        "all_articles_sentiment_distribution": (
            all_articles_sentiment_counts
        ),

        "company_relevance_distribution": relevance_counts,

        "corporate_event_distribution": corporate_event_counts,

        "corporate_event_distribution_scope": (
            "confirmed_relevant_articles_only"
        ),

        "articles": analyzed_articles,

        "analysis_method": (
            "FinBERT sentiment analysis, conservative rule-based "
            "company relevance detection, rule-based corporate "
            "event detection, extractive summarization, news "
            "source metadata validation, and official "
            "announcement source classification."
        )

    }


# ==================================================
# 9. COLLECT AND ANALYZE COMPANY NEWS
# ==================================================

def analyze_company_news(
    ticker: str,
    market: str,
    company_name: str,
    count: int = 50,
    aliases: Optional[list[str]] = None,
    official_company_domains: Optional[list[str]] = None,
    max_summary_sentences: int = 2
) -> dict:

    # --------------------------------------------------
    # INPUT VALIDATION
    # --------------------------------------------------

    if (
        not isinstance(count, int)
        or isinstance(count, bool)
        or not 1 <= count <= 100
    ):

        raise ValueError(
            "News count must be an integer between 1 and 100."
        )

    if (
        not isinstance(ticker, str)
        or not ticker.strip()
    ):

        raise ValueError(
            "Ticker cannot be empty."
        )

    if (
        not isinstance(market, str)
        or not market.strip()
    ):

        raise ValueError(
            "Market cannot be empty."
        )

    if (
        not isinstance(company_name, str)
        or not company_name.strip()
    ):

        raise ValueError(
            "Company name cannot be empty."
        )

    # --------------------------------------------------
    # STEP 1: COLLECT FINANCIAL NEWS
    # --------------------------------------------------

    news_data = collect_financial_news(
        ticker=ticker,
        market=market,
        count=count
    )

    if not isinstance(news_data, dict):

        raise ValueError(
            "News collection returned an invalid response."
        )

    articles = news_data.get("news", [])

    if not isinstance(articles, list):

        raise ValueError(
            "News collection returned an invalid article list."
        )

    # --------------------------------------------------
    # STEP 2: GET NORMALIZED TICKER
    # --------------------------------------------------

    normalized_ticker = news_data.get(
        "ticker",
        ticker
    )

    if (
        not isinstance(normalized_ticker, str)
        or not normalized_ticker.strip()
    ):

        normalized_ticker = ticker

    # --------------------------------------------------
    # STEP 3: AUTOMATICALLY LOAD COMPANY DOMAINS
    # --------------------------------------------------

    effective_domains = resolve_official_company_domains(
        ticker=normalized_ticker,
        official_company_domains=official_company_domains
    )

    # --------------------------------------------------
    # STEP 4: ANALYZE COLLECTED ARTICLES
    # --------------------------------------------------

    analysis = analyze_news_articles(

        articles=articles,

        company_name=company_name,

        ticker=normalized_ticker,

        aliases=aliases,

        official_company_domains=effective_domains,

        max_summary_sentences=max_summary_sentences

    )

    # --------------------------------------------------
    # STEP 5: ADD COLLECTION METADATA
    # --------------------------------------------------

    analysis["market"] = market

    analysis["normalized_ticker"] = normalized_ticker

    analysis["total_news_collected"] = news_data.get(
        "total_news",
        len(articles)
    )

    analysis["news_collection_status"] = news_data.get(
        "collection_status",
        "completed" if articles else "no_articles_found"
    )

    analysis["feed_status"] = news_data.get(
        "feed_status",
        {}
    )

    return analysis


# ==================================================
# 10. PUBLIC HELPER FUNCTION
# ==================================================

def run_news_sentiment_analysis(
    ticker: str,
    market: str,
    company_name: str,
    count: int = 50,
    aliases: Optional[list[str]] = None,
    official_company_domains: Optional[list[str]] = None,
    max_summary_sentences: int = 2
) -> dict:

    return analyze_company_news(

        ticker=ticker,

        market=market,

        company_name=company_name,

        count=count,

        aliases=aliases,

        official_company_domains=official_company_domains,

        max_summary_sentences=max_summary_sentences

    )
