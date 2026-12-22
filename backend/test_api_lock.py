
import getpass
import requests

from sqlalchemy import text

from database import SessionLocal
from models import ResearchTask
from routes.agents import EXECUTION_LOCK_NAMESPACE

BASE_URL = "http://127.0.0.1:8000"
USER_ID = 3


def main():
    db = SessionLocal()
    research_id = None

    try:
        email = input("Email: ").strip()
        password = getpass.getpass("Password: ")

        login = requests.post(
            f"{BASE_URL}/auth/login",
            json={"email": email, "password": password},
            timeout=30,
        )
        login.raise_for_status()

        headers = {
            "Authorization": f"Bearer {login.json()['access_token']}"
        }

        research = ResearchTask(
            user_id=USER_ID,
            company_name="API Lock Test",
            ticker="LOCKTEST",
            market="NYQ",
            analysis_period="1y",
            status="Pending",
        )

        db.add(research)
        db.commit()
        db.refresh(research)

        research_id = research.research_id

        print("Temporary research ID:", research_id)

        acquired = db.execute(
            text(
                "SELECT pg_try_advisory_xact_lock("
                ":namespace, :research_id)"
            ),
            {
                "namespace": EXECUTION_LOCK_NAMESPACE,
                "research_id": research_id,
            },
        ).scalar()

        print("Test lock acquired:", acquired)

        if not acquired:
            raise RuntimeError("Could not acquire test lock.")

        payload = {
            "company_name": "API Lock Test",
            "ticker": "LOCKTEST",
            "market": "NYQ",
            "analysis_period": "1y",
            "agent_name": "technical",
        }

        response = requests.post(
            f"{BASE_URL}/agents/{research_id}/execute",
            json=payload,
            headers=headers,
            timeout=30,
        )

        print("API HTTP status:", response.status_code)
        print("API response:", response.text[:1000])

        if response.status_code == 409:
            print("RESULT: PASS")
        else:
            print("RESULT: FAIL")

    finally:
        db.rollback()

        if research_id is not None:
            research = db.query(ResearchTask).filter(
                ResearchTask.research_id == research_id,
                ResearchTask.user_id == USER_ID,
            ).first()

            if research:
                db.delete(research)
                db.commit()

            print("Temporary research cleaned up.")

        db.close()


if __name__ == "__main__":
    main()
