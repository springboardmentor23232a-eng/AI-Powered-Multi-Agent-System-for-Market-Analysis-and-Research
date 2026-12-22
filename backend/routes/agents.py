
import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    status,
)

from database import get_db, SessionLocal

from models import ResearchTask, AgentTask, User

from routes.authentication import get_current_user

from services.stock_data_service import collect_stock_data

from agents.technical_agent import run_technical_agent
from agents.fundamental_agent import run_fundamental_agent
from agents.news_agent import run_news_agent
from agents.risk_agent import run_risk_agent

from agents.execution_service import (
    execute_agent_with_persistence,
)

from agents.supervisor import run_supervisor

from agents.schemas import (
    AgentExecutionRequest,
    AgentExecutionResponse,
    SupervisorExecutionRequest,
    SupervisorExecutionResponse,
    AgentResult,
    AgentTaskHistoryResponse,
    AgentAttemptResponse,
)


router = APIRouter(
    prefix="/agents",
    tags=["Specialist Agents"],
)


# Shared lock namespace for both execution modes.
EXECUTION_LOCK_NAMESPACE = 71001


AGENT_FUNCTIONS = {
    "technical": run_technical_agent,
    "fundamental": run_fundamental_agent,
    "news": run_news_agent,
    "risk": run_risk_agent,
}


SPECIALIST_AGENTS = [
    "technical",
    "fundamental",
    "news",
    "risk",
]


# =====================================================
# 1. EXECUTE ONE INDEPENDENT AGENT
# =====================================================

@router.post(
    "/{research_id}/execute",
    response_model=AgentExecutionResponse,
)
def execute_independent_agent(
    research_id: int,
    request: AgentExecutionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):

    # -------------------------------------------------
    # VERIFY RESEARCH TASK OWNERSHIP
    # -------------------------------------------------

    research_task = db.query(ResearchTask).filter(
        ResearchTask.research_id == research_id,
        ResearchTask.user_id == current_user.id,
    ).first()

    if research_task is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )

    # -------------------------------------------------
    # VERIFY REQUEST DETAILS
    # -------------------------------------------------

    if (
        request.company_name.strip().lower()
        != research_task.company_name.strip().lower()
        or request.ticker.strip().upper()
        != research_task.ticker.strip().upper()
        or request.market.strip().upper()
        != research_task.market.strip().upper()
        or request.analysis_period.strip()
        != research_task.analysis_period.strip()
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Request details do not match "
                "the selected research task."
            ),
        )

    # -------------------------------------------------
    # VALIDATE AGENT
    # -------------------------------------------------

    agent_name = request.agent_name

    agent_function = AGENT_FUNCTIONS.get(agent_name)

    if agent_function is None:

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported specialist agent.",
        )

    # -------------------------------------------------
    # ACQUIRE SHARED EXECUTION LOCK
    # -------------------------------------------------

    # A separate database session is necessary because
    # execute_agent_with_persistence() commits multiple
    # times during agent execution.

    lock_db = SessionLocal()

    try:

        lock_acquired = lock_db.execute(
            text(
                "SELECT pg_try_advisory_xact_lock("
                ":lock_namespace, :research_id)"
            ),
            {
                "lock_namespace": EXECUTION_LOCK_NAMESPACE,
                "research_id": research_id,
            },
        ).scalar()

        if not lock_acquired:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Another agent or Supervisor workflow "
                    "is already running for this research."
                ),
            )

        # -------------------------------------------------
        # COLLECT STOCK DATA
        # -------------------------------------------------

        try:

            stock_data = collect_stock_data(
                ticker=research_task.ticker,
                market=research_task.market,
                period=research_task.analysis_period,
            )

            if not isinstance(stock_data, dict) or not stock_data:

                raise ValueError(
                    "Stock data collection returned no usable data."
                )

        except ValueError as error:

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(error),
            ) from error

        except Exception as error:

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to collect stock market data.",
            ) from error

        # -------------------------------------------------
        # PREPARE AGENT STATE
        # -------------------------------------------------

        agent_state = {

            "research_id": research_id,
            "user_id": current_user.id,

            "company_name": research_task.company_name,
            "ticker": research_task.ticker,
            "market": research_task.market,
            "analysis_period": research_task.analysis_period,

            "execution_mode": "independent",
            "selected_agent": agent_name,

            "stock_data": stock_data,

            "historical_data": stock_data.get(
                "historical_data",
                [],
            ),

            "agent_statuses": {},
            "agent_errors": {},
            "retry_counts": {},
        }

        # -------------------------------------------------
        # EXECUTE AND PERSIST AGENT
        # -------------------------------------------------

        try:

            result = execute_agent_with_persistence(
                db=db,
                research_id=research_id,
                user_id=current_user.id,
                agent_name=agent_name,
                agent_function=agent_function,
                agent_state=agent_state,
            )

        except ValueError as error:

            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(error),
            ) from error

        except Exception as error:

            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to execute the specialist agent.",
            ) from error

        # -------------------------------------------------
        # RETURN AGENT RESPONSE
        # -------------------------------------------------

        return {
            "agent_task_id": result["agent_task_id"],
            "research_id": research_id,

            "company_name": research_task.company_name,
            "ticker": research_task.ticker,
            "market": research_task.market,

            "agent_name": agent_name,
            "status": result["status"],

            "result": result["result"],
            "error": result["error"],

            "retry_count": result["retry_count"],
        }

    finally:

        # Releases the transaction-level advisory lock.
        # This runs on success, failure, and HTTP errors.

        lock_db.rollback()
        lock_db.close()


