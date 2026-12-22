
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

db = SessionLocal()
research_id = None

try:

    print("\n========== FIRST RETRY SUCCESS TEST ==========\n")

    # 1. Verify test user.

    user = db.query(User).filter(
        User.id == USER_ID
    ).first()

    if user is None:
        raise RuntimeError("Test user does not exist.")

    # 2. Create temporary research.

    research = ResearchTask(
        user_id=USER_ID,
        company_name="First Retry Recovery Test",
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

    # 3. Fail once, then succeed.

    execution_counter = {"count": 0}

    def recovering_agent(state):

        execution_counter["count"] += 1

        attempt_number = execution_counter["count"]

        print(f"Executing attempt: {attempt_number}")

        if attempt_number == 1:
            raise RuntimeError(
                "Simulated first-attempt failure."
            )

        return {
            "message": "Recovered on first retry.",
            "success": True,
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

    # 5. Verify database records.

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

    # 6. Automated checks.

    checks = {

        "Execution returned Completed":
            result["status"] == "Completed",

        "AgentTask status is Completed":
            agent_task.status == "Completed",

        "Retry count equals 1":
            agent_task.retry_count == 1,

        "Exactly 2 attempts recorded":
            len(attempts) == 2,

        "First attempt failed":
            attempts[0].status == "Failed",

        "Second attempt completed":
            attempts[1].status == "Completed",

        "Agent executed exactly twice":
            execution_counter["count"] == 2,

        "Final attempt number equals 2":
            result["attempt_number"] == 2,

        "Final error cleared":
            agent_task.error is None,

        "Successful result persisted":
            agent_task.result == result["result"],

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

    # 7. Clean up temporary research.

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
