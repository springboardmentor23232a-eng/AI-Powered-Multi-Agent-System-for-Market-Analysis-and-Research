from typing import List, Optional
from pydantic import BaseModel


class StockSearchResult(BaseModel):
    """Single stock search / autocomplete match."""
    ticker: str
    name: str
    market: str  # "US" or "IN"
    currency: str  # "USD" or "INR"
    exchange: Optional[str] = None
    sector: Optional[str] = None
    is_curated: bool = False


class StockSearchResponse(BaseModel):
    """Response schema for GET /api/stocks/search."""
    query: str
    total: int
    results: List[StockSearchResult]
