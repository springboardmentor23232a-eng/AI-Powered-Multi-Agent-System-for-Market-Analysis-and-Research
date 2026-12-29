from fastapi import APIRouter, Depends, Query
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.stocks import StockSearchResponse
from app.services.stock_search import search_stocks

router = APIRouter(
    prefix="/api/stocks",
    tags=["Stocks"],
)


@router.get(
    "/search",
    response_model=StockSearchResponse,
    summary="Search Stocks by Name or Ticker",
    description=(
        "Searches US and Indian equities by company name or ticker symbol, "
        "combining FinCrew's curated stock catalog with live Yahoo Finance lookup."
    ),
)
def search_equities(
    q: str = Query(
        "",
        max_length=100,
        description="Search query (company name or ticker symbol, e.g. Apple, Reliance, RELIANCE.NS, TCS)",
    ),
    market: str = Query(
        "ALL",
        pattern="^(ALL|US|IN|all|us|in)$",
        description="Optional market filter: ALL, US, or IN",
    ),
    limit: int = Query(12, ge=1, le=25, description="Maximum number of search results"),
    current_user: User = Depends(get_current_user),
):
    results = search_stocks(query=q, market=market, limit=limit)
    return StockSearchResponse(
        query=q.strip(),
        total=len(results),
        results=results,
    )
