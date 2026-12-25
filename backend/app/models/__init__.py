"""Export MongoDB collection names and document builder helpers."""

from app.models.research import (
    AGENT_RESULTS_COLLECTION,
    REPORTS_COLLECTION,
    TASKS_COLLECTION,
    build_agent_result_document,
    build_analysis_task_document,
    build_research_report_document,
)
from app.models.user import (
    PREFERENCES_COLLECTION,
    USERS_COLLECTION,
    WATCHLIST_COLLECTION,
    build_preference_document,
    build_user_document,
    build_watchlist_document,
    serialize_doc,
)

__all__ = [
    "USERS_COLLECTION",
    "PREFERENCES_COLLECTION",
    "WATCHLIST_COLLECTION",
    "TASKS_COLLECTION",
    "AGENT_RESULTS_COLLECTION",
    "REPORTS_COLLECTION",
    "serialize_doc",
    "build_user_document",
    "build_preference_document",
    "build_watchlist_document",
    "build_analysis_task_document",
    "build_agent_result_document",
    "build_research_report_document",
]
