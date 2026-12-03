"""Multi-stock comparison, similar companies, the offline dataset provider and experience level."""

import math
import random
from datetime import date, timedelta

import pandas as pd
import pytest

from app.deps import get_provider
from app.main import app
from app.market_data.base import TickerNotFoundError
from app.market_data.dataset_provider import DatasetProvider
from app.market_data.markets import AnalysisPeriod, Market
from app.technicals.comparison import compare_stocks, similar_stocks
from tests.conftest import csrf

COMPANIES = {
    "INFY": ("Infosys Ltd.", "IT", 0.002),
    "TCS": ("Tata Consultancy Services Ltd.", "IT", -0.002),
    "WIPRO": ("Wipro Ltd.", "IT", 0.0),
    "RELIANCE": ("Reliance Industries Ltd.", "ENERGY", 0.001),
}


@pytest.fixture
def dataset(tmp_path):
    rows, rng = [], random.Random(3)
    days = [date(2019, 1, 1) + timedelta(days=i) for i in range(600)]
    days = [d for d in days if d.weekday() < 5]
    for sym, (name, industry, drift) in COMPANIES.items():
        p = 1000.0
        for d in days:
            o = p
            p *= math.exp(drift + rng.gauss(0, 0.004))
            rows.append({"date": d.isoformat(), "symbol": sym, "open": o, "high": max(o, p) * 1.003,
                         "low": min(o, p) * 0.997, "close": p, "volume": 1e5, "adj_factor": 1.0,
                         "company": name, "industry": industry})
    path = tmp_path / "nifty.csv.gz"
    pd.DataFrame(rows).to_csv(path, index=False, compression="gzip")
    return DatasetProvider(path)


def test_dataset_provider(dataset):
    assert [r.ticker for r in dataset.search("inf")] == ["INFY"]
    assert [r.ticker for r in dataset.search("tata")] == ["TCS"]
    assert dataset.search("inf", Market.NASDAQ) == []
    profile = dataset.get_profile("INFY", Market.NSE)
    assert profile.name == "Infosys Ltd." and profile.sector == "Technology" and profile.currency == "INR"
    h = dataset.get_price_history("INFY", Market.NSE, AnalysisPeriod.THREE_MONTHS)
    assert 60 <= len(h.bars) <= 66 and h.bars[-1].close == pytest.approx(profile.current_price)
    assert h.source.url.startswith("https://www.kaggle.com") and h.source.content_hash
    with pytest.raises(TickerNotFoundError):
        dataset.get_financials("INFY", Market.NSE)
    with pytest.raises(TickerNotFoundError):
        dataset.get_profile("AAPL", Market.NASDAQ)


def test_compare_stocks(dataset):
    items = compare_stocks(dataset, ["INFY", "TCS", "infy", "NOPE"], Market.NSE, AnalysisPeriod.SIX_MONTHS)
    assert [i.ticker for i in items] == ["INFY", "TCS", "NOPE"]  # duplicates removed, order kept
    infy, tcs, nope = items
    assert infy.status == "ok" and nope.status == "error"
    assert infy.series[0].rebased == pytest.approx(100.0)
    assert infy.series[-1].rebased == pytest.approx(100 * (1 + infy.period_return), rel=1e-4)
    assert infy.ml_trend is not None and tcs.ml_trend is not None
    assert infy.series[-1].rebased > tcs.series[-1].rebased  # INFY drifts up, TCS down


def test_similar_stocks(dataset):
    sector, items = similar_stocks(dataset, "INFY", Market.NSE, AnalysisPeriod.ONE_YEAR)
    assert sector == "Technology"
    assert {i.ticker for i in items} == {"TCS", "WIPRO"}  # same sector; other IT names absent from the fixture
    assert all(len(i.series) <= 60 and i.ml_trend for i in items)


def test_compare_and_similar_endpoints(auth_client, dataset):
    app.dependency_overrides[get_provider] = lambda: dataset
    r = auth_client.get("/api/market/compare", params={"tickers": "INFY,TCS,WIPRO", "market": "NSE", "period": "6M"})
    assert r.status_code == 200
    body = r.json()
    assert [s["ticker"] for s in body["stocks"]] == ["INFY", "TCS", "WIPRO"]
    assert {s["ml_trend"]["display"] for s in body["stocks"]} <= {"Rising", "Stable", "Dropping"}
    r = auth_client.get("/api/market/INFY/similar", params={"market": "NSE"})
    assert r.status_code == 200 and {s["ticker"] for s in r.json()["stocks"]} == {"TCS", "WIPRO"}
    assert auth_client.get("/api/market/NOPE/similar", params={"market": "NSE"}).status_code == 404


def test_experience_level_preference(auth_client):
    assert auth_client.get("/api/preferences").json()["experience_level"] == "beginner"
    h = csrf(auth_client)
    body = {"market": "NSE", "analysis_period": "1Y", "experience_level": "professional"}
    assert auth_client.put("/api/preferences", json=body, headers=h).json()["experience_level"] == "professional"
    body["experience_level"] = "guru"
    assert auth_client.put("/api/preferences", json=body, headers=h).status_code == 422
    opts = auth_client.get("/api/preferences/options").json()
    assert [o["value"] for o in opts["experience_levels"]] == ["beginner", "professional"]
