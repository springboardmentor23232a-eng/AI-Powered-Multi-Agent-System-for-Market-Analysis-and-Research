"""Financial ratios from annual statements. Missing input gives None, never a guess."""


def div(a, b):
    return None if a is None or b is None or b == 0 else a / b


def growth(new, old):
    return None if new is None or old is None or old <= 0 else new / old - 1


def yearly_ratios(f: dict) -> list[dict]:
    out = []
    n = len(f["periods"])
    for i, period in enumerate(f["periods"]):
        g = lambda k: f[k][i]
        prev = lambda k: f[k][i + 1] if i + 1 < n else None
        out.append({
            "period": period,
            "revenue": g("revenue"), "net_income": g("net_income"),
            "revenue_growth": growth(g("revenue"), prev("revenue")),
            "earnings_growth": growth(g("net_income"), prev("net_income")),
            "gross_margin": div(g("gross_profit"), g("revenue")),
            "operating_margin": div(g("operating_income"), g("revenue")),
            "net_margin": div(g("net_income"), g("revenue")),
            "roe": div(g("net_income"), g("equity")) if (g("equity") or 0) > 0 else None,
            "debt_to_equity": div(g("total_debt"), g("equity")) if (g("equity") or 0) > 0 else None,
            "current_ratio": div(g("current_assets"), g("current_liabilities")),
        })
    return out


def valuation(f: dict) -> tuple[dict, list[str]]:
    """P/E and P/B on the latest annual figures (not trailing twelve months)."""
    notes = []
    if f.get("currency") and f.get("financial_currency") and f["currency"] != f["financial_currency"]:
        notes.append(f"P/E and P/B skipped: price is in {f['currency']} but statements are in {f['financial_currency']}")
        return {"pe": None, "pb": None}, notes
    cap = f.get("market_cap")
    ni = f["net_income"][0] if f["periods"] else None
    eq = f["equity"][0] if f["periods"] else None
    pe = div(cap, ni) if ni and ni > 0 else None
    pb = div(cap, eq) if eq and eq > 0 else None
    if pe is None:
        notes.append("P/E unavailable (missing market cap or non-positive earnings)")
    if pb is None:
        notes.append("P/B unavailable (missing market cap or non-positive equity)")
    return {"pe": pe, "pb": pb}, notes
