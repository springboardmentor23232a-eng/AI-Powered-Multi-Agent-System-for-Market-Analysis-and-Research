"""Pydantic schemas for user watchlist and saved stocks."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class WatchlistCreate(BaseModel):
    """Payload to add or update a stock in the user's watchlist."""

    ticker: str = Field(..., min_length=1, max_length=32, examples=["RELIANCE.NS"])
    exchange: Optional[str] = Field(None, max_length=32, examples=["NSI"])
    company_name: Optional[str] = Field(None, max_length=255, examples=["Reliance Industries Limited"])
    is_saved: bool = True
    notes: Optional[str] = Field(None, max_length=500)


class WatchlistItemResponse(BaseModel):
    """Single saved/watchlisted stock item."""

    id: str
    user_id: str
    ticker: str
    exchange: Optional[str] = None
    company_name: Optional[str] = None
    is_saved: bool
    notes: Optional[str] = None
    created_at: datetime


class WatchlistResponse(BaseModel):
    """List of watchlist stocks for the authenticated user."""

    count: int
    items: List[WatchlistItemResponse]


class NamedWatchlistCreate(BaseModel):
    """Payload to create a named watchlist."""

    name: str = Field(..., min_length=1, max_length=60, examples=["Indian IT Leaders"])
    description: Optional[str] = Field(None, max_length=240)


class WatchlistStockAdd(BaseModel):
    """Payload to add a stock to a specific named watchlist."""

    ticker: str = Field(..., min_length=1, max_length=32, examples=["TCS.NS"])
    exchange: Optional[str] = Field(None, max_length=32)
    company_name: Optional[str] = Field(None, max_length=255)
    notes: Optional[str] = Field(None, max_length=400)


class NamedWatchlistResponse(BaseModel):
    """Named watchlist containing saved stocks."""

    id: str
    user_id: str
    name: str
    description: Optional[str] = None
    stocks: List[Dict[str, Any]] = []
    created_at: datetime
    updated_at: datetime


class NamedWatchlistListResponse(BaseModel):
    """All named watchlists belonging to the authenticated user."""

    count: int
    items: List[NamedWatchlistResponse]
