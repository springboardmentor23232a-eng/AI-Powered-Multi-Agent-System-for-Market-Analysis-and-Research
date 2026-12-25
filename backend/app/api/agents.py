"""API endpoints for running individual analysis agents (Phases 3 & 4)."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status

from app.agents.fundamental_agent import run_fundamental_agent
from app.agents.news_sentiment_agent import run_news_sentiment_agent
from app.agents.risk_agent import run_risk_agent
from app.agents.technical_agent import run_technical_agent
from app.api.deps import get_current_user
from app.schemas.agent import (
    AgentExecutionEnvelope,
    FundamentalAgentRequest,
    NewsSentimentRequest,
    RiskAgentRequest,
    TechnicalAgentRequest,
)

router = APIRouter(prefix="/api/agents", tags=["Agents"])


@router.post("/fundamental", response_model=AgentExecutionEnvelope)
def run_fundamental_endpoint(
    payload: FundamentalAgentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Run the Fundamental Analysis Agent and return Input -> Processing -> Output JSON."""
    try:
        return run_fundamental_agent(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Market data provider temporarily unavailable: {exc}",
        )


@router.post("/technical", response_model=AgentExecutionEnvelope)
def run_technical_endpoint(
    payload: TechnicalAgentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Run the Technical Analysis Agent and return Input -> Processing -> Output JSON."""
    try:
        return run_technical_agent(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Market data provider temporarily unavailable: {exc}",
        )


@router.post("/news-sentiment", response_model=AgentExecutionEnvelope)
def run_news_sentiment_endpoint(
    payload: NewsSentimentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Run the News & Sentiment Agent and return Input -> Processing -> Output JSON."""
    try:
        return run_news_sentiment_agent(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"News provider temporarily unavailable: {exc}",
        )


@router.post("/risk", response_model=AgentExecutionEnvelope)
def run_risk_endpoint(
    payload: RiskAgentRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Run the Risk Analysis Agent and return Input -> Processing -> Output JSON."""
    try:
        return run_risk_agent(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Risk analysis temporarily unavailable: {exc}",
        )
