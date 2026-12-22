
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


def create_test_research():

    research = ResearchTask(
        user_id=USER_ID,
        company_name="Invalid Agent Result Test",
        ticker="TEST",
        market="NSI",
        analysis_period="1mo",
        status="Pending",
    )

    db.add(research)
    db.commit()
    db.refresh(research)

    return research


def run_invalid_result_test(research, invalid_result, test_name):

    print(f"\n---------- {test_name} ----------")

    execution_counter = {"count": 0}

    def invalid_agent(state):

        execution_counter["count"] += 1

        print(
            f"Executing attempt: {execution_counter['count']}"
        )

        return invalid_result

    result = execute_agent_with_persistence(
        db=db,
        research_id=research.research_id,
        user_id=USER_ID,
        agent_name="technical",
        agent_function=invalid_agent,
        agent_state={},
        max_retries=2,
    )

    agent_task = db.query(AgentTask).filter(
        AgentTask.research_id == research.research_id,
        AgentTask.agent_name == "technical",
    ).first()

    attempts = db.query(AgentTaskAttempt).filter(
        AgentTaskAttempt.agent_task_id
        == agent_task.agent_task_id
    ).order_by(
        AgentTaskAttempt.attempt_number
    ).all()

    checks = {

        "Execution returned Failed":
            result["status"] == "Failed",

        "AgentTask status is Failed":
            agent_task.status == "Failed",

        "Three attempts recorded":
            len(attempts) == 3,

        "All attempts failed":
            all(a.status == "Failed" for a in attempts),

        "Retry count equals 2":
            agent_task.retry_count == 2,

        "Agent executed three times":
            execution_counter["count"] == 3,

        "Final result is empty":
            agent_task.result is None,

        "Validation error recorded":
            "invalid result" in agent_task.error.lower(),

    }

    print("Final status:", agent_task.status)
    print("Retry count:", agent_task.retry_count)
    print("Attempts:", len(attempts))
    print("Final error:", agent_task.error)

    for description, passed in checks.items():

        print(
            f"{description}: "
            f"{'PASS' if passed else 'FAIL'}"
        )

    return all(checks.values())


try:

    print("\n========== INVALID AGENT RESULT TEST ==========")

    user = db.query(User).filter(
        User.id == USER_ID
    ).first()

    if user is None:
        raise RuntimeError("Test user does not exist.")

    # Test 1: None result.

    research_none = create_test_research()

    research_id = research_none.research_id

    none_passed = run_invalid_result_test(
        research=research_none,
        invalid_result=None,
        test_name="NONE RESULT TEST",
    )

    # Test 2: Empty dictionary.

    research_empty = create_test_research()

    empty_passed = run_invalid_result_test(
        research=research_empty,
        invalid_result={},
        test_name="EMPTY DICTIONARY TEST",
    )

    print("\n========== FINAL TEST RESULT ==========")

    if none_passed and empty_passed:
        print("RESULT: PASS")
    else:
        print("RESULT: FAIL")

finally:

    # Clean up both temporary research records.

    db.rollback()

    temporary_records = db.query(
        ResearchTask
    ).filter(
        ResearchTask.company_name == "Invalid Agent Result Test",
        ResearchTask.user_id == USER_ID,
    ).all()

    for record in temporary_records:
        db.delete(record)

    db.commit()

    print("\nTemporary research records cleaned up.")

    db.close()
