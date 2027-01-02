import csv
import logging
import math
import re
from datetime import date, datetime, timezone
from functools import lru_cache
from time import monotonic

import joblib
import pandas as pd

from ..config import BACKEND_DIR, settings
from .yahoo_finance import StockNotFoundError, yahoo_finance_service

DATA_DIR = BACKEND_DIR / "data"
SOURCE = "Financial Statements.csv"
FORECAST_YEAR = 2026
logger = logging.getLogger(__name__)

# The fitted pipeline uses USD millions for statement totals.
FORECAST_TOTALS = {
    "Revenue": "Total Revenue", "Gross Profit": "Gross Profit",
    "Net Income": "Net Income", "EBITDA": "EBITDA",
    "Share Holder Equity": "Stockholders Equity",
    "Cash Flow from Operating": "Operating Cash Flow",
    "Cash Flow from Investing": "Investing Cash Flow",
    "Cash Flow from Financial Activities": "Financing Cash Flow",
}
# Display aliases for tickers in the training file. These are local catalog metadata.
COMPANIES = {
    "AAPL": ("Apple Inc.", "NASDAQ"), "AIG": ("American International Group", "NYSE"),
    "AMZN": ("Amazon.com", "NASDAQ"), "BCS": ("Barclays ADR", "NYSE"),
    "GOOG": ("Alphabet Inc.", "NASDAQ"), "INTC": ("Intel Corporation", "NASDAQ"),
    "MCD": ("McDonald's Corporation", "NYSE"), "MSFT": ("Microsoft Corporation", "NASDAQ"),
    "NVDA": ("NVIDIA Corporation", "NASDAQ"), "PCG": ("PG&E Corporation", "NYSE"),
    "PYPL": ("PayPal Holdings", "NASDAQ"), "SHLDQ": ("Sears Holdings", "OTC"),
}
METRIC_COLUMNS = {
    "revenue": "Revenue", "net_income": "Net Income", "gross_profit": "Gross Profit",
    "ebitda": "EBITDA", "equity": "Share Holder Equity",
    "operating_cash_flow": "Cash Flow from Operating",
    "investing_cash_flow": "Cash Flow from Investing",
    "financing_cash_flow": "Cash Flow from Financial Activities",
    "market_cap": "Market Cap(in B USD)", "employees": "Number of Employees",
    "eps": "Earning Per Share", "current_ratio": "Current Ratio",
    "debt_equity": "Debt/Equity Ratio", "roe": "ROE", "roa": "ROA",
    "net_margin": "Net Profit Margin", "total_debt": "Total Debt",
}


@lru_cache(maxsize=1)
def load_pipeline():
    return joblib.load(settings.profitability_model_path)


@lru_cache(maxsize=1)
def statements_csv():
    data = pd.read_csv(DATA_DIR / SOURCE)
    data.columns = data.columns.str.strip()
    data["Company"] = data["Company"].str.strip().str.upper()
    return data.sort_values("Year", ascending=False)


def catalog(query="", market="ALL"):
    rows = statements_csv().drop_duplicates("Company").sort_values("Company")
    query = query.strip().casefold()
    result = []
    for row in rows.to_dict("records"):
        ticker = row["Company"]
        company_name, exchange = COMPANIES.get(ticker, (ticker, "DATASET"))
        if query not in ticker.casefold() and query not in company_name.casefold():
            continue
        if market != "ALL" and market != exchange:
            continue
        result.append({
            "ticker": ticker, "company_name": company_name, "market": exchange,
            "exchange": exchange, "category": row["Category"], "currency": "USD",
            "data_source": SOURCE, "retrieved_at": datetime.now(timezone.utc).isoformat(),
        })
    return result


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def ratio(numerator, denominator, scale=1):
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator * scale


