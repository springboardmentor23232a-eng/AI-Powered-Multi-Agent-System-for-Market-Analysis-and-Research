"""Deterministic fundamental metrics.

Everything numeric in the Fundamental Agent's output comes from here. The LLM
only explains these numbers; it never calculates them.
"""

from datetime import date
from statistics import median

from pydantic import BaseModel

from app.fundamentals import ratios as r
from app.fundamentals.statements import FiscalYear, standardize
from app.market_data.base import CompanyProfile, FinancialStatements
from app.market_data.fx import FxRate, get_fx
from app.ml.registry import StabilityPrediction, predict_stability

_TREND_THRESHOLD = 0.02  # +/-2% counts as flat
_STALE_DAYS = 15 * 31
_BALANCE_TOLERANCE = 0.05
_PEER_TOLERANCE = 0.10


class DataIssue(BaseModel):
    severity: str  # "warning" | "info"
    field: str
    message: str


class YearMetrics(BaseModel):
    period_end: str
    revenue: float | None = None
    gross_profit: float | None = None
    operating_income: float | None = None
    net_income: float | None = None
    shareholders_equity: float | None = None
    total_debt: float | None = None
    free_cash_flow: float | None = None
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_margin: float | None = None
    roe: float | None = None
    roa: float | None = None
    debt_to_equity: float | None = None
    current_ratio: float | None = None
    interest_coverage: float | None = None
    eps: float | None = None
    revenue_growth: float | None = None
    net_income_growth: float | None = None


class GrowthSummary(BaseModel):
    years_covered: int
    revenue_growth_latest: float | None = None
    net_income_growth_latest: float | None = None
    revenue_cagr: float | None = None
    net_income_cagr: float | None = None
    revenue_trend: str = "insufficient_data"  # growing | declining | stable | mixed | insufficient_data
    earnings_trend: str = "insufficient_data"


class Valuation(BaseModel):
    price: float | None = None
    price_currency: str | None = None
    financial_currency: str | None = None
    eps: float | None = None
    eps_basis: str | None = None
    book_value_per_share: float | None = None
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    market_cap: float | None = None
    # Price and statements in different currencies (ADR / cross-listing): EPS and book value per share are converted into
    # the price's currency at this rate (1 financial_currency = fx_rate price_currency), so P/E and P/B compare like with like.
    fx_rate: float | None = None
    fx_pair: str | None = None  # "USD/INR"
    fx_date: str | None = None
    fx_provider: str | None = None
    eps_reported: float | None = None  # in the statements' currency, before conversion
    book_value_per_share_reported: float | None = None
    basis: str | None = None  # "Calculated - converted at 1 USD = 85.20 INR (Yahoo Finance, 2026-12-29)"
    unavailable_reason: str | None = None  # why P/E and P/B are missing, when they are


class FundamentalMetrics(BaseModel):
    ticker: str
    market: str
    company_name: str
    sector: str | None = None
    industry: str | None = None
    currency: str | None = None
    latest_period: str | None = None
    years: list[YearMetrics]
    growth: GrowthSummary
    valuation: Valuation
    issues: list[DataIssue]
    stability_model: StabilityPrediction | None = None  # trained distress-risk classifier (notebook 2)

    @property
    def latest(self) -> YearMetrics | None:
        return self.years[-1] if self.years else None


class PeerSnapshot(BaseModel):
    ticker: str
    market: str
    name: str
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    roe: float | None = None
    net_margin: float | None = None
    debt_to_equity: float | None = None
    revenue_growth: float | None = None
    market_cap: float | None = None  # in the company's quote currency (the peer bubble chart sizes bubbles by it)
    currency: str | None = None
    valuation_basis: str | None = None  # how P/E and P/B were calculated (e.g. converted at an exchange rate)
    valuation_unavailable: str | None = None  # why P/E and P/B are missing


class PeerMetricComparison(BaseModel):
    metric: str
    company_value: float | None
    peer_median: float | None
    peers_with_data: int
    position: str  # above | below | in_line | unavailable


class PeerComparison(BaseModel):
    peers: list[PeerSnapshot]
    comparisons: list[PeerMetricComparison]
    note: str


# ---------------------------------------------------------------------------


