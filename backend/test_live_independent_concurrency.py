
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

token_data = login_response.json()
TOKEN = token_data.get("access_token")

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

db.close()

print("Temporary Research ID:", research_id)

# -------------------------------------------------
# 3. PREPARE IDENTICAL API REQUESTS
# -------------------------------------------------

payload = {
    "company_name": "Tata Consultancy Services",
    "ticker": "TCS.NS",
    "market": "NSI",
    "analysis_period": "1mo",
    "agent_name": "technical",
}

barrier = threading.Barrier(3)


def execute_request(request_number):

    barrier.wait()

    try:
        response = requests.post(
            f"{BASE_URL}/agents/{research_id}/execute",
            headers=HEADERS,
            json=payload,
            timeout=300,
        )

        return {
            "request": request_number,
            "status": response.status_code,
            "body": response.text[:1000],
        }

    except Exception as exc:
        return {
            "request": request_number,
            "error": str(exc),
        }


# -------------------------------------------------
# 4. START BOTH REQUESTS SIMULTANEOUSLY
# -------------------------------------------------

results = []

try:

    print("\nStarting two simultaneous API requests...")

    with ThreadPoolExecutor(max_workers=2) as executor:

        futures = [
            executor.submit(execute_request, 1),
            executor.submit(execute_request, 2),
        ]

        # Release both workers together.
        barrier.wait()

        for future in futures:
            results.append(future.result())

    print("\n========== API RESPONSES ==========")

    for result in results:
        print(result)

    # -------------------------------------------------
    # 5. VERIFY DATABASE EXECUTION RECORDS
    # -------------------------------------------------

    check_db = SessionLocal()

    agent_task = check_db.query(AgentTask).filter(
        AgentTask.research_id == research_id,
        AgentTask.agent_name == "technical",
    ).first()

    attempt_count = 0

    if agent_task:
        attempt_count = check_db.query(
            AgentTaskAttempt
        ).filter(
            AgentTaskAttempt.agent_task_id
            == agent_task.agent_task_id
        ).count()

    print("\n========== DATABASE VERIFICATION ==========")

    print(
        "Agent task count:",
        1 if agent_task else 0,
    )

    print("Agent status:", agent_task.status if agent_task else None)
    print("Recorded attempts:", attempt_count)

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
        and agent_task is not None
        and attempt_count == 1
    ):
        print("RESULT: PASS")
        print("Only one execution was accepted.")
        print("The competing request was rejected.")
        print("Exactly one execution attempt was recorded.")
    else:
        print("RESULT: INCONCLUSIVE / REVIEW REQUIRED")
        print("Inspect the API responses and database records.")

    check_db.close()

finally:

    # -------------------------------------------------
    # 6. CLEANUP TEMPORARY RESEARCH
    # -------------------------------------------------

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
