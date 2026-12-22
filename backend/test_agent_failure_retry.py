
from sqlalchemy.orm import Session

from database import SessionLocal
from models import (
    User,
    ResearchTask,
    AgentTask,
    AgentTaskAttempt,
)

from agents.execution_service import (
    execute_agent_with_persistence,
)


USER_ID = 3

db: Session = SessionLocal()

research_id = None

try:

    print("\n========== AGENT FAILURE AND RETRY TEST ==========\n")

    # 1. Verify test user exists.

    user = db.query(User).filter(
        User.id == USER_ID
    ).first()

    if user is None:
        raise RuntimeError(
            f"Test user {USER_ID} does not exist."
        )

    # 2. Create temporary research record.

    research = ResearchTask(
        user_id=USER_ID,
        company_name="Retry Failure Test",
        ticker="TEST",
        market="NSI",
        analysis_period="1mo",
        status="Pending",
    )

    db.add(research)
    db.commit()
    db.refresh(research)

    research_id = research.research_id

    print("Temporary Research ID:", research_id)

    # 3. Create an agent that always fails.

    execution_counter = {"count": 0}

    def deliberately_failing_agent(state):

        execution_counter["count"] += 1

        print(
            f"Executing simulated failure: "
            f"{execution_counter['count']}"
        )

        raise RuntimeError(
            "Simulated agent failure for retry testing."
        )

    # 4. Execute using the real persistence service.

    result = execute_agent_with_persistence(
        db=db,
        research_id=research_id,
        user_id=USER_ID,
        agent_name="technical",
        agent_function=deliberately_failing_agent,
        agent_state={},
        max_retries=2,
    )

    print("\nExecution result:")
    print(result)

    # 5. Read final database records.

    agent_task = db.query(AgentTask).filter(
        AgentTask.research_id == research_id,
        AgentTask.agent_name == "technical",
    ).first()

    if agent_task is None:
        raise RuntimeError("AgentTask record was not created.")

    attempts = db.query(AgentTaskAttempt).filter(
        AgentTaskAttempt.agent_task_id
        == agent_task.agent_task_id
    ).order_by(
        AgentTaskAttempt.attempt_number
    ).all()

    print("\n========== DATABASE VERIFICATION ==========")

    print("Agent status:", agent_task.status)
    print("Retry count:", agent_task.retry_count)
    print("Total attempts:", len(attempts))

    for attempt in attempts:
        print(
            f"Attempt {attempt.attempt_number}: "
            f"{attempt.status}"
        )

    # 6. Verify expected behaviour.

    checks = {
        "Agent execution returned Failed":
            result["status"] == "Failed",

        "AgentTask status is Failed":
            agent_task.status == "Failed",

        "Retry count equals 2":
            agent_task.retry_count == 2,

        "Exactly 3 attempts recorded":
            len(attempts) == 3,

        "All attempts marked Failed":
            all(a.status == "Failed" for a in attempts),

        "All attempts have error details":
            all(bool(a.error) for a in attempts),

        "AgentTask has final error":
            bool(agent_task.error),

        "AgentTask result is empty":
            agent_task.result is None,

        "Agent executed exactly 3 times":
            execution_counter["count"] == 3,
    }

    print("\n========== TEST RESULTS ==========")

    for description, passed in checks.items():
        print(
            f"{description}: "
            f"{'PASS' if passed else 'FAIL'}"
        )

    if all(checks.values()):
        print("\nRESULT: PASS")
    else:
        print("\nRESULT: FAIL")

finally:

    # 7. Remove only this temporary research record.

    if research_id is not None:

        db.rollback()

        temporary_research = db.query(
            ResearchTask
        ).filter(
            ResearchTask.research_id == research_id
        ).first()

        if temporary_research is not None:
            db.delete(temporary_research)
            db.commit()

        print("\nTemporary research cleaned up.")

    db.close()