def annual_row(row):
    annual = {key: number(row.get(column)) for key, column in METRIC_COLUMNS.items()}
    cap = annual["market_cap"]
    cap_in_millions = cap * 1000 if cap is not None and cap > 0 else None
    annual.update(
        year=int(row["Year"]),
        gross_margin=ratio(annual["gross_profit"], annual["revenue"], 100),
        pe=ratio(cap_in_millions, annual["net_income"]),
        pb=ratio(cap_in_millions, annual["equity"]),
    )
    return annual


@lru_cache(maxsize=64)
def forecast_statements(ticker, market, cache_hour):
    statements = yahoo_finance_service.get_financial_statements(ticker, market, include_raw=True)
    raw = statements.get("raw_statements") or {}
    if not any(number(row.get(key)) is not None for row in raw.values()
               for key in ("Total Revenue", "Operating Revenue", "Net Income")):
        # Do not cache a temporary empty provider response for an entire hour.
        raise FundamentalsUnavailable("Yahoo Finance returned no usable annual statements.")
    return statements


def live_forecast(company):
    try:
        statements = get_live_statements(company["ticker"], company["market"])
    except Exception:
        logger.warning("Could not retrieve forecast statements for %s", company["ticker"], exc_info=True)
        statements = None
    return forecast_from_statements(statements)


