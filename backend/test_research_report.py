
import json

from database import SessionLocal
from models import ResearchTask


db = SessionLocal()

try:

    task = (
        db.query(ResearchTask)
        .order_by(ResearchTask.research_id.desc())
        .first()
    )

    if not task:

        print("No research task found.")

    else:

        print("Research ID:", task.research_id)
        print("Ticker:", task.ticker)
        print("Status:", task.status)

        if not task.report_content:

            print("Report content is empty.")

        else:

            report = json.loads(task.report_content)

            print("\nREPORT SECTION CHECK")

            for section in [
                "technical_analysis",
                "technical_analysis_data",
                "fundamental_analysis",
                "peer_comparison",
                "news_sentiment_analysis",
                "prediction_analysis",
                "risk_analysis"
            ]:

                print(
                    section,
                    ":",
                    "FOUND" if section in report else "MISSING"
                )

            prediction = report.get(
                "prediction_analysis", {}
            )

            risk = report.get(
                "risk_analysis", {}
            )

            print("\nPREDICTION STATUS:")
            print(
                prediction.get(
                    "analysis_available",
                    "Not available"
                )
            )

            print("\nRISK ANALYSIS STATUS:")
            print(
                risk.get("analysis_status")
            )

            print(
                "Risk Analysis Available:",
                risk.get("risk_analysis_available")
            )

            print(
                "Risk Component Summary:",
                risk.get("summary", {})
            )

finally:

    db.close()
