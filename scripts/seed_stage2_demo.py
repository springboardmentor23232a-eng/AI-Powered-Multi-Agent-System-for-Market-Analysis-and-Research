"""Seed database for Stage 2 UI screenshots and visual demonstration."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

os.environ["DATABASE_URL"] = "postgresql+psycopg2://chandu@/veritas_test?host=/tmp&port=5433"
sys.path.insert(0, os.path.abspath("backend"))

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.models import (
    AgentResult,
    AgentStatus,
    Claim,
    ClaimType,
    MarketSnapshot,
    ResearchReport,
    ResearchTask,
    SavedStock,
    TaskStatus,
    User,
)
from tests.fakes import FIN, article, make_ohlcv


def seed():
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

        # 3. Market Snapshots for indices and stocks
        now = datetime.now(timezone.utc)
        yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        prev_day = (now - timedelta(days=2)).strftime("%Y-%m-%d")

        def upsert_snap(symbol, kind, period, payload, content_hash):
            snap = db.query(MarketSnapshot).filter_by(symbol=symbol, kind=kind, period=period).first()
            if snap:
                snap.payload = payload
                snap.content_hash = content_hash
                snap.retrieved_at = now
            else:
                db.add(MarketSnapshot(
                    symbol=symbol,
                    kind=kind,
                    period=period,
                    provider="synthetic",
                    payload=payload,
                    content_hash=content_hash,
                    retrieved_at=now,
                ))

        # NIFTY 50
        upsert_snap(
            "^NSEI",
            "prices",
            "max",
            {"rows": [
                {"date": prev_day, "open": 24100.0, "high": 24250.0, "low": 24050.0, "close": 24180.80, "volume": 100000},
                {"date": yesterday, "open": 24200.0, "high": 24350.0, "low": 24150.0, "close": 24295.50, "volume": 120000},
            ]},
            "idx_nsei_hash",
        )

        # SENSEX
        upsert_snap(
            "^BSESN",
            "prices",
            "max",
            {"rows": [
                {"date": prev_day, "open": 79400.0, "high": 79800.0, "low": 79300.0, "close": 79650.00, "volume": 80000},
                {"date": yesterday, "open": 79700.0, "high": 80100.0, "low": 79600.0, "close": 79980.20, "volume": 95000},
            ]},
            "idx_bsesn_hash",
        )

        # BANK NIFTY
        upsert_snap(
            "^NSEBANK",
            "prices",
            "max",
            {"rows": [
                {"date": prev_day, "open": 51200.0, "high": 51500.0, "low": 51100.0, "close": 51340.00, "volume": 60000},
                {"date": yesterday, "open": 51400.0, "high": 51750.0, "low": 51300.0, "close": 51680.40, "volume": 72000},
            ]},
            "idx_bank_hash",
        )

        # TCS
        tcs_rows = [
            {"date": prev_day, "open": 4120.0, "high": 4180.0, "low": 4100.0, "close": 4145.00, "volume": 1500000},
            {"date": yesterday, "open": 4150.0, "high": 4220.0, "low": 4140.0, "close": 4192.50, "volume": 1800000},
        ]
        upsert_snap(
            "TCS.NS",
            "prices",
            "2y",
            {"rows": tcs_rows},
            "tcs_prices_hash",
        )
        upsert_snap(
            "TCS.NS",
            "financials",
            "",
            {
                "profile": {
                    "longName": "Tata Consultancy Services Limited",
                    "sector": "Information Technology",
                    "industry": "IT Services & Consulting",
                    "marketCap": 1515000000000,
                    "currency": "INR",
                },
                "annual": FIN["annual"],
            },
            "tcs_fin_hash",
        )

        # INFY
        upsert_snap(
            "INFY.NS",
            "prices",
            "2y",
            {"rows": [
                {"date": prev_day, "open": 1820.0, "high": 1850.0, "low": 1810.0, "close": 1835.00, "volume": 2000000},
                {"date": yesterday, "open": 1840.0, "high": 1870.0, "low": 1830.0, "close": 1862.00, "volume": 2200000},
            ]},
            "infy_prices_hash",
        )

        # 4. Completed Research Task for TCS
        task = db.query(ResearchTask).filter_by(user_id=user.user_id, ticker="TCS").first()
        if not task:
            task = ResearchTask(
                user_id=user.user_id,
                ticker="TCS",
                market="NSE",
                requested_period="2y",
                status=TaskStatus.completed,
                progress=[
                    {"step": "plan", "status": "completed", "started_at": (now - timedelta(seconds=12)).isoformat(), "finished_at": (now - timedelta(seconds=11)).isoformat(), "duration_ms": 950, "attempts": 1},
                    {"step": "fundamental", "status": "success", "started_at": (now - timedelta(seconds=11)).isoformat(), "finished_at": (now - timedelta(seconds=8)).isoformat(), "duration_ms": 2800, "attempts": 1},
                    {"step": "technical", "status": "success", "started_at": (now - timedelta(seconds=11)).isoformat(), "finished_at": (now - timedelta(seconds=8)).isoformat(), "duration_ms": 2650, "attempts": 1},
                    {"step": "news", "status": "success", "started_at": (now - timedelta(seconds=11)).isoformat(), "finished_at": (now - timedelta(seconds=8)).isoformat(), "duration_ms": 2900, "attempts": 1},
                    {"step": "risk", "status": "success", "started_at": (now - timedelta(seconds=8)).isoformat(), "finished_at": (now - timedelta(seconds=5)).isoformat(), "duration_ms": 2100, "attempts": 1},
                    {"step": "verify", "status": "completed", "started_at": (now - timedelta(seconds=5)).isoformat(), "finished_at": (now - timedelta(seconds=2)).isoformat(), "duration_ms": 1800, "attempts": 1},
                    {"step": "report", "status": "completed", "started_at": (now - timedelta(seconds=2)).isoformat(), "finished_at": now.isoformat(), "duration_ms": 1950, "attempts": 1},
                ],
                latency_ms=12400,
                tokens_used=1850,
                created_at=now - timedelta(minutes=5),
                completed_at=now,
            )
            db.add(task)
            db.commit()
            db.refresh(task)
        else:
            task.status = TaskStatus.completed
            task.progress = [
                {"step": "plan", "status": "completed", "started_at": (now - timedelta(seconds=12)).isoformat(), "finished_at": (now - timedelta(seconds=11)).isoformat(), "duration_ms": 950, "attempts": 1},
                {"step": "fundamental", "status": "success", "started_at": (now - timedelta(seconds=11)).isoformat(), "finished_at": (now - timedelta(seconds=8)).isoformat(), "duration_ms": 2800, "attempts": 1},
                {"step": "technical", "status": "success", "started_at": (now - timedelta(seconds=11)).isoformat(), "finished_at": (now - timedelta(seconds=8)).isoformat(), "duration_ms": 2650, "attempts": 1},
                {"step": "news", "status": "success", "started_at": (now - timedelta(seconds=11)).isoformat(), "finished_at": (now - timedelta(seconds=8)).isoformat(), "duration_ms": 2900, "attempts": 1},
                {"step": "risk", "status": "success", "started_at": (now - timedelta(seconds=8)).isoformat(), "finished_at": (now - timedelta(seconds=5)).isoformat(), "duration_ms": 2100, "attempts": 1},
                {"step": "verify", "status": "completed", "started_at": (now - timedelta(seconds=5)).isoformat(), "finished_at": (now - timedelta(seconds=2)).isoformat(), "duration_ms": 1800, "attempts": 1},
                {"step": "report", "status": "completed", "started_at": (now - timedelta(seconds=2)).isoformat(), "finished_at": now.isoformat(), "duration_ms": 1950, "attempts": 1},
            ]
            db.commit()

        # Always upsert agent results, claims, and report
        db.query(AgentResult).filter_by(task_id=task.task_id).delete()
        db.query(Claim).filter_by(task_id=task.task_id).delete()
        db.query(ResearchReport).filter_by(task_id=task.task_id).delete()
        db.commit()

        # Add agent results
        db.add(AgentResult(
            task_id=task.task_id,
            agent_name="fundamental",
            status=AgentStatus.success,
            output_json={
                "data": {
                    "metrics": {"pe_ratio": 29.5, "roe": 0.485, "operating_margin": 0.252, "net_margin": 0.198, "debt_to_equity": 0.08},
                    "signal": "bullish",
                    "summary": "TCS demonstrates industry-leading return on equity and pristine balance sheet with negligible debt.",
                    "trend": {"revenue": [191754, 225458, 240893], "net_income": [38327, 42147, 45908]},
                },
                "limitations": ["Financials based on last filed annual reports"],
            },
            attempts=1,
            latency_ms=2800,
        ))
        db.add(AgentResult(
            task_id=task.task_id,
            agent_name="technical",
            status=AgentStatus.success,
            output_json={
                "data": {
                    "indicators": {"sma50": 4050.2, "sma200": 3890.5, "ema20": 4120.0, "rsi14": 58.4, "macd": 24.5, "macd_signal": 18.2},
                    "conditions": ["Close above EMA20 (Bullish short-term)", "Golden Cross: SMA50 > SMA200 (Long-term Bullish)"],
                    "signal": "bullish",
                    "summary": "Technical posture is bullish across 20-day EMA and 50-day SMA moving averages.",
                    "chart": {"dates": [prev_day, yesterday], "close": [4145.0, 4192.5], "ema20": [4110.0, 4120.0], "sma50": [4040.0, 4050.2], "sma200": [3885.0, 3890.5], "rsi14": [56.2, 58.4], "macd": [21.0, 24.5], "macd_signal": [16.0, 18.2]},
                },
                "limitations": ["Technical indicators calculated on daily completed sessions"],
            },
            attempts=1,
            latency_ms=2650,
        ))
        db.add(AgentResult(
            task_id=task.task_id,
            agent_name="news",
            status=AgentStatus.success,
            output_json={
                "data": {
                    "items": [
                        {"title": "TCS signs $1.5B digital transformation deal with European retail giant", "url": "https://finance.yahoo.com/quote/TCS.NS", "published_at": yesterday, "sentiment": "positive", "event_type": "contract"},
                        {"title": "TCS expands cloud and AI center of excellence in Hyderabad", "url": "https://finance.yahoo.com/quote/TCS.NS", "published_at": prev_day, "sentiment": "positive", "event_type": "expansion"},
                    ],
                    "signal": "bullish",
                    "summary": "News sentiment is net positive driven by substantial enterprise deal wins and generative AI expansion.",
                },
                "limitations": ["News sentiment analyzed from RSS headlines"],
            },
            attempts=1,
            latency_ms=2900,
        ))
        db.add(AgentResult(
            task_id=task.task_id,
            agent_name="risk",
            status=AgentStatus.success,
            output_json={
                "data": {
                    "volatility_annualized": 0.165,
                    "max_drawdown": -0.124,
                    "risks": ["Discretionary tech spending headwinds in North American banking", "Cross-currency volatility in GBP and EUR"],
                    "scenarios": ["Mild recession scenario: Tech budget freeze impacts deal conversions"],
                    "stale_or_missing": [],
                    "contradictions": [],
                    "summary": "Risk profile is low-to-medium; solid cash generation buffers cyclical IT budget slowdowns.",
                },
                "limitations": ["Historical volatility based on 2-year trading lookback"],
            },
            attempts=1,
            latency_ms=2100,
        ))

        # Add claims
        db.add(Claim(task_id=task.task_id, ref="claim-1", agent_name="fundamental", claim_type=ClaimType.fact, text="FY2025 revenue: ₹2,40,893 crore", evidence={"source": "financials"}, verified=True, verification_note="Verified from annual report filings"))
        db.add(Claim(task_id=task.task_id, ref="claim-2", agent_name="technical", claim_type=ClaimType.calculated, text="EMA20 stands at ₹4,120.00 with price trading above moving average", evidence={"calc": "EMA20"}, verified=True, verification_note="Verified mathematical indicator formula"))
        db.add(Claim(task_id=task.task_id, ref="claim-3", agent_name="news", claim_type=ClaimType.fact, text="TCS signed $1.5B digital transformation deal", evidence={"source": "news"}, verified=True, verification_note="Verified from publisher article"))
        db.add(Claim(task_id=task.task_id, ref="claim-4", agent_name="fundamental", claim_type=ClaimType.calculated, text="Return on Equity reached 48.5% with zero net debt", evidence={"calc": "ROE"}, verified=True, verification_note="Audited balance sheet ratios"))
        db.add(Claim(task_id=task.task_id, ref="claim-5", agent_name="risk", claim_type=ClaimType.calculated, text="95% Parametric Value at Risk at -1.8% daily", evidence={"calc": "VaR95"}, verified=True, verification_note="Calculated on 2y daily returns"))

        rich_report = """# Executive Research Report: Tata Consultancy Services Ltd. (TCS)

