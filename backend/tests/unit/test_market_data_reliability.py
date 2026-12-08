from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app.agents.base import AgentContext
from app.agents.fundamental import FundamentalAgent
from app.agents.risk import RiskAgent
from app.agents.technical import TechnicalAgent
from app.schemas.agents import AgentStatus
from app.services.llm import TemplateLLM
from app.services.validation import validate_ohlcv
from tests.fakes import FakeNews, FakeProvider, make_ohlcv

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


def test_sparse_bse_ohlcv_degrades_cleanly_without_fabrication(db):
    # Simulate Yahoo .BO feed returning 20 rows where 12 have null OHLC, leaving 8 usable (< MIN_ROWS=15)
    df = make_ohlcv(20)
    df.loc[df.index[:12], "close"] = np.nan

    cleaned, report = validate_ohlcv(df, reference_date=NOW.date())
    assert report.rows_in == 20
    assert report.rows_out == 8
    assert report.is_usable is False
    assert any(i.code == "insufficient_history" for i in report.issues)

    provider = FakeProvider(df=df)
    tech = TechnicalAgent().run(
        AgentContext(db=db, market=provider, news=FakeNews(), llm=TemplateLLM(), ticker="RELIANCE", market_code="BSE", now=NOW)
    )
    assert tech.status == AgentStatus.unavailable
    assert tech.claims == []
    assert tech.data == {}

    risk = RiskAgent().run(
        AgentContext(db=db, market=provider, news=FakeNews(), llm=TemplateLLM(), ticker="RELIANCE", market_code="BSE", now=NOW),
        {"technical": tech},
    )
    assert risk.status == AgentStatus.unavailable
    assert risk.claims == []
    assert risk.data == {}


def test_missing_and_non_positive_fundamentals_never_fabricate_ratios(db):
    bad_fin = {
        "profile": {"longName": "Loss Co", "sharesOutstanding": 10.0},
        "annual": [
            {"year": 2025, "revenue": 100.0, "net_income": -15.0, "total_debt": 50.0, "total_equity": -10.0},
            {"year": 2024, "revenue": 110.0, "net_income": -5.0, "total_debt": 40.0, "total_equity": 5.0},
        ],
    }
    res = FundamentalAgent().run(
        AgentContext(db=db, market=FakeProvider(df=make_ohlcv(60), financials=bad_fin), news=FakeNews(), llm=TemplateLLM(), ticker="TCS", now=NOW)
    )
    assert res.status == AgentStatus.success
    m = res.data["metrics"]
    assert m["pe"] is None
    assert m["pb"] is None
    assert m["roe"] is None
    assert m["debt_to_equity"] is None
    assert m["cash_conversion"] is None
    assert any("non-positive" in l.lower() or "could not be computed" in l.lower() for l in res.limitations)
