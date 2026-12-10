"""Unit tests for advisory non-overriding M3-M6 live ML insights."""
from datetime import datetime, timezone
import math

from app.algorithms.live_ml import (
    fundamental_cohort_anomaly,
    news_ml_sentiment_insights,
    risk_ml_insights,
    supervisor_orchestration_insights,
    technical_ml_insights,
)
from app.models import MarketSnapshot
from app.schemas.agents import AgentResult, AgentStatus


def test_technical_ml_insights_computes_regime_and_ridge():
    closes = [100.0 * math.exp(0.0005 * i + 0.01 * math.sin(i * 0.3)) for i in range(130)]
    res = technical_ml_insights(closes)
    assert res["status"] == "computed"
    assert res["regime_classification"]["regime"] in ("Normal Regime", "Stressed Regime")
    assert res["ridge_projection_20d"]["spot_price"] == round(closes[-1], 2)
    low_1s, high_1s = res["ridge_projection_20d"]["band_1sigma"]
    assert low_1s < high_1s


def test_news_ml_sentiment_insights_scores_headlines():
    headlines = [
        "Company reports strong Q4 profit growth and margin expansion",
        "Regulator imposes heavy fine after sudden revenue decline",
        "Board schedules annual general meeting for next month",
    ]
    res = news_ml_sentiment_insights(headlines, ["positive", "negative", "neutral"])
    assert res["status"] == "computed"
    assert res["algorithm"] == "multinomial_nb_tfidf_ngrams"
    assert res["ml_signal"] in ("bullish", "neutral", "bearish")
    assert sum(res["counts"].values()) == 3


def test_risk_ml_insights_computes_tail_anomaly():
    closes = [100.0 * math.exp(0.0004 * i + 0.012 * math.cos(i * 0.25)) for i in range(120)]
    res = risk_ml_insights(closes)
    assert res["status"] == "computed"
    assert res["tail_anomaly"]["window_count"] > 50
    assert isinstance(res["tail_anomaly"]["is_tail_outlier"], bool)
    assert res["tail_anomaly"]["historical_tail_loss_95_daily_pct"] < 0


def test_fundamental_cohort_anomaly_with_cached_peers(db):
    now = datetime.now(timezone.utc)
    for idx in range(9):
        db.add(MarketSnapshot(
            symbol=f"PEER{idx}.NS",
            kind="financials",
            retrieved_at=now,
            provider="fake",
            content_hash=f"hash{idx}",
            payload={
                "profile": {"sector": "Technology"},
                "annual": [
                    {"revenue": 1000 + idx * 50, "net_income": 120 + idx * 5, "total_equity": 800,
                     "total_debt": 100 + idx * 10, "current_assets": 400, "current_liabilities": 200},
                    {"revenue": 900 + idx * 40},
                ],
            },
        ))
    db.commit()
    res = fundamental_cohort_anomaly(
        db,
        "TARGET",
        {"roe": 0.16, "net_margin": 0.12, "debt_to_equity": 0.15, "current_ratio": 2.0, "revenue_growth": 0.11},
        "Technology",
    )
    assert res["status"] == "computed"
    assert res["cohort_size"] == 9
    assert isinstance(res["is_statistical_outlier"], bool)


def test_supervisor_orchestration_insights_tracks_agents_and_coherence():
    class _Claim:
        def __init__(self, agent, text, verified=True):
            self.agent = agent
            self.text = text
            self.verified = verified

    results = {
        "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, attempts=1),
        "technical": AgentResult(agent="technical", status=AgentStatus.success, attempts=1),
        "news": AgentResult(agent="news", status=AgentStatus.unavailable, attempts=3),
        "risk": AgentResult(agent="risk", status=AgentStatus.success, attempts=1),
    }
    claims = [
        _Claim("fundamental", "Revenue growth and net margin expanded year over year"),
        _Claim("technical", "Price closed above SMA 50 with RSI 14 at 58"),
        _Claim("risk", "Annualised volatility and maximum drawdown over the last 120 sessions"),
    ]
    res = supervisor_orchestration_insights(
        plan=["fundamental", "technical", "news"],
        results=results,
        claims=claims,
        contradictions=[],
        max_retries=2,
    )
    assert res["status"] == "computed"
    assert res["succeeded_agents"] == ["fundamental", "technical", "risk"]
    assert res["unavailable_agents"] == ["news"]
    assert res["total_attempts"] == 6
    assert res["verification_rate_pct"] == 100.0
    if res["routing_coherence_pct"] is not None:
        assert res["routing_coherence_pct"] >= 66.0
