import re
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class WatchlistCreateRequest(BaseModel):
    """Request payload to save a stock to the authenticated user's watchlist."""
    ticker: str = Field(
        ...,
        min_length=1,
        max_length=30,
        description="Stock ticker symbol (e.g. AAPL, RELIANCE.NS)",
    )
    company_name: Optional[str] = Field(
        None,
        max_length=150,
        description="Company display name",
    )
    market: Optional[str] = Field(
        None,
        max_length=10,
        description="Market identifier ('US' or 'IN'). Auto-detected if omitted.",
    )

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Ticker symbol cannot be empty.")
        cleaned = v.strip().upper()
        if not re.match(r"^[A-Z0-9.\-]{1,30}$", cleaned):
            raise ValueError(
                f"Invalid ticker symbol format: '{v}'. Ticker must be 1 to 30 alphanumeric characters."
            )
        return cleaned

    @field_validator("market")
    @classmethod
    def validate_market(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().upper()
        if cleaned not in ("US", "IN"):
            raise ValueError("Market must be either 'US' or 'IN'.")
        return cleaned


class WatchlistItemResponse(BaseModel):
    """Serialized watchlist item."""
    id: int
    user_id: int
    ticker: str
    company_name: Optional[str] = None
    market: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WatchlistListResponse(BaseModel):
    """List of saved watchlist stocks for the authenticated user."""
    total: int
    items: List[WatchlistItemResponse]
