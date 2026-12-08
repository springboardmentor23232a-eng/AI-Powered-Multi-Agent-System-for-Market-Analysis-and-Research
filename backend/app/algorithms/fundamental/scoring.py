"""Deterministic and statistical financial-health scoring algorithms for M3."""
from __future__ import annotations

import math
from typing import Any

from app.algorithms.common.dataset import is_financial_services

ALGORITHM_VERSION = "1.0.0"


def _finite(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    fv = float(val)
    return fv if math.isfinite(fv) else None


def _scale_linear(value: float | None, low: float, high: float, higher_is_better: bool = True) -> float | None:
    fv = _finite(value)
    if fv is None or high == low:
        return None
    ratio = (fv - low) / (high - low) if higher_is_better else (high - fv) / (high - low)
    return max(0.0, min(100.0, ratio * 100.0))


def _avg_scores(pairs: list[tuple[float | None, float, float, bool]]) -> float | None:
    vals = [_scale_linear(v, lo, hi, hib) for v, lo, hi, hib in pairs]
    valid_vals = [x for x in vals if x is not None]
    if not valid_vals:
        return None
    return sum(valid_vals) / len(valid_vals)


def weighted_health_score(
    metrics: dict[str, float | None],
    sector: str | None = None,
) -> dict[str, Any]:
    """Composite 0-100 financial health score across 5 fundamental dimensions.

    Missing values are excluded from dimension averages and weights are
    re-normalized over available dimensions rather than substituting zeros.
    """
    fin_serv = is_financial_services(sector)
    limitations: list[str] = []

    dimensions: dict[str, tuple[float, float | None]] = {
        "growth": (
            0.20,
            _avg_scores([
                (metrics.get("revenue_growth"), -0.10, 0.25, True),
                (metrics.get("net_income_growth"), -0.20, 0.30, True),
            ]),
        ),
        "profitability": (
            0.25,
            _avg_scores([
                (metrics.get("net_margin"), -0.05, 0.25, True),
                (metrics.get("roe"), 0.0, 0.25, True),
                (metrics.get("roa"), 0.0, 0.15, True),
            ]),
        ),
        "leverage": (
            0.20,
            _avg_scores([
                (metrics.get("debt_to_assets"), 0.0, 0.80, False),
            ])
            if fin_serv
            else _avg_scores([
                (metrics.get("debt_to_equity"), 0.0, 2.0, False),
                (metrics.get("debt_to_assets"), 0.0, 0.80, False),
            ]),
        ),
        "liquidity": (
            0.15,
            None
            if fin_serv
            else _avg_scores([
                (metrics.get("current_ratio"), 0.5, 2.5, True),
                (metrics.get("interest_coverage"), 1.0, 10.0, True),
            ]),
        ),
        "cash_quality": (
            0.20,
            _avg_scores([
                (metrics.get("cash_conversion"), 0.0, 1.2, True),
                (metrics.get("fcf_margin"), -0.05, 0.20, True),
            ]),
        ),
    }

    if fin_serv:
        limitations.append(
            "Weighted score excludes debt-to-equity, current ratio, and interest coverage for Financial Services"
        )

    applicable_weight = sum(w for k, (w, _) in dimensions.items() if not (fin_serv and k == "liquidity"))
    available_dims = {k: (w, s) for k, (w, s) in dimensions.items() if s is not None}
    available_weight = sum(w for w, _ in available_dims.values())
    availability = (available_weight / applicable_weight) if applicable_weight > 0 else 0.0

    dimension_scores = {k: (round(s, 2) if s is not None else None) for k, (_, s) in dimensions.items()}

    if len(available_dims) < 2 or availability < 0.40:
        limitations.append("Insufficient fundamental dimensions to compute weighted health score")
        return {
            "algorithm": "weighted_health_score",
            "version": ALGORITHM_VERSION,
            "status": "insufficient_data",
            "score": None,
            "band": None,
            "feature_availability": round(availability, 4),
            "dimension_scores": dimension_scores,
            "limitations": limitations,
        }

    composite = sum(w * s for w, s in available_dims.values()) / available_weight
    band = "strong" if composite >= 70.0 else "moderate" if composite >= 45.0 else "weak"
    return {
        "algorithm": "weighted_health_score",
        "version": ALGORITHM_VERSION,
        "status": "computed",
        "score": round(composite, 2),
        "band": band,
        "feature_availability": round(availability, 4),
        "dimension_scores": dimension_scores,
        "limitations": limitations,
    }


def altman_z_score(
    raw_inputs: dict[str, float | None],
    sector: str | None = None,
    variant: str = "auto",
) -> dict[str, Any]:
    """Compute Altman Z-Score (1968 public manufacturing) or Z''-Score (1995 non-manufacturing).

    Explicitly refused for Financial Services and whenever required accounting inputs
    (such as retained_earnings, working_capital, or total_assets) are missing.
    """
    if is_financial_services(sector):
        return {
            "algorithm": "altman_z_score",
            "version": ALGORITHM_VERSION,
            "status": "not_applicable",
            "variant": None,
            "score": None,
            "zone": None,
            "missing_inputs": [],
            "reason": "Altman Z-Score is not applicable to Financial Services institutions.",
        }

    assets = _finite(raw_inputs.get("total_assets"))
    liab = _finite(raw_inputs.get("total_liabilities"))
    wc = _finite(raw_inputs.get("working_capital"))
    if wc is None:
        ca = _finite(raw_inputs.get("current_assets"))
        cl = _finite(raw_inputs.get("current_liabilities"))
        wc = (ca - cl) if ca is not None and cl is not None else None
    re_val = _finite(raw_inputs.get("retained_earnings"))
    ebit = _finite(raw_inputs.get("ebit"))
    rev = _finite(raw_inputs.get("revenue"))
    mcap = _finite(raw_inputs.get("market_cap"))
    equity = _finite(raw_inputs.get("total_equity"))

    chosen = variant
    if chosen == "auto":
        chosen = "public_manufacturing" if (mcap is not None and rev is not None) else "non_manufacturing"
    if chosen not in ("public_manufacturing", "non_manufacturing"):
        raise ValueError(f"Unsupported Altman Z-Score variant: {chosen}")

    missing: list[str] = []
    if assets is None or assets <= 0:
        missing.append("total_assets")
    if liab is None or liab <= 0:
        missing.append("total_liabilities")
    if wc is None:
        missing.append("working_capital")
    if re_val is None:
        missing.append("retained_earnings")
    if ebit is None:
        missing.append("ebit")
    if chosen == "public_manufacturing":
        if mcap is None:
            missing.append("market_cap")
        if rev is None:
            missing.append("revenue")
    else:
        if equity is None:
            missing.append("total_equity")

    if missing:
        return {
            "algorithm": "altman_z_score",
            "version": ALGORITHM_VERSION,
            "status": "incomplete_inputs",
            "variant": chosen,
            "score": None,
            "zone": None,
            "missing_inputs": missing,
            "reason": f"Missing required accounting inputs: {', '.join(missing)}.",
        }

    x1 = wc / assets
    x2 = re_val / assets
    x3 = ebit / assets

    if chosen == "public_manufacturing":
        x4 = mcap / liab
        x5 = rev / assets
        z = 1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * x4 + 1.0 * x5
        zone = "safe" if z > 2.99 else "grey" if z >= 1.81 else "distress"
    else:
        x4 = equity / liab
        z = 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4
        zone = "safe" if z > 2.60 else "grey" if z >= 1.10 else "distress"

    return {
        "algorithm": "altman_z_score",
        "version": ALGORITHM_VERSION,
        "status": "computed",
        "variant": chosen,
        "score": round(z, 4),
        "zone": zone,
        "missing_inputs": [],
        "reason": None,
    }

