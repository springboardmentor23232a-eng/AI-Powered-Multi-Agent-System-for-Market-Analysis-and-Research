"""Data-quality checks for OHLCV price history.

Checks: missing values, duplicate dates, out-of-order dates, inconsistent bars
(high < low, open/close outside the high-low range, non-positive prices,
negative volume), large gaps, and whether the provider returned roughly the
requested amount of history.
"""

from datetime import date

from pydantic import BaseModel

from app.market_data.base import PriceBar, PriceHistory
from app.market_data.markets import PERIOD_DAYS

# Small tolerance so float rounding in provider data doesn't produce false alarms
_EPS = 1e-6
_GAP_DAYS = 7
_MIN_COVERAGE = 0.8


class ValidationIssue(BaseModel):
    severity: str  # "error" (row removed) | "warning" (kept, flagged)
    check: str
    date: str | None = None
    message: str


class ValidationReport(BaseModel):
    input_rows: int
    output_rows: int
    removed_rows: int
    issues: list[ValidationIssue]
    first_date: str | None
    last_date: str | None
    coverage_ratio: float | None  # actual span / requested span

    @property
    def is_clean(self) -> bool:
        return not self.issues


def validate_price_history(history: PriceHistory) -> tuple[PriceHistory, ValidationReport]:
    """Return a cleaned copy of the history and a report of everything found."""
    issues: list[ValidationIssue] = []
    rows = list(history.bars)

    # Out-of-order dates
    dates = [b.date for b in rows]
    if dates != sorted(dates):
        issues.append(ValidationIssue(severity="warning", check="order", message="Dates were out of order; sorted"))
        rows.sort(key=lambda b: b.date)

    # Duplicate dates: keep the last occurrence
    by_date: dict[str, PriceBar] = {}
    for bar in rows:
        if bar.date in by_date:
            issues.append(
                ValidationIssue(
                    severity="error", check="duplicate_date", date=bar.date, message="Duplicate date; kept last row"
                )
            )
        by_date[bar.date] = bar
    rows = list(by_date.values())

    cleaned: list[PriceBar] = []
    for bar in rows:
        ohlc = {"open": bar.open, "high": bar.high, "low": bar.low, "close": bar.close}
        missing = [k for k, v in ohlc.items() if v is None]
        if bar.close is None:
            issues.append(
                ValidationIssue(severity="error", check="missing_value", date=bar.date, message="Missing close; removed")
            )
            continue
        if missing:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    check="missing_value",
                    date=bar.date,
                    message=f"Missing {', '.join(missing)}",
                )
            )
        if bar.volume is None:
            issues.append(
                ValidationIssue(severity="warning", check="missing_value", date=bar.date, message="Missing volume")
            )

        present = [v for v in ohlc.values() if v is not None]
        if any(v <= 0 for v in present):
            issues.append(
                ValidationIssue(
                    severity="error", check="non_positive_price", date=bar.date, message="Price <= 0; removed"
                )
            )
            continue
        if bar.volume is not None and bar.volume < 0:
            issues.append(
                ValidationIssue(severity="error", check="negative_volume", date=bar.date, message="Volume < 0; removed")
            )
            continue
        if bar.high is not None and bar.low is not None:
            if bar.high + _EPS < bar.low:
                issues.append(
                    ValidationIssue(
                        severity="error", check="inconsistent_bar", date=bar.date, message="High < Low; removed"
                    )
                )
                continue
            for name in ("open", "close"):
                v = ohlc[name]
                if v is not None and not (bar.low - _EPS <= v <= bar.high + _EPS):
                    issues.append(
                        ValidationIssue(
                            severity="warning",
                            check="inconsistent_bar",
                            date=bar.date,
                            message=f"{name.capitalize()} outside High-Low range",
                        )
                    )
        cleaned.append(bar)

    # Large gaps between trading days (holidays are shorter than this)
    for prev, cur in zip(cleaned, cleaned[1:]):
        gap = (date.fromisoformat(cur.date) - date.fromisoformat(prev.date)).days
        if gap > _GAP_DAYS:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    check="gap",
                    date=cur.date,
                    message=f"{gap}-day gap since {prev.date}",
                )
            )

    coverage = None
    first = cleaned[0].date if cleaned else None
    last = cleaned[-1].date if cleaned else None
    if first and last:
        span = (date.fromisoformat(last) - date.fromisoformat(first)).days + 1
        coverage = round(min(span / PERIOD_DAYS[history.period], 1.0), 3)
        # Short periods can legitimately start a few days late because of weekends/holidays
        if coverage < _MIN_COVERAGE and PERIOD_DAYS[history.period] > 31:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    check="coverage",
                    message=(
                        f"Provider returned data from {first} to {last}, about {coverage:.0%} of the requested "
                        f"{history.period.value} period"
                    ),
                )
            )

    report = ValidationReport(
        input_rows=len(history.bars),
        output_rows=len(cleaned),
        removed_rows=len(history.bars) - len(cleaned),
        issues=issues,
        first_date=first,
        last_date=last,
        coverage_ratio=coverage,
    )
    out = history.model_copy(update={"bars": cleaned})
    if cleaned:  # the stored source says what the data covers after cleaning
        out.source = history.source.model_copy(update={"data_as_of": cleaned[-1].date})
    return out, report


def summarize_prices(history: PriceHistory) -> dict:
    """Simple descriptive statistics used in API responses and reports."""
    closes = [b.close for b in history.bars if b.close is not None]
    if not closes:
        return {"observations": 0}
    first, last = closes[0], closes[-1]
    highs = [b.high for b in history.bars if b.high is not None]
    lows = [b.low for b in history.bars if b.low is not None]
    return {
        "observations": len(closes),
        "first_date": history.bars[0].date,
        "last_date": history.bars[-1].date,
        "first_close": first,
        "last_close": last,
        "period_return": (last - first) / first if first else None,
        "period_high": max(highs) if highs else None,
        "period_low": min(lows) if lows else None,
        "currency": history.currency,
    }
