from fastapi import APIRouter, Depends, Query
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.fundamental import FundamentalAnalysisResponse
from app.services.stock_service import (
    get_company_overview,
    get_financial_statements,
)
from app.agents.fundamental_analysis.agent import run_fundamental_analysis

router = APIRouter(
    prefix="/fundamental",
    tags=["Fundamental Analysis Agent"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/{ticker}", response_model=FundamentalAnalysisResponse)
def get_fundamental_analysis(
    ticker: str,
    current_user: User = Depends(get_current_user),
) -> FundamentalAnalysisResponse:
    """
    Execute comprehensive fundamental analysis (Module 3) for the given ticker.
    Analyzes revenue/earnings, profitability, debt/stability, valuation ratios,
    historical trends, peer comparison, and data integrity.
    """
    overview = get_company_overview(ticker=ticker)
    financials = get_financial_statements(ticker=ticker)
    return run_fundamental_analysis(ticker=ticker, financials=financials, overview=overview)
