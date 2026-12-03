"""Checks on daily price data before anyone uses it.

Free data feeds are not perfect: duplicated days, empty rows, prices of zero or
a high that is lower than the low all happen now and then. Each problem is either
fixed (duplicates removed, rows sorted) or the row is dropped, and every action
is reported so the user can see exactly what was changed.
"""

from datetime import date

import pandas as pd

from app.schemas.market import DataQualityIssue, DataQualityReport

PRICE_COLUMNS = ["open", "high", "low", "close"]
MAX_EXAMPLES = 5
# A one-day move bigger than this is unusual enough to point out (bad tick or split).
EXTREME_MOVE = 0.25
# Gaps longer than this many calendar days are more than weekends and holidays.
LONG_GAP_DAYS = 7
# Allow tiny rounding differences when checking open/close against the day's range.
RANGE_TOLERANCE = 0.005
# Fewer rows than this share of the expected trading days counts as a short history.
SHORT_HISTORY_RATIO = 0.6


def _dates(index) -> list[str]:
    return [d.strftime("%Y-%m-%d") for d in list(index)[:MAX_EXAMPLES]]


def validate_ohlcv(
    frame: pd.DataFrame, today: date | None = None, expected_rows: int | None = None
) -> tuple[pd.DataFrame, DataQualityReport]:
    """Return (cleaned frame, report). The input frame is not modified.

    `expected_rows` is roughly how many trading days the requested period should
    have; if far fewer rows survive, the history is reported as incomplete.
    """
    today = today or date.today()
    issues: list[DataQualityIssue] = []
    rows_received = len(frame)

    def add(code, severity, message, index=()):
        issues.append(
            DataQualityIssue(
                code=code,
                severity=severity,
                message=message,
                affected_rows=len(index),
                examples=_dates(index),
            )
        )

    if frame.empty:
        add("no_data", "error", "The provider returned no price rows.")
        return frame.copy(), DataQualityReport(rows_received=0, rows_returned=0, usable=False, issues=issues)

    df = frame.copy()
    df.index = pd.DatetimeIndex(df.index)

    if not df.index.is_monotonic_increasing:
        df = df.sort_index()
        add("unsorted_dates", "info", "Rows were not in date order and have been sorted.")

    duplicated = df.index.duplicated(keep="last")
    if duplicated.any():
        add(
            "duplicate_dates",
            "warning",
            "Some dates appeared more than once. The last row for each date was kept.",
            df.index[duplicated],
        )
        df = df[~duplicated]

    future = df.index.date > today
    if future.any():
        add("future_dates", "error", "Rows dated in the future were removed.", df.index[future])
        df = df[~future]

    for column in PRICE_COLUMNS + ["volume"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    missing = df[PRICE_COLUMNS].isna().any(axis=1)
    if missing.any():
        add(
            "missing_prices",
            "warning",
            "Rows with a missing open, high, low or close price were removed.",
            df.index[missing],
        )
        df = df[~missing]

    non_positive = (df[PRICE_COLUMNS] <= 0).any(axis=1)
    if non_positive.any():
        add("non_positive_prices", "error", "Rows with a price of zero or less were removed.", df.index[non_positive])
        df = df[~non_positive]

    high_below_low = df["high"] < df["low"]
    if high_below_low.any():
        add(
            "high_below_low",
            "error",
            "Rows where the high was lower than the low are impossible and were removed.",
            df.index[high_below_low],
        )
        df = df[~high_below_low]

    upper = df["high"] * (1 + RANGE_TOLERANCE)
    lower = df["low"] * (1 - RANGE_TOLERANCE)
    outside = (df["open"] > upper) | (df["open"] < lower) | (df["close"] > upper) | (df["close"] < lower)
    if outside.any():
        add(
            "open_close_outside_range",
            "warning",
            "On some days the open or close lies outside the day's high-low range. Rows were kept.",
            df.index[outside],
        )

    missing_volume = df["volume"].isna()
    if missing_volume.any():
        add("missing_volume", "info", "Missing volume values were set to 0.", df.index[missing_volume])
        df["volume"] = df["volume"].fillna(0)

    zero_volume = df["volume"] <= 0
    if zero_volume.any():
        add(
            "zero_volume",
            "info",
            "Some days have no trading volume (holiday entries or trading halts).",
            df.index[zero_volume],
        )

    if len(df) > 1:
        gaps = df.index.to_series().diff().dt.days
        long_gaps = gaps[gaps > LONG_GAP_DAYS]
        if not long_gaps.empty:
            add(
                "long_gaps",
                "info",
                f"There are gaps of more than {LONG_GAP_DAYS} days between trading dates.",
                long_gaps.index,
            )

        moves = df["close"].pct_change().abs()
        extreme = moves[moves > EXTREME_MOVE]
        if not extreme.empty:
            add(
                "extreme_moves",
                "warning",
                f"Some days moved more than {EXTREME_MOVE:.0%}. Check for a stock split or a bad price.",
                extreme.index,
            )

    if expected_rows and len(df) < expected_rows * SHORT_HISTORY_RATIO:
        add(
            "short_history",
            "warning",
            f"Only {len(df)} trading days are available, about {expected_rows} were expected. "
            "The provider's history for this listing is incomplete.",
        )

    df["volume"] = df["volume"].astype("int64")
    report = DataQualityReport(
        rows_received=rows_received,
        rows_returned=len(df),
        usable=len(df) > 0,
        issues=issues,
    )
    return df, report
