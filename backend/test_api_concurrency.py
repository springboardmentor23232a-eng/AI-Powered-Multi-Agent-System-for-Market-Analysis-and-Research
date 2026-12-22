
import getpass
import requests

from sqlalchemy import text

from database import SessionLocal
from models import ResearchTask
from routes.agents import EXECUTION_LOCK_NAMESPACE


BASE_URL = "http://127.0.0.1:8000"
USER_ID = 3


def login():
    print("\n========== LOGIN ==========")

    email = input("Enter your account email: ").strip()
    password = getpass.getpass("Enter your password: ")

    response = requests.post(
        f"{BASE_URL}/auth/login",
        json={
            "email": email,
            "password": password,
        },
        timeout=30,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Login failed: HTTP {response.status_code} "
            f"- {response.text}"
        )

    token = response.json()["access_token"]

    print("Login successful.")

    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def create_temporary_research():
    db = SessionLocal()

    try:
        research = ResearchTask(
            user_id=USER_ID,
            company_name="API Concurrency Test",
            ticker="LOCKTEST",
            market="NYQ",
            analysis_period="1y",
            status="Pending",
        )

        db.add(research)
        db.commit()
        db.refresh(research)

        research_id = research.research_id

        print("Temporary Research ID:", research_id)

        return research_id

    finally:
        db.close()


def acquire_test_lock(research_id):
    lock_db = SessionLocal()

    try:
        acquired = lock_db.execute(
            text(
                "SELECT pg_try_advisory_xact_lock("
                ":namespace, :research_id)"
            ),
            {
                "namespace": EXECUTION_LOCK_NAMESPACE,
                "research_id": research_id,
            },
        ).scalar()

        if not acquired:
            raise RuntimeError(
                "Could not acquire the temporary test lock."
            )

        print("Temporary PostgreSQL advisory lock acquired.")

        return lock_db

    except Exception:
        lock_db.rollback()
        lock_db.close()
        raise


def send_independent_request(research_id, headers):
    payload = {
        "company_name": "API Concurrency Test",
        "ticker": "LOCKTEST",
        "market": "NYQ",
        "analysis_period": "1y",
        "agent_name": "technical",
    }

    return requests.post(
        f"{BASE_URL}/agents/{research_id}/execute",
        json=payload,
        headers=headers,
        timeout=30,
    )


def send_supervisor_request(research_id, headers):
    payload = {
        "company_name": "API Concurrency Test",
        "ticker": "LOCKTEST",
        "market": "NYQ",
        "analysis_period": "1y",
    }

    return requests.post(
        f"{BASE_URL}/agents/{research_id}/supervisor",
        json=payload,
        headers=headers,
        timeout=30,
    )


def main():
    research_id = None
    lock_db = None

    results = []

    try:
        headers = login()

        research_id = create_temporary_research()

        # Hold the same PostgreSQL advisory lock used by both
        # execution endpoints.
        lock_db = acquire_test_lock(research_id)

        print("\n========== SCENARIO 1 ==========")
        print("Independent agent request while research is locked.")

        independent_response = send_independent_request(
            research_id,
            headers,
        )

        print(
            "Independent HTTP status:",
            independent_response.status_code,
        )

        print("Response:", independent_response.text)

        scenario_1_passed = (
            independent_response.status_code == 409
        )

        results.append(scenario_1_passed)

        print(
            "Scenario 1:",
            "PASS" if scenario_1_passed else "FAIL",
        )

        print("\n========== SCENARIO 2 ==========")
        print("Supervisor request while research is locked.")

        supervisor_response = send_supervisor_request(
            research_id,
            headers,
        )

        print(
            "Supervisor HTTP status:",
            supervisor_response.status_code,
        )

        print("Response:", supervisor_response.text)

        scenario_2_passed = (
            supervisor_response.status_code == 409
        )

        results.append(scenario_2_passed)

        print(
            "Scenario 2:",
            "PASS" if scenario_2_passed else "FAIL",
        )

        print("\n========== FINAL RESULTS ==========")

        print("Independent lock rejection:", scenario_1_passed)
        print("Supervisor lock rejection:", scenario_2_passed)

        print(
            "\nOVERALL RESULT:",
            "PASS" if all(results) else "FAIL",
        )

    except Exception as error:
        print("\nTEST ERROR:", type(error).__name__, str(error))

    finally:
        # Release the test lock before deleting temporary data.
        if lock_db is not None:
            lock_db.rollback()
            lock_db.close()
            print("\nTemporary advisory lock released.")

        if research_id is not None:
            db = SessionLocal()

            try:
                research = db.query(ResearchTask).filter(
                    ResearchTask.research_id == research_id,
                    ResearchTask.user_id == USER_ID,
                ).first()

                if research:
                    db.delete(research)
                    db.commit()

                print("Temporary research data cleaned up.")

            except Exception as error:
                db.rollback()
                print("Cleanup error:", str(error))

            finally:
                db.close()


if __name__ == "__main__":
    main()
