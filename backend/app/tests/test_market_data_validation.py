"""Tests for OHLCV cross-field validation, staleness detection, session-gap analysis,
and NSE/BSE Indian market ticker normalization."""

from datetime import date, datetime, timedelta, timezone
import pandas as pd
import pytest

from app.services import stock_service
from app.services.stock_service import normalize_ticker, TickerNotFoundError, KNOWN_TICKERS
from app.utils.indicators import normalize_ohlcv_dataframe
from app.utils.market_calendar import (
    assess_staleness,
    detect_session_gaps,
    latest_expected_session_date,
)


UTC = timezone.utc


def _bar(day: str, o: float, h: float, l: float, c: float, v: float) -> dict:
    return {"date": day, "open": o, "high": h, "low": l, "close": c, "volume": v}


def test_cross_field_invalid_ohlcv_rows_are_dropped_with_explicit_notes():
    rows = [
        _bar("2026-01-05", 10.0, 11.0, 9.5, 10.5, 1000),  # valid
        _bar("2026-01-06", 10.0, 9.0, 9.5, 10.5, 1000),  # high below low
        _bar("2026-01-07", 12.5, 11.0, 9.5, 10.5, 1000),  # open above high
        _bar("2026-01-08", 10.0, 11.0, 9.5, 9.0, 1000),  # close below low
        _bar("2026-01-09", 10.0, 11.0, 9.5, -10.5, 1000),  # negative close
        _bar("2026-01-12", 10.0, 11.0, 9.5, 10.5, -5),  # negative volume
        _bar("2026-01-13", 10.0, None, 9.5, 10.5, 1000),  # sparse high, retained
    ]
    df = pd.DataFrame(rows)

    clean, notes = normalize_ohlcv_dataframe(df)

    joined = "\n".join(notes)
    assert "high below low: 1" in joined
    assert "open outside the high-low range: 2" in joined
    assert "close outside the high-low range: 3" in joined
    assert "negative price or volume: 2" in joined
    assert "Removed 5 OHLCV record(s) failing cross-field validation" in joined
    assert "missing high/low values" in joined

    # Valid rows survive untouched; sparse rows are retained, never fabricated.
    assert list(clean["date"].dt.strftime("%Y-%m-%d")) == ["2026-01-05", "2026-01-13"]
    assert float(clean.iloc[0]["close"]) == 10.5
    assert pd.isna(clean.iloc[1]["high"])


def test_staleness_never_flags_weekends_and_treats_one_weekday_lag_as_ambiguous():
    friday_ts = datetime(2026, 1, 9, 21, 0, tzinfo=UTC)

    saturday = assess_staleness(friday_ts, datetime(2026, 1, 10, 12, 0, tzinfo=UTC), "NSE")
    assert saturday["status"] == "current"
    assert saturday["lag_market_days"] == 0

    sunday = assess_staleness(friday_ts, datetime(2026, 1, 11, 12, 0, tzinfo=UTC), "NSE")
    assert sunday["status"] == "current"

    monday = assess_staleness(friday_ts, datetime(2026, 1, 12, 12, 0, tzinfo=UTC), "NSE")
    assert monday["status"] == "possibly_delayed"
    assert monday["lag_market_days"] == 1
    assert "holiday" in monday["note"].lower()

    wednesday = assess_staleness(friday_ts, datetime(2026, 1, 14, 12, 0, tzinfo=UTC), "NSE")
    assert wednesday["status"] == "stale"
    assert wednesday["lag_market_days"] == 3

    unknown = assess_staleness(None, datetime(2026, 1, 14, 12, 0, tzinfo=UTC), "NSE")
    assert unknown["status"] == "unknown"
    assert unknown["lag_market_days"] is None


