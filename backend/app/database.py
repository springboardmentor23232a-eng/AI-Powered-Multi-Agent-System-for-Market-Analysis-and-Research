"""MongoDB connection, database dependency, and index initialization."""

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

from app.config import get_settings

settings = get_settings()

# Single shared MongoClient manages connection pooling across FastAPI requests.
client = MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000)


def get_db() -> Database:
    """FastAPI dependency returning the configured MongoDB database."""
    return client[settings.MONGODB_DB_NAME]


def init_db_indexes() -> None:
    """Verify MongoDB connectivity and create unique/query indexes at startup."""
    client.admin.command("ping")
    db = get_db()

    # Users: fast lookup & prevent duplicate emails
    db["users"].create_index([("email", ASCENDING)], unique=True)

    # Preferences: one preference document per user
    db["user_preferences"].create_index([("user_id", ASCENDING)], unique=True)

    # Watchlist: prevent duplicate (user_id, ticker) entries and named watchlists
    db["watchlist_items"].create_index(
        [("user_id", ASCENDING), ("ticker", ASCENDING)],
        unique=True,
    )
    db["watchlists"].create_index(
        [("user_id", ASCENDING), ("name", ASCENDING)],
        unique=True,
    )

    # Research workflow collections
    db["analysis_tasks"].create_index([("user_id", ASCENDING), ("created_at", ASCENDING)])
    db["agent_results"].create_index([("task_id", ASCENDING)])
    db["research_reports"].create_index([("task_id", ASCENDING)], unique=True)
    db["research_reports"].create_index([("user_id", ASCENDING), ("generated_at", ASCENDING)])


def close_db_client() -> None:
    """Close MongoDB connection pool cleanly on application shutdown."""
    client.close()
