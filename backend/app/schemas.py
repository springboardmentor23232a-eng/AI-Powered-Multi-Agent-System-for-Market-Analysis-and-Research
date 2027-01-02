from typing import Literal

from pydantic import BaseModel, EmailStr, Field

Market = Literal["NSE", "BSE", "US"]
Period = Literal["6mo", "1y", "2y", "5y"]
TICKER_PATTERN = r"^[A-Za-z0-9.&\-]{1,20}$"


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class Preferences(BaseModel):
    preferred_market: Market
    analysis_period: Period


class SaveStock(BaseModel):
    ticker: str = Field(pattern=TICKER_PATTERN)
