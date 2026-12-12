
import yfinance as yf
import pandas as pd
import numpy as np


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def safe_float(value):
    """Convert a value into a valid Python float or None."""

    if value is None:
        return None

    try:
        value = float(value)

        if not np.isfinite(value):
            return None

        return value

    except (TypeError, ValueError, OverflowError):
        return None


def normalize_row_name(name):
    """Normalize financial statement row names for matching."""

    return "".join(
        character.lower()
        for character in str(name)
        if character.isalnum()
    )


def find_statement_row(statement, possible_names):
    """
    Find the first available row matching a list of possible names.

    Matching is case-insensitive and ignores spaces and punctuation.
    """

    if statement is None or statement.empty:
        return None

    available_rows = {
        normalize_row_name(row): row
        for row in statement.index
    }

    for name in possible_names:

        normalized_name = normalize_row_name(name)

        if normalized_name in available_rows:
            return available_rows[normalized_name]

    return None


def get_latest_statement_value(statement, row, date):
    """Safely retrieve a financial statement value."""

    if statement is None or statement.empty:
        return None

    if row is None or row not in statement.index:
        return None

    if date not in statement.columns:
        return None

    return safe_float(statement.loc[row, date])


def get_statement_value(statement, possible_names, date):
    """Retrieve a value using alternative financial statement row names."""

    row = find_statement_row(statement, possible_names)

    if row is None:
        return None

    return get_latest_statement_value(statement, row, date)


def get_statement_dates(statement):
    """Return statement dates in chronological order."""

    if statement is None or statement.empty:
        return []

    return sorted(statement.columns)


# --------------------------------------------------
# 1. RETRIEVE FINANCIAL DATA
# --------------------------------------------------

