"""The window every volatility and drawdown figure was measured over, in the same words in the web report, the PDF, the
Markdown and the Excel file. The technical analysis measures over the requested period ("6M window"); the risk analysis
measures drawdown over its whole price history ("5-year history") and volatility over the last year ("1 year")."""

from app.risk.drawdown import history_window_label

VOL_1Y = "1 year"


def tech_window(analysis: dict | None) -> str:
    period = (analysis or {}).get("period")
    return f"{period} window" if period else "analysis window"


def dd_window(drawdown: dict | None) -> str:
    dd = drawdown or {}
    if dd.get("window_label"):
        return dd["window_label"]
    dates = (dd.get("underwater") or {}).get("dates") or []  # results stored before window_label existed
    return history_window_label(dates[0], dates[-1]) if dates else "full history"
