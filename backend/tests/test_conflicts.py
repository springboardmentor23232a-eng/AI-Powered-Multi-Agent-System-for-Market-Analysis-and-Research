from app.agents.supervisor import Supervisor


def _fund(rating):
    return {"agent": "fundamental", "ticker": "X", "valuation": {}, "data_quality": {},
            "limitations": [],
            "assessment": {"sections": {"a": {"rating": rating}, "b": {"rating": rating},
                                         "c": {"rating": rating}}}}


def _tech(verdict):
    return {"agent": "technical", "ticker": "X", "price": 1, "indicators": {},
            "limitations": [], "assessment": {"verdict": verdict}}


def _news():
    return {"agent": "news", "ticker": "X", "status": "ok", "items": [], "sources": [],
            "limitations": [], "assessment": {"key": "insufficient"}}


def _risk():
    return {"agent": "risk", "ticker": "X", "assessment": {}, "volatility": {},
            "drawdown": {}, "conflicts": [], "data_gaps": [], "limitations": []}


def _run(fund, tech):
    runners = {
        "fundamental": lambda req, prior: fund,
        "technical": lambda req, prior: tech,
        "news": lambda req, prior: _news(),
        "risk": lambda req, prior: _risk(),
    }
    return Supervisor(runners=runners).run({"ticker": "X", "market": "NASDAQ"})


def test_disagreement_is_detected():
    out = _run(_fund("negative"), _tech("upward"))
    kinds = [c["type"] for c in out["conflicts"]]
    assert "signal_disagreement" in kinds
    assert out["status"] == "completed"


def test_no_conflict_when_signals_agree():
    out = _run(_fund("positive"), _tech("upward"))
    assert out["conflicts"] == []
