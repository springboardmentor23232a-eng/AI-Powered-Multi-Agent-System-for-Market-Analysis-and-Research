"""The inputs to the models. Both training and live analysis compute them from the same
financial statement ratios (fundamental/metrics.py), so any data source that supplies
statements, whether Kaggle, yfinance or the test data, feeds the models the same way."""
import math

FEATURES = ["revenue_growth", "earnings_growth", "gross_margin", "operating_margin", "net_margin", "roe", "roa",
            "debt_to_equity", "interest_coverage", "current_ratio", "cash_conversion", "pe", "pb", "log_revenue"]
LABELS = {"revenue_growth": "Revenue growth", "earnings_growth": "Net income growth", "gross_margin": "Gross margin",
          "operating_margin": "Operating margin", "net_margin": "Net margin", "roe": "Return on equity", "roa": "Return on assets",
          "debt_to_equity": "Debt to equity", "interest_coverage": "Interest cover", "current_ratio": "Current ratio",
          "cash_conversion": "Cash conversion", "pe": "P/E", "pb": "P/B", "log_revenue": "Company size"}
# Extreme values are capped so one odd figure cannot dominate. Applied in training and in live use.
CAPS = {"revenue_growth": (-1, 2), "earnings_growth": (-3, 3), "gross_margin": (-1, 1), "operating_margin": (-2, 1),
        "net_margin": (-2, 1), "roe": (-2, 2), "roa": (-1, 1), "debt_to_equity": (0, 20), "interest_coverage": (-50, 100),
        "current_ratio": (0, 20), "cash_conversion": (-5, 10), "pe": (0, 200), "pb": (0, 50)}


def clip(f: dict) -> dict:
    out = {}
    for k in FEATURES:
        v = f.get(k)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            out[k] = None
        else:
            lo, hi = CAPS.get(k, (-math.inf, math.inf))
            out[k] = min(max(float(v), lo), hi)
    return out


def extract(series: dict, year: str, val: dict) -> dict:
    """Feature values for one fiscal year. `val` is the output of metrics.valuation."""
    g = lambda k: series[k].get(year)  # noqa: E731
    f = {k: g(k) for k in ("revenue_growth", "earnings_growth", "gross_margin", "operating_margin", "net_margin",
                           "roe", "roa", "debt_to_equity", "interest_coverage", "current_ratio", "cash_conversion")}
    f["pe"], f["pb"] = val.get("pe"), val.get("pb")
    rev = g("revenue")
    f["log_revenue"] = math.log(rev) if rev and rev > 0 else None
    return clip(f)
