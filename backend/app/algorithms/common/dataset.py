"""Reproducible financial feature dataset preparation for M3 Fundamental algorithms.

Preserves missing values as None / NaN (never substituting 0 for unavailable data)
and records fiscal period, currency, units, and provenance for every observation.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any

from app.tools import fundamentals as ftools

FEATURE_NAMES: tuple[str, ...] = (
    "revenue_growth",
    "net_income_growth",
    "gross_margin",
    "operating_margin",
    "net_margin",
    "debt_to_equity",
    "debt_to_assets",
    "current_ratio",
    "interest_coverage",
    "cash_conversion",
    "fcf_margin",
    "roe",
    "roa",
    "working_capital_to_assets",
    "ebit_to_assets",
    "sales_to_assets",
    "equity_to_liabilities",
)

FINANCIAL_SERVICES_EXCLUDED_FEATURES: frozenset[str] = frozenset({
    "gross_margin",
    "debt_to_equity",
    "current_ratio",
    "interest_coverage",
    "working_capital_to_assets",
})


def _clean_float(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    fv = float(val)
    return fv if math.isfinite(fv) else None


def is_financial_services(sector: str | None) -> bool:
    return isinstance(sector, str) and sector.strip().casefold() == "financial services"


@dataclass
class FinancialFeatureRecord:
    """Single standardized company-fiscal-year observation."""

    ticker: str
    market: str
    fiscal_year: int
    currency: str | None
    sector: str | None
    units: str = "ratios_and_currency_units"
    provenance: dict[str, Any] = field(default_factory=dict)
    features: dict[str, float | None] = field(default_factory=dict)
    raw_inputs: dict[str, float | None] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def feature_availability(self) -> float:
        applicable = [
            k for k in FEATURE_NAMES
            if not (is_financial_services(self.sector) and k in FINANCIAL_SERVICES_EXCLUDED_FEATURES)
        ]
        if not applicable:
            return 0.0
        present = sum(1 for k in applicable if self.features.get(k) is not None)
        return present / len(applicable)


def extract_feature_record(
    ticker: str,
    market: str,
    profile: dict[str, Any],
    annual: list[dict[str, Any]],
    provenance: dict[str, Any] | None = None,
) -> FinancialFeatureRecord | None:
    """Build one FinancialFeatureRecord from the latest complete fiscal year."""
    valid_years = [
        y for y in (annual or [])
        if isinstance(y, dict)
        and isinstance(y.get("year"), int)
        and not isinstance(y.get("year"), bool)
        and _clean_float(y.get("revenue")) is not None
        and _clean_float(y.get("net_income")) is not None
    ]
    if not valid_years:
        return None

    sorted_years = sorted(valid_years, key=lambda y: -y["year"])
    cur = sorted_years[0]
    fy = cur["year"]
    prev = next((y for y in annual if isinstance(y, dict) and y.get("year") == fy - 1), {})

    sector = profile.get("sector") if isinstance(profile.get("sector"), str) else None
    currency = profile.get("currency") if isinstance(profile.get("currency"), str) else None
    fin_serv = is_financial_services(sector)

    rev = _clean_float(cur.get("revenue"))
    prev_rev = _clean_float(prev.get("revenue"))
    ni = _clean_float(cur.get("net_income"))
    prev_ni = _clean_float(prev.get("net_income"))
    gp = _clean_float(cur.get("gross_profit"))
    op_inc = _clean_float(cur.get("operating_income"))
    ebit = _clean_float(cur.get("ebit")) if _clean_float(cur.get("ebit")) is not None else op_inc
    int_exp = _clean_float(cur.get("interest_expense"))
    assets = _clean_float(cur.get("total_assets"))
    prev_assets = _clean_float(prev.get("total_assets"))
    liab = _clean_float(cur.get("total_liabilities"))
    curr_assets = _clean_float(cur.get("current_assets"))
    curr_liab = _clean_float(cur.get("current_liabilities"))
    debt = _clean_float(cur.get("total_debt"))
    equity = _clean_float(cur.get("total_equity"))
    prev_equity = _clean_float(prev.get("total_equity"))
    ocf = _clean_float(cur.get("operating_cash_flow"))
    fcf = _clean_float(cur.get("free_cash_flow"))
    retained_earnings = _clean_float(cur.get("retained_earnings"))
    market_cap = _clean_float(profile.get("marketCap"))

    working_capital = (
        (curr_assets - curr_liab)
        if curr_assets is not None and curr_liab is not None and not fin_serv
        else None
    )

    features: dict[str, float | None] = {
        "revenue_growth": ftools.growth_rate(rev, prev_rev),
        "net_income_growth": ftools.growth_rate(ni, prev_ni),
        "gross_margin": None if fin_serv else ftools.margin(gp, rev),
        "operating_margin": ftools.margin(op_inc, rev),
        "net_margin": ftools.margin(ni, rev),
        "debt_to_equity": None if fin_serv else ftools.debt_to_equity(debt, equity),
        "debt_to_assets": ftools.debt_to_assets(debt, assets),
        "current_ratio": None if fin_serv else ftools.current_ratio(curr_assets, curr_liab),
        "interest_coverage": None if fin_serv else ftools.interest_coverage(ebit, int_exp),
        "cash_conversion": ftools.cash_conversion(ocf, ni),
        "fcf_margin": ftools.margin(fcf, rev),
        "roe": ftools.roe(ni, equity, prev_equity),
        "roa": ftools.roa(ni, assets, prev_assets),
        "working_capital_to_assets": (
            (working_capital / assets) if working_capital is not None and assets is not None and assets > 0 else None
        ),
        "ebit_to_assets": (ebit / assets) if ebit is not None and assets is not None and assets > 0 else None,
        "sales_to_assets": (rev / assets) if rev is not None and assets is not None and assets > 0 else None,
        "equity_to_liabilities": (
            (equity / liab) if equity is not None and liab is not None and liab > 0 else None
        ),
    }

    raw_inputs: dict[str, float | None] = {
        "revenue": rev,
        "net_income": ni,
        "ebit": ebit,
        "total_assets": assets,
        "total_liabilities": liab,
        "current_assets": curr_assets,
        "current_liabilities": curr_liab,
        "working_capital": working_capital,
        "total_debt": debt,
        "total_equity": equity,
        "retained_earnings": retained_earnings,
        "market_cap": market_cap,
        "operating_cash_flow": ocf,
        "free_cash_flow": fcf,
    }

    return FinancialFeatureRecord(
        ticker=ticker,
        market=market,
        fiscal_year=fy,
        currency=currency,
        sector=sector,
        provenance=dict(provenance or {}),
        features=features,
        raw_inputs=raw_inputs,
    )


def build_fundamental_dataset(
    observations: list[dict[str, Any]],
) -> list[FinancialFeatureRecord]:
    """Build a list of standardized FinancialFeatureRecord objects from raw snapshots."""
    records: list[FinancialFeatureRecord] = []
    for obs in observations:
        rec = extract_feature_record(
            ticker=str(obs["ticker"]),
            market=str(obs.get("market", "NSE")),
            profile=obs.get("profile") or {},
            annual=obs.get("annual") or [],
            provenance=obs.get("provenance"),
        )
        if rec is not None:
            records.append(rec)
    return records

