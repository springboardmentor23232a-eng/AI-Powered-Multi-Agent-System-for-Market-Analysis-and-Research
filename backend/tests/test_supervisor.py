import copy
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from app.supervisor.graph import Ctx, execute
from app.supervisor.understand import understand


class ProviderError(Exception):  # the supervisor classifies errors by class name
    pass


class SymbolNotFound(Exception):
    pass


@lru_cache(maxsize=1)
def REAL():
    """Real agent outputs computed once from the bundled Kaggle data (no network, no database)."""
    import pandas as pd
    from app.config import KAGGLE_DATA_DIR
    from app.fundamental.agent import analyze as fa
    from app.fundamental.metrics import build_series
    from app.marketdata.providers.kaggle import KaggleProvider
    from app.marketdata.validation import validate_and_clean
    from app.news import agent as na, sources
    from app.technical.agent import analyze as ta, with_model
    p = KaggleProvider(KAGGLE_DATA_DIR)
    h, _ = validate_and_clean(p.history("AAPL", "5Y"))
    prof, fin = p.profile("AAPL"), p.financials("AAPL")
    fund = fa(fin, prof, "NASDAQ", float(h.close.iloc[-1]), str(h.date.iloc[-1])[:10], [], [])
    fund["ml"] = {"available": False}
    tech = with_model(ta(h, prof, "AAPL", "NASDAQ", "1Y"), h)
    arts, st = sources.collect("DEMO", "Demo", "NASDAQ", 30, "file", Path(__file__).resolve().parent / "fixtures")
    news = na.analyze(arts, "AAPL", "Apple", "NASDAQ", 30, source_status=st)
    years, series = build_series(fin)
    return {"h": h, "prof": prof, "fin": fin, "fund": fund, "tech": tech, "news": news, "series": series, "years": years}


def row(result, i=1):
    return SimpleNamespace(result=copy.deepcopy(result), analysis_id=i)


def agents(news=None, market=None, fund=None):
    R = REAL()
    col = SimpleNamespace(collection_id=7, ticker="AAPL", market="NASDAQ", company_name="Apple Inc.", financials=R["fin"], profile=R["prof"])

    def risk(ctx, st):
        from app.risk.agent import analyze
        errs = {k: v for k, v in st["errors"].items() if k in ("Fundamental", "Technical", "News")}
        r = analyze(R["h"], None, "x", R["series"], R["years"], R["prof"], "Kaggle", st["results"].get("Fundamental"), st["results"].get("Technical"), st["results"].get("News"), errs, "AAPL", "NASDAQ", "Apple", st["links"])
        return row(r, 4)
    return {"Market data": market or (lambda c, s: col), "Fundamental": fund or (lambda c, s: row(R["fund"], 1)), "Technical": lambda c, s: row(R["tech"], 2),
            "News": news or (lambda c, s: row(R["news"], 3)), "Risk": risk}


def run(req="Full research on AAPL", **kw):
    ctx = Ctx(db=None, provider=None, user_id=1, agents=agents(**kw), max_retries=2, backoff=0, sleep=lambda s: None)
    return execute(ctx, req, force_builtin=True)


def flaky(times, exc):
    n = {"c": 0}

    def f(c, s):
        n["c"] += 1
        if n["c"] <= times:
            raise exc
        return row(REAL()["news"], 3)
    return f


def test_understand():
    assert understand("Full research on AAPL")["requested"] == ["Fundamental", "Technical", "News", "Risk"]
    u = understand("RELIANCE.NS news and risk")
    assert (u["ticker"], u["market"], u["requested"]) == ("RELIANCE", "NSE", ["News", "Risk"])
    u = understand("technical analysis of MSFT over the last 6 months")
    assert u["requested"] == ["Technical"] and u["period"] == "6M" and u["ticker"] == "MSFT"
    assert understand("$TSLA fundamentals only")["requested"] == ["Fundamental"]
    assert understand("what about stuff", ticker="infy", market="NSE")["ticker"] == "INFY"
    try:
        understand("tell me something interesting")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_plan_adds_dependencies():
    s = run("risk analysis for AAPL")
    names = [p["name"] for p in s["plan"]]
    assert names == ["Market data", "Fundamental", "Technical", "News", "Risk", "Conflict check", "Final report"]
    assert s["tasks"]["News"]["reason"].startswith("required by the Risk")


def test_full_success():
    s = run()
    assert s["status"] == "completed" and all(t["status"] in ("done", "done_with_warnings") for t in s["tasks"].values())
    titles = [x["title"] for x in s["report"]["sections"]]
    assert "Company overview" in titles and "News and sentiment summary" in titles and s["conflicts"]["source"] == "Risk agent"
    assert s["links"] == {"Fundamental": 1, "Technical": 2, "News": 3, "Risk": 4}


def test_transient_failure_is_retried_then_succeeds():
    s = run(news=flaky(2, ProviderError("Yahoo Finance could not be reached")))
    t = s["tasks"]["News"]
    assert t["attempts"] == 3 and t["status"] in ("done", "done_with_warnings") and s["status"] == "completed"
    assert sum(1 for e in s["log"] if "will be retried" in e["message"]) == 2


def test_news_failure_marked_unavailable_and_nothing_invented():  # the specification's example
    s = run(news=flaky(99, ProviderError("no news could be retrieved")))
    assert s["tasks"]["News"]["status"] == "unavailable" and s["tasks"]["News"]["attempts"] == 3 and s["status"] == "partial"
    titles = [x["title"] for x in s["report"]["sections"]]
    assert "News analysis is unavailable" in str([i["text"] for x in s["report"]["sections"] if x["id"] == "news" for i in x["items"]]) and "News" not in s["results"]
    assert "News" in s["results"].get("Risk", {}).get("errors", {}) and s["tasks"]["Risk"]["status"] in ("done", "done_with_warnings")
    assert "No substitute was generated" in s["report"]["markdown"] and s["report"]["unavailable"][0]["agent"] == "News"


def test_permanent_error_is_not_retried():
    s = run(news=flaky(99, ValueError("not enough history")))
    assert s["tasks"]["News"]["attempts"] == 1 and s["tasks"]["News"]["status"] == "unavailable"


def test_incomplete_output_is_retried_then_unavailable():
    bad = copy.deepcopy(REAL()["news"])
    bad["articles"] = []
    s = run(news=lambda c, s_: row(bad, 3))
    t = s["tasks"]["News"]
    assert t["attempts"] == 3 and t["status"] == "unavailable" and "incomplete output" in t["errors"][0]


def test_market_data_failure_skips_dependents_but_news_still_runs():
    def boom(c, s):
        raise ProviderError("Yahoo Finance could not be reached right now")
    s = run(market=boom)
    st = {k: v["status"] for k, v in s["tasks"].items()}
    assert st["Market data"] == "unavailable" and st["Fundamental"] == st["Technical"] == st["Risk"] == "skipped" and st["News"].startswith("done")
    assert s["status"] == "partial" and s["report"] is not None


def test_everything_fails_gives_no_report():
    def boom(c, s):
        raise ProviderError("offline")
    s = run(market=boom, news=lambda c, s_: boom(c, s_))
    assert s["status"] == "failed" and s["report"] is None


def test_validators_catch_bad_technical_output():
    from app.supervisor.validators import technical
    bad = copy.deepcopy(REAL()["tech"])
    bad["verdict"] = "Maybe"
    bad["chart"]["rsi14"] = bad["chart"]["rsi14"][:-3]
    assert len(technical(bad)[0]) == 2
