"""Price data validation: every rule is tested with a small hand-made frame."""

from datetime import date

import pandas as pd
import pytest

from app.services.market_data.validation import validate_ohlcv


def frame(rows):
    """rows: (date, open, high, low, close, volume)"""
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    df["adj_close"] = df["close"]
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")


GOOD = [
    ("2026-11-02", 100, 102, 99, 101, 1000),
    ("2026-11-03", 101, 103, 100, 102, 1200),
    ("2026-11-04", 102, 104, 101, 103, 1100),
]
TODAY = date(2026, 11, 30)


def codes(report):
    return {issue.code for issue in report.issues}


def test_clean_data_passes_without_issues():
    clean, report = validate_ohlcv(frame(GOOD), today=TODAY)
    assert report.usable
    assert report.issues == []
    assert report.rows_received == report.rows_returned == 3
    assert len(clean) == 3


def test_empty_frame_is_not_usable():
    clean, report = validate_ohlcv(frame([]), today=TODAY)
    assert not report.usable
    assert codes(report) == {"no_data"}


def test_duplicate_dates_keep_last_row():
    rows = GOOD + [("2026-11-04", 102, 105, 101, 104.5, 900)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    assert "duplicate_dates" in codes(report)
    assert len(clean) == 3
    assert clean.loc["2026-11-04", "close"] == 104.5


def test_unsorted_rows_are_sorted():
    clean, report = validate_ohlcv(frame(list(reversed(GOOD))), today=TODAY)
    assert "unsorted_dates" in codes(report)
    assert clean.index.is_monotonic_increasing


def test_missing_prices_are_dropped():
    rows = GOOD + [("2026-11-05", None, 104, 101, 103, 1000)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    issue = next(i for i in report.issues if i.code == "missing_prices")
    assert issue.affected_rows == 1
    assert issue.examples == ["2026-11-05"]
    assert len(clean) == 3


def test_zero_or_negative_prices_are_dropped():
    rows = GOOD + [("2026-11-05", 0, 104, 101, 103, 1000), ("2026-11-06", 103, 104, -1, 103, 1000)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    issue = next(i for i in report.issues if i.code == "non_positive_prices")
    assert issue.severity == "error"
    assert issue.affected_rows == 2
    assert len(clean) == 3


def test_high_below_low_is_dropped():
    rows = GOOD + [("2026-11-05", 103, 100, 104, 102, 1000)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    assert "high_below_low" in codes(report)
    assert len(clean) == 3


def test_close_outside_range_is_flagged_but_kept():
    rows = GOOD + [("2026-11-05", 103, 104, 101, 110, 1000)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    assert "open_close_outside_range" in codes(report)
    assert len(clean) == 4


def test_future_dates_are_removed():
    rows = GOOD + [("2026-12-15", 103, 104, 101, 103, 1000)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    assert "future_dates" in codes(report)
    assert clean.index.max() == pd.Timestamp("2026-11-04")


def test_zero_and_missing_volume_are_reported():
    rows = GOOD + [("2026-11-05", 103, 104, 101, 103, 0), ("2026-11-06", 103, 104, 101, 103, None)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    assert {"zero_volume", "missing_volume"} <= codes(report)
    assert clean["volume"].dtype == "int64"
    assert clean.loc["2026-11-06", "volume"] == 0


def test_long_gaps_and_extreme_moves_are_reported():
    rows = GOOD + [("2026-11-20", 140, 145, 139, 144, 1000)]
    _clean, report = validate_ohlcv(frame(rows), today=TODAY)
    assert {"long_gaps", "extreme_moves"} <= codes(report)


def test_short_history_is_reported():
    _clean, report = validate_ohlcv(frame(GOOD), today=TODAY, expected_rows=20)
    issue = next(i for i in report.issues if i.code == "short_history")
    assert issue.severity == "warning"
    assert "Only 3 trading days" in issue.message
    _clean, report = validate_ohlcv(frame(GOOD), today=TODAY, expected_rows=4)
    assert "short_history" not in codes(report)


def test_input_frame_is_not_modified():
    original = frame(list(reversed(GOOD)))
    snapshot = original.copy()
    validate_ohlcv(original, today=TODAY)
    pd.testing.assert_frame_equal(original, snapshot)


@pytest.mark.parametrize("bad_value", ["abc", None])
def test_non_numeric_price_counts_as_missing(bad_value):
    rows = GOOD + [("2026-11-05", 103, bad_value, 101, 103, 1000)]
    clean, report = validate_ohlcv(frame(rows), today=TODAY)
    assert "missing_prices" in codes(report)
    assert len(clean) == 3
