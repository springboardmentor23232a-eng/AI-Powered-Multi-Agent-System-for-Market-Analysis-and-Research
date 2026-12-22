
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Callable

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import (
    ResearchTask,
    AgentTask,
    AgentTaskAttempt,
)


# Maximum number of retries after the initial attempt.
# Total executions = 1 initial attempt + 2 retries.
MAX_RETRIES = 2


VALID_AGENTS = {
    "technical",
    "fundamental",
    "news",
    "risk",
}


def get_current_time():
    return datetime.now(timezone.utc)


def validate_agent_name(agent_name: str):
    if agent_name not in VALID_AGENTS:
        raise ValueError(
            f"Unsupported agent: {agent_name}"
        )


def get_or_create_agent_task(
    db: Session,
    research_task: ResearchTask,
    agent_name: str,
) -> AgentTask:

    validate_agent_name(agent_name)

    agent_task = db.query(AgentTask).filter(
        AgentTask.research_id == research_task.research_id,
        AgentTask.agent_name == agent_name,
    ).first()

    if agent_task is None:

        agent_task = AgentTask(
            research_id=research_task.research_id,
            agent_name=agent_name,
            status="Pending",
            retry_count=0,
        )

        db.add(agent_task)
        db.flush()

    return agent_task


def execute_agent_with_persistence(
    db: Session,
    research_id: int,
    user_id: int,
    agent_name: str,
    agent_function: Callable,
    agent_state: dict[str, Any],
    max_retries: int = MAX_RETRIES,
) -> dict[str, Any]:

    # -------------------------------------------------
    # 1. VALIDATE INPUT
    # -------------------------------------------------

    validate_agent_name(agent_name)

    if max_retries < 0:
        raise ValueError(
            "max_retries cannot be negative."
        )

    if not callable(agent_function):
        raise ValueError(
            "agent_function must be callable."
        )

    if not isinstance(agent_state, dict):
        raise ValueError(
            "agent_state must be a dictionary."
        )

    # -------------------------------------------------
    # 2. VERIFY OWNERSHIP AND LOCK RESEARCH TASK
    # -------------------------------------------------

    research_task = db.execute(
        select(ResearchTask).where(
            ResearchTask.research_id == research_id,
            ResearchTask.user_id == user_id,
        ).with_for_update()
    ).scalar_one_or_none()

    if research_task is None:
        db.rollback()

        raise ValueError(
            "Research task not found or access denied."
        )

    # -------------------------------------------------
    # 3. GET OR CREATE AGENT TASK
    # -------------------------------------------------

    agent_task = get_or_create_agent_task(
        db=db,
        research_task=research_task,
        agent_name=agent_name,
    )

    if agent_task.status == "Processing":

        db.rollback()

        raise ValueError(
            "This agent is already processing."
        )

    agent_task_id = agent_task.agent_task_id

    # -------------------------------------------------
    # 4. DETERMINE NEXT ATTEMPT NUMBER
    # -------------------------------------------------

    previous_attempt = db.query(
        AgentTaskAttempt
    ).filter(
        AgentTaskAttempt.agent_task_id == agent_task_id
    ).order_by(
        AgentTaskAttempt.attempt_number.desc()
    ).first()

    first_attempt_number = (
        previous_attempt.attempt_number + 1
        if previous_attempt
        else 1
    )

    # -------------------------------------------------
    # 5. INITIALIZE AGENT TASK
    # -------------------------------------------------

    agent_task.status = "Processing"
    agent_task.result = None
    agent_task.error = None
    agent_task.retry_count = 0
    agent_task.started_at = get_current_time()
    agent_task.completed_at = None

    # Commit releases the ResearchTask row lock.
    # A second request will now see Processing.
    db.commit()

    # -------------------------------------------------
    # 6. EXECUTE WITH BOUNDED RETRIES AND TIMING
    # -------------------------------------------------

    final_error = None

    attempt_durations_sec: list[float] = []
    total_duration_sec = 0.0

    total_attempts = max_retries + 1

    for attempt_index in range(total_attempts):

        attempt_number = (
            first_attempt_number + attempt_index
        )

        attempt = AgentTaskAttempt(
            agent_task_id=agent_task_id,
            attempt_number=attempt_number,
            status="Processing",
            started_at=get_current_time(),
        )

        db.add(attempt)
        db.commit()

        # Measure agent execution and result validation.
        attempt_start_time = perf_counter()

        try:

            # -----------------------------------------
            # A. EXECUTE AGENT
            # -----------------------------------------

            result = agent_function(
                dict(agent_state)
            )

            # -----------------------------------------
            # B. VALIDATE AGENT RESULT
            # -----------------------------------------

            if not isinstance(result, dict) or not result:
                raise ValueError(
                    f"{agent_name} Agent returned an invalid result."
                )

            # -----------------------------------------
            # C. CONVERT RESULT TO JSON
            # -----------------------------------------

            encoded_result = jsonable_encoder(
                result
            )

            if not isinstance(encoded_result, dict):
                raise ValueError(
                    "Agent result could not be converted "
                    "into a JSON object."
                )

        except Exception as error:

            # -----------------------------------------
            # D. HANDLE EXECUTION FAILURE
            # -----------------------------------------

            attempt_duration = (
                perf_counter() - attempt_start_time
            )

            attempt_duration = round(
                attempt_duration, 4
            )

            attempt_durations_sec.append(
                attempt_duration
            )

            total_duration_sec += attempt_duration

            final_error = (
                f"{type(error).__name__}: {str(error)}"
            )

            attempt.status = "Failed"
            attempt.error = final_error
            attempt.completed_at = get_current_time()

            is_last_attempt = (
                attempt_index == total_attempts - 1
            )

            if is_last_attempt:

                agent_task.status = "Failed"
                agent_task.result = None
                agent_task.error = final_error
                agent_task.retry_count = max_retries
                agent_task.completed_at = get_current_time()

            else:

                agent_task.status = "Processing"
                agent_task.error = final_error
                agent_task.retry_count = attempt_index + 1

            db.commit()

            continue

        # -------------------------------------------------
        # 7. SAVE SUCCESSFUL EXECUTION
        # -------------------------------------------------

        attempt_duration = (
            perf_counter() - attempt_start_time
        )

        attempt_duration = round(
            attempt_duration, 4
        )

        attempt_durations_sec.append(
            attempt_duration
        )

        total_duration_sec += attempt_duration

        attempt.status = "Completed"
        attempt.error = None
        attempt.completed_at = get_current_time()

        agent_task.status = "Completed"
        agent_task.result = encoded_result
        agent_task.error = None
        agent_task.retry_count = attempt_index
        agent_task.completed_at = get_current_time()

        db.commit()
        db.refresh(agent_task)

        return {
            "agent_task_id": agent_task.agent_task_id,
            "research_id": research_id,
            "agent_name": agent_name,
            "status": "Completed",
            "result": encoded_result,
            "error": None,
            "retry_count": attempt_index,
            "attempt_number": attempt_number,

            # Execution timing
            "duration_sec": round(
                total_duration_sec, 4
            ),
            "attempt_durations_sec": attempt_durations_sec,
        }

    # -------------------------------------------------
    # 8. FINAL FAILURE RESPONSE
    # -------------------------------------------------

    db.refresh(agent_task)

    return {
        "agent_task_id": agent_task.agent_task_id,
        "research_id": research_id,
        "agent_name": agent_name,
        "status": "Failed",
        "result": None,
        "error": final_error,
        "retry_count": max_retries,
        "attempt_number": first_attempt_number + max_retries,

        # Execution timing, including failed attempts
        "duration_sec": round(
            total_duration_sec, 4
        ),
        "attempt_durations_sec": attempt_durations_sec,
    }
