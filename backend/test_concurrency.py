
import threading
import time

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt
from agents.execution_service import execute_agent_with_persistence


# Shared test state
started_event = threading.Event()
release_event = threading.Event()

results = []
errors = []

research_id = None
user_id = 3


def slow_test_agent(state):
    """Simulates an agent that takes time to execute."""

    started_event.set()

    # Keep the first execution running.
    if not release_event.wait(timeout=15):
        raise TimeoutError("Test agent timed out.")

    return {
        "test": True,
        "message": "Concurrency test successful"
    }


def run_execution():
    db = SessionLocal()

    try:
        result = execute_agent_with_persistence(
            db=db,
            research_id=research_id,
            user_id=user_id,
            agent_name="technical",
            agent_function=slow_test_agent,
            agent_state={}
        )

        results.append(result)

    except Exception as error:
        errors.append(
            f"{type(error).__name__}: {error}"
        )

    finally:
        db.close()


def main():

    global research_id

    db = SessionLocal()

    try:
        # -----------------------------------------
        # 1. CREATE TEMPORARY RESEARCH
        # -----------------------------------------

        research = ResearchTask(
            user_id=user_id,
            company_name="Concurrency Test",
            ticker="CONCURRENCY_TEST",
            market="NYQ",
            analysis_period="1y",
            status="Pending"
        )

        db.add(research)
        db.commit()
        db.refresh(research)

        research_id = research.research_id

        print("Temporary Research ID:", research_id)

    finally:
        db.close()

    first_thread = threading.Thread(
        target=run_execution
    )

    second_thread = threading.Thread(
        target=run_execution
    )

    try:
        # -----------------------------------------
        # 2. START FIRST EXECUTION
        # -----------------------------------------

        print("\nStarting first execution...")

        first_thread.start()

        if not started_event.wait(timeout=10):
            raise RuntimeError(
                "First execution did not start."
            )

        print("First execution is running.")

        # -----------------------------------------
        # 3. START SECOND EXECUTION
        # -----------------------------------------

        print("\nStarting second execution...")

        second_thread.start()

        # Wait for the second request to finish.
        second_thread.join(timeout=10)

        if second_thread.is_alive():
            raise RuntimeError(
                "Second execution did not finish in time."
            )

        print("Second execution finished.")

    finally:
        # Allow first execution to finish.
        release_event.set()

        first_thread.join(timeout=20)
        second_thread.join(timeout=20)

    # ---------------------------------------------
    # 4. CHECK RESULTS
    # ---------------------------------------------

    print("\n========== TEST RESULTS ==========")

    print("Successful executions:", len(results))

    for error in errors:
        print("Rejected execution:", error)

    passed = (
        len(results) == 1
        and len(errors) == 1
        and "already processing" in errors[0].lower()
    )

    db = SessionLocal()

    try:
        agent_task = db.query(AgentTask).filter(
            AgentTask.research_id == research_id,
            AgentTask.agent_name == "technical"
        ).first()

        attempt_count = 0

        if agent_task:
            attempt_count = db.query(
                AgentTaskAttempt
            ).filter(
                AgentTaskAttempt.agent_task_id
                == agent_task.agent_task_id
            ).count()

        print("Agent task status:",
              agent_task.status if agent_task else None)

        print("Recorded attempts:", attempt_count)

        passed = passed and (
            agent_task is not None
            and agent_task.status == "Completed"
            and attempt_count == 1
        )

        print(
            "\nRESULT:",
            "PASS" if passed else "FAIL"
        )

    finally:
        # -----------------------------------------
        # 5. CLEAN UP TEMPORARY DATA
        # -----------------------------------------

        db.query(ResearchTask).filter(
            ResearchTask.research_id == research_id
        ).delete(synchronize_session=False)

        db.commit()
        db.close()

        print("Temporary research data cleaned up.")


if __name__ == "__main__":
    main()