def test_session_gap_detection_counts_weekdays_only_and_reports_holiday_limitation():
    mon, tue, wed, thu, fri = (
        date(2026, 1, 5),
        date(2026, 1, 6),
        date(2026, 1, 7),
        date(2026, 1, 8),
        date(2026, 1, 9),
    )

    gaps = detect_session_gaps([mon, tue, thu, fri])
    assert gaps["missing_weekday_sessions"] == 1
    assert "holiday" in gaps["note"].lower()
    assert gaps["first_session"] == "2026-01-05"
    assert gaps["last_session"] == "2026-01-09"

    # A weekend span contributes zero gaps: Sat/Sun are expected non-trading days.
    weekend_span = detect_session_gaps([fri, date(2026, 1, 12)])
    assert weekend_span["missing_weekday_sessions"] == 0
    assert "No weekday trading sessions are missing" in weekend_span["note"]

    single = detect_session_gaps([mon])
    assert single["missing_weekday_sessions"] == 0
    assert "skipped" in single["note"].lower()


class _DummyTicker:
    """Stand-in for yfinance.Ticker with canned history, info, and fast_info."""

    def __init__(self, df: pd.DataFrame, info: dict | None = None):
        self._df = df
        self.info = info or {}
        self.fast_info = {"currency": "USD"}

    def history(self, period: str = "1y", interval: str = "1d", auto_adjust: bool = False):
        return self._df


def test_history_response_propagates_validation_staleness_and_gap_analysis(monkeypatch):
    rows = [
        _bar("2024-01-08", 10.0, 11.0, 9.5, 10.5, 1000),  # Monday, valid
        _bar("2024-01-09", 10.2, 11.2, 9.6, 10.8, 1100),  # Tuesday, valid
        _bar("2024-01-10", 10.0, 11.0, 9.5, 9.0, 1200),  # Wednesday, close below low
        _bar("2024-01-11", 10.4, 11.4, 9.7, 11.0, 1300),  # Thursday, valid
        _bar("2024-01-12", 10.6, 11.6, 9.8, 11.2, 1400),  # Friday, valid
    ]
    df = pd.DataFrame(rows)

    monkeypatch.setattr(stock_service.yf, "Ticker", lambda _symbol: _DummyTicker(df))

    resp, tech_summary = stock_service.get_stock_history("TEST", period="1y", market="US")

    joined_notes = "\n".join(resp.validation_notes)
    assert "close outside the high-low range: 1" in joined_notes
    assert resp.record_count == 4
    assert {b.date for b in resp.ohlcv} == {
        "2024-01-08",
        "2024-01-09",
        "2024-01-11",
        "2024-01-12",
    }
    assert all((b.close or 0) > 0 for b in resp.ohlcv)
    assert resp.session_gap_analysis["missing_weekday_sessions"] == 1
    assert "holiday" in resp.session_gap_analysis["note"].lower()
    assert resp.staleness["status"] == "stale"
    assert (resp.staleness["lag_market_days"] or 0) >= 2
    assert any("stale by" in lim.lower() for lim in resp.limitations)
    assert any("holiday" in lim.lower() for lim in resp.limitations)
    assert tech_summary["latest"]["latest_close"] == 11.2


def test_quote_response_propagates_validation_notes_and_current_staleness(monkeypatch):
    latest_expected = latest_expected_session_date()
    weekdays: list[date] = []
    cursor = latest_expected
    while len(weekdays) < 5:
        if cursor.weekday() < 5:
            weekdays.append(cursor)
        cursor -= timedelta(days=1)
    weekdays.reverse()

    rows = [
        _bar(weekdays[0].isoformat(), 10.0, 11.0, 9.5, 10.5, 1000),
        _bar(weekdays[1].isoformat(), 10.2, 11.2, 9.6, 10.8, 1100),
        _bar(weekdays[2].isoformat(), 12.9, 11.3, 9.7, 11.0, 1200),  # open above high
        _bar(weekdays[3].isoformat(), 10.4, 11.4, 9.8, 11.0, 1300),
        _bar(weekdays[4].isoformat(), 10.6, 11.6, 9.9, 11.2, 1400),
    ]
    df = pd.DataFrame(rows)
    info = {"currency": "USD", "sector": "Technology"}

    monkeypatch.setattr(stock_service.yf, "Ticker", lambda _symbol: _DummyTicker(df, info))

    quote = stock_service.get_stock_quote("TEST", market="NASDAQ")

    joined_notes = "\n".join(quote.validation_notes)
    assert "open outside the high-low range: 1" in joined_notes
    assert quote.current_price == 11.2
    assert quote.previous_close == 11.0
    assert "company_name" in quote.missing_fields
    assert "market_cap" in quote.missing_fields
    assert quote.staleness["status"] == "current"
    assert quote.staleness["lag_market_days"] == 0


