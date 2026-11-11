"""Seed database for UI demonstration by running the real LangGraph multi-agent pipeline with DATA_PROVIDER=synthetic.

Strictly dev-only; production config refuses this script.
Every claim in the database is verified by the real Verifier Agent.
"""
import getpass
import os
import sys
from datetime import datetime, timezone

# Ensure dev environment and synthetic provider
os.environ["DATA_PROVIDER"] = "synthetic"
os.environ["NEWS_PROVIDER"] = "synthetic"
os.environ.setdefault("DATABASE_URL", f"postgresql+psycopg2://{getpass.getuser()}@/veritas_test?host=/tmp&port=5433")

sys.path.insert(0, os.path.abspath("backend"))

from app.core.config import settings

if settings.is_production:
    raise RuntimeError("seed_demo_real_pipeline cannot run in production!")

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.evaluation.synthetic import SyntheticMarket, SyntheticNews
from app.graph.workflow import Deps
from app.models import (
    AgentResult,
    Claim,
    Contradiction,
    MarketSnapshot,
    ResearchReport,
    ResearchTask,
    SavedStock,
    SourceDocument,
    User,
)
from app.services.llm import TemplateLLM
from app.services.research import execute_task


def seed():
    print("--- Running Demo Seeder with Real Pipeline (DATA_PROVIDER=synthetic) ---")
    market = SyntheticMarket()
    news = SyntheticNews()
    llm = TemplateLLM()

    with SessionLocal() as db:
        # 1. User
        user = db.query(User).filter_by(email="analyst@example.com").first()
        if not user:
            user = User(
                email="analyst@example.com",
                full_name="Chandu M",
                password_hash=hash_password("password123"),
                preferences={"market": "NSE", "analysis_period": "2y"},
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            user.full_name = "Chandu M"
            user.preferences = {"market": "NSE", "analysis_period": "2y"}
            db.commit()

        # 2. Watchlist
        for ticker in ["TCS", "INFY", "RELIANCE"]:
            if not db.query(SavedStock).filter_by(user_id=user.user_id, ticker=ticker).first():
                db.add(SavedStock(user_id=user.user_id, ticker=ticker))
        db.commit()

        # 3. Market snapshots generated from SyntheticMarket for indices and stocks
        now = datetime.now(timezone.utc)

        def upsert_synthetic_prices(symbol: str, period: str = "2y"):
            df = market.get_ohlcv(symbol, period)
            rows = [
                {
                    "date": str(r["date"].date()) if hasattr(r["date"], "date") else str(r["date"]),
                    "open": float(r["open"]),
                    "high": float(r["high"]),
                    "low": float(r["low"]),
                    "close": float(r["close"]),
                    "volume": int(r["volume"]),
                }
                for _, r in df.iterrows()
            ]
            snap = db.query(MarketSnapshot).filter_by(symbol=symbol, kind="prices", period=period).first()
            if snap:
                snap.payload = {"rows": rows}
                snap.retrieved_at = now
            else:
                db.add(MarketSnapshot(
                    symbol=symbol,
                    kind="prices",
                    period=period,
                    provider="synthetic",
                    payload={"rows": rows},
                    content_hash=f"synthetic_{symbol}_prices",
                    retrieved_at=now,
                ))

        def upsert_synthetic_fin(symbol: str):
            fin = market.get_financials(symbol)
            snap = db.query(MarketSnapshot).filter_by(symbol=symbol, kind="financials").first()
            if snap:
                snap.payload = fin
                snap.retrieved_at = now
            else:
                db.add(MarketSnapshot(
                    symbol=symbol,
                    kind="financials",
                    period="",
                    provider="synthetic",
                    payload=fin,
                    content_hash=f"synthetic_{symbol}_fin",
                    retrieved_at=now,
                ))

        # Snapshot indices
        for idx in ["^NSEI", "^BSESN", "^NSEBANK"]:
            upsert_synthetic_prices(idx, period="max")

        # Snapshot stocks
        for ticker in ["TCS.NS", "INFY.NS", "RELIANCE.NS"]:
            upsert_synthetic_prices(ticker, period="2y")
            upsert_synthetic_fin(ticker)
        db.commit()

        # 4. Clean up previous demo research tasks for clean run
        old_tasks = db.query(ResearchTask).filter_by(user_id=user.user_id, ticker="TCS").all()
        for ot in old_tasks:
            db.query(ResearchReport).filter_by(task_id=ot.task_id).delete()
            db.query(Claim).filter_by(task_id=ot.task_id).delete()
            db.query(Contradiction).filter_by(task_id=ot.task_id).delete()
            db.query(AgentResult).filter_by(task_id=ot.task_id).delete()
            db.query(SourceDocument).filter_by(task_id=ot.task_id).delete()
            db.delete(ot)
        db.commit()

        # Create fresh ResearchTask for TCS and execute through real pipeline
        task = ResearchTask(
            user_id=user.user_id,
            ticker="TCS",
            market="NSE",
            requested_period="2y",
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        task_id = task.task_id

    # Run real pipeline outside the open transaction
    print(f"Executing real pipeline for TCS task {task_id}...")
    deps = Deps(session_factory=SessionLocal, market=market, news=news, llm=llm)
    execute_task(task_id, deps)
    print("Real pipeline execution completed successfully!")

    with SessionLocal() as db:
        finished_task = db.get(ResearchTask, task_id)
        token = create_access_token(str(user.user_id))

        with open("/tmp/stage2_token.txt", "w") as f:
            f.write(token)
        with open("/tmp/stage2_task_id.txt", "w") as f:
            f.write(str(task_id))

        print(f"Demo seeded successfully. Task ID: {task_id}, Status: {finished_task.status}")


if __name__ == "__main__":
    seed()
