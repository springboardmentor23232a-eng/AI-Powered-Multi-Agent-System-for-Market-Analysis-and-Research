"""Pydantic schemas for Analysis Agents (Fundamental, Technical, News & Sentiment, Risk)."""

from datetime import datetime
from typing import Any, Dict, List, Literal
from pydantic import BaseModel, Field


class FundamentalAgentRequest(BaseModel):
    """Input JSON payload for the Fundamental Analysis Agent."""

    ticker: str = Field(..., min_length=1, max_length=32, examples=["RELIANCE.NS"])
    peers: List[str] = Field(
        default_factory=list,
        description="Optional custom peer tickers; auto-selected by sector if empty.",
    )


class TechnicalAgentRequest(BaseModel):
    """Input JSON payload for the Technical Analysis Agent."""

    ticker: str = Field(..., min_length=1, max_length=32, examples=["RELIANCE.NS"])
    period: Literal["3mo", "6mo", "1y", "3y", "5y"] = "1y"
    interval: Literal["1d", "1wk"] = "1d"


class NewsSentimentRequest(BaseModel):
    """Input JSON payload for the News & Sentiment Agent."""

    ticker: str = Field(..., min_length=1, max_length=32, examples=["TCS.NS"])
    max_articles: int = Field(10, ge=1, le=20)


class RiskAgentRequest(BaseModel):
    """Input JSON payload for the Risk Analysis Agent."""

    ticker: str = Field(..., min_length=1, max_length=32, examples=["TCS.NS"])
    period: Literal["3mo", "6mo", "1y", "3y", "5y"] = "1y"


class AgentSourceLink(BaseModel):
    """Source attribution entry for agent output."""

    label: str
    url: str


class AgentExecutionEnvelope(BaseModel):
    """Standardized Input -> Processing -> Output JSON structure for every agent."""

    agent_name: str
    input: Dict[str, Any]
    processing_steps: List[str]
    output: Dict[str, Any]
    sources: List[AgentSourceLink]
    timestamp: datetime