# =====================================================
# 2. EXECUTE COMPLETE SUPERVISOR WORKFLOW
# =====================================================

@router.post(
    "/{research_id}/supervisor",
    response_model=SupervisorExecutionResponse,
)
def execute_supervisor(
    research_id: int,
    request: SupervisorExecutionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):

    # -------------------------------------------------
    # VERIFY RESEARCH TASK OWNERSHIP
    # -------------------------------------------------

    research_task = db.query(ResearchTask).filter(
        ResearchTask.research_id == research_id,
        ResearchTask.user_id == current_user.id,
    ).first()

    if research_task is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )

    # -------------------------------------------------
    # VERIFY REQUEST DETAILS
    # -------------------------------------------------

    if (
        request.company_name.strip().lower()
        != research_task.company_name.strip().lower()
        or request.ticker.strip().upper()
        != research_task.ticker.strip().upper()
        or request.market.strip().upper()
        != research_task.market.strip().upper()
        or request.analysis_period.strip()
        != research_task.analysis_period.strip()
    ):

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Request details do not match "
                "the selected research task."
            ),
        )

    # -------------------------------------------------
    # ACQUIRE SHARED EXECUTION LOCK
    # -------------------------------------------------

    try:

        lock_acquired = db.execute(
            text(
                "SELECT pg_try_advisory_xact_lock("
                ":lock_namespace, :research_id)"
            ),
            {
                "lock_namespace": EXECUTION_LOCK_NAMESPACE,
                "research_id": research_id,
            },
        ).scalar()

        if not lock_acquired:

            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Another agent or Supervisor workflow "
                    "is already running for this research."
                ),
            )

        # Check whether an agent was already processing
        # before the shared lock was acquired.

        processing_task = db.query(AgentTask).filter(
            AgentTask.research_id == research_id,
            AgentTask.status == "Processing",
        ).first()

        if processing_task is not None:

            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"The {processing_task.agent_name} agent "
                    "is already processing this research."
                ),
            )

    except HTTPException:

        raise

    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Unable to acquire the research "
                "execution lock."
            ),
        ) from error

    # -------------------------------------------------
    # PREPARE SUPERVISOR REQUEST
    # -------------------------------------------------

    supervisor_request = {

        "research_id": research_id,
        "user_id": current_user.id,

        "company_name": research_task.company_name,
        "ticker": research_task.ticker,
        "market": research_task.market,
        "analysis_period": research_task.analysis_period,

        "execution_mode": "supervisor",
    }

    # -------------------------------------------------
    # EXECUTE SUPERVISOR
    # -------------------------------------------------

    try:

        result = run_supervisor(
            supervisor_request
        )

        if not isinstance(result, dict):

            raise ValueError(
                "Supervisor returned an invalid response."
            )

    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to execute the Supervisor workflow.",
        ) from error

    # -------------------------------------------------
    # RETRIEVE PERSISTED AGENT TASKS
    # -------------------------------------------------

    db.expire_all()

    agent_tasks = db.query(AgentTask).filter(
        AgentTask.research_id == research_id,
        AgentTask.agent_name.in_(SPECIALIST_AGENTS),
    ).all()

    task_lookup = {
        task.agent_name: task
        for task in agent_tasks
    }

    state_statuses = result.get(
        "agent_statuses",
        {},
    ) or {}

    state_errors = result.get(
        "agent_errors",
        {},
    ) or {}

    state_retry_counts = result.get(
        "retry_counts",
        {},
    ) or {}

    agent_results = []

    # -------------------------------------------------
    # BUILD SPECIALIST AGENT RESPONSES
    # -------------------------------------------------

    for agent_name in SPECIALIST_AGENTS:

        agent_task = task_lookup.get(agent_name)

        if agent_task is not None:

            agent_results.append(
                AgentResult(
                    agent_name=agent_name,
                    status=agent_task.status,
                    result=agent_task.result,
                    error=agent_task.error,
                    started_at=agent_task.started_at,
                    completed_at=agent_task.completed_at,
                    retry_count=agent_task.retry_count,
                )
            )

        else:

            agent_results.append(
                AgentResult(
                    agent_name=agent_name,
                    status=state_statuses.get(
                        agent_name,
                        "Skipped",
                    ),
                    result=None,
                    error=state_errors.get(agent_name),
                    retry_count=state_retry_counts.get(
                        agent_name,
                        0,
                    ),
                )
            )

    # -------------------------------------------------
    # BUILD SUPERVISOR RESPONSE
    # -------------------------------------------------

    overall_status = result.get(
        "overall_status",
        "Failed",
    )

    allowed_statuses = {
        "Pending",
        "Processing",
        "Completed",
        "Completed with warnings",
        "Failed",
        "Skipped",
    }

    if overall_status not in allowed_statuses:

        overall_status = "Failed"

    final_report = result.get("final_report")

    # -------------------------------------------------
    # VALIDATE FINAL REPORT
    # -------------------------------------------------

    if not isinstance(final_report, dict):

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Supervisor did not produce "
                "a valid final report."
            ),
        )

    # -------------------------------------------------
    # SAVE COMPLETE SUPERVISOR REPORT
    # -------------------------------------------------

    try:

        report_json = json.dumps(
            final_report,
            indent=4,
            allow_nan=False,
            default=str,
        )

        research_task.report_content = report_json

        # Preserve compatibility with existing
        # ResearchTask status values.

        if overall_status in {
            "Completed",
            "Completed with warnings",
        }:

            research_task.status = "Completed"

        else:

            research_task.status = "Failed"

        # This commit releases the shared advisory lock.

        db.commit()

        db.refresh(research_task)

    except Exception as error:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Supervisor completed, but the final "
                "research report could not be saved."
            ),
        ) from error

    # -------------------------------------------------
    # RETURN SUPERVISOR RESPONSE
    # -------------------------------------------------

    return SupervisorExecutionResponse(

        research_id=research_id,

        company_name=research_task.company_name,

        ticker=research_task.ticker,

        market=research_task.market,

        status=overall_status,

        agent_results=agent_results,

        conflicts=(
            result.get("conflicts")
            or final_report.get("conflicts", [])
        ),

        missing_information=(
            result.get("missing_information")
            or final_report.get("missing_information", [])
        ),

        final_report=final_report,

        error=result.get("error_message"),
    )


