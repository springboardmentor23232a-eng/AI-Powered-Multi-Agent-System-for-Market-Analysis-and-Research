
import getpass
import threading
from concurrent.futures import ThreadPoolExecutor

import requests
from sqlalchemy.orm import Session

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt


BASE_URL = "http://127.0.0.1:8000"
USER_ID = 3

EMAIL = input("Email: ").strip()
PASSWORD = getpass.getpass("Password: ")

research_id = None


# -------------------------------------------------
# 1. LOGIN
# -------------------------------------------------

login_response = requests.post(
    f"{BASE_URL}/auth/login",
    json={
        "email": EMAIL,
        "password": PASSWORD,
    },
    timeout=30,
)

if login_response.status_code != 200:
    raise RuntimeError(
        f"Login failed: {login_response.status_code} "
        f"{login_response.text}"
    )

TOKEN = login_response.json().get("access_token")

if not TOKEN:
    raise RuntimeError("Access token was not returned.")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json",
}

print("\nLogin successful.")


# -------------------------------------------------
# 2. CREATE TEMPORARY RESEARCH
# -------------------------------------------------

db: Session = SessionLocal()

try:
    research = ResearchTask(
        user_id=USER_ID,
        company_name="Tata Consultancy Services",
        ticker="TCS.NS",
        market="NSI",
        analysis_period="1mo",
        status="Pending",
    )

    db.add(research)
    db.commit()
    db.refresh(research)

    research_id = research.research_id

finally:
    db.close()

print("Temporary Research ID:", research_id)


# -------------------------------------------------
# 3. PREPARE SUPERVISOR REQUEST
# -------------------------------------------------

payload = {
    "company_name": "Tata Consultancy Services",
    "ticker": "TCS.NS",
    "market": "NSI",
    "analysis_period": "1mo",
}

barrier = threading.Barrier(3)


def execute_supervisor(request_number):

    try:
        barrier.wait(timeout=30)

        response = requests.post(
            f"{BASE_URL}/agents/{research_id}/supervisor",
            headers=HEADERS,
            json=payload,
            timeout=600,
        )

        return {
            "request": request_number,
            "status": response.status_code,
            "body": response.text[:1200],
        }

    except Exception as exc:
        return {
            "request": request_number,
            "error": str(exc),
        }


# -------------------------------------------------
# 4. SEND TWO SIMULTANEOUS REQUESTS
# -------------------------------------------------

results = []

try:

    print("\nStarting two simultaneous Supervisor requests...")

    with ThreadPoolExecutor(max_workers=2) as executor:

        futures = [
            executor.submit(execute_supervisor, 1),
            executor.submit(execute_supervisor, 2),
        ]

        # Release both requests together.
        barrier.wait(timeout=30)

        for future in futures:
            results.append(future.result())

    print("\n========== API RESPONSES ==========")

    for result in results:
        print(result)


    # -------------------------------------------------
    # 5. VERIFY DATABASE RECORDS
    # -------------------------------------------------

    check_db = SessionLocal()

    try:

        agent_tasks = check_db.query(
            AgentTask
        ).filter(
            AgentTask.research_id == research_id
        ).all()

        total_attempts = 0

        print("\n========== DATABASE VERIFICATION ==========")

        print("Agent task count:", len(agent_tasks))

        for task in agent_tasks:

            task_attempts = check_db.query(
                AgentTaskAttempt
            ).filter(
                AgentTaskAttempt.agent_task_id
                == task.agent_task_id
            ).count()

            total_attempts += task_attempts

            print(
                task.agent_name,
                "Status:", task.status,
                "Attempts:", task_attempts,
            )

        print("Total recorded attempts:", total_attempts)

    finally:
        check_db.close()


    # -------------------------------------------------
    # 6. RESULT
    # -------------------------------------------------

    successful = sum(
        1 for result in results
        if result.get("status") == 200
    )

    rejected = sum(
        1 for result in results
        if result.get("status") == 409
    )

    print("\n========== TEST RESULT ==========")

    if (
        successful == 1
        and rejected == 1
        and len(agent_tasks) > 0
        and total_attempts > 0
    ):
        print("RESULT: PASS")
        print("Only one Supervisor request was accepted.")
        print("The competing Supervisor request was rejected.")

    else:
        print("RESULT: INCONCLUSIVE / REVIEW REQUIRED")
        print("Inspect the API responses and database records.")


finally:

    # -------------------------------------------------
    # 7. CLEANUP TEMPORARY RESEARCH
    # -------------------------------------------------

    if research_id is not None:

        cleanup_db = SessionLocal()

        try:

            temporary_research = cleanup_db.query(
                ResearchTask
            ).filter(
                ResearchTask.research_id == research_id
            ).first()

            if temporary_research:
                cleanup_db.delete(temporary_research)
                cleanup_db.commit()

            print("\nTemporary research cleaned up.")

        except Exception:
            cleanup_db.rollback()
            raise

        finally:
            cleanup_db.close()
