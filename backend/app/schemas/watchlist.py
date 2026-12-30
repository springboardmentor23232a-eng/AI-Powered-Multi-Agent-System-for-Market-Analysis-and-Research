"""Watchlist API request and response schemas."""

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class WatchlistCreateRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=32)
    market: str | None = Field(default=None, max_length=16)
    company_name: str | None = Field(default=None, max_length=255)


class WatchlistItemResponse(BaseModel):
    saved_stock_id: str
    ticker: str
    market: str | None = None
    company_name: str | None = None
    created_at: datetime
    latest_price: float | None = None
    price_change_percent: float | None = None
    currency: str | None = None
    # Quote enrichment transparency: "ok", "unavailable" (fetch failed), or "skipped".
    quote_status: str | None = None
    quote_error: str | None = None

    model_config = ConfigDict(from_attributes=True)


class WatchlistListResponse(BaseModel):
    items: list[WatchlistItemResponse]
    total: int