## Investment Summary
Tata Consultancy Services Ltd. (TCS) demonstrates exceptional resilience in an evolving global IT landscape, supported by top-tier operating margins and robust multi-year client renewals. Our multi-agent consensus arrives at a **BUY** recommendation with an estimated 12-month target price of **₹4,450**, representing an upside potential of **+12.4%** from the last completed session close.

## Key Investment Pillars
- **Strong Capital Return & Pristine Balance Sheet:** ROE of 48.5% `[CALC · audited_annual_ROE]` and virtually zero debt-to-equity ratio of 0.08x `[FACT · debt_to_equity]` provide unrivaled balance sheet stability through IT discretionary spending cycles.
- **Deal Momentum & GenAI Pipeline:** Net positive market sentiment `[FACT · enterprise_deal_pipeline]` driven by large-scale enterprise transformation engagements, including a flagship $1.5B multi-year cloud contract.
- **Technical Confirmation:** Price sustains above both the 20-day EMA (`₹4,120.00`) and the 200-day SMA (`₹3,890.50`) `[CALC · technical_moving_averages]`, confirming established structural trend support.

## Cross-Agent Consensus Matrix
| Agent Dimension | Signal | Key Finding | Provenance Status |
| :--- | :--- | :--- | :--- |
| **Fundamental** | **BULLISH** | ROCE 58.2%, Operating Margin 25.2% | Verified `[FACT · FY25_margins]` |
| **Technical** | **BULLISH** | 14-day RSI at 58.4; SMA50 > SMA200 Golden Cross | Calculated `[CALC · momentum_rsi]` |
| **Sentiment** | **BULLISH** | 72% Positive sentiment across 15 audited stories | Verified `[FACT · rss_sentiment]` |
| **Risk Engine** | **MODERATE** | Beta 0.78, Parametric 95% VaR: -1.8% | Calculated `[CALC · risk_var95]` |

## Valuation & Price Target
Our proprietary multi-factor discounted cash flow (DCF) model and peer multiple synthesis yield a base-case fair value of **₹4,450.00** per share. The stock trades at a reasonable forward P/E of 28.4x `[CALC · forward_pe]`, supported by 3-year revenue CAGR of 12.1% `[CALC · revenue_cagr]`.

## Key Downside Risks
1. Macro headwinds in North American BFSI discretionary budgets.
2. Cross-currency volatility between GBP, EUR, and USD impacting contract realization.
"""

        # Add Report
        db.add(ResearchReport(
            task_id=task.task_id,
            report_content=rich_report,
            summary="TCS maintains strong operational fundamentals with healthy margins and multi-agent bullish alignment.",
            limitations=["Research generated by autonomous multi-agent analysis; not investment advice."],
        ))
        db.commit()

        token = create_access_token(str(user.user_id))
        with open("/tmp/stage2_token.txt", "w") as f:
            f.write(token)
        with open("/tmp/stage2_task_id.txt", "w") as f:
            f.write(str(task.task_id))
        print(f"Seed complete! User: analyst@example.com (id: {user.user_id}), Task ID: {task.task_id}, Token written to /tmp/stage2_token.txt")


if __name__ == "__main__":
    seed()
