"""MongoDB collection definitions and document builders for users, preferences, and watchlist."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

USERS_COLLECTION = "users"
PREFERENCES_COLLECTION = "user_preferences"
WATCHLIST_COLLECTION = "watchlist_items"
WATCHLISTS_COLLECTION = "watchlists"


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def serialize_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Convert MongoDB ObjectId '_id' into string 'id' for JSON/Pydantic responses."""
    if doc is None:
        return None
    serialized = dict(doc)
    if "_id" in serialized:
        serialized["id"] = str(serialized.pop("_id"))
    return serialized


def build_user_document(full_name: str, email: str, hashed_password: str) -> Dict[str, Any]:
    """Create a MongoDB document for the 'users' collection."""
    return {
        "full_name": full_name.strip(),
        "email": email.lower(),
        "hashed_password": hashed_password,
        "is_active": True,
        "created_at": utc_now(),
    }


def build_preference_document(
    user_id: str,
    preferred_market: str = "ALL",
    default_period: str = "1y",
) -> Dict[str, Any]:
    """Create a MongoDB document for the 'user_preferences' collection."""
    return {
        "user_id": user_id,
        "preferred_market": preferred_market,  # ALL, INDIA, US
        "default_period": default_period,      # 3mo, 6mo, 1y, 3y, 5y
        "updated_at": utc_now(),
    }


def build_watchlist_document(
    user_id: str,
    ticker: str,
    exchange: Optional[str] = None,
    company_name: Optional[str] = None,
    is_saved: bool = True,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a MongoDB document for the 'watchlist_items' collection."""
    return {
        "user_id": user_id,
        "ticker": ticker.upper(),
        "exchange": exchange,
        "company_name": company_name,
        "is_saved": is_saved,
        "notes": notes,
        "created_at": utc_now(),
    }


def build_named_watchlist_document(
    user_id: str,
    name: str,
    description: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a MongoDB document for the 'watchlists' collection supporting multiple user watchlists."""
    now = utc_now()
    return {
        "user_id": user_id,
        "name": name.strip(),
        "description": description.strip() if description else None,
        "stocks": [],
        "created_at": now,
        "updated_at": now,
    }
