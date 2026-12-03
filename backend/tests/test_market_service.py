"""Market data service, using the offline fake provider."""

import pandas as pd
import pytest

from app.models.enums import AnalysisPeriod, Market
from app.services.market_data import MarketDataService, ProviderUnavailableError, SymbolNotFoundError
from app.services.market_data.symbols import from_yahoo_symbol, market_from_exchange, to_yahoo_symbol
from tests.fake_market import FakeMarketProvider


@pytest.fixture()
def provider():
    return FakeMarketProvider()


@pytest.fixture()
def service(provider):
    return MarketDataService(provider, cache_seconds=0)


@pytest.mark.parametrize(
    ("ticker", "market", "symbol"),
    [("RELIANCE", Market.NSE, "RELIANCE.NS"), ("RELIANCE", Market.BSE, "RELIANCE.BO"),
     ("AAPL", Market.NASDAQ, "AAPL"), ("jpm", Market.NYSE, "JPM")],
)
def test_symbol_mapping_round_trip(ticker, market, symbol):
    assert to_yahoo_symbol(ticker, market) == symbol
    assert from_yahoo_symbol(symbol) == ticker.upper()


def test_exchange_codes_map_to_markets():
    assert market_from_exchange("NSI") == Market.NSE
    assert market_from_exchange("NMS") == Market.NASDAQ
    assert market_from_exchange("NYQ") == Market.NYSE
    assert market_from_exchange("LSE") is None
    assert market_from_exchange(None) is None


def test_search_by_name_returns_equities_only(service):
    results = service.search("reliance")
    assert {(r.ticker, r.market) for r in results} == {("RELIANCE", Market.NSE), ("RELIANCE", Market.BSE)}
    assert all(r.name == "Reliance Industries Limited" for r in results)


def test_search_can_filter_by_market(service):
    results = service.search("reliance", Market.BSE)
    assert [(r.ticker, r.market) for r in results] == [("RELIANCE", Market.BSE)]


def test_search_by_ticker(service):
    assert [r.ticker for r in service.search("AAPL")] == ["AAPL"]


def test_blank_search_does_not_call_provider(service, provider):
    assert service.search("   ") == []
    assert provider.calls == []


def test_price_history_has_bars_source_and_quality(service):
    history = service.get_price_history("RELIANCE", Market.NSE, AnalysisPeriod.THREE_MONTHS)
    assert history.currency == "INR"
    assert len(history.bars) == 64
    assert history.bars[0].date < history.bars[-1].date
    assert history.quality.usable and history.quality.issues == []
    assert history.source.url == "https://finance.yahoo.com/quote/RELIANCE.NS"
    assert history.source.retrieved_at.tzinfo is not None
    bar = history.bars[-1]
    assert bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high


def test_bad_rows_are_cleaned_and_reported(service, provider):
    good = provider.history("TCS.NS", "1mo")
    bad = pd.concat([good, good.tail(1)])  # duplicate the last day
    bad.iloc[0, bad.columns.get_loc("close")] = -5  # and break the first one
    provider.history_override["TCS.NS"] = bad

    history = service.get_price_history("TCS", Market.NSE, AnalysisPeriod.ONE_MONTH)
    codes = {issue.code for issue in history.quality.issues}
    assert {"duplicate_dates", "non_positive_prices"} <= codes
    assert history.quality.rows_received == len(good) + 1
    assert history.quality.rows_returned == len(good) - 1


def test_extra_days_downloads_more_and_trims(service, provider):
    frame, _report, _source = service.get_history_frame("AAPL", Market.NASDAQ, AnalysisPeriod.SIX_MONTHS, extra_days=300)
    assert ("history", "AAPL") in provider.calls
    span = (frame.index[-1] - frame.index[0]).days
    assert 183 + 300 - 10 <= span <= 183 + 300


def test_unknown_symbol_raises_not_found(service):
    with pytest.raises(SymbolNotFoundError):
        service.get_price_history("NOSUCH", Market.NSE, AnalysisPeriod.ONE_YEAR)
    assert service.symbol_exists("NOSUCH", Market.NSE) is False
    assert service.symbol_exists("INFY", Market.NSE) is True


def test_provider_outage_is_passed_on(service, provider):
    provider.unavailable = True
    with pytest.raises(ProviderUnavailableError):
        service.get_price_history("INFY", Market.NSE, AnalysisPeriod.ONE_YEAR)


def test_profile_fields(service):
    profile = service.get_profile("AAPL", Market.NASDAQ)
    assert profile.name == "Apple Inc."
    assert profile.currency == "USD"
    assert profile.employees == 1000
    assert profile.source.provider == "Fake provider (tests)"


def test_financials_are_normalised_newest_first(service):
    data = service.get_financials("INFY", Market.NSE)
    income = data.income_statement
    assert [p.year for p in income.periods] == [2026, 2025, 2024, 2023]
    revenue = next(item for item in income.items if item.key == "total_revenue")
    assert revenue.values[0] > revenue.values[-1]
    assert data.currency == "INR"
    assert data.missing_items == []


def test_missing_statement_items_are_listed(service, provider):
    statements = provider.statements("JPM")
    statements["income"] = statements["income"].drop(index=["Gross Profit", "Cost Of Revenue"])
    statements["balance"] = statements["balance"].drop(index=["Current Assets"])
    provider.statements_override["JPM"] = statements

    data = service.get_financials("JPM", Market.NYSE)
    assert {"Gross profit", "Cost of revenue", "Current assets"} <= set(data.missing_items)


def test_alternative_row_names_are_used(service, provider):
    statements = provider.statements("MSFT")
    statements["income"] = statements["income"].rename(index={"Total Revenue": "Operating Revenue"})
    provider.statements_override["MSFT"] = statements
    data = service.get_financials("MSFT", Market.NASDAQ)
    assert any(item.key == "total_revenue" for item in data.income_statement.items)


def test_years_without_any_values_are_dropped(service, provider):
    statements = provider.statements("AAPL")
    statements["income"][pd.Timestamp("2022-03-31")] = float("nan")
    provider.statements_override["AAPL"] = statements
    data = service.get_financials("AAPL", Market.NASDAQ)
    assert [p.year for p in data.income_statement.periods] == [2026, 2025, 2024, 2023]
    assert all(len(item.values) == 4 for item in data.income_statement.items)


def test_company_without_statements_is_not_found(service):
    with pytest.raises(SymbolNotFoundError):
        service.get_financials("NOSUCH", Market.NYSE)


def test_cache_reuses_downloads(provider):
    cached = MarketDataService(provider, cache_seconds=60)
    cached.get_price_history("INFY", Market.NSE, AnalysisPeriod.ONE_YEAR)
    cached.get_price_history("INFY", Market.NSE, AnalysisPeriod.ONE_YEAR)
    assert provider.calls.count(("history", "INFY.NS")) == 1
