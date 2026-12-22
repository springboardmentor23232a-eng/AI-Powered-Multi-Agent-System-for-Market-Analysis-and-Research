
from typing import Any, Annotated, TypedDict


# =====================================================
# MERGE DICTIONARY UPDATES FROM PARALLEL NODES
# =====================================================

def merge_state_dicts(
    existing: dict | None,
    updates: dict | None
) -> dict:
    """
    Merge dictionary updates from parallel LangGraph nodes.

    New values overwrite existing values only for
    matching keys. Unrelated agent updates are preserved.
    """

    merged = dict(existing or {})

    merged.update(updates or {})

    return merged


# =====================================================
# SHARED MULTI-AGENT EXECUTION STATE
# =====================================================

class AgentExecutionState(TypedDict, total=False):
    """
    Shared state for the MarketMind AI multi-agent workflow.
    """

    # -------------------------------------------------
    # RESEARCH REQUEST INFORMATION
    # -------------------------------------------------

    research_id: int
    user_id: int

    company_name: str
    ticker: str
    market: str
    analysis_period: str

    # -------------------------------------------------
    # EXECUTION CONFIGURATION
    # -------------------------------------------------

    execution_mode: str
    selected_agent: str | None

    # -------------------------------------------------
    # STOCK DATA
    # -------------------------------------------------

    stock_data: dict[str, Any] | None

    # Extended five-year stock data for prediction.
    prediction_stock_data: dict[str, Any] | None

    historical_data: Any

    closing_prices: list[float] | None

    sector: str | None

    # -------------------------------------------------
    # INDIVIDUAL SPECIALIST AGENT RESULTS
    # -------------------------------------------------

    technical_result: dict[str, Any] | None

    fundamental_result: dict[str, Any] | None

    news_result: dict[str, Any] | None

    risk_result: dict[str, Any] | None

    # -------------------------------------------------
    # SUPPORTING ANALYSIS RESULTS
    # -------------------------------------------------

    peer_comparison_result: dict[str, Any] | None

    prediction_result: dict[str, Any] | None

    # -------------------------------------------------
    # AGENT EXECUTION TRACKING
    # -------------------------------------------------

    agent_statuses: Annotated[
        dict[str, str],
        merge_state_dicts
    ]

    agent_errors: Annotated[
        dict[str, str],
        merge_state_dicts
    ]

    retry_counts: Annotated[
        dict[str, int],
        merge_state_dicts
    ]

    # Duration of each specialist agent, including retries.
    agent_durations_sec: Annotated[
        dict[str, float],
        merge_state_dicts
    ]

    # Individual execution duration for each attempt.
    agent_attempt_durations_sec: Annotated[
        dict[str, list[float]],
        merge_state_dicts
    ]

    # -------------------------------------------------
    # WORKFLOW STAGE TIMING
    # -------------------------------------------------

    # Wall-clock duration of individual workflow stages.
    workflow_timings: Annotated[
        dict[str, float],
        merge_state_dicts
    ]

    # -------------------------------------------------
    # SUPERVISOR INFORMATION
    # -------------------------------------------------

    execution_plan: list[str]

    completed_agents: list[str]

    failed_agents: list[str]

    conflicts: list[dict[str, Any]]

    missing_information: list[str]

    # -------------------------------------------------
    # FINAL OUTPUT
    # -------------------------------------------------

    final_report: dict[str, Any] | None

    overall_status: str

    error_message: str | None
