"""Risk metrics. Pure functions."""
import numpy as np
import pandas as pd

from app.tools._common import TRADING_DAYS, as_series


def historical_volatility(values, trading_days: int = TRADING_DAYS) -> float | None:
    """Annualised sample standard deviation (ddof=1) of daily log returns."""
    s = as_series(values)
    if len(s) < 3 or (s <= 0).any():
        return None
    returns = np.log(s).diff().dropna()
    return float(returns.std(ddof=1) * np.sqrt(trading_days))


def drawdown_series(values) -> pd.Series:
    s = as_series(values)
    return s / s.cummax() - 1.0


def max_drawdown(values) -> float | None:
    """Largest peak-to-trough decline as a negative fraction (e.g. -0.25 = -25%)."""
    s = as_series(values)
    if len(s) < 2 or (s <= 0).any():
        return None
    return float(drawdown_series(s).min())


def _format_date(d) -> str | None:
    if d is None:
        return None
    if hasattr(d, "strftime"):
        return d.strftime("%Y-%m-%d")
    return str(d)[:10]


def max_drawdown_detail(values, dates=None) -> dict:
    """Compute max drawdown along with peak date, trough date, and recovery status."""
    s = as_series(values)
    if len(s) < 2 or (s <= 0).any():
        return {
            "max_drawdown": None,
            "peak_date": None,
            "trough_date": None,
            "recovery_status": "insufficient_data",
            "recovery_date": None,
        }
    if dates is not None and len(dates) != len(values):
        raise ValueError("dates length must match values length")
    date_list = [_format_date(d) for d in dates] if dates is not None else [None] * len(s)
    dd = drawdown_series(s).reset_index(drop=True)
    s_reset = s.reset_index(drop=True)
    trough_idx = int(dd.idxmin())
    peak_idx = int(s_reset.iloc[: trough_idx + 1].idxmax())
    mdd = float(dd.iloc[trough_idx])
    peak_val = float(s_reset.iloc[peak_idx])

    recovery_status = "not_recovered"
    recovery_date = None
    if mdd == 0.0:
        recovery_status = "recovered"
        recovery_date = date_list[trough_idx]
    else:
        for idx in range(trough_idx + 1, len(s_reset)):
            if float(s_reset.iloc[idx]) >= peak_val:
                recovery_status = "recovered"
                recovery_date = date_list[idx]
                break

    return {
        "max_drawdown": mdd,
        "peak_date": date_list[peak_idx],
        "trough_date": date_list[trough_idx],
        "recovery_status": recovery_status,
        "recovery_date": recovery_date,
    }


def total_return(values) -> float | None:
    s = as_series(values)
    if len(s) < 2 or s.iloc[0] <= 0:
        return None
    return float(s.iloc[-1] / s.iloc[0] - 1.0)
