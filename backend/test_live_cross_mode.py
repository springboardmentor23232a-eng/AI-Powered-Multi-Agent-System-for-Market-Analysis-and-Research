
import getpass
import threading
import time
import requests

from sqlalchemy import text

from database import SessionLocal
from models import ResearchTask, AgentTask


BASE_URL = "http://127.0.0.1:8000"
USER_ID = 3

# Must match routes/agents.py
LOCK_NAMESPACE = 71001

COMPANY = "Tata Consultancy Services"
TICKER = "TCS.NS"
MARKET = "NSI"
PERIOD = "1mo"


def login():
    email = input("Account email: ").strip()
    password = getpass.getpass("Account password: ")

    response = requests.post(
        f"{BASE_URL}/auth/login",
        json={"email": email, "password": password},
        timeout=30,
    )

    response.raise_for_status()

    token = response.json()["access_token"]

    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def create_research():
    db = SessionLocal()

    try:
        research = ResearchTask(
            user_id=USER_ID,
            company_name=COMPANY,
            ticker=TICKER,
            market=MARKET,
            analysis_period=PERIOD,
            status="Pending",
        )

        db.add(research)
        db.commit()
        db.refresh(research)

        return research.research_id

    finally:
        db.close()


def run_independent_agent(research_id, headers, result):
    try:
        response = requests.post(
            f"{BASE_URL}/agents/{research_id}/execute",
            json={
                "company_name": COMPANY,
                "ticker": TICKER,
                "market": MARKET,
                "analysis_period": PERIOD,
                "agent_name": "technical",
            },
            headers=headers,
            timeout=600,
        )

        result["response"] = response

    except Exception as error:
        result["error"] = str(error)


def wait_for_processing(research_id, worker_result):
    deadline = time.time() + 120

    while time.time() < deadline:

        if not worker.is_alive():
            return False

        db = SessionLocal()

        try:
            task = db.query(AgentTask).filter(
                AgentTask.research_id == research_id,
                AgentTask.agent_name == "technical",
                AgentTask.status == "Processing",
            ).first()

            if task is not None:
                return True

        finally:
            db.close()

        time.sleep(0.1)

    return False


def main():
    research_id = None
    worker_result = {}

    try:
        print("\n========== LOGIN ==========")
        headers = login()
        print("Login successful.")

        research_id = create_research()
        print("Temporary Research ID:", research_id)

        print("\n========== SCENARIO 1 ==========")
        print("Starting independent technical agent...")

        global worker

        worker = threading.Thread(
            target=run_independent_agent,
            args=(research_id, headers, worker_result),
            daemon=True,
        )

        worker.start()

        processing = wait_for_processing(
            research_id,
            worker_result,
        )

        if not processing:
            print(
                "INCONCLUSIVE: Agent did not remain in "
                "Processing long enough to test."
            )
            return

        print("Independent agent is Processing.")

        print("\nSending Supervisor request...")

        supervisor_response = requests.post(
            f"{BASE_URL}/agents/{research_id}/supervisor",
            json={
                "company_name": COMPANY,
                "ticker": TICKER,
                "market": MARKET,
                "analysis_period": PERIOD,
            },
            headers=headers,
            timeout=60,
        )

        print(
            "Supervisor HTTP status:",
            supervisor_response.status_code,
        )
        print("Response:", supervisor_response.text)

        passed = supervisor_response.status_code == 409

        print(
            "\nSCENARIO 1:",
            "PASS" if passed else "FAIL",
        )

        worker.join(timeout=620)

        if "response" in worker_result:
            print(
                "\nIndependent agent HTTP status:",
                worker_result["response"].status_code,
            )
        elif "error" in worker_result:
            print("\nIndependent agent error:", worker_result["error"])

    except Exception as error:
        print("\nTEST ERROR:", type(error).__name__, str(error))

    finally:
        if research_id is not None:

            if "worker" in globals() and worker.is_alive():
                worker.join(timeout=620)

            db = SessionLocal()

            try:
                research = db.query(ResearchTask).filter(
                    ResearchTask.research_id == research_id,
                    ResearchTask.user_id == USER_ID,
                ).first()

                if research:
                    db.delete(research)
                    db.commit()

                print("\nTemporary research data cleaned up.")

            except Exception as error:
                db.rollback()
                print("Cleanup error:", str(error))

            finally:
                db.close()


if __name__ == "__main__":
    main()
