"""
Module 6: Risk Analysis Schemas (Planned)
"""
from typing import Optional
from pydantic import BaseModel


class RiskAnalysisPlaceholder(BaseModel):
    ticker: str
    status: str = "planned"
    message: str = "Risk Analysis Agent is scheduled for Module 6 implementation."
