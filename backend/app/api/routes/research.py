"""Research endpoints: start the Supervisor, follow its progress, read results and history."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Response, status

from app.agents.supervisor import RequestNotUnderstoodError, Supervisor
from app.api.deps import CurrentUser, DbSession, Filings, MarketData, SessionFactory, market_data_errors
from app.core.config import get_settings
from app.models import ResearchTask
from app.schemas import ResearchHistoryPage
from app.schemas.research import AgentKey, ResearchRequest, ResearchTaskDetail
from app.services import research_service
from app.services.market_data import MarketDataError

router = APIRouter(prefix="/research", tags=["research"])


def own_task(db: DbSession, user: CurrentUser, task_id: int) -> ResearchTask:
    """404 for a missing task and for someone else's, so task ids reveal nothing."""
    task = research_service.get_task(db, user, task_id)
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research task not found")
    return task


@router.post("", response_model=ResearchTaskDetail, status_code=status.HTTP_202_ACCEPTED)
def start_research(
    request: ResearchRequest,
    current_user: CurrentUser,
    db: DbSession,
    market_data: MarketData,
    filings: Filings,
    session_factory: SessionFactory,
    background: BackgroundTasks,
):
    """Start a full research run. Send a sentence (`{"query": "Analyse Infosys over 6 months"}`)
    or an exact stock (`{"ticker": "INFY", "market": "NSE"}`).

    The reply comes at once with the task id; follow it with GET /research/{task_id}.
    """
    try:
        task, resolved = research_service.start_research(db, current_user, request, market_data)
    except RequestNotUnderstoodError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from None
    except research_service.TooManyActiveTasksError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from None
    except MarketDataError as exc:
        raise market_data_errors(exc) from None

    settings = get_settings()
    supervisor = Supervisor(market_data, filings, settings.supervisor_max_attempts, settings.supervisor_retry_seconds)
    background.add_task(research_service.run_research, session_factory, supervisor, task.task_id, resolved)
    return research_service.task_detail(db, task)


@router.get("/history", response_model=ResearchHistoryPage)
def read_research_history(
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = research_service.list_research_history(db, current_user, limit, offset)
    return ResearchHistoryPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/{task_id}", response_model=ResearchTaskDetail)
def read_task(task_id: int, current_user: CurrentUser, db: DbSession):
    """Status, finished agents, the plan, output checks and the Supervisor's log so far."""
    return research_service.task_detail(db, own_task(db, current_user, task_id))


@router.get("/{task_id}/agents/{agent}")
def read_agent_output(task_id: int, agent: AgentKey, current_user: CurrentUser, db: DbSession) -> dict:
    """The full saved output of one agent, exactly as it was when the task ran."""
    row = research_service.get_agent_output(db, own_task(db, current_user, task_id).task_id, agent)
    if row is None or row.output_json is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This analysis has no saved output")
    return row.output_json


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, current_user: CurrentUser, db: DbSession):
    research_service.delete_task(db, own_task(db, current_user, task_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
