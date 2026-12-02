from app.services.agents.base import BaseResearchAgent
from app.services.agents.fundamental_agent import FundamentalAnalysisAgent
from app.services.agents.news_agent import NewsSentimentAgent
from app.services.agents.risk_agent import RiskAnalysisAgent
from app.services.agents.technical_agent import TechnicalAnalysisAgent

NewsSentimentAnalysisAgent = NewsSentimentAgent

__all__ = [
    "BaseResearchAgent",
    "FundamentalAnalysisAgent",
    "TechnicalAnalysisAgent",
    "NewsSentimentAgent",
    "NewsSentimentAnalysisAgent",
    "RiskAnalysisAgent",
]
