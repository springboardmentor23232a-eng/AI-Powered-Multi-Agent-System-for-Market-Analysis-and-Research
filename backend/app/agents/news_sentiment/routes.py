"""
Module 5: News & Sentiment Routes (Task 1: Financial News Retrieval)
"""

import logging
from fastapi import APIRouter, Depends, Query, HTTPException, status

from app.core.dependencies import get_current_user
from app.models.user import User
from app.agents.news_sentiment.agent import NewsSentimentAgent
from app.agents.news_sentiment.providers import NewsProviderError
from app.agents.news_sentiment.schemas import (
    FinancialNewsResponse,
    OfficialAnnouncementsResponse,
    CorporateEventsResponse,
    FinancialDevelopmentsResponse,
    NewsSentimentClassificationResponse,
    ConflictsUncertaintyResponse,
)

logger = logging.getLogger("uvicorn.error")

router = APIRouter(
    prefix="/sentiment",
    tags=["Module 5 - News & Sentiment Agent"],
    dependencies=[Depends(get_current_user)],
)

news_agent = NewsSentimentAgent()


@router.get(
    "/{ticker}/news",
    response_model=FinancialNewsResponse,
    summary="Retrieve Recent Financial News",
    description="Module 5 Task 1: Retrieves recent relevant financial news from permitted sources.",
)
def get_financial_news(
    ticker: str,
    days: int = Query(7, ge=1, le=90, description="Lookback window in days (1-90)"),
    limit: int = Query(20, ge=1, le=50, description="Maximum number of articles to return (1-50)"),
    current_user: User = Depends(get_current_user),
) -> FinancialNewsResponse:
    try:
        return news_agent.retrieve_financial_news(ticker=ticker, days=days, limit=limit)
    except HTTPException:
        raise
    except NewsProviderError as exc:
        logger.error(f"News provider error for '{ticker}': {exc}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Financial news provider error: {str(exc)}",
        )
    except Exception as exc:
        logger.error(f"Unexpected error retrieving news for '{ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve financial news: {str(exc)}",
        )


@router.get(
    "/{ticker}/announcements",
    response_model=OfficialAnnouncementsResponse,
    summary="Retrieve Official Company Announcements",
    description="Module 5 Task 2: Retrieves and classifies official company announcements from permitted exchange/regulatory sources.",
)
def get_official_announcements(
    ticker: str,
    days: int = Query(30, ge=1, le=365, description="Lookback window in days (1-365)"),
    limit: int = Query(20, ge=1, le=50, description="Maximum number of announcements to return (1-50)"),
    current_user: User = Depends(get_current_user),
) -> OfficialAnnouncementsResponse:
    try:
        return news_agent.retrieve_official_announcements(ticker=ticker, days=days, limit=limit)
    except HTTPException:
        raise
    except NewsProviderError as exc:
        logger.error(f"Official announcement provider error for '{ticker}': {exc}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Official announcement provider error: {str(exc)}",
        )
    except Exception as exc:
        logger.error(f"Unexpected error retrieving announcements for '{ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve official announcements: {str(exc)}",
        )


@router.get(
    "/{ticker}/events",
    response_model=CorporateEventsResponse,
    summary="Summarize Important Corporate Events",
    description="Module 5 Task 3: Extracts and summarizes evidence-grounded corporate events from official announcements and financial news.",
)
def get_corporate_events(
    ticker: str,
    days: int = Query(30, ge=1, le=365, description="Lookback window in days (1-365)"),
    limit: int = Query(20, ge=1, le=50, description="Maximum number of events to return (1-50)"),
    current_user: User = Depends(get_current_user),
) -> CorporateEventsResponse:
    try:
        return news_agent.summarize_corporate_events(ticker=ticker, days=days, limit=limit)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Unexpected error summarizing corporate events for '{ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to summarize corporate events: {str(exc)}",
        )


@router.get(
    "/{ticker}/developments",
    response_model=FinancialDevelopmentsResponse,
    summary="Identify Important Financial Developments",
    description="Module 5 Task 4: Identifies and classifies material financial developments with importance and impact direction.",
)
def get_financial_developments(
    ticker: str,
    days: int = Query(30, ge=1, le=365, description="Lookback window in days (1-365)"),
    limit: int = Query(20, ge=1, le=50, description="Maximum number of developments to return (1-50)"),
    current_user: User = Depends(get_current_user),
) -> FinancialDevelopmentsResponse:
    try:
        return news_agent.identify_financial_developments(ticker=ticker, days=days, limit=limit)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Unexpected error identifying financial developments for '{ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to identify financial developments: {str(exc)}",
        )


@router.get(
    "/{ticker}/classify",
    response_model=NewsSentimentClassificationResponse,
    summary="Classify News & Announcement Sentiment",
    description="Module 5 Task 5: Classifies financial news and official announcements as Positive, Negative, or Neutral.",
)
def classify_news_sentiment(
    ticker: str,
    days: int = Query(30, ge=1, le=365, description="Lookback window in days (1-365)"),
    limit: int = Query(20, ge=1, le=50, description="Maximum number of items to classify (1-50)"),
    current_user: User = Depends(get_current_user),
) -> NewsSentimentClassificationResponse:
    try:
        return news_agent.classify_news_sentiment(ticker=ticker, days=days, limit=limit)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Unexpected error classifying sentiment for '{ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to classify news sentiment: {str(exc)}",
        )


@router.get(
    "/{ticker}/conflicts",
    response_model=ConflictsUncertaintyResponse,
    summary="Identify Conflicting Reports and Uncertain Information",
    description="Module 5 Task 7: Detects conflicting financial figures/dates and uncertain/unverified claims across sources.",
)
def get_conflicts_and_uncertainty(
    ticker: str,
    days: int = Query(30, ge=1, le=365, description="Lookback window in days (1-365)"),
    limit: int = Query(20, ge=1, le=50, description="Maximum number of findings to return (1-50)"),
    current_user: User = Depends(get_current_user),
) -> ConflictsUncertaintyResponse:
    try:
        return news_agent.analyze_conflicts_and_uncertainty(ticker=ticker, days=days, limit=limit)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Unexpected error analyzing conflicts for '{ticker}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to analyze conflicting reports and uncertainty: {str(exc)}",
        )