def run_supervisor_background(
    research_id: int,
    user_id: int,
):
    """
    Execute the Supervisor workflow in the background
    using an independent database session.
    """

    db = SessionLocal()

    try:

        # -------------------------------------------------
        # LOAD RESEARCH TASK
        # -------------------------------------------------

        research_task = db.query(ResearchTask).filter(
            ResearchTask.research_id == research_id,
            ResearchTask.user_id == user_id,
        ).first()

        if research_task is None:
            return

        # -------------------------------------------------
        # LOAD USER
        # -------------------------------------------------

        current_user = db.query(User).filter(
            User.id == user_id,
        ).first()

        if current_user is None:

            research_task.status = "Failed"
            db.commit()
            return

        # -------------------------------------------------
        # MARK RESEARCH AS PROCESSING
        # -------------------------------------------------

        research_task.status = "Processing"
        db.commit()

        # -------------------------------------------------
        # PREPARE SUPERVISOR REQUEST
        # -------------------------------------------------

        request = SupervisorExecutionRequest(
            company_name=research_task.company_name,
            ticker=research_task.ticker,
            market=research_task.market,
            analysis_period=research_task.analysis_period,
        )

        # -------------------------------------------------
        # REUSE EXISTING SUPERVISOR ENDPOINT LOGIC
        # -------------------------------------------------

        execute_supervisor(
            research_id=research_id,
            request=request,
            db=db,
            current_user=current_user,
        )

    except Exception as error:

        db.rollback()

        try:

            research_task = db.query(ResearchTask).filter(
                ResearchTask.research_id == research_id,
                ResearchTask.user_id == user_id,
            ).first()

            if research_task is not None:

                research_task.status = "Failed"
                db.commit()

        except Exception:

            db.rollback()

        print(
            f"Background Supervisor execution failed "
            f"for research {research_id}: {error}"
        )

    finally:

        db.close()

