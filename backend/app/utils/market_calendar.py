"""Weekday-aware market session context for staleness and trading-gap analysis.

The project has no authoritative exchange holiday calendar available offline, so
this module deliberately models only the universal property shared by the
supported markets (NYSE, NASDAQ, NSE, BSE): trading sessions occur on weekdays
and never on Saturday/Sunday. Holiday-aware conclusions are never invented; every
result carries an explicit caveat when holiday data could change the answer.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any


def parse_iso_datetime(value: str | datetime | None) -> datetime | None:
    """Parse an ISO-8601 timestamp (or pass through a datetime) into an aware UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if not text:
            return None
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def latest_expected_session_date(now: datetime | None = None) -> date:
    """Most recent weekday on which every supported market would schedule a session."""
    reference = (now or _utc_now()).date()
    while reference.weekday() >= 5:  # Saturday/Sunday are never trading sessions
        reference -= timedelta(days=1)
    return reference


def _weekdays_between_inclusive(start: date, end: date) -> set[date]:
    days: set[date] = set()
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5:
            days.add(cursor)
        cursor += timedelta(days=1)
    return days


def market_weekday_lag(
    market_data_date: date,
    now: datetime | None = None,
) -> int:
    """Count weekday sessions strictly after the data date up to the latest expected session.

    Weekends never contribute to the lag. A lag of 1 can correspond to an exchange
    holiday, which this project cannot rule out, so callers treat it as ambiguous.
    """
    expected = latest_expected_session_date(now)
    if market_data_date >= expected:
        return 0
    sessions = _weekdays_between_inclusive(market_data_date + timedelta(days=1), expected)
    return len(sessions)


def assess_staleness(
    market_data_timestamp: str | datetime | None,
    retrieved_at: str | datetime,
    market: str | None = None,
) -> dict[str, Any]:
    """Classify how far behind the latest expected weekday session the data timestamp is."""
    retrieved_dt = parse_iso_datetime(retrieved_at) or _utc_now()
    market_dt = parse_iso_datetime(market_data_timestamp)
    market_label = (market or "the configured market").upper()

    if market_dt is None:
        return {
            "status": "unknown",
            "lag_market_days": None,
            "market": market_label,
            "note": (
                f"Staleness could not be assessed for {market_label}: the provider returned no "
                "market data timestamp."
            ),
        }

    lag = market_weekday_lag(market_dt.date(), retrieved_dt)
    if market_dt.date() > retrieved_dt.date():
        return {
            "status": "current",
            "lag_market_days": 0,
            "market": market_label,
            "note": (
                f"Market timestamp for {market_label} is not older than the retrieval time; "
                "no staleness flagged."
            ),
        }
    if lag == 0:
        return {
            "status": "current",
            "lag_market_days": 0,
            "market": market_label,
            "note": (
                f"Market data for {market_label} reflects the most recent expected weekday "
                "trading session; weekends are never counted as staleness."
            ),
        }
    if lag == 1:
        return {
            "status": "possibly_delayed",
            "lag_market_days": 1,
            "market": market_label,
            "note": (
                f"Market data for {market_label} may lag by one weekday session. Holiday "
                "calendar data is unavailable, so an exchange holiday is not ruled out and "
                "this is not flagged as stale."
            ),
        }
    return {
        "status": "stale",
        "lag_market_days": lag,
        "market": market_label,
        "note": (
            f"Market data for {market_label} appears stale by {lag} weekday session(s) "
            "(weekends excluded). Holiday calendar data is unavailable, so the true lag "
            "may be smaller by the number of exchange holidays in that window."
        ),
    }


def detect_session_gaps(session_dates: list[date | datetime]) -> dict[str, Any]:
    """Count weekday sessions with no bar between the first and last retrieved bar.

    Weekends are structurally excluded from the gap count. Because exchange
    holiday calendars are unavailable, any counted weekday may be an expected
    market holiday; the note says so instead of asserting missing data.
    """
    cleaned: list[date] = []
    for value in session_dates or []:
        if isinstance(value, datetime):
            cleaned.append(value.astimezone(timezone.utc).date() if value.tzinfo else value.date())
        elif isinstance(value, date):
            cleaned.append(value)
    unique_dates = sorted(set(cleaned))

    if len(unique_dates) < 2:
        return {
            "missing_weekday_sessions": 0,
            "first_session": unique_dates[0].isoformat() if unique_dates else None,
            "last_session": unique_dates[-1].isoformat() if unique_dates else None,
            "note": (
                "Trading-session gap analysis was skipped: fewer than two distinct session "
                "dates were retrieved."
            ),
        }

    expected_weekdays = _weekdays_between_inclusive(unique_dates[0], unique_dates[-1])
    missing = sorted(expected_weekdays - set(unique_dates))
    gap_count = len(missing)

    if gap_count == 0:
        note = (
            "No weekday trading sessions are missing between the first and last retrieved bar; "
            "weekends are excluded and holiday calendars are not modeled."
        )
    else:
        note = (
            f"{gap_count} weekday session(s) between the first and last retrieved bar have no "
            "price record. Exchange holiday calendar data is unavailable, so expected market "
            "holidays may account for some or all of these; no sessions or prices are fabricated."
        )

    return {
        "missing_weekday_sessions": gap_count,
        "first_session": unique_dates[0].isoformat(),
        "last_session": unique_dates[-1].isoformat(),
        "note": note,
    }