# ---------------------------------------------------------------------------
# NSE / BSE Indian market ticker normalization tests
# ---------------------------------------------------------------------------

class TestIndianMarketTickerNormalization:
    """Verify that NSE (.NS) and BSE (.BO) suffix normalization works correctly."""

    def test_nse_market_appends_ns_suffix(self):
        """Bare ticker with NSE market → TICKER.NS"""
        assert normalize_ticker("RELIANCE", "NSE") == "RELIANCE.NS"
        assert normalize_ticker("TCS", "NSE") == "TCS.NS"
        assert normalize_ticker("INFY", "NSE") == "INFY.NS"
        assert normalize_ticker("HDFCBANK", "NSE") == "HDFCBANK.NS"
        assert normalize_ticker("ICICIBANK", "NSE") == "ICICIBANK.NS"

    def test_bse_market_appends_bo_suffix(self):
        """Bare ticker with BSE market → TICKER.BO"""
        assert normalize_ticker("RELIANCE", "BSE") == "RELIANCE.BO"
        assert normalize_ticker("TCS", "BSE") == "TCS.BO"
        assert normalize_ticker("INFY", "BSE") == "INFY.BO"
        assert normalize_ticker("HDFCBANK", "BSE") == "HDFCBANK.BO"

    def test_already_suffixed_ticker_is_not_double_suffixed(self):
        """Tickers that already contain a '.' are returned as-is."""
        assert normalize_ticker("RELIANCE.NS", "NSE") == "RELIANCE.NS"
        assert normalize_ticker("TCS.BO", "BSE") == "TCS.BO"
        assert normalize_ticker("AAPL", "NASDAQ") == "AAPL"

    def test_lowercase_input_is_uppercased(self):
        """normalize_ticker upper-cases the input before applying suffix logic."""
        assert normalize_ticker("reliance", "NSE") == "RELIANCE.NS"
        assert normalize_ticker("tcs", "BSE") == "TCS.BO"

    def test_empty_ticker_raises_ticker_not_found(self):
        """Empty or whitespace-only tickers must raise TickerNotFoundError."""
        with pytest.raises(TickerNotFoundError):
            normalize_ticker("", "NSE")
        with pytest.raises(TickerNotFoundError):
            normalize_ticker("   ", "NSE")

    def test_known_tickers_list_contains_nse_and_bse_entries(self):
        """KNOWN_TICKERS must include Indian stocks on both NSE (.NS) and BSE (.BO)."""
        nse_tickers = {k["ticker"] for k in KNOWN_TICKERS if k["market"] == "NSE"}
        bse_tickers = {k["ticker"] for k in KNOWN_TICKERS if k["market"] == "BSE"}
        # At least the core NSE stocks should be present
        assert "RELIANCE.NS" in nse_tickers
        assert "TCS.NS" in nse_tickers
        assert "INFY.NS" in nse_tickers
        assert "HDFCBANK.NS" in nse_tickers
        # BSE equivalents
        assert "RELIANCE.BO" in bse_tickers
        assert "TCS.BO" in bse_tickers

    def test_known_tickers_indian_entries_have_inr_currency(self):
        """All NSE/BSE entries in KNOWN_TICKERS must specify INR as currency."""
        indian_entries = [k for k in KNOWN_TICKERS if k.get("market") in ("NSE", "BSE")]
        assert len(indian_entries) > 0, "No Indian market entries found in KNOWN_TICKERS"
        for entry in indian_entries:
            assert entry.get("currency") == "INR", (
                f"Expected INR for {entry['ticker']} but got {entry.get('currency')}"
            )

    def test_us_market_does_not_add_suffix(self):
        """US, NYSE, NASDAQ markets must not add any suffix."""
        assert normalize_ticker("AAPL", "US") == "AAPL"
        assert normalize_ticker("AAPL", "NYSE") == "AAPL"
        assert normalize_ticker("AAPL", "NASDAQ") == "AAPL"
        # Explicit None defaults to US behaviour
        assert normalize_ticker("MSFT", None) == "MSFT"
