"""Pydantic output schemas for the four agents. Extra fields are allowed."""
from typing import Any
from pydantic import BaseModel, ConfigDict


class _Out(BaseModel):
    model_config = ConfigDict(extra="allow")
    agent: str
    ticker: str
    assessment: dict
    limitations: Any = None


class FundamentalOut(_Out):
    valuation: dict
    data_quality: dict


class TechnicalOut(_Out):
    price: Any
    indicators: dict


class NewsOut(_Out):
    status: str
    items: list
    sources: list


class RiskOut(_Out):
    volatility: dict
    drawdown: dict
    conflicts: list
    data_gaps: list


OUTPUT_SCHEMAS = {
    "fundamental": FundamentalOut,
    "technical": TechnicalOut,
    "news": NewsOut,
    "risk": RiskOut,
}