def get_financial_data(ticker: str):
    """Retrieve financial statements and company information."""

    if not isinstance(ticker, str) or not ticker.strip():
        raise ValueError("Please provide a valid stock ticker.")

    ticker = ticker.strip().upper()

    try:
        stock = yf.Ticker(ticker)

        income_stmt = stock.income_stmt
        balance_sheet = stock.balance_sheet
        cashflow = stock.cashflow
        info = stock.info or {}

    except Exception as e:
        raise ValueError(
            f"Unable to retrieve financial data for {ticker}: {str(e)}"
        ) from e

    if income_stmt is None or income_stmt.empty:
        raise ValueError(
            f"Invalid ticker or no financial data available for {ticker}"
        )

    return {
        "ticker": ticker,
        "company_name": info.get("longName", ticker),
        "currency": info.get("currency"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "market_cap": safe_float(info.get("marketCap")),
        "trailing_pe": safe_float(info.get("trailingPE")),
        "price_to_book": safe_float(info.get("priceToBook")),
        "return_on_equity": safe_float(info.get("returnOnEquity")),
        "income_stmt": income_stmt,
        "balance_sheet": balance_sheet,
        "cashflow": cashflow
    }


# --------------------------------------------------
# 2. REVENUE ANALYSIS
# --------------------------------------------------

def analyze_revenue_growth(income_stmt):
    """Analyze annual revenue and revenue growth."""

    if income_stmt is None or income_stmt.empty:
        return {"error": "Income statement unavailable."}

    revenue_row = find_statement_row(
        income_stmt,
        [
            "Total Revenue",
            "Operating Revenue",
            "Revenue",
            "Total Operating Revenue"
        ]
    )

    if revenue_row is None:
        return {"error": "Revenue data unavailable."}

    revenue = income_stmt.loc[revenue_row].dropna()

    revenue = revenue.sort_index()

    results = []

    previous_revenue = None
    previous_year = None

    for date, current_revenue in revenue.items():

        current_revenue = safe_float(current_revenue)

        if current_revenue is None:
            continue

        year = int(date.year)

        growth = None

        if (
            previous_revenue is not None
            and previous_revenue > 0
            and year == previous_year + 1
        ):
            growth = (
                (current_revenue - previous_revenue)
                / previous_revenue
            ) * 100

        results.append({
            "year": year,
            "revenue": current_revenue,
            "revenue_growth": (
                round(growth, 2)
                if growth is not None else None
            )
        })

        previous_revenue = current_revenue
        previous_year = year

    if not results:
        return {"error": "No valid revenue values available."}

    return results


# --------------------------------------------------
# 3. PROFITABILITY ANALYSIS
# --------------------------------------------------

def analyze_profitability(income_stmt):
    """Analyze gross profit, net income and profitability margins."""

    if income_stmt is None or income_stmt.empty:
        return {"error": "Income statement unavailable."}

    revenue_row = find_statement_row(
        income_stmt,
        [
            "Total Revenue",
            "Operating Revenue",
            "Revenue",
            "Total Operating Revenue"
        ]
    )

    gross_profit_row = find_statement_row(
        income_stmt,
        [
            "Gross Profit"
        ]
    )

    net_income_row = find_statement_row(
        income_stmt,
        [
            "Net Income",
            "Net Income Common Stockholders",
            "Net Income From Continuing Operation Net Minority Interest"
        ]
    )

    ebitda_row = find_statement_row(
        income_stmt,
        [
            "EBITDA",
            "Normalized EBITDA"
        ]
    )

    if revenue_row is None:
        return {"error": "Revenue data unavailable."}

    if gross_profit_row is None:
        return {"error": "Gross Profit data unavailable."}

    if net_income_row is None:
        return {"error": "Net Income data unavailable."}

    results = []

    for date in get_statement_dates(income_stmt):

        revenue = get_latest_statement_value(
            income_stmt, revenue_row, date
        )

        gross_profit = get_latest_statement_value(
            income_stmt, gross_profit_row, date
        )

        net_income = get_latest_statement_value(
            income_stmt, net_income_row, date
        )

        ebitda = get_latest_statement_value(
            income_stmt, ebitda_row, date
        )

        if revenue is None or revenue <= 0:
            continue

        results.append({

            "year": int(date.year),

            "revenue": revenue,

            "gross_profit": gross_profit,

            "net_income": net_income,

            "ebitda": ebitda,

            "gross_profit_margin": (
                round(gross_profit / revenue * 100, 2)
                if gross_profit is not None else None
            ),

            "net_profit_margin": (
                round(net_income / revenue * 100, 2)
                if net_income is not None else None
            ),

            "ebitda_margin": (
                round(ebitda / revenue * 100, 2)
                if ebitda is not None else None
            )
        })

    if not results:
        return {"error": "No valid profitability data available."}

    return results


# --------------------------------------------------
# 4. FINANCIAL STABILITY ANALYSIS
# --------------------------------------------------

def analyze_financial_stability(balance_sheet):
    """Analyze debt, equity, assets and short-term liquidity."""

    if balance_sheet is None or balance_sheet.empty:
        return {"error": "Balance sheet unavailable."}

    results = []

    for date in get_statement_dates(balance_sheet):

        total_debt = get_statement_value(
            balance_sheet,
            ["Total Debt"],
            date
        )

        total_assets = get_statement_value(
            balance_sheet,
            ["Total Assets"],
            date
        )

        equity = get_statement_value(
            balance_sheet,
            ["Stockholders Equity", "Total Stockholder Equity"],
            date
        )

        current_assets = get_statement_value(
            balance_sheet,
            ["Current Assets"],
            date
        )

        current_liabilities = get_statement_value(
            balance_sheet,
            ["Current Liabilities"],
            date
        )

        debt_to_equity = None
        current_ratio = None

        if (
            total_debt is not None
            and equity is not None
            and equity > 0
        ):
            debt_to_equity = total_debt / equity

        if (
            current_assets is not None
            and current_liabilities is not None
            and current_liabilities > 0
        ):
            current_ratio = current_assets / current_liabilities

        if all(value is None for value in [
            total_debt,
            total_assets,
            equity,
            current_assets,
            current_liabilities
        ]):
            continue

        results.append({
            "year": int(date.year),

            "total_debt": total_debt,

            "total_assets": total_assets,

            "stockholders_equity": equity,

            "debt_to_equity_ratio": (
                round(debt_to_equity, 2)
                if debt_to_equity is not None else None
            ),

            "current_ratio": (
                round(current_ratio, 2)
                if current_ratio is not None else None
            )
        })

    if not results:
        return {"error": "Financial stability data unavailable."}

    return results


# --------------------------------------------------
# 5. CASH FLOW ANALYSIS
# --------------------------------------------------

def analyze_cash_flow(cashflow):
    """Analyze operating, investing, financing and free cash flow."""

    if cashflow is None or cashflow.empty:
        return {"error": "Cash flow data unavailable."}

    required_rows = [
        "Operating Cash Flow",
        "Investing Cash Flow",
        "Financing Cash Flow",
        "Free Cash Flow"
    ]

    available_rows = [
        row for row in required_rows
        if find_statement_row(cashflow, [row]) is not None
    ]

    if not available_rows:
        return {"error": "Cash flow data unavailable."}

    results = []

    for date in get_statement_dates(cashflow):

        results.append({
            "year": int(date.year),

            "operating_cash_flow": get_statement_value(
                cashflow,
                ["Operating Cash Flow"],
                date
            ),

            "investing_cash_flow": get_statement_value(
                cashflow,
                ["Investing Cash Flow"],
                date
            ),

            "financing_cash_flow": get_statement_value(
                cashflow,
                ["Financing Cash Flow"],
                date
            ),

            "free_cash_flow": get_statement_value(
                cashflow,
                ["Free Cash Flow"],
                date
            )
        })

    return results


# --------------------------------------------------
# 6. VALUATION ANALYSIS
# --------------------------------------------------

def analyze_valuation(financial_data):
    """Analyze P/E, P/B and ROE."""

    pe_ratio = financial_data.get("trailing_pe")
    pb_ratio = financial_data.get("price_to_book")
    roe = financial_data.get("return_on_equity")

    return {
        "pe_ratio": (
            round(pe_ratio, 2)
            if pe_ratio is not None and pe_ratio > 0
            else None
        ),

        "pb_ratio": (
            round(pb_ratio, 2)
            if pb_ratio is not None and pb_ratio > 0
            else None
        ),

        "roe_percentage": (
            round(roe * 100, 2)
            if roe is not None
            else None
        )
    }


# --------------------------------------------------
# 7. DATA QUALITY ANALYSIS
# --------------------------------------------------

def analyze_data_quality(financial_data):
    """Analyze missing values in financial statements."""

    statements = {
        "income_statement": financial_data.get("income_stmt"),
        "balance_sheet": financial_data.get("balance_sheet"),
        "cash_flow": financial_data.get("cashflow")
    }

    quality_report = {}

    for statement_name, statement in statements.items():

        if statement is None or statement.empty:

            quality_report[statement_name] = {
                "status": "unavailable",
                "total_missing_values": None,
                "total_values": 0,
                "missing_values_by_year": {}
            }

            continue

        total_values = int(statement.size)

        total_missing = int(
            statement.isna().sum().sum()
        )

        missing_by_year = {}

        for date in statement.columns:

            missing_count = int(
                statement[date].isna().sum()
            )

            missing_by_year[str(date.year)] = missing_count

        status = (
            "complete"
            if total_missing == 0
            else "available_with_missing_values"
        )

        quality_report[statement_name] = {
            "status": status,
            "total_missing_values": total_missing,
            "total_values": total_values,
            "missing_values_by_year": missing_by_year
        }

    return quality_report


# --------------------------------------------------
# 8. REVENUE INTERPRETATION
# --------------------------------------------------

def interpret_revenue_growth(revenue_analysis):
    """Interpret revenue growth in simple language."""

    if isinstance(revenue_analysis, dict):
        return "Revenue data is unavailable."

    if not revenue_analysis:
        return "No revenue data available for interpretation."

    latest = revenue_analysis[-1]

    growth = latest.get("revenue_growth")

    if growth is None:
        return "Revenue growth cannot be calculated for this period."

    if growth > 10:
        return "Strong revenue growth."

    elif growth > 0:
        return "Revenue is growing moderately."

    elif growth == 0:
        return "Revenue remained unchanged."

    return "Revenue has declined."


# --------------------------------------------------
# 9. PROFITABILITY INTERPRETATION
# --------------------------------------------------

def interpret_profitability(profitability_analysis):
    """Interpret company profitability margins."""

    if isinstance(profitability_analysis, dict):
        return ["Profitability data unavailable."]

    if not profitability_analysis:
        return ["No profitability data available."]

    latest = profitability_analysis[-1]

    interpretations = []

    margins = {
        "Gross Profit Margin": latest.get("gross_profit_margin"),
        "Net Profit Margin": latest.get("net_profit_margin"),
        "EBITDA Margin": latest.get("ebitda_margin")
    }

    for metric, value in margins.items():

        if value is None:
            interpretations.append(
                f"{metric}: Data unavailable."
            )

        elif value < 0:
            interpretations.append(
                f"{metric}: Negative profitability."
            )

        elif value < 5:
            interpretations.append(
                f"{metric}: Low margin."
            )

        elif value < 15:
            interpretations.append(
                f"{metric}: Moderate margin."
            )

        else:
            interpretations.append(
                f"{metric}: Strong margin."
            )

    return interpretations


# --------------------------------------------------
# 10. FINANCIAL STABILITY INTERPRETATION
# --------------------------------------------------

def interpret_financial_stability(financial_stability):
    """Interpret debt and short-term liquidity."""

    if isinstance(financial_stability, dict):
        return ["Financial stability data unavailable."]

    if not financial_stability:
        return ["No financial stability data available."]

    latest = financial_stability[-1]

    interpretations = []

    debt_to_equity = latest.get("debt_to_equity_ratio")
    current_ratio = latest.get("current_ratio")
    equity = latest.get("stockholders_equity")

    if equity is not None and equity <= 0:
        interpretations.append(
            "Shareholder equity is zero or negative; "
            "debt-to-equity interpretation is not meaningful."
        )

    elif debt_to_equity is None:
        interpretations.append(
            "Debt-to-equity ratio is unavailable."
        )

    elif debt_to_equity <= 1:
        interpretations.append(
            "Low debt relative to shareholder equity."
        )

    elif debt_to_equity <= 2:
        interpretations.append(
            "Moderate debt relative to shareholder equity."
        )

    else:
        interpretations.append(
            "High debt relative to shareholder equity."
        )

    if current_ratio is None:
        interpretations.append(
            "Current ratio is unavailable."
        )

    elif current_ratio < 1:
        interpretations.append(
            "Possible short-term liquidity pressure."
        )

    elif current_ratio <= 2:
        interpretations.append(
            "Reasonable short-term liquidity position."
        )

    else:
        interpretations.append(
            "Strong current asset coverage of short-term liabilities."
        )

    return interpretations


# --------------------------------------------------
# 11. CASH FLOW INTERPRETATION
# --------------------------------------------------

def interpret_cash_flow(cash_flow_analysis):
    """Interpret operating and free cash flow."""

    if isinstance(cash_flow_analysis, dict):
        return ["Cash flow data unavailable."]

    if not cash_flow_analysis:
        return ["No cash flow data available."]

    latest = cash_flow_analysis[-1]

    interpretations = []

    operating_cash_flow = latest.get("operating_cash_flow")
    free_cash_flow = latest.get("free_cash_flow")

    if operating_cash_flow is None:
        interpretations.append(
            "Operating cash flow data unavailable."
        )

    elif operating_cash_flow > 0:
        interpretations.append(
            "The company generates positive cash from operations."
        )

    elif operating_cash_flow < 0:
        interpretations.append(
            "The company has negative operating cash flow."
        )

    else:
        interpretations.append(
            "Operating cash flow is zero."
        )

    if free_cash_flow is None:
        interpretations.append(
            "Free cash flow data unavailable."
        )

    elif free_cash_flow > 0:
        interpretations.append(
            "The company generates positive free cash flow."
        )

    elif free_cash_flow < 0:
        interpretations.append(
            "The company has negative free cash flow."
        )

    else:
        interpretations.append(
            "Free cash flow is zero."
        )

    return interpretations


# --------------------------------------------------
# 12. VALUATION INTERPRETATION
# --------------------------------------------------

def interpret_valuation(valuation_analysis):
    """Interpret valuation ratios and return on equity."""

    interpretations = []

    pe_ratio = valuation_analysis.get("pe_ratio")
    pb_ratio = valuation_analysis.get("pb_ratio")
    roe = valuation_analysis.get("roe_percentage")

    if pe_ratio is None:
        interpretations.append(
            "P/E ratio is unavailable or not meaningful."
        )
    else:
        interpretations.append(
            f"P/E ratio is {pe_ratio}. Compare it with industry peers "
            "and historical levels to assess valuation."
        )

    if pb_ratio is None:
        interpretations.append(
            "P/B ratio is unavailable or not meaningful."
        )
    else:
        interpretations.append(
            f"P/B ratio is {pb_ratio}. Compare it with industry peers "
            "and the company's historical levels."
        )

    if roe is None:
        interpretations.append(
            "Return on equity (ROE) is unavailable."
        )
    else:
        interpretations.append(
            f"Return on equity (ROE) is {roe}%."
        )

    return interpretations


# --------------------------------------------------
# 13. HISTORICAL PERFORMANCE ANALYSIS
# --------------------------------------------------

def analyze_historical_performance(
    revenue_analysis,
    profitability_analysis
):
    """Summarize historical revenue, net income and profitability."""

    summary = {
        "revenue_trend": "Insufficient data",
        "net_income_trend": "Insufficient data",
        "profitability_trend": "Insufficient data",
        "period_analyzed": None
    }

    if isinstance(revenue_analysis, dict):
        revenue_analysis = []

    if isinstance(profitability_analysis, dict):
        profitability_analysis = []

    # Revenue trend

    valid_revenue = [
        item for item in revenue_analysis
        if safe_float(item.get("revenue")) is not None
    ]

    if len(valid_revenue) >= 2:

        first = valid_revenue[0]
        latest = valid_revenue[-1]

        first_value = first["revenue"]
        latest_value = latest["revenue"]

        if first_value > 0:

            change = (
                (latest_value - first_value) / first_value
            ) * 100

            if change > 0:
                summary["revenue_trend"] = (
                    f"Revenue increased by {change:.2f}% "
                    f"from {first['year']} to {latest['year']}."
                )

            elif change < 0:
                summary["revenue_trend"] = (
                    f"Revenue decreased by {abs(change):.2f}% "
                    f"from {first['year']} to {latest['year']}."
                )

            else:
                summary["revenue_trend"] = (
                    "Revenue remained unchanged."
                )

            summary["period_analyzed"] = {
                "start_year": first["year"],
                "end_year": latest["year"]
            }

    # Net income trend

    valid_income = [
        item for item in profitability_analysis
        if safe_float(item.get("net_income")) is not None
    ]

    if len(valid_income) >= 2:

        first_income = valid_income[0]["net_income"]
        latest_income = valid_income[-1]["net_income"]

        if first_income > 0:

            change = (
                (latest_income - first_income) / first_income
            ) * 100

            if change > 0:
                summary["net_income_trend"] = (
                    f"Net income increased by {change:.2f}%."
                )

            elif change < 0:
                summary["net_income_trend"] = (
                    f"Net income decreased by {abs(change):.2f}%."
                )

            else:
                summary["net_income_trend"] = (
                    "Net income remained unchanged."
                )

        else:
            summary["net_income_trend"] = (
                "Percentage growth cannot be calculated "
                "because initial net income was zero or negative."
            )

    # Net profit margin trend

    valid_margins = [
        item for item in profitability_analysis
        if safe_float(item.get("net_profit_margin")) is not None
    ]

    if len(valid_margins) >= 2:

        first_margin = valid_margins[0]["net_profit_margin"]
        latest_margin = valid_margins[-1]["net_profit_margin"]

        change = latest_margin - first_margin

        if change > 0:
            summary["profitability_trend"] = (
                f"Net profit margin improved by "
                f"{change:.2f} percentage points."
            )

        elif change < 0:
            summary["profitability_trend"] = (
                f"Net profit margin declined by "
                f"{abs(change):.2f} percentage points."
            )

        else:
            summary["profitability_trend"] = (
                "Net profit margin remained unchanged."
            )

    return summary


# --------------------------------------------------
# 14. GENERATE COMPLETE FUNDAMENTAL REPORT
# --------------------------------------------------

def generate_fundamental_report(ticker: str):
    """Generate a complete fundamental analysis report."""

    data = get_financial_data(ticker)

    # Step 1: Financial analysis

    revenue_analysis = analyze_revenue_growth(
        data["income_stmt"]
    )

    profitability_analysis = analyze_profitability(
        data["income_stmt"]
    )

    financial_stability = analyze_financial_stability(
        data["balance_sheet"]
    )

    cash_flow_analysis = analyze_cash_flow(
        data["cashflow"]
    )

    valuation_analysis = analyze_valuation(data)

    # Step 2: Historical performance

    historical_performance = analyze_historical_performance(
        revenue_analysis,
        profitability_analysis
    )

    # Step 3: Interpretations

    interpretation = {
        "revenue": interpret_revenue_growth(
            revenue_analysis
        ),

        "profitability": interpret_profitability(
            profitability_analysis
        ),

        "financial_stability": interpret_financial_stability(
            financial_stability
        ),

        "cash_flow": interpret_cash_flow(
            cash_flow_analysis
        ),

        "valuation": interpret_valuation(
            valuation_analysis
        )
    }

    # Step 4: Complete report

    report = {
        "company": {
            "ticker": data["ticker"],
            "company_name": data["company_name"],
            "sector": data["sector"],
            "industry": data["industry"],
            "currency": data["currency"],
            "market_cap": data["market_cap"]
        },

        "revenue_analysis": revenue_analysis,

        "profitability_analysis": profitability_analysis,

        "financial_stability": financial_stability,

        "cash_flow_analysis": cash_flow_analysis,

        "valuation_analysis": valuation_analysis,

        "historical_performance": historical_performance,

        "interpretation": interpretation,

        "data_quality": analyze_data_quality(data)
    }

    return report