# =====================================================
# 3. GET AGENT EXECUTION HISTORY
# =====================================================

@router.get(
    "/{research_id}/history",
    response_model=list[AgentTaskHistoryResponse],
)
def get_agent_execution_history(
    research_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):

    # -------------------------------------------------
    # VERIFY RESEARCH TASK OWNERSHIP
    # -------------------------------------------------

    research_task = db.query(ResearchTask).filter(
        ResearchTask.research_id == research_id,
        ResearchTask.user_id == current_user.id,
    ).first()

    if research_task is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found.",
        )

    # -------------------------------------------------
    # RETRIEVE AGENT TASKS
    # -------------------------------------------------

    agent_tasks = db.query(AgentTask).filter(
        AgentTask.research_id == research_id,
    ).order_by(
        AgentTask.agent_task_id.asc()
    ).all()

    history = []

    # -------------------------------------------------
    # BUILD EXECUTION HISTORY
    # -------------------------------------------------

    for agent_task in agent_tasks:

        attempts = [
            AgentAttemptResponse(
                attempt_id=attempt.attempt_id,
                agent_task_id=attempt.agent_task_id,
                attempt_number=attempt.attempt_number,
                status=attempt.status,
                error=attempt.error,
                started_at=attempt.started_at,
                completed_at=attempt.completed_at,
            )
            for attempt in sorted(
                agent_task.attempts,
                key=lambda item: item.attempt_number,
            )
        ]

        history.append(
            AgentTaskHistoryResponse(
                agent_task_id=agent_task.agent_task_id,
                research_id=agent_task.research_id,
                agent_name=agent_task.agent_name,
                status=agent_task.status,
                result=agent_task.result,
                error=agent_task.error,
                retry_count=agent_task.retry_count,
                started_at=agent_task.started_at,
                completed_at=agent_task.completed_at,
                attempts=attempts,
            )
        )

    return history
