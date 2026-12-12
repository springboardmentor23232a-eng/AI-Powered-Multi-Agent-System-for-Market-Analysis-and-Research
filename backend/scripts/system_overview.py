"""
System Overview & Walkthrough Script for Multi-Agent Stock Research Analyst (Modules 1-4).

Run from backend/:
    python scripts/system_overview.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
from sqlalchemy import inspect, text

from app.core.config import settings
from app.database import engine
from app.main import app
from app.services.agents import FundamentalAnalysisAgent, TechnicalAnalysisAgent
from app.services.market_data_service import validate_ohlcv_dataframe


def print_database_summary() -> None:
    print("=" * 72)
    print("1. LOCAL SQL DATABASE (PostgreSQL)")
    print("=" * 72)
    print(f"DATABASE_URL : {settings.DATABASE_URL}")
    insp = inspect(engine)
    tables = insp.get_table_names()
    print(f"Tables ({len(tables)}): {', '.join(tables)}")
    with engine.connect() as conn:
        for tbl in tables:
            cnt = conn.execute(text(f"SELECT COUNT(*) FROM {tbl}")).scalar()
            print(f"  - {tbl:<20} {cnt} row(s)")
        users = conn.execute(
            text("SELECT user_id, full_name, email, created_at FROM users ORDER BY user_id")
        ).fetchall()
        print("\nRegistered Users:")
        for uid, name, email, created in users:
            print(f"  [{uid}] {name} <{email}> (created {created})")


def print_api_routes() -> None:
    print("\n" + "=" * 72)
    print("2. FASTAPI ENDPOINTS")
    print("=" * 72)
    for route in app.routes:
        if hasattr(route, "methods") and route.path.startswith("/api"):
            methods = ",".join(sorted(m for m in route.methods if m not in {"HEAD", "OPTIONS"}))
            print(f"  {methods:<12} {route.path}")


async def run_agent_walkthrough() -> None:
    print("\n" + "=" * 72)
    print("3. LIVE MODULE 2-4 PIPELINE WALKTHROUGH (Synthetic Sample)")
    print("=" * 72)
    dates = pd.date_range("2025-01-01", periods=220, freq="B")
    close = np.linspace(100.0, 165.0, 220) + np.sin(np.arange(220) / 5.0) * 2.0
    raw_df = pd.DataFrame({
        "Open": close - 0.8,
        "High": close + 1.5,
        "Low": close - 1.5,
        "Close": close,
        "Volume": [1_500_000] * 220,
    }, index=dates)

    cleaned_df, dq = validate_ohlcv_dataframe(raw_df)
    print(f"Module 2 Validation : {dq['quality_status']} ({dq['valid_rows']}/{dq['total_raw_rows']} bars)")

    market_data = {
        "profile": {
            "ticker": "DEMO",
            "company_name": "Demo Equity Corp",
            "market": "NASDAQ",
            "currency": "USD",
            "sector": "Technology",
            "current_price": round(float(cleaned_df["Close"].iloc[-1]), 2),
            "market_cap": 50_000_000_000.0,
        },
        "raw_info": {},
        "ohlcv_df_full": cleaned_df,
        "ohlcv_df_period": cleaned_df,
        "financial_statements": {
            "income_statement": {
                "periods": ["2025-12-31", "2024-12-31"],
                "rows": {
                    "Total Revenue": [10_000_000_000.0, 8_500_000_000.0],
                    "Gross Profit": [5_500_000_000.0, 4_500_000_000.0],
                    "Operating Income": [2_500_000_000.0, 2_000_000_000.0],
                    "Net Income": [2_000_000_000.0, 1_600_000_000.0],
                    "Diluted EPS": [5.5, 4.4],
                },
            },
            "balance_sheet": {
                "periods": ["2025-12-31"],
                "rows": {
                    "Total Debt": [3_000_000_000.0],
                    "Cash And Cash Equivalents": [4_200_000_000.0],
                    "Stockholders Equity": [12_000_000_000.0],
                    "Total Assets": [20_000_000_000.0],
                    "Current Assets": [7_500_000_000.0],
                    "Current Liabilities": [3_000_000_000.0],
                },
            },
            "cash_flow": {
                "periods": ["2025-12-31"],
                "rows": {
                    "Operating Cash Flow": [2_600_000_000.0],
                    "Capital Expenditure": [-400_000_000.0],
                },
            },
        },
    }

    fund = await FundamentalAnalysisAgent().analyze("DEMO", "NASDAQ", "1 Year", market_data, include_peers=False)
    print(
        f"Module 3 Fundamental: Rev YoY {fund['revenue_and_earnings']['revenue_yoy_growth_pct']}%, "
        f"P/E {fund['financial_ratios']['pe_ratio']['value']}x, "
        f"P/B {fund['financial_ratios']['pb_ratio']['value']}x, "
        f"ROE {fund['financial_ratios']['roe_pct']['value']}%"
    )

    tech = await TechnicalAnalysisAgent().analyze("DEMO", "NASDAQ", "1 Year", market_data)
    ind = tech["latest_indicators"]
    print(
        f"Module 4 Technical  : {tech['trend_summary']['overall_signal']} | "
        f"SMA20={ind['sma_20']} SMA50={ind['sma_50']} SMA200={ind['sma_200']} | "
        f"RSI14={ind['rsi_14']} MACD={ind['macd']} | "
        f"AnnVol={tech['volatility']['annualized_volatility_pct']}% | "
        f"Conditions={len(tech['technical_conditions'])}"
    )


if __name__ == "__main__":
    print_database_summary()
    print_api_routes()
    asyncio.run(run_agent_walkthrough())

