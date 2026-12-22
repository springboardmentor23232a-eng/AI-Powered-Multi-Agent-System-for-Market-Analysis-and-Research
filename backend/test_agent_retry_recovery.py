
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

    print("\n========== AGENT RETRY RECOVERY TEST ==========\n")

    # 1. Verify test user.

    user = db.query(User).filter(
        User.id == USER_ID
    ).first()

    if user is None:
        raise RuntimeError("Test user does not exist.")

    # 2. Create temporary research.

    research = ResearchTask(
        user_id=USER_ID,
        company_name="Retry Recovery Test",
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

    # 3. Simulate two failures followed by success.

    execution_counter = {"count": 0}

    def recovering_agent(state):

        execution_counter["count"] += 1

        current_attempt = execution_counter["count"]

        print(f"Executing attempt: {current_attempt}")

        if current_attempt <= 2:
            raise RuntimeError(
                f"Simulated failure on attempt {current_attempt}."
            )

        return {
            "message": "Agent recovered successfully.",
            "analysis": {
                "trend": "Positive",
                "confidence": 0.85,
            },
        }

    # 4. Execute using the real persistence service.

    result = execute_agent_with_persistence(
        db=db,
        research_id=research_id,
        user_id=USER_ID,
        agent_name="technical",
        agent_function=recovering_agent,
        agent_state={},
        max_retries=2,
    )

    print("\nExecution result:")
    print(result)

    # 5. Verify persisted database records.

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
    print("Final error:", agent_task.error)
    print("Persisted result:", agent_task.result)

    for attempt in attempts:
        print(
            f"Attempt {attempt.attempt_number}: "
            f"{attempt.status} | Error: {attempt.error}"
        )

    # 6. Automated assertions.

    checks = {

        "Execution returned Completed":
            result["status"] == "Completed",

        "AgentTask status is Completed":
            agent_task.status == "Completed",

        "Retry count equals 2":
            agent_task.retry_count == 2,

        "Exactly 3 attempts recorded":
            len(attempts) == 3,

        "First attempt failed":
            attempts[0].status == "Failed",

        "Second attempt failed":
            attempts[1].status == "Failed",

        "Third attempt completed":
            attempts[2].status == "Completed",

        "Final error cleared":
            agent_task.error is None,

        "Successful result persisted":
            agent_task.result == result["result"],

        "Agent executed exactly 3 times":
            execution_counter["count"] == 3,

        "Final attempt number is 3":
            result["attempt_number"] == 3,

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

    # 7. Delete only the temporary research record.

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