def _year_metrics(year: FiscalYear, previous: FiscalYear | None) -> YearMetrics:
    v = year.values
    fcf = v.get("free_cash_flow")
    if fcf is None:
        fcf = r.free_cash_flow(v.get("operating_cash_flow"), v.get("capital_expenditure"))
    eps = v.get("diluted_eps")
    if eps is None:
        eps = r.earnings_per_share(v.get("net_income"), v.get("diluted_shares") or v.get("shares_outstanding"))
    prev = previous.values if previous else {}
    return YearMetrics(
        period_end=year.period_end,
        revenue=v.get("revenue"),
        gross_profit=v.get("gross_profit"),
        operating_income=v.get("operating_income"),
        net_income=v.get("net_income"),
        shareholders_equity=v.get("shareholders_equity"),
        total_debt=v.get("total_debt"),
        free_cash_flow=fcf,
        gross_margin=r.gross_margin(v.get("gross_profit"), v.get("revenue")),
        operating_margin=r.operating_margin(v.get("operating_income"), v.get("revenue")),
        net_margin=r.net_margin(v.get("net_income"), v.get("revenue")),
        roe=r.return_on_equity(v.get("net_income"), v.get("shareholders_equity")),
        roa=r.return_on_assets(v.get("net_income"), v.get("total_assets")),
        debt_to_equity=r.debt_to_equity(v.get("total_debt"), v.get("shareholders_equity")),
        current_ratio=r.current_ratio(v.get("current_assets"), v.get("current_liabilities")),
        interest_coverage=r.interest_coverage(v.get("ebit"), v.get("interest_expense")),
        eps=eps,
        revenue_growth=r.growth_rate(v.get("revenue"), prev.get("revenue")),
        net_income_growth=r.growth_rate(v.get("net_income"), prev.get("net_income")),
    )


def classify_trend(growth_rates: list[float | None]) -> str:
    """From the year-over-year changes of one line (revenue or net income; each is judged on its own):
    higher every year = growing, lower every year = declining, otherwise flat within +/-2% a year = stable, else mixed.
    Revenue of 18.21 -> 18.56 -> 19.28 -> 20.16 (growth 1.9%, 3.9%, 4.6%) rose every year, so it is growing."""
    rates = [g for g in growth_rates if g is not None]
    if not rates:
        return "insufficient_data"
    if all(g > 0 for g in rates):
        return "growing"
    if all(g < 0 for g in rates):
        return "declining"
    if all(abs(g) <= _TREND_THRESHOLD for g in rates):
        return "stable"
    return "mixed"


def _money(v: float, cur: str) -> str:
    return f"{cur} {v:,.2f}"


def _years_between(start: str, end: str) -> float:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days / 365.25


def _data_issues(
    years: list[FiscalYear], metrics: list[YearMetrics], profile: CompanyProfile, today: date,
    fx: FxRate | None = None, fx_error: str | None = None,
) -> list[DataIssue]:
    issues: list[DataIssue] = []
    if not years:
        issues.append(DataIssue(severity="warning", field="financial_statements", message="No annual statements available"))
        return issues
    if len(years) < 2:
        issues.append(
            DataIssue(severity="warning", field="history", message="Only one fiscal year available; growth cannot be computed")
        )

    latest = years[-1]
    lv = latest.values
    key_fields = {
        "revenue": "revenue, margins and growth",
        "net_income": "earnings, margins, ROE and P/E",
        "shareholders_equity": "ROE, debt-to-equity and P/B",
        "total_debt": "debt-to-equity",
        "gross_profit": "gross margin",
        "current_assets": "current ratio",
        "current_liabilities": "current ratio",
        "interest_expense": "interest coverage",
    }
    for field, affects in key_fields.items():
        if lv.get(field) is None:
            issues.append(
                DataIssue(
                    severity="warning",
                    field=field,
                    message=f"{field.replace('_', ' ').capitalize()} not reported for FY ending {latest.period_end}; "
                    f"{affects} unavailable",
                )
            )

    age = (today - date.fromisoformat(latest.period_end)).days
    if age > _STALE_DAYS:
        issues.append(
            DataIssue(
                severity="warning",
                field="latest_period",
                message=f"Latest annual statement is {age} days old (FY ending {latest.period_end}); figures may be outdated",
            )
        )

    for y in years:
        v = y.values
        rev, ni, gp = v.get("revenue"), v.get("net_income"), v.get("gross_profit")
        if rev is not None and ni is not None and rev > 0 and ni > rev:
            issues.append(
                DataIssue(
                    severity="warning",
                    field="net_income",
                    message=f"FY {y.period_end}: net income exceeds revenue - possible one-off gain or data error",
                )
            )
        if rev is not None and gp is not None and gp > rev:
            issues.append(
                DataIssue(severity="warning", field="gross_profit", message=f"FY {y.period_end}: gross profit exceeds revenue")
            )
        eq = v.get("shareholders_equity")
        if eq is not None and eq <= 0:
            issues.append(
                DataIssue(
                    severity="warning",
                    field="shareholders_equity",
                    message=f"FY {y.period_end}: shareholders' equity is zero or negative; ROE, D/E and P/B not meaningful",
                )
            )
        ta, tl = v.get("total_assets"), v.get("total_liabilities")
        if ta and tl is not None and eq is not None:
            gap = abs(ta - (tl + eq)) / ta
            if gap > _BALANCE_TOLERANCE:
                issues.append(
                    DataIssue(
                        severity="info",
                        field="balance_sheet",
                        message=f"FY {y.period_end}: assets differ from liabilities + equity by {gap:.1%} "
                        "(often minority interest; check the filing)",
                    )
                )

    # Cross-check reported EPS against net income / diluted shares
    reported, ni, shares = lv.get("diluted_eps"), lv.get("net_income"), lv.get("diluted_shares")
    computed = r.earnings_per_share(ni, shares)
    if reported and computed and abs(reported - computed) / abs(reported) > 0.10:
        issues.append(
            DataIssue(
                severity="info",
                field="eps",
                message=f"Reported diluted EPS ({reported:.2f}) differs from net income / diluted shares "
                f"({computed:.2f}) by more than 10%",
            )
        )

    if profile.currency and profile.financial_currency and profile.currency != profile.financial_currency:
        head = f"Shares trade in {profile.currency} but statements are in {profile.financial_currency} (likely an ADR or cross-listing)"
        if fx is not None:
            msg = f"{head}; EPS and book value per share were {fx.label} for P/E and P/B. Margins, ROE and growth need no conversion"
        else:
            msg = f"{head}; P/E and P/B not computed: {fx_error or 'no exchange rate was available'}"
        issues.append(DataIssue(severity="warning", field="currency", message=msg))
    if profile.current_price is None:
        issues.append(DataIssue(severity="warning", field="price", message="Current price unavailable; valuation ratios not computed"))
    return issues


