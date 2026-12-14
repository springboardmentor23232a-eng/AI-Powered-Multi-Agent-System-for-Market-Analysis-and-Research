import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from market_data import get_stock_info
from models import ResearchTask, User
from provenance import elapsed_ms, log_fetch, now_utc

from .analysis import analyze, load_model, summarize
from .sources import BING, ECONOMIC_TIMES, SOURCE_ERRORS, YAHOO, get_items, official_source
from .storage import save_articles

router = APIRouter(tags=["news"])
logger = logging.getLogger(__name__)
executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="news-feed")


@router.get("/stocks/{ticker}/news-analysis")
def news_analysis(
    ticker: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    ticker = ticker.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.^=\-]{1,30}", ticker):
        raise HTTPException(400, "Invalid ticker")
    stock = get_stock_info(ticker)
    if not stock:
        raise HTTPException(400, "Unknown or unverifiable ticker")
    try:
        load_model()
    except Exception as exc:
        logger.exception("News sentiment model failed to load")
        raise HTTPException(503, "News sentiment model is unavailable") from exc

    started, retrieved_at = time.monotonic(), now_utc()
    official = official_source(stock["ticker"])
    providers = [YAHOO, BING]
    if stock["ticker"].endswith(".NS"):
        providers.append(ECONOMIC_TIMES)
    if official:
        providers.append(official)
    pending = {provider: executor.submit(get_items, stock, provider) for provider in providers}
    articles, states = [], {}
    for provider, future in pending.items():
        try:
            found = future.result(timeout=max(0, 18 - (time.monotonic() - started)))
            articles.extend(found)
            states[provider] = {"status": "success", "count": len(found)}
        except (*SOURCE_ERRORS, TimeoutError) as exc:
            future.cancel()
            logger.warning("News provider unavailable: %s (%s)", provider, type(exc).__name__)
            states[provider] = {"status": "failed", "count": 0}

    try:
        results = analyze(articles)
    except Exception as exc:
        logger.exception("News analysis failed")
        raise HTTPException(503, "News analysis is temporarily unavailable") from exc

    user_id = current_user.user_id
    task_id = db.scalar(
        select(ResearchTask.task_id)
        .where(ResearchTask.user_id == user_id, ResearchTask.ticker == stock["ticker"])
        .order_by(ResearchTask.created_at.desc(), ResearchTask.task_id.desc()).limit(1)
    )
    try:
        save_articles(db, stock["ticker"], results, retrieved_at)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not persist news analysis")
        raise HTTPException(503, "News analysis storage is unavailable") from exc
    for provider, state in states.items():
        dates = [item["published_at"][:10] for item in results
                 if item["provider"] == provider and item["published_at"]]
        log_fetch(
            db, user_id=user_id, task_id=task_id, source=provider, data_type="news_analysis",
            status=state["status"], ticker=stock["ticker"], record_count=state["count"],
            as_of=max(dates, default=None), duration_ms=elapsed_ms(started), retrieved_at=retrieved_at,
            error="Feed could not be retrieved or parsed." if state["status"] == "failed" else None,
        )

    media = [item for item in results if not item["official"]]
    announcements = [item for item in results if item["official"]]
    availability = "available" if announcements else "no_recent_results"
    if not official:
        availability = "unsupported"
    elif states[official]["status"] == "failed":
        availability = "source_unavailable"
    return {
        "ticker": stock["ticker"], "retrieved_at": retrieved_at, "research_task_id": task_id,
        "articles": media, "official_announcements": announcements,
        "official_availability": availability, "official_source": official, "sources": states,
        **summarize(media),
    }
