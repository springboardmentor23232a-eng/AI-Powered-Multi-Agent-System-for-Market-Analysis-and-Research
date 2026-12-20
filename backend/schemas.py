from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, model_validator


# ---------- Auth ----------
class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    confirm_password: str

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class UserOut(BaseModel):
    user_id: int
    full_name: str
    email: EmailStr

    model_config = {"from_attributes": True}


class RegisterResponse(BaseModel):
    message: str
    user: UserOut


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    message: str
    user: UserOut


class GoogleLoginRequest(BaseModel):
    credential: str


# ---------- Workspace ----------
Market = Literal["NSE", "BSE", "NASDAQ", "NYSE"]
Period = Literal["1M", "3M", "6M", "1Y", "5Y"]


class PreferencesIn(BaseModel):
    market: Market
    analysis_period: Period


class PreferencesOut(PreferencesIn):
    model_config = {"from_attributes": True}


class StockOut(BaseModel):
    name: str
    ticker: str
    market: str


class ResearchStart(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    request: str = Field(default="", max_length=500)


class ResearchStepOut(BaseModel):
    agent: str
    status: str
    attempts: int
    message: str | None = None
    highlight: str | None = None


class ResearchTaskOut(BaseModel):
    task_id: int
    company_name: str
    ticker: str
    market: str
    analysis_period: str
    status: str
    created_at: datetime
    request: str = ""
    progress: int = 0
    steps: list[ResearchStepOut] = Field(default_factory=list)
    report_ready: bool = False

    model_config = {"from_attributes": True}


class PricePoint(BaseModel):
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class PriceHistory(BaseModel):
    ticker: str
    name: str
    market: str
    period: str
    points: list[PricePoint]
    source: str
    retrieved_at: datetime
    as_of: str | None = None
    currency: str | None = None
# ---------- Watchlists ----------
class SavedStockOut(BaseModel):
    saved_stock_id: int
    ticker: str
    company_name: str
    market: str
    created_at: datetime

    model_config = {"from_attributes": True}


class WatchlistOut(BaseModel):
    watchlist_id: int
    name: str
    created_at: datetime
    stocks: list[SavedStockOut]


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)


class StockAdd(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)


class SavedStockMove(BaseModel):
    watchlist_id: int

Horizon = Literal["short_term", "long_term"]


class WatchlistAdd(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    horizon: Horizon = "long_term"


class WatchlistItem(BaseModel):
    saved_stock_id: int
    ticker: str
    name: str | None = None
    market: str | None = None
    horizon: Horizon
    created_at: datetime


class HorizonUpdate(BaseModel):
    horizon: Horizon

# ---------- Company data ----------
class CompanyProfile(BaseModel):
    ticker: str
    name: str
    market: str
    sector: str | None = None
    industry: str | None = None
    country: str | None = None
    description: str | None = None
    website: str | None = None
    employees: int | None = None
    market_cap: float | None = None
    currency: str | None = None
    financial_currency: str | None = None
    source: str
    retrieved_at: datetime


class StatementRow(BaseModel):
    item: str
    values: list[float | None]


class Statement(BaseModel):
    available: bool
    periods: list[str]
    rows: list[StatementRow]


class Financials(BaseModel):
    ticker: str
    name: str
    frequency: Literal["annual", "quarterly"]
    currency: str | None = None
    income_statement: Statement
    balance_sheet: Statement
    cash_flow: Statement
    source: str
    retrieved_at: datetime
    as_of: str | None = None