def compute_fundamental_metrics(
    profile: CompanyProfile,
    financials: FinancialStatements,
    price: float | None = None,
    today: date | None = None,
    fx: FxRate | None = None,
    fx_error: str | None = None,
) -> FundamentalMetrics:
    """`fx`: rate from the statements' currency to the price's currency, needed only when they differ (see market_data.fx);
    without it P/E and P/B stay unavailable and `fx_error` says why."""
    today = today or date.today()
    years = standardize(financials)
    yearly = [_year_metrics(y, years[i - 1] if i else None) for i, y in enumerate(years)]

    growth = GrowthSummary(years_covered=len(yearly))
    if yearly:
        latest = yearly[-1]
        growth.revenue_growth_latest = latest.revenue_growth
        growth.net_income_growth_latest = latest.net_income_growth
        growth.revenue_trend = classify_trend([y.revenue_growth for y in yearly[1:]])
        growth.earnings_trend = classify_trend([y.net_income_growth for y in yearly[1:]])
        if len(yearly) >= 2:
            span = _years_between(yearly[0].period_end, latest.period_end)
            growth.revenue_cagr = r.cagr(yearly[0].revenue, latest.revenue, span)
            growth.net_income_cagr = r.cagr(yearly[0].net_income, latest.net_income, span)

    price = price if price is not None else profile.current_price
    if profile.current_price is None and price is not None:
        profile = profile.model_copy(update={"current_price": price})
    valuation = Valuation(
        price=price,
        price_currency=profile.currency,
        financial_currency=profile.financial_currency or profile.currency,
        market_cap=profile.market_cap,
    )
    mixed = bool(profile.currency and profile.financial_currency and profile.currency != profile.financial_currency)
    usable_fx = fx if (mixed and fx is not None and fx.base == profile.financial_currency.upper()
                       and fx.quote == profile.currency.upper() and fx.rate > 0) else None
    if mixed and fx is not None and usable_fx is None:
        fx, fx_error = None, f"the exchange rate {fx.base}/{fx.quote} does not match {profile.financial_currency}/{profile.currency}"
    if mixed and usable_fx is None:
        valuation.unavailable_reason = (f"Shares trade in {profile.currency} but statements are in {profile.financial_currency}, and "
                                        f"{fx_error or 'no exchange rate was available'}")
    if yearly and (not mixed or usable_fx is not None):
        latest_v = years[-1].values
        shares = profile.shares_outstanding or latest_v.get("shares_outstanding")
        eps = yearly[-1].eps
        bvps = r.book_value_per_share(latest_v.get("shareholders_equity"), shares)
        valuation.eps_basis = f"Annual diluted EPS, FY ending {yearly[-1].period_end}"
        if usable_fx is not None:
            conv = usable_fx.rate
            valuation.eps_reported, valuation.book_value_per_share_reported = eps, bvps
            eps = eps * conv if eps is not None else None
            bvps = bvps * conv if bvps is not None else None
            valuation.fx_rate, valuation.fx_pair, valuation.fx_date = conv, f"{usable_fx.base}/{usable_fx.quote}", usable_fx.date
            valuation.fx_provider = usable_fx.provider
            valuation.basis = f"Calculated - {usable_fx.label}"
            valuation.eps_basis += (f" ({_money(valuation.eps_reported, usable_fx.base)} reported, {usable_fx.label})"
                                    if valuation.eps_reported is not None else f" ({usable_fx.label})")
        else:
            valuation.basis = "Calculated - price and statements in the same currency"
        valuation.eps, valuation.book_value_per_share = eps, bvps
        valuation.pe_ratio = r.price_to_earnings(price, valuation.eps)
        valuation.pb_ratio = r.price_to_book(price, valuation.book_value_per_share)
    fx = usable_fx

    try:
        stability = predict_stability(years[-1].values) if years else None
    except Exception as exc:  # a model problem must never break the analysis
        stability = StabilityPrediction(available=False, reason=f"Model error: {exc}")

    return FundamentalMetrics(
        stability_model=stability,
        ticker=profile.ticker,
        market=profile.market.value,
        company_name=profile.name,
        sector=profile.sector,
        industry=profile.industry,
        currency=profile.financial_currency or profile.currency,
        latest_period=yearly[-1].period_end if yearly else None,
        years=yearly,
        growth=growth,
        valuation=valuation,
        issues=_data_issues(years, yearly, profile, today, fx, fx_error),
    )


