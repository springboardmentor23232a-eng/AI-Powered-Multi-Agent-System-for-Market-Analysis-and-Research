
from typing import Any

from agents.state import AgentExecutionState

from services.news_sentiment_service import (
    run_news_sentiment_analysis,
)


def run_news_agent(
    state: AgentExecutionState,
) -> dict[str, Any]:
    """
    Execute the News Sentiment Agent.

    Handles:
    - Successful news retrieval.
    - Empty news results.
    - Partial feed retrieval.
    - Complete feed retrieval failure.
    - Explicit sentiment availability.
    - Collection warnings and limitations.

    Retrieval failures that raise exceptions are handled
    by the execution service and its retry mechanism.
    """

    agent_name = "news"

    # --------------------------------------------------
    # STEP 1: GET INPUT INFORMATION
    # --------------------------------------------------

    stock_data = state.get("stock_data") or {}

    ticker = (
        stock_data.get("ticker")
        or state.get("ticker")
    )

    company_name = (
        stock_data.get("company_name")
        or state.get("company_name")
    )

    market = state.get("market")

    # --------------------------------------------------
    # STEP 2: VALIDATE INPUT
    # --------------------------------------------------

    if not isinstance(ticker, str) or not ticker.strip():
        raise ValueError(
            "News Agent cannot execute: ticker is missing."
        )

    if not isinstance(company_name, str) or not company_name.strip():
        raise ValueError(
            "News Agent cannot execute: company name is missing."
        )

    if not isinstance(market, str) or not market.strip():
        raise ValueError(
            "News Agent cannot execute: market is missing."
        )

    ticker = ticker.strip().upper()
    company_name = company_name.strip()
    market = market.strip().upper()

    # --------------------------------------------------
    # STEP 3: UPDATE EXECUTION STATUS
    # --------------------------------------------------

    agent_statuses = dict(
        state.get("agent_statuses") or {}
    )

    agent_statuses[agent_name] = "Processing"

    # --------------------------------------------------
    # STEP 4: RUN NEWS SENTIMENT SERVICE
    # --------------------------------------------------

    news_result = run_news_sentiment_analysis(
        ticker=ticker,
        market=market,
        company_name=company_name,
        count=50,
    )

    if not isinstance(news_result, dict) or not news_result:
        raise ValueError(
            "News Sentiment service returned an invalid result."
        )

    # --------------------------------------------------
    # STEP 5: VALIDATE COLLECTION STATUS
    # --------------------------------------------------

    collection_status = news_result.get(
        "news_collection_status"
    )

    allowed_statuses = {
        "completed",
        "partial",
        "no_articles_found"
    }

    if collection_status not in allowed_statuses:
        raise ValueError(
            "News collection returned an unsupported status: "
            f"{collection_status!r}."
        )

    articles = news_result.get("articles")

    if not isinstance(articles, list):
        raise ValueError(
            "News analysis returned an invalid article list."
        )

    total_articles = len(articles)

    # --------------------------------------------------
    # STEP 6: INITIALIZE AVAILABILITY METADATA
    # --------------------------------------------------

    warnings = []
    limitations = []

    news_result["analysis_available"] = False
    news_result["sentiment_analysis_available"] = False

    # --------------------------------------------------
    # STEP 7: HANDLE NO ARTICLES
    # --------------------------------------------------

    if total_articles == 0:

        if collection_status == "completed":
            # Defensive fallback for an inconsistent response.
            collection_status = "no_articles_found"

            news_result["news_collection_status"] = (
                collection_status
            )

        news_result["analysis_available"] = False

        news_result["sentiment_analysis_available"] = False

        limitations.append(
            "No usable news articles were collected. "
            "Company news sentiment conclusions are unavailable."
        )

        if collection_status == "partial":

            warnings.append(
                "News retrieval was partial. At least one feed "
                "failed, and the successful feed provided no "
                "usable articles."
            )

        elif collection_status == "no_articles_found":

            limitations.append(
                "Both news feeds were retrieved successfully, "
                "but no usable articles were found."
            )

    # --------------------------------------------------
    # STEP 8: HANDLE ARTICLES AVAILABLE
    # --------------------------------------------------

    else:

        news_result["analysis_available"] = True

        if collection_status == "partial":

            warnings.append(
                "News retrieval was partially successful. "
                "The sentiment analysis uses only the articles "
                "retrieved successfully."
            )

        # Determine whether FinBERT produced usable predictions.

        sentiment_distribution = news_result.get(
            "all_articles_sentiment_distribution"
        )

        if not isinstance(sentiment_distribution, dict):
            sentiment_distribution = {}

        usable_sentiment_count = sum(
            sentiment_distribution.get(label, 0)
            for label in ["positive", "negative", "neutral"]
            if isinstance(sentiment_distribution.get(label, 0), int)
            and not isinstance(
                sentiment_distribution.get(label, 0),
                bool
            )
        )

        if usable_sentiment_count > 0:

            news_result["sentiment_analysis_available"] = True

        else:

            news_result["sentiment_analysis_available"] = False

            limitations.append(
                "Articles were collected, but no usable FinBERT "
                "sentiment predictions were available."
            )

    # --------------------------------------------------
    # STEP 9: ADD COLLECTION DIAGNOSTICS
    # --------------------------------------------------

    news_result["collection_message"] = news_result.get(
        "collection_message"
    )

    news_result["analysis_warnings"] = warnings

    news_result["analysis_limitations"] = limitations

    if warnings or limitations:

        news_result["analysis_limitation"] = " ".join(
            warnings + limitations
        )

    else:

        news_result["analysis_limitation"] = None

    # --------------------------------------------------
    # STEP 10: MARK AGENT COMPLETED
    # --------------------------------------------------

    # An empty successful collection is not an execution failure.
    # Both-feed retrieval failures raise exceptions before this point.

    agent_statuses[agent_name] = "Completed"

    agent_errors = dict(
        state.get("agent_errors") or {}
    )

    agent_errors.pop(agent_name, None)

    # --------------------------------------------------
    # STEP 11: RETURN LANGGRAPH STATE UPDATE
    # --------------------------------------------------

    return {
        "news_result": news_result,
        "agent_statuses": agent_statuses,
        "agent_errors": agent_errors,
    }
