"""Feature 2: maximum drawdown with dates and recovery, current drawdown, underwater series, top 3 drawdowns."""

from collections.abc import Sequence
from datetime import date

from app.risk.types import DrawdownAnalysis, DrawdownEpisode, UnderwaterSeries
from app.technicals.indicators import TRADING_DAYS, max_drawdown

TOP_N = 3  # number of deepest drawdowns listed
MIN_EPISODE_DEPTH = -0.02  # falls shallower than 2% below a peak are not listed as drawdown episodes


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def underwater(closes: Sequence[float]) -> list[float]:
    """Fraction below the running peak at each date (0 at a new high, negative below)."""
    out, peak = [], None
    for c in closes:
        peak = c if peak is None else max(peak, c)
        out.append(c / peak - 1 if peak and peak > 0 else 0.0)
    return out


def drawdown_episodes(dates: Sequence[str], closes: Sequence[float]) -> list[DrawdownEpisode]:
    """Every fall from a peak to its trough and (if it happened) the recovery to that peak, deepest first."""
    episodes: list[DrawdownEpisode] = []
    n = len(closes)
    i = 0
    while i < n:
        peak_i = i
        j = i + 1
        trough_i = i
        # walk forward until the price gets back to (at least) the peak
        while j < n and closes[j] < closes[peak_i]:
            if closes[j] < closes[trough_i]:
                trough_i = j
            j += 1
        depth = closes[trough_i] / closes[peak_i] - 1 if closes[peak_i] > 0 else 0.0
        if trough_i != peak_i and depth <= MIN_EPISODE_DEPTH:
            recovered = j < n
            episodes.append(DrawdownEpisode(
                depth=depth, peak_date=dates[peak_i], peak_price=closes[peak_i],
                trough_date=dates[trough_i], trough_price=closes[trough_i], recovered=recovered,
                recovery_date=dates[j] if recovered else None,
                days_peak_to_trough=_days(dates[peak_i], dates[trough_i]),
                days_to_recover=_days(dates[trough_i], dates[j]) if recovered else None,
            ))
        i = j if j > i else i + 1
    return sorted(episodes, key=lambda e: e.depth)


def history_window_label(first: str | None, last: str | None) -> str:
    """The span a figure was measured over, in words: "5-year history", "8-month history" (from the first and last dates)."""
    if not first or not last:
        return "full history"
    days = (date.fromisoformat(last[:10]) - date.fromisoformat(first[:10])).days
    years = days / 365.25
    if years >= 0.95:
        n = round(years)
        return f"{n}-year history"
    months = max(1, round(days / 30.44))
    return f"{months}-month history"


def analyze_drawdown(dates: Sequence[str], closes: Sequence[float]) -> DrawdownAnalysis:
    n = len(closes)
    if n < 2:
        return DrawdownAnalysis(period_used="no price history", max_drawdown=None, worst=None, top=[],
                                current_drawdown_from_1y_high=None, underwater=UnderwaterSeries(dates=[], drawdown=[]))
    eps = drawdown_episodes(dates, closes)
    year_closes = list(closes[-TRADING_DAYS:])
    year_dates = list(dates[-TRADING_DAYS:])
    hi = max(range(len(year_closes)), key=lambda k: year_closes[k])
    uw = underwater(closes)
    return DrawdownAnalysis(
        period_used=f"{n} trading days, {dates[0]} to {dates[-1]}",
        window_label=history_window_label(dates[0], dates[-1]),
        max_drawdown=max_drawdown(list(closes)),
        worst=eps[0] if eps else None,
        top=eps[:TOP_N],
        current_drawdown_from_1y_high=closes[-1] / year_closes[hi] - 1 if year_closes[hi] > 0 else None,
        high_1y_date=year_dates[hi], high_1y_price=year_closes[hi],
        last_close=closes[-1], last_date=dates[-1],
        underwater=UnderwaterSeries(dates=list(dates), drawdown=[round(x, 4) for x in uw]),
    )