def metrics_with_fx(provider, profile: CompanyProfile, financials: FinancialStatements, price: float | None = None,
                    today: date | None = None) -> tuple[FundamentalMetrics, list]:
    """compute_fundamental_metrics, fetching an exchange rate first when the price and the statements use different
    currencies. Returns the metrics and the sources to cite (the rate's source, when one was used)."""
    fx, fx_error = None, None
    if profile.currency and profile.financial_currency and profile.currency != profile.financial_currency:
        fx, fx_error = get_fx(provider, profile.financial_currency, profile.currency)
    metrics = compute_fundamental_metrics(profile, financials, price=price, today=today, fx=fx, fx_error=fx_error)
    return metrics, ([fx.source] if fx is not None and metrics.valuation.fx_rate is not None else [])


def peer_snapshot(metrics: FundamentalMetrics) -> PeerSnapshot:
    latest = metrics.latest
    return PeerSnapshot(
        ticker=metrics.ticker,
        market=metrics.market,
        name=metrics.company_name,
        pe_ratio=metrics.valuation.pe_ratio,
        pb_ratio=metrics.valuation.pb_ratio,
        roe=latest.roe if latest else None,
        net_margin=latest.net_margin if latest else None,
        debt_to_equity=latest.debt_to_equity if latest else None,
        revenue_growth=latest.revenue_growth if latest else None,
        market_cap=metrics.valuation.market_cap,
        currency=metrics.valuation.price_currency,
        valuation_basis=metrics.valuation.basis if metrics.valuation.fx_rate is not None else None,
        valuation_unavailable=metrics.valuation.unavailable_reason,
    )


def compare_with_peers(company: PeerSnapshot, peers: list[PeerSnapshot]) -> PeerComparison:
    comparisons = []
    for metric in ("pe_ratio", "pb_ratio", "roe", "net_margin", "debt_to_equity", "revenue_growth"):
        values = [getattr(p, metric) for p in peers if getattr(p, metric) is not None]
        mine = getattr(company, metric)
        med = median(values) if values else None
        if mine is None or med is None:
            position = "unavailable"
        elif med == 0:
            position = "above" if mine > 0 else "below" if mine < 0 else "in_line"
        else:
            diff = (mine - med) / abs(med)
            position = "in_line" if abs(diff) <= _PEER_TOLERANCE else "above" if diff > 0 else "below"
        comparisons.append(
            PeerMetricComparison(
                metric=metric, company_value=mine, peer_median=med, peers_with_data=len(values), position=position
            )
        )
    note = (
        "Peer medians use each peer's latest annual statements and current price. "
        "'in_line' means within 10% of the median."
    )
    if not peers:
        note = "No comparable peer data was available."
    return PeerComparison(peers=peers, comparisons=comparisons, note=note)
