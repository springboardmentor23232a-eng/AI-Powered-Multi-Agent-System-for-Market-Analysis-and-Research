from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from math import sqrt

from urllib.parse import urlsplit

from .fundamentals import FundamentalsUnavailable, fundamental_report, number
from .news_sentiment import analyze_news
from .technical import technical_analysis
from .yahoo_finance import yahoo_finance_service


def assess_risk(report):
    annual = report["history"][0]
    company = report["company"]
    technical = report["technical"]
    news = report["news_sentiment"]
    flags, conflicts, limitations = [], [], []
    financial_tests = (
        ("net_income", lambda value: value <= 0, "Zero or negative annual net income."),
        ("current_ratio", lambda value: value < 1, "Reported current liabilities exceed current assets."),
        ("equity", lambda value: value <= 0, "Reported book equity is zero or negative."),
        ("operating_cash_flow", lambda value: value < 0, "Operating cash flow is negative."),
        ("net_income_growth_pct", lambda value: value < 0, "Net income declined year over year."),
    )
    missing, stale, financial_checks = [], [], []
    for key, risky, message in financial_tests:
        value = number(annual.get(key))
        financial_checks.append({"metric": key, "value": value,
                                 "status": "missing" if value is None else ("flagged" if risky(value) else "within threshold")})
        if value is None:
            missing.append(key.replace("_", " "))
        elif risky(value):
            flags.append(message)
    if missing:
        limitations.append("Missing financial inputs: " + ", ".join(missing) + ".")

    close_rows = technical.get("history") or report["prices"].get("bars") or []
    observations = [(row, value) for row in close_rows
                    if (value := number(row.get("close"))) is not None and value > 0]
    closes = [value for _, value in observations]
    volatility = number((technical.get("latest") or {}).get("volatility20"))
    if volatility is not None:
        volatility *= 100
    elif not technical.get("history") and report["prices"].get("metrics"):
        volatility = number(report["prices"]["metrics"].get("volatility_pct"))
    peak, drawdown = None, None
    risk_history = []
    if len(closes) >= 2:
        peak = closes[0]
        drawdown = 0.0
        for row, close in observations:
            peak = max(peak, close)
            decline = 100 * (close / peak - 1)
            drawdown = min(drawdown, decline)
            daily_volatility = number(row.get("volatility20"))
            if row.get("date"):
                risk_history.append({"date": row["date"], "drawdown_pct": decline,
                                     "volatility_pct": daily_volatility * 100 if daily_volatility is not None else None})
    if volatility is None or drawdown is None:
        limitations.append("Available prices were insufficient for one or both historical risk metrics.")
    if volatility is not None and volatility >= 25:
        flags.append("Annualized historical volatility is at least 25%.")

    forecast = technical.get("forecast") or {}
    next_session = forecast.get("next_session") or {}
    if next_session.get("above_sma50") is True and any(
        number(annual.get(key)) is not None and annual[key] < 0
        for key in ("net_income", "net_income_growth_pct")
    ):
        conflicts.append("The next-session model points above SMA50 while the annual statements show a loss or declining earnings. These signals cover different time horizons.")
    for conflict in news.get("conflicting_reports", []):
        conflicts.append(f"Publisher headlines disagree on approval status for {conflict['subject']}. Review the sources in the news section.")
    if any(item.get("uncertain") for item in news.get("events", [])):
        limitations.append("Some event headlines use tentative or unconfirmed language.")
    if news.get("events") and any("Regulatory or listing development" in item["categories"] for item in news["events"]):
        flags.append("A retrieved headline flagged a regulatory or listing development. Review the linked source and confirm the impact.")
    if news.get("status") != "ready":
        limitations.append("Recent news sentiment coverage is incomplete.")
    if (news.get("official_announcements") or {}).get("status") != "ready":
        limitations.append("Official announcements were unavailable or had no matching filings in the returned window.")
    if report["prediction"].get("class_id") is None:
        limitations.append(report["prediction"].get("reason") or "The profitability forecast is unavailable.")

    today = datetime.now(timezone.utc).date()
    as_of = technical.get("as_of") or (close_rows[-1]["date"] if close_rows else None)
    if as_of and (today - date.fromisoformat(as_of)).days > 7:
        stale.append(f"Latest price observation is dated {as_of}, over seven calendar days before this assessment.")
    if annual.get("year") is not None and today.year - annual["year"] >= 2:
        stale.append(f"FY{annual['year']} financial statements are historical and may omit recent developments.")
    sector = company.get("sector")
    if not sector and company.get("category") != company.get("market"):
        sector = company.get("category")
    peer_margins = [value for item in report["peers"] if (value := number(item.get("net_margin"))) is not None]
    own_margin = number(annual.get("net_margin"))
    sector_risk = "Comparable sector profitability was unavailable."
    if peer_margins and own_margin is not None:
        average = sum(peer_margins) / len(peer_margins)
        sector_risk = f"Net margin is {own_margin:.1f}% versus {average:.1f}% across {len(peer_margins)} comparable peers."
        if own_margin < average:
            flags.append("Net margin trails the selected same-category peers.")

    scenarios = []
    if volatility is not None and closes:
        daily_move = volatility / sqrt(252)
        scenarios = [{"label": label, "change_pct": change, "price": closes[-1] * (1 + change / 100)}
                     for label, change in (("Downside", -min(daily_move, 100)), ("Unchanged", 0.0), ("Upside", daily_move))]
    return {
        "flags": flags, "conflicts": conflicts, "limitations": limitations,
        "data_quality": {"missing": missing, "outdated": stale}, "history": risk_history,
        "financial_checks": financial_checks, "financial_currency": company.get("currency"),
        "metrics": {"volatility_pct": volatility, "max_drawdown_pct": drawdown, "sessions": len(closes),
                    "as_of": as_of, "source": technical.get("source") if technical.get("history") else report["prices"].get("source")},
        "sector": sector, "sector_risk": sector_risk, "scenarios": scenarios,
        "scenario_basis": "One-session sensitivity using one historical daily standard deviation. These are illustrative shocks.",
        "currency": technical.get("currency") if technical.get("history") else "USD",
    }


