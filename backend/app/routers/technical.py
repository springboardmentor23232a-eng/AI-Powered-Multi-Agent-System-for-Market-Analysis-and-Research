import logging
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import SavedStock, User, Watchlist
from app.schemas import Market
from app.services.technical_analysis import get_technical_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/technical", tags=["Technical Analysis"])

PeriodQueryPattern = "^(1 Month|3 Months|6 Months|1 Year|5 Years|Max|Maximum)$"


class CompareCompanyItem(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    market: Market
    company_name: str | None = Field(default=None, max_length=200)


class CompareRequest(BaseModel):
    watchlist_id: str | None = Field(default=None, max_length=36)
    companies: list[CompareCompanyItem] | None = Field(default=None, max_length=10)
    period: str = Field(default="6 Months", pattern=PeriodQueryPattern)


@router.get("/analyze")
def analyze_technical(
    ticker: str = Query(min_length=1, max_length=32),
    market: str = Query(pattern="^(NSE|BSE|NASDAQ|NYSE)$"),
    period: str = Query(default="1 Year", pattern=PeriodQueryPattern),
    forecast_horizon: int | None = Query(default=None),
    user: User = Depends(get_current_user),
):
    """Run complete Module 4 Technical Analysis, indicators, signals, recursive forecast, and future outlook."""
    if forecast_horizon is not None and forecast_horizon not in {5, 7, 21, 30, 90}:
        raise HTTPException(422, "forecast_horizon must be 7, 30, or 90 trading days (or omitted for volatility-adaptive 5/21).")
    service = get_technical_service()
    try:
        return service.analyze_stock(ticker=ticker, market=market, period=period, forecast_horizon=forecast_horizon)
    except ValueError as ve:
        raise HTTPException(400, str(ve))
    except LookupError as le:
        raise HTTPException(404, str(le))
    except Exception as exc:
        logger.exception("Technical analysis endpoint failed for %s (%s)", ticker, market)
        raise HTTPException(502, f"Unable to complete technical analysis right now: {type(exc).__name__}")


@router.get("/indicators")
def get_technical_indicators(
    ticker: str = Query(min_length=1, max_length=32),
    market: str = Query(pattern="^(NSE|BSE|NASDAQ|NYSE)$"),
    period: str = Query(default="1 Year", pattern=PeriodQueryPattern),
    user: User = Depends(get_current_user),
):
    """Return historical technical indicators and estimated future indicator outlook for a stock."""
    service = get_technical_service()
    try:
        full = service.analyze_stock(ticker=ticker, market=market, period=period)
        return {
            "meta": full["meta"],
            "latest_indicators": full["latest_indicators"],
            "volatility": full["volatility"],
            "historical_series": full["historical_series"],
            "future_indicator_outlook": full["future_indicator_outlook"],
            "disclaimer": full["disclaimer"],
        }
    except ValueError as ve:
        raise HTTPException(400, str(ve))
    except LookupError as le:
        raise HTTPException(404, str(le))
    except Exception as exc:
        logger.exception("Technical indicators endpoint failed for %s (%s)", ticker, market)
        raise HTTPException(502, f"Unable to compute technical indicators: {type(exc).__name__}")


@router.get("/forecast")
def get_technical_forecast(
    ticker: str = Query(min_length=1, max_length=32),
    market: str = Query(pattern="^(NSE|BSE|NASDAQ|NYSE)$"),
    period: str = Query(default="1 Year", pattern=PeriodQueryPattern),
    forecast_horizon: int | None = Query(default=None),
    user: User = Depends(get_current_user),
):
    """Return recursive daily ML future price forecast."""
    if forecast_horizon is not None and forecast_horizon not in {5, 7, 21, 30, 90}:
        raise HTTPException(422, "forecast_horizon must be 7, 30, or 90 trading days (or omitted for volatility-adaptive 5/21).")
    service = get_technical_service()
    try:
        full = service.analyze_stock(ticker=ticker, market=market, period=period, forecast_horizon=forecast_horizon)
        return {
            "meta": full["meta"],
            "volatility": full["volatility"],
            "forecast": full["forecast"],
            "disclaimer": full["disclaimer"],
        }
    except ValueError as ve:
        raise HTTPException(400, str(ve))
    except LookupError as le:
        raise HTTPException(404, str(le))
    except Exception as exc:
        logger.exception("Technical forecast endpoint failed for %s (%s)", ticker, market)
        raise HTTPException(502, f"Unable to generate stock forecast: {type(exc).__name__}")


@router.get("/signals")
def get_technical_signals(
    ticker: str = Query(min_length=1, max_length=32),
    market: str = Query(pattern="^(NSE|BSE|NASDAQ|NYSE)$"),
    period: str = Query(default="1 Year", pattern=PeriodQueryPattern),
    user: User = Depends(get_current_user),
):
    """Return rule-based multi-indicator technical condition summary and trend explanation."""
    service = get_technical_service()
    try:
        full = service.analyze_stock(ticker=ticker, market=market, period=period)
        return {
            "meta": full["meta"],
            "latest_indicators": full["latest_indicators"],
            "volatility": full["volatility"],
            "technical_signals": full["technical_signals"],
            "disclaimer": full["disclaimer"],
        }
    except ValueError as ve:
        raise HTTPException(400, str(ve))
    except LookupError as le:
        raise HTTPException(404, str(le))
    except Exception as exc:
        logger.exception("Technical signals endpoint failed for %s (%s)", ticker, market)
        raise HTTPException(502, f"Unable to evaluate technical signals: {type(exc).__name__}")


@router.post("/compare")
def compare_watchlist_companies(
    payload: CompareRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Compare multiple companies (or a user watchlist) on a currency-neutral normalized index (Baseline = 100)."""
    companies_input: list[dict[str, str]] = []

    if payload.watchlist_id:
        wl = (
            db.query(Watchlist)
            .filter(Watchlist.id == payload.watchlist_id, Watchlist.user_id == user.id)
            .first()
        )
        if not wl:
            raise HTTPException(404, "Watchlist not found.")

        if payload.companies:
            companies_input = [
                {"ticker": c.ticker, "market": c.market, "company_name": c.company_name or c.ticker}
                for c in payload.companies
            ]
        else:
            saved = (
                db.query(SavedStock)
                .filter(SavedStock.watchlist_id == wl.id, SavedStock.user_id == user.id)
                .order_by(SavedStock.created_at.desc())
                .all()
            )
            companies_input = [
                {"ticker": s.ticker, "market": s.market, "company_name": s.company_name}
                for s in saved
            ]
    elif payload.companies:
        companies_input = [
            {"ticker": c.ticker, "market": c.market, "company_name": c.company_name or c.ticker}
            for c in payload.companies
        ]

    if not companies_input:
        raise HTTPException(400, "No companies selected or found in the chosen watchlist to compare.")

    service = get_technical_service()
    try:
        return service.compare_companies(companies=companies_input, period=payload.period)
    except ValueError as ve:
        raise HTTPException(400, str(ve))
    except LookupError as le:
        raise HTTPException(404, str(le))
    except Exception as exc:
        logger.exception("Technical comparison endpoint failed")
        raise HTTPException(502, f"Unable to generate company comparison: {type(exc).__name__}")


@router.get("/model-status")
def model_status(
    run_validation: bool = Query(default=False),
    user: User = Depends(get_current_user),
):
    """Return technical ML model status, feature verification, and optional chronological validation metrics."""
    service = get_technical_service()
    resp = {
        "status": service.model_status,
        "error": service.model_error,
        "metadata": service.bundle_meta,
        "expected_features": service.features,
    }
    if run_validation and service.model_status == "ready":
        resp["chronological_validation"] = service.run_chronological_validation()
    return resp
