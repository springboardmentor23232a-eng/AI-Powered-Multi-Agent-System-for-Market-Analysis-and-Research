import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from data_quality import assess_data_quality
from historical_analysis import analyze_historical_performance, get_value
from market_data import get_company_profile, get_financials, get_stock_info
from models import User
from news_agent.storage import NewsArticle
from provenance import SOURCE, log_fetch, now_utc
from risk_evidence import research_evidence
from technical_agent.agent import fetch_history

router = APIRouter(tags=["risk"])
logger = logging.getLogger(__name__)
executor = ThreadPoolExecutor(max_workers=9, thread_name_prefix="risk-data")
SECTOR_EXPOSURES = {
    "technology": "Rapid product cycles, cybersecurity incidents, and competition can pressure margins and growth.",
    "consumer defensive": "Input-cost inflation, pricing pressure, and changes in consumer preferences can affect margins.",
    "consumer cyclical": "A slowdown in discretionary spending can reduce sales and operating margins.",
    "financial services": "Credit losses, interest-rate changes, and funding conditions can affect earnings and capital.",
    "energy": "Commodity prices, production disruptions, and environmental rules can affect cash flow.",
    "industrials": "Capital spending cycles, input costs, and supply disruptions can affect orders and margins.",
    "healthcare": "Regulatory approvals, reimbursement changes, and patent expiry can affect revenue.",
    "basic materials": "Commodity cycles, energy costs, and global construction or industrial demand can affect earnings.",
    "communication services": "Competition, advertising demand, and regulatory changes can affect operating results.",
    "real estate": "Interest rates, refinancing costs, and occupancy can affect cash flow and valuations.",
    "utilities": "Rate decisions, financing costs, and infrastructure spending can affect returns.",
}


def price_risk(history):
    close = history.set_index("Date")["Close"].tail(252)
    returns = close.pct_change(fill_method=None).dropna()
    drawdowns = (close / close.cummax() - 1) * 100
    rolling = returns.rolling(21).std() * math.sqrt(252) * 100
    monthly = close.pct_change(21, fill_method=None).dropna() * 100
    scenarios = []
    if len(monthly) >= 30:
        scenarios = [
            {"name": label, "percentile": percentile, "change_pct": round(float(monthly.quantile(percentile / 100)), 2)}
            for label, percentile in (("Downside", 10), ("Median", 50), ("Upside", 90))
        ]
    worst = drawdowns.idxmin() if len(close) >= 2 else None
    peak = close.loc[:worst].idxmax() if worst is not None and drawdowns.loc[worst] < 0 else None
    return {
        "sessions": len(close),
        "as_of": close.index[-1].date().isoformat(),
        "return_21_pct": float(monthly.iloc[-1]) if len(monthly) else None,
        "return_21_start": close.index[-22].date().isoformat() if len(monthly) else None,
        "scenario_sample_count": len(monthly),
        "scenarios": scenarios,
        "annualized_volatility_pct": round(float(returns.std() * math.sqrt(252) * 100), 2) if len(returns) >= 2 else None,
        "max_drawdown_pct": round(float(drawdowns.loc[worst]), 2) if worst is not None else None,
        "peak_date": peak.date().isoformat() if peak is not None else None,
        "trough_date": worst.date().isoformat() if peak is not None else None,
        "series": [
            {"date": day.date().isoformat(), "drawdown_pct": round(float(value), 2),
             "volatility_pct": round(float(rolling[day]), 2) if day in rolling.index and math.isfinite(rolling[day]) else None}
            for day, value in drawdowns.items()
        ],
    }


def financial_risk(financials, historical, sector):
    if not historical["records"]:
        return {"period": None, "checks": []}
    latest = historical["records"][-1]
    period = latest["period"]
    balance = financials.get("balance_sheet") or {}
    assets = get_value(balance, ["Current Assets", "Total Current Assets"], period)
    liabilities = get_value(balance, ["Current Liabilities", "Total Current Liabilities"], period)
    current_ratio = assets / liabilities if assets is not None and assets >= 0 and liabilities is not None and liabilities > 0 else None
    checks = [
        ("Net margin (%)", latest["net_margin"], 0, "below", "Negative net margin indicates a loss relative to sales."),
        ("Operating cash flow", latest["operating_cash_flow"], 0, "below", "Negative operating cash flow may increase reliance on financing."),
    ]
    if sector != "financial services":
        debt_equity = latest["debt_equity"]
        checks.extend([
            ("Debt-to-equity (×)", debt_equity if debt_equity is not None and debt_equity >= 0 else None, 2, "above", "Debt above twice equity may increase refinancing exposure."),
            ("Current ratio (×)", current_ratio, 1, "below", "Current liabilities exceed current assets."),
            ("Shareholders’ equity", latest["equity"], 0, "at or below", "Non-positive equity can indicate a thin capital buffer and makes debt-to-equity unsuitable."),
        ])
    results = []
    for name, value, threshold, direction, explanation in checks:
        flagged = value is not None and (
            value > threshold if direction == "above" else value <= threshold if direction == "at or below" else value < threshold
        )
        results.append({
            "name": name, "value": round(value, 4) if value is not None else None,
            "threshold": threshold, "direction": direction, "explanation": explanation,
            "status": "unavailable" if value is None else "flagged" if flagged else "within_threshold",
        })
    return {"period": period, "checks": results}