def get_live_statements(ticker, market):
    return forecast_statements(ticker, market, int(monotonic() // 3600))


def forecast_from_statements(statements):
    if statements is None:
        return forecast({}, reason="FY2026 statements could not be retrieved from Yahoo Finance.")

    source = {
        "name": statements["data_source"],
        "url": statements["source_url"],
        "retrieved_at": statements["retrieval_timestamp"],
    }
    periods = sorted(period for period in statements["raw_statements"]
                     if period.startswith(f"{FORECAST_YEAR}-"))
    if len(periods) != 1:
        return forecast({}, source=source, reason="A single FY2026 annual statement period is required.")
    source["period"] = periods[0]
    if statements["financial_currency"] != "USD":
        return forecast({}, source=source, reason="The model requires confirmed USD financial statements.")

    return forecast(statement_features(statements["raw_statements"][periods[0]]), source=source)


def statement_features(raw):
    def value(*labels):
        for label in labels:
            val = number(raw.get(label))
            if val is not None:
                return val
        return None

    fallback_totals = {
        "Revenue": ("Total Revenue", "Operating Revenue"),
        "Gross Profit": ("Gross Profit",),
        "Net Income": ("Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"),
        "EBITDA": ("EBITDA", "Normalized EBITDA"),
        "Share Holder Equity": ("Stockholders Equity", "Common Stock Equity", "Total Capitalization"),
        "Cash Flow from Operating": ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"),
        "Cash Flow from Investing": ("Investing Cash Flow", "Cash Flow From Continuing Investing Activities"),
        "Cash Flow from Financial Activities": ("Financing Cash Flow", "Cash Flow From Continuing Financing Activities"),
    }
    row = {label: ratio(value(*fields), 1_000_000) for label, fields in fallback_totals.items()}
    earnings = value("Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations")
    equity = value("Stockholders Equity", "Common Stock Equity", "Total Capitalization")
    revenue = value("Total Revenue", "Operating Revenue")
    debt = value("Total Debt", "Long Term Debt", "Long Term Debt And Capital Lease Obligation")
    row.update({
        "Earning Per Share": value("Basic EPS", "Diluted EPS"),
        "Current Ratio": ratio(value("Current Assets"), value("Current Liabilities")),
        "Debt/Equity Ratio": ratio(debt, equity),
        "ROE": ratio(earnings, equity, 100),
        "ROA": ratio(earnings, value("Total Assets"), 100),
        "Net Profit Margin": ratio(earnings, revenue, 100),
        "Free Cash Flow per Share": ratio(value("Free Cash Flow"), value("Basic Average Shares", "Diluted Average Shares")),
    })
    return row


def forecast(row, *, source=None, reason=None):
    pipeline = load_pipeline()
    columns = pipeline.feature_names_in_.tolist()
    features = {column: number(row.get(column)) for column in columns}
    missing = [column for column, value in features.items() if value is None]
    result = {
        "model": "Random Forest", "input_year": FORECAST_YEAR, "target_year": FORECAST_YEAR + 1,
        "class_id": None, "missing_inputs": missing, "reason": reason,
        "inputs": features, "votes": [], "actual_class": None, "source": source,
        "importance": [], "tree_checks": [],
    }
    if reason:
        return result
    if len(columns) - len(missing) < 12 or {"Revenue", "Net Income"}.intersection(missing):
        result["reason"] = "Prediction requires revenue, net income, and at least 12 usable inputs."
        return result
    frame = pd.DataFrame([features], columns=columns, dtype=float)
    forest = pipeline.steps[-1][1]
    result["class_id"] = int(pipeline.predict(frame)[0])
    result["votes"] = [
        {"class_id": int(label), "score": float(score)}
        for label, score in zip(pipeline.classes_, pipeline.predict_proba(frame)[0])
    ]
    transformed = pipeline[:-1].transform(frame)
    scaler = pipeline.steps[-2][1]
    # One fitted tree illustrates how an actual split used this row.
    tree = forest.estimators_[0]
    for node in tree.decision_path(transformed).indices:
        feature_index = tree.tree_.feature[node]
        if feature_index < 0 or len(result["tree_checks"]) == 4:
            break
        threshold = tree.tree_.threshold[node]
        result["tree_checks"].append({
            "feature": columns[feature_index],
            "operator": "≤" if transformed[0, feature_index] <= threshold else ">",
            "threshold": float(threshold * scaler.scale_[feature_index] + scaler.mean_[feature_index]),
        })
    result["importance"] = [
        {"feature": feature, "weight": float(weight)}
        for feature, weight in sorted(zip(columns, forest.feature_importances_), key=lambda item: -item[1])[:5]
    ]
    return result


POSITIVE = {"beats", "growth", "gain", "gains", "surge", "raises", "record", "expands", "profit"}
NEGATIVE = {"misses", "falls", "loss", "losses", "decline", "cuts", "probe", "investigation", "layoffs"}


def news_summary(ticker, through_year):
    path = DATA_DIR / "news.csv"
    if not path.is_file():
        return {"status": "missing", "items": []}
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"ticker", "date", "headline"}.issubset(reader.fieldnames or []):
            return {"status": "invalid", "items": []}
        items = []
        for row in reader:
            title = (row.get("headline") or "").strip()
            if (row.get("ticker") or "").strip().upper() != ticker or not title:
                continue
            try:
                published = date.fromisoformat(row.get("date") or "")
            except ValueError:
                continue
            if published.year > through_year:
                continue
            words = set(re.findall(r"[a-z]+", title.lower()))
            score = len(words & POSITIVE) - len(words & NEGATIVE)
            label = "Positive" if score > 0 else "Negative" if score < 0 else "Neutral"
            items.append({"date": published.isoformat(), "headline": title, "sentiment": label})
    return {"status": "ready", "items": sorted(items, key=lambda item: item["date"], reverse=True)[:10]}


def csv_report(ticker, year=None):
    ticker = ticker.strip().upper()
    company = next((row for row in catalog(ticker) if row["ticker"] == ticker), None)
    if company is None:
        return None
    data = statements_csv()
    rows = data[data["Company"].eq(ticker)].drop_duplicates("Year").to_dict("records")
    by_year = {int(row["Year"]): row for row in rows}
    year = max(by_year) if year is None else year
    if year not in by_year:
        return None
    annual = {fy: annual_row(row) for fy, row in by_year.items() if fy <= year}
    add_growth(annual)

    category = company["category"].strip().casefold()
    peers = data[
        data["Category"].str.strip().str.casefold().eq(category)
        & data["Year"].eq(year) & data["Company"].ne(ticker)
    ].drop_duplicates("Company")
    peers_list = [
        {"ticker": row["Company"], "company_name": COMPANIES.get(row["Company"], (row["Company"],))[0],
         **annual_row(row)}
        for row in peers.to_dict("records")
    ]
    report = {
        "company": company, "fiscal_years": list(by_year), "year": year,
        "history": list(annual.values()),
        "peers": peers_list,
        "prediction": live_forecast(company),
        "news": news_summary(ticker, year),
    }
    report["fundamental"] = fundamental_findings(report)
    return report


def add_growth(annual):
    for fy, row in annual.items():
        previous = annual.get(fy - 1, {})
        for key in ("revenue", "net_income", "operating_cash_flow", "ebitda"):
            change = ratio(row.get(key), previous.get(key), 100)
            row[f"{key}_growth_pct"] = change - 100 if change is not None else None


class FundamentalsUnavailable(Exception):
    pass


def fundamental_report(ticker, year=None, market=None, source=None):
    ticker = ticker.strip().upper()
    if source != "live":
        bundled = csv_report(ticker, year)
        if bundled is not None:
            return bundled

    bundled_company = next((item for item in catalog(ticker) if item["ticker"] == ticker), None)
    exchange = (market or (bundled_company or {}).get("market") or "ALL").strip().upper()
    try:
        statements = get_live_statements(ticker, exchange)
    except StockNotFoundError:
        return None
    except Exception as exc:
        raise FundamentalsUnavailable("Yahoo Finance could not load annual statements. Try again shortly.") from exc

    annual = {}
    for period, raw in sorted(statements["raw_statements"].items(), reverse=True):
        if number(raw.get("Total Revenue")) is None and number(raw.get("Operating Revenue")) is None and number(raw.get("Net Income")) is None:
            continue
        fiscal_year = date.fromisoformat(period).year
        if fiscal_year not in annual:
            row = annual_row({
                "Year": fiscal_year, **statement_features(raw),
                "Total Debt": ratio(number(raw.get("Total Debt")), 1_000_000),
            })
            row["period"] = period
            annual[fiscal_year] = row
    if not annual:
        return None
    if year is None:
        year = max(annual)
    if year not in annual:
        return None
    add_growth(annual)
    currency = statements.get("financial_currency") or yahoo_finance_service._infer_currency(exchange, ticker)
    company = {
        "ticker": statements.get("ticker", ticker),
        "company_name": statements.get("company_name", ticker),
        "market": exchange,
        "category": exchange,
        "currency": currency,
        "data_source": statements["data_source"],
        "source_url": statements["source_url"],
        "retrieved_at": statements["retrieval_timestamp"],
    }
    report = {
        "company": company, "fiscal_years": list(annual), "year": year,
        "history": [row for fy, row in annual.items() if fy <= year],
        "peers": [], "prediction": forecast_from_statements(statements),
        "valuation_snapshot": {
            "pe": number(statements.get("valuation", {}).get("trailing_pe")),
            "pb": number(statements.get("valuation", {}).get("price_to_book")),
            "retrieved_at": statements["retrieval_timestamp"],
        },
        "news": news_summary(company["ticker"], year),
    }
    report["fundamental"] = fundamental_findings(report)
    return report


def fundamental_findings(report):
    company = report.get("company") or {}
    history = report.get("history") or []
    if not history:
        return {"findings": [], "limitations": ["No annual financial statements were available."]}

    annual = history[0]
    fy = annual.get("year")
    prior = next((item for item in history[1:] if fy is not None and item.get("year") == fy - 1), None)
    currency = company.get("currency") or "reporting currency"
    is_live = bool(company.get("source_url"))
    findings = []
    missing = []

    for key, label in (
        ("revenue", "Revenue"), ("net_income", "Net income"),
        ("total_debt", "Total debt"), ("operating_cash_flow", "Operating cash flow"),
    ):
        value = annual.get(key)
        if value is None:
            if not (key == "total_debt" and not is_live):
                missing.append(label)
            continue
        growth = annual.get(f"{key}_growth_pct")
        prev_val = prior.get(key) if prior else None
        parts = []
        if growth is not None:
            parts.append(f"{growth:+.1f}% year over year")
        if prev_val is not None and prior:
            parts.append(f"vs {prev_val:,.2f} million {currency} in FY{prior['year']}")
        detail = f" ({', '.join(parts)})" if parts else ""
        findings.append(f"{label} was {value:,.2f} million {currency}{detail}.")

    if len(history) >= 3:
        earliest = history[-1]
        if annual.get("revenue") is not None and earliest.get("revenue") is not None:
            direction = "expanded" if annual["revenue"] >= earliest["revenue"] else "contracted"
            findings.append(
                f"Across the {len(history)}-year window (FY{earliest['year']}-FY{fy}), revenue {direction} "
                f"from {earliest['revenue']:,.2f} million to {annual['revenue']:,.2f} million {currency}."
            )

    if annual.get("net_income") is not None:
        if annual["net_income"] > 0:
            findings.append(f"Profitability remained positive in FY{fy} with {annual['net_income']:,.2f} million {currency} in net income.")
        else:
            findings.append(f"The company posted zero or negative net income ({annual['net_income']:,.2f} million {currency}) in FY{fy}.")

    if annual.get("operating_cash_flow") is not None:
        ocf = annual["operating_cash_flow"]
        icf = annual.get("investing_cash_flow")
        fcf_note = ""
        if annual.get("net_income") is not None and annual["net_income"] > 0 and ocf > 0:
            conv = ocf / annual["net_income"] * 100
            fcf_note = f" (cash conversion {conv:,.0f}% of net income)"
        icf_note = f" Investing cash flow was {icf:,.2f} million {currency}." if icf is not None else ""
        findings.append(
            f"Operating cash flow was {'positive' if ocf >= 0 else 'negative'} at {ocf:,.2f} million {currency}{fcf_note}.{icf_note}"
        )

    for key, label, unit in (
        ("gross_margin", "Gross margin", "%"),
        ("net_margin", "Net margin", "%"), ("roe", "ROE", "%"), ("roa", "ROA", "%"),
        ("current_ratio", "Current ratio", "×"), ("debt_equity", "Debt-to-equity", "×"),
        ("pe", "Implied annual P/E", "×"), ("pb", "Implied annual P/B", "×"),
    ):
        value = annual.get(key)
        if value is None:
            missing.append(label)
        else:
            prev_val = prior.get(key) if prior else None
            if prev_val is not None and prior:
                diff = value - prev_val
                suffix = " pp" if unit == "%" else unit
                findings.append(f"{label} was {value:,.2f}{unit} ({diff:+.2f}{suffix} vs FY{prior['year']}).")
            else:
                findings.append(f"{label} was {value:,.2f}{unit}.")

    if annual.get("current_ratio") is not None:
        if annual["current_ratio"] >= 1:
            findings.append(f"Short-term liquidity appears adequate with a current ratio of {annual['current_ratio']:,.2f}× (current assets cover current liabilities).")
        else:
            findings.append(f"Liquidity risk flag: current ratio of {annual['current_ratio']:,.2f}× indicates current liabilities exceed current assets.")

    if annual.get("equity") is not None and annual["equity"] <= 0:
        findings.append(f"Financial stability warning: reported book equity was zero or negative ({annual['equity']:,.2f} million {currency}).")

    limitations = []
    if not is_live and annual.get("total_debt") is None:
        limitations.append("Financial Statements.csv does not report standalone total debt; leverage is assessed using the reported debt-to-equity ratio.")
    if missing:
        limitations.append("Unavailable metrics for this fiscal year: " + ", ".join(missing) + ".")

    # YoY gap diagnostics
    if len(history) == 1:
        limitations.append("Year-over-year comparisons are unavailable because no prior fiscal-year statement is present.")
    elif prior is None:
        prev_available = history[1].get("year")
        limitations.append(
            f"Year-over-year calculation gap: FY{fy - 1} is missing (closest prior statement is FY{prev_available}), preventing consecutive YoY growth."
        )
    else:
        for key, label in (("revenue", "revenue"), ("net_income", "net income")):
            if annual.get(f"{key}_growth_pct") is None:
                prev_val = prior.get(key)
                if prev_val is None:
                    limitations.append(f"YoY {label} growth could not be calculated because FY{prior['year']} {label} is missing.")
                elif prev_val <= 0:
                    limitations.append(f"YoY {label} growth is omitted because the FY{prior['year']} base was zero or negative ({prev_val:,.2f} million {currency}).")

    snapshot = report.get("valuation_snapshot") or {}
    snap_date = (snapshot.get("retrieved_at") or "")[:10]
    for key, label in (("pe", "Trailing P/E"), ("pb", "P/B")):
        if snapshot.get(key) is not None:
            date_note = f" as of {snap_date}" if snap_date else " at retrieval"
            findings.append(f"Yahoo Finance {label} was {snapshot[key]:,.2f}×{date_note}.")
    if any(snapshot.get(key) is not None for key in ("pe", "pb")):
        limitations.append(
            f"Yahoo Finance valuation snapshots reflect the live retrieval date ({snap_date or 'retrieval'}) and can differ from fiscal-year-end valuations."
        )

    peers = report.get("peers") or []
    if not peers:
        if is_live:
            limitations.append("Peer comparison is unavailable for live single-ticker Yahoo Finance statements because peer statements are not fetched in this request.")
        else:
            limitations.append(f"No comparable peer statements were available in {company.get('category') or 'the same category'} for FY{fy}.")
    else:
        limitations.append(f"Peer benchmarking includes {len(peers)} same-category ({company.get('category')}), FY{fy} companies.")

    # Consistency checks
    income, revenue, margin = (annual.get(key) for key in ("net_income", "revenue", "net_margin"))
    expected_margin = ratio(income, revenue, 100)
    if margin is not None and expected_margin is not None and abs(margin - expected_margin) > 0.5:
        limitations.append(
            f"Inconsistent figure: reported net margin ({margin:,.2f}%) differs from net income / revenue ({expected_margin:,.2f}%)."
        )
    gross_profit, gross_margin = annual.get("gross_profit"), annual.get("gross_margin")
    if gross_profit is not None and revenue is not None and revenue > 0 and gross_profit > revenue:
        limitations.append("Inconsistent figure: reported gross profit exceeds revenue.")
    if gross_margin is not None and gross_profit is not None and revenue is not None and revenue > 0:
        expected_gm = ratio(gross_profit, revenue, 100)
        if expected_gm is not None and abs(gross_margin - expected_gm) > 0.5:
            limitations.append(
                f"Inconsistent figure: gross margin ({gross_margin:,.2f}%) differs from gross profit / revenue ({expected_gm:,.2f}%)."
            )
    equity, roe_val = annual.get("equity"), annual.get("roe")
    if equity is not None and equity <= 0 and roe_val is not None:
        limitations.append("Inconsistent figure: ROE is reported despite zero or negative book equity.")
    elif roe_val is not None and income is not None and equity is not None and equity > 0:
        expected_roe = ratio(income, equity, 100)
        if expected_roe is not None and abs(roe_val - expected_roe) > 1.0:
            limitations.append(
                f"Inconsistent figure: reported ROE ({roe_val:,.2f}%) differs from net income / equity ({expected_roe:,.2f}%)."
            )
    debt, de_val = annual.get("total_debt"), annual.get("debt_equity")
    if de_val is not None and de_val < 0:
        limitations.append("Inconsistent figure: reported debt-to-equity ratio is negative.")
    elif debt is not None and de_val is not None and equity is not None and equity > 0:
        expected_de = ratio(debt, equity)
        if expected_de is not None and abs(de_val - expected_de) > 0.15:
            limitations.append(
                f"Inconsistent figure: reported debt-to-equity ({de_val:,.2f}×) differs from total debt / equity ({expected_de:,.2f}×)."
            )
    return {"findings": findings, "limitations": limitations}
