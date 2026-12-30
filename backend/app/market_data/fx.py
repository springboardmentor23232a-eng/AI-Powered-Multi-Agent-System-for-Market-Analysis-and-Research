"""Exchange rates, for valuation ratios when a share's price and its financial statements use different currencies
(an ADR or a cross-listing: INFY.NS trades in INR but Infosys reports in USD).

Only per-share figures are converted (EPS, book value per share), so P/E and P/B compare like with like. Ratios inside the
statements (margins, ROE, debt-to-equity, growth) need no conversion. The rate, its date and its source are kept with the
result and cited; when no rate can be fetched the ratios stay "not available" with the reason.
"""

from pydantic import BaseModel

from app.market_data.base import ProviderError, SourceInfo


class FxRate(BaseModel):
    base: str  # the statements' currency, e.g. USD
    quote: str  # the price's currency, e.g. INR
    rate: float  # 1 base = rate quote
    date: str  # trading day of the rate (ISO)
    symbol: str  # provider symbol, e.g. USDINR=X
    provider: str  # e.g. Yahoo Finance
    source: SourceInfo

    @property
    def rate_text(self) -> str:
        return format_rate(self.rate)

    @property
    def label(self) -> str:
        """converted at 1 USD = 85.20 INR (Yahoo Finance, 2026-12-29)"""
        return f"converted at 1 {self.base} = {self.rate_text} {self.quote} ({self.provider}, {self.date})"


def format_rate(rate: float) -> str:
    if rate >= 10:
        return f"{rate:,.2f}"
    if rate >= 1:
        return f"{rate:.4f}"
    return f"{rate:.6f}"


def get_fx(provider, base: str | None, quote: str | None, on: str | None = None) -> tuple[FxRate | None, str | None]:
    """(rate, None) or (None, reason). Never raises: a missing rate must not stop an analysis."""
    if not base or not quote:
        return None, "the currency of the price or of the statements is not known"
    if base.upper() == quote.upper():
        return None, None
    getter = getattr(provider, "get_fx_rate", None)
    if getter is None:
        return None, f"the data source ({getattr(provider, 'name', 'provider')}) has no exchange rates"
    try:
        return getter(base.upper(), quote.upper(), on), None
    except ProviderError as exc:
        return None, f"the {base.upper()}/{quote.upper()} exchange rate could not be fetched ({exc})"
    except Exception as exc:  # a provider bug must not break the analysis
        return None, f"the {base.upper()}/{quote.upper()} exchange rate could not be fetched ({type(exc).__name__}: {exc})"