def _yahoo_source(data):
    url = data.get("source_url")
    return bool(url and urlsplit(url).hostname == "finance.yahoo.com")


def assess_public_risk(report, *, retrieve_statements=True):
    company = report["company"]
    statements = report if _yahoo_source(company) else None
    if statements is None and retrieve_statements:
        try:
            statements = fundamental_report(company["ticker"], report["year"], company["market"], "live")
        except FundamentalsUnavailable:
            statements = None

    if statements and not _yahoo_source(statements["company"]):
        statements = None

    technical = report["technical"]
    public_prices = technical if _yahoo_source(technical) and not technical.get("fallback") else {}
    public_inputs = {
        "company": statements["company"] if statements else company,
        "history": statements["history"] if statements else [{"year": report["year"]}],
        "peers": statements["peers"] if statements else [],
        "prediction": statements["prediction"] if statements else {"class_id": None},
        "technical": public_prices,
        "prices": {},
        "news_sentiment": report["news_sentiment"],
    }
    risk = assess_risk(public_inputs)
    risk["input_policy"] = "published_sources"
    risk["sources"] = []
    if public_prices.get("history"):
        risk["sources"].append({"label": "Yahoo Finance historical prices", "url": public_prices["source_url"]})
    else:
        risk["data_quality"]["missing"].append("Yahoo Finance historical prices")
    if statements:
        risk["sources"].append({"label": "Yahoo Finance annual financial statements", "url": statements["company"]["source_url"]})
    else:
        year_label = f" for FY{report['year']}" if report["year"] is not None else ""
        risk["data_quality"]["missing"].append(f"Yahoo Finance annual statements{year_label}")
    profile_url = public_inputs["company"].get("profile_url")
    if profile_url:
        risk["sources"].append({"label": "Yahoo Finance company profile", "url": profile_url})
    return risk


def _public_profile(ticker, market):
    try:
        profile = yahoo_finance_service.get_company_profile(ticker, market)
    except Exception:
        return {}
    if not _yahoo_source(profile):
        return {}
    fields = {key: profile[key] for key in ("sector", "industry") if profile.get(key) not in (None, "", "N/A")}
    return {**fields, "profile_url": profile["source_url"]} if fields else {}


def company_risk(ticker, market):
    with ThreadPoolExecutor(max_workers=4) as pool:
        statements_task = pool.submit(fundamental_report, ticker, None, market, "live")
        technical_task = pool.submit(technical_analysis, ticker, market)
        profile_task = pool.submit(_public_profile, ticker, market)
        news_task = pool.submit(analyze_news, ticker, market, include_official=False)
        try:
            statements = statements_task.result()
        except FundamentalsUnavailable:
            statements = None
        technical = technical_task.result()
        news = news_task.result()
        profile = profile_task.result()
    report = statements or {
        "company": {"ticker": technical.get("ticker") or ticker,
                    "company_name": technical.get("company_name") or ticker,
                    "market": technical.get("market") or market},
        "year": None,
    }
    report = {**report, "company": {**report["company"], **profile}}
    inputs = {**report, "technical": technical, "news_sentiment": news}
    return {"company": report["company"], "year": report["year"],
            "assessment": assess_public_risk(inputs, retrieve_statements=False)}
