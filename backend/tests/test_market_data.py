import pandas as pd
import pytest

from app.market_data.base import PriceBar, PriceHistory, SourceInfo
from app.market_data.markets import (
    AnalysisPeriod,
    InvalidTickerError,
    Market,
    from_yahoo_symbol,
    normalize_ticker,
    to_yahoo_symbol,
)
from app.market_data.validation import summarize_prices, validate_price_history
from app.market_data.yfinance_provider import _frame_to_statement


@pytest.mark.parametrize(
    "ticker,market,expected",
    [
        ("reliance", Market.NSE, "RELIANCE.NS"),
        ("RELIANCE.NS", Market.NSE, "RELIANCE.NS"),
        ("TCS", Market.BSE, "TCS.BO"),
        ("M&M", Market.NSE, "M&M.NS"),
        ("BAJAJ-AUTO", Market.NSE, "BAJAJ-AUTO.NS"),
        ("500325", Market.BSE, "500325.BO"),
        ("aapl", Market.NASDAQ, "AAPL"),
        ("BRK.B", Market.NYSE, "BRK-B"),
    ],
)
def test_yahoo_symbols(ticker, market, expected):
    assert to_yahoo_symbol(ticker, market) == expected


def test_invalid_tickers():
    for bad in ("", "  ", "AA PL", "DROP;TABLE", "X" * 25):
        with pytest.raises(InvalidTickerError):
            normalize_ticker(bad, Market.NASDAQ)
    with pytest.raises(InvalidTickerError):
        normalize_ticker("RELIANCE.NS", Market.BSE)


def test_from_yahoo_symbol():
    assert from_yahoo_symbol("INFY.NS") == ("INFY", Market.NSE)
    assert from_yahoo_symbol("INFY.BO") == ("INFY", Market.BSE)
    assert from_yahoo_symbol("AAPL") == ("AAPL", None)


def _history(bars, period=AnalysisPeriod.ONE_MONTH):
    return PriceHistory(
        ticker="X", market=Market.NASDAQ, provider_symbol="X", period=period, bars=bars,
        source=SourceInfo(provider="t", source_type="price_history", title="t"),
    )


def _bar(d, o=10, h=11, low=9, c=10, v=100):
    return PriceBar(date=d, open=o, high=h, low=low, close=c, volume=v)


def test_validation_detects_problems():
    bars = [
        _bar("2025-01-03"),
        _bar("2025-01-02"),  # out of order
        _bar("2025-01-06"),
        _bar("2025-01-06", c=10.5),  # duplicate date (kept: this one)
        _bar("2025-01-07", c=None),  # missing close -> removed
        _bar("2025-01-08", h=8, low=9),  # high < low -> removed
        _bar("2025-01-09", c=12),  # close above high -> warning, kept
        _bar("2025-01-10", o=-1),  # negative price -> removed
        _bar("2025-01-13", v=-5),  # negative volume -> removed
        _bar("2025-01-14", v=None),  # missing volume -> warning
        _bar("2025-01-30"),  # 16-day gap -> warning
    ]
    cleaned, report = validate_price_history(_history(bars))
    checks = [i.check for i in report.issues]
    assert "order" in checks
    assert checks.count("duplicate_date") == 1
    assert {"missing_value", "inconsistent_bar", "non_positive_price", "negative_volume", "gap"} <= set(checks)
    dates = [b.date for b in cleaned.bars]
    assert dates == sorted(dates) and len(dates) == len(set(dates))
    assert "2025-01-07" not in dates and "2025-01-08" not in dates and "2025-01-10" not in dates
    assert next(b for b in cleaned.bars if b.date == "2025-01-06").close == 10.5
    assert report.removed_rows == 5  # 1 duplicate + 4 invalid


def test_validation_clean_data_and_coverage_warning():
    bars = [_bar(f"2025-06-{d:02d}") for d in (2, 3, 4, 5, 6, 9, 10)]
    _, report = validate_price_history(_history(bars))
    assert report.is_clean
    _, report_1y = validate_price_history(_history(bars, AnalysisPeriod.ONE_YEAR))
    assert any(i.check == "coverage" for i in report_1y.issues)


def test_summarize_prices():
    s = summarize_prices(_history([_bar("2025-01-02", c=10), _bar("2025-01-03", c=12, h=12.5)]))
    assert s["period_return"] == pytest.approx(0.2)
    assert s["period_high"] == 12.5 and s["observations"] == 2


def test_frame_to_statement_converts_nan_to_none():
    df = pd.DataFrame(
        {pd.Timestamp("2024-12-31"): [100.0, float("nan")], pd.Timestamp("2023-12-31"): [90.0, 5.0]},
        index=["Total Revenue", "Gross Profit"],
    )
    st = _frame_to_statement(df)
    assert st["2024-12-31"] == {"Total Revenue": 100.0, "Gross Profit": None}
    assert st["2023-12-31"]["Gross Profit"] == 5.0


def test_market_endpoints(auth_client):
    r = auth_client.get("/api/market/search", params={"q": "acme"})
    assert r.json()["results"][0]["ticker"] == "ACME"
    r = auth_client.get("/api/market/search", params={"q": "rel", "market": "NSE"})
    assert [x["ticker"] for x in r.json()["results"]] == ["RELIANCE"]

    p = auth_client.get("/api/market/ACME/prices", params={"market": "NASDAQ", "period": "1M"}).json()
    assert p["validation"]["issues"] == [] and len(p["bars"]) > 15
    assert p["source"]["content_hash"]

    assert auth_client.get("/api/market/ACME/profile", params={"market": "NASDAQ"}).json()["name"] == "Acme Corp"
    assert auth_client.get("/api/market/NOPE/profile", params={"market": "NASDAQ"}).status_code == 404
    assert auth_client.get("/api/market/ACME/financials", params={"market": "NASDAQ"}).status_code == 200


def test_market_endpoints_require_login(client):
    assert client.get("/api/market/search", params={"q": "acme"}).status_code == 401


def test_technicals_endpoint(auth_client):
    r = auth_client.get("/api/market/ACME/technicals", params={"market": "NASDAQ", "period": "6M"})
    assert r.status_code == 200
    body = r.json()
    assert body["period"] == "6M" and body["series"][0]["sma_200"] is not None
    assert {c["id"] for c in body["conditions"]} >= {"golden_cross", "rsi_overbought", "macd_above_signal"}
    assert auth_client.get("/api/market/NOPE/technicals", params={"market": "NASDAQ"}).status_code == 404