def load_inputs(ticker):
    zone = "Asia/Kolkata" if ticker.endswith((".NS", ".BO")) else "America/New_York"
    deadline = time.monotonic() + 25
    pending = {
        "history": executor.submit(fetch_history, ticker, zone),
        "profile": executor.submit(get_company_profile, ticker),
        "financials": executor.submit(get_financials, ticker, "annual"),
    }
    inputs = {}
    for name, future in pending.items():
        try:
            inputs[name] = future.result(timeout=max(0, deadline - time.monotonic()))
        except Exception as exc:
            future.cancel()
            logger.warning("Risk %s unavailable for %s (%s)", name, ticker, type(exc).__name__)
    history = inputs.get("history")
    return price_risk(history) if history is not None else None, inputs.get("profile", {}), inputs.get("financials", {})


@router.get("/stocks/{ticker}/risk-analysis")
def risk_analysis(ticker: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    stock = get_stock_info(ticker)
    if not stock:
        raise HTTPException(400, "Unknown or unverifiable ticker")
    ticker = stock["ticker"]
    retrieved_at = now_utc()
    prices, profile, financials = load_inputs(ticker)

    sector = profile.get("sector")
    sector_key = (sector or "").casefold()
    historical = analyze_historical_performance(financials)
    financial = financial_risk(financials, historical, sector_key)
    quality = assess_data_quality(financials, historical, {})
    news_cutoff = retrieved_at - timedelta(days=30)
    saved_articles = db.scalars(select(NewsArticle).where(
        NewsArticle.ticker == ticker,
        NewsArticle.retrieved_at >= retrieved_at - timedelta(days=7),
        or_(NewsArticle.published_at >= news_cutoff,
            NewsArticle.official.is_(True) & NewsArticle.published_at.is_(None)),
    )).all()
    articles = [
        article for article in saved_articles
        if article.published_at or (
            article.analysis.get("updated_at")
            and datetime.fromisoformat(article.analysis["updated_at"]) >= news_cutoff
        )
    ]
    media = [article for article in articles if not article.official]
    latest_news = db.scalar(select(func.max(NewsArticle.retrieved_at)).where(NewsArticle.ticker == ticker))
    conflicts = sum(bool(article.analysis.get("conflicts")) for article in articles)
    official = len(articles) - len(media)
    evidence = research_evidence(
        prices, financials, financial, quality, sector, media, official, latest_news, retrieved_at,
        annual_records=historical["records"],
    )
    price_status = "unavailable"
    if prices:
        stale = (retrieved_at.date() - date.fromisoformat(prices["as_of"])).days > 7
        price_status = "limited" if prices["sessions"] < 60 or stale else "available"
    financial_status = "unavailable"
    if any(check["value"] is not None for check in financial["checks"]):
        financial_status = "available" if quality["status"] == "complete" and (
            0 <= (retrieved_at.date() - date.fromisoformat(financial["period"])).days <= 550
        ) and all(
            check["value"] is not None for check in financial["checks"]
        ) else "limited"
    news_status = "unavailable" if not articles else "limited" if conflicts or not official else "available"
    combined = [price_status, financial_status, news_status]
    status = combined[0] if len(set(combined)) == 1 else "limited"
    if status == "available" and (
        evidence["issues"] or any(row["status"] == "divergent" for row in evidence["comparisons"])
    ):
        status = "limited"
    log_fetch(db, user_id=current_user.user_id, data_type="risk_analysis", ticker=ticker,
              status="success" if status == "available" else "partial" if status == "limited" else "failed",
              as_of=prices["as_of"] if prices else None, retrieved_at=retrieved_at)
    return {
        "ticker": ticker, "market_risk": prices, "financial_risk": financial,
        "sector": sector, "industry": profile.get("industry"), "sector_exposure": SECTOR_EXPOSURES.get(sector_key),
        "reliability": {
            "status": status, "price_status": price_status, "financial_status": financial_status,
            "news_status": news_status, "financial_quality": quality,
            "media_records": len(media), "official_records": official, "records_with_conflicts": conflicts,
        },
        "source": SOURCE, "retrieved_at": retrieved_at,
        "evidence": evidence,
    }
