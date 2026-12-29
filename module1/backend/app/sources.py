"""Records every data retrieval in `source_documents` (what, where from, when, how clean, content hash).

Two kinds of rows: one per retrieval (prices, profile, financials, a news feed) and one per individual document
(each news article / official announcement with its own title, link, publication date and content hash)."""
import hashlib
import json
from datetime import datetime

from sqlalchemy.orm import Session

from .catalog import Stock
from .market_data import Fetched
from .models import SourceDocument

_TITLES = {"ohlcv": "Daily OHLCV price history", "profile": "Company profile", "financials": "Annual financial statements", "news": "News feed"}


def content_hash(payload) -> str:
    """SHA-256 of any JSON-like content (stable key order), so a later retrieval of changed content is detectable."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def record_source(db: Session, stock: Stock, doc_type: str, fetched: Fetched, *, user_id: int | None = None,
                  task_id: int | None = None, record_count: int | None = None,
                  quality: dict | None = None, title: str | None = None) -> SourceDocument:
    doc = SourceDocument(
        task_id=task_id, user_id=user_id, ticker=stock.ticker, market=stock.market, doc_type=doc_type,
        source_name=fetched.source[:150], title=(title or f"{_TITLES.get(doc_type, doc_type)} for {stock.ticker}")[:300],
        source_url=fetched.source_url, is_synthetic=fetched.synthetic, retrieved_at=fetched.retrieved_at,
        published_at=None, content_hash=content_hash(fetched.data), record_count=record_count, quality=quality,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def record_documents(db: Session, stock: Stock, doc_type: str, source_name: str, retrieved_at: datetime, synthetic: bool,
                     items: list[dict], *, user_id: int | None = None, task_id: int | None = None) -> int:
    """One row per document. Each item: {title, url, published_at, ...anything else that identifies the content}."""
    for it in items:
        db.add(SourceDocument(
            task_id=task_id, user_id=user_id, ticker=stock.ticker, market=stock.market, doc_type=doc_type,
            source_name=(it.get("source") or source_name)[:150], title=(it.get("title") or "")[:300] or None,
            source_url=(it.get("url") or None) and it["url"][:500], published_at=it.get("published_at"),
            content_hash=content_hash(it), is_synthetic=synthetic, retrieved_at=retrieved_at, record_count=1, quality=None))
    db.commit()
    return len(items)
