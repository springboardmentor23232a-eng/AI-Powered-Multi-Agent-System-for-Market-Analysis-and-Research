
from services.fundamental_analysis_service import (
    generate_fundamental_report
)


# Predefined peer groups.
# These are approximate comparison groups, not exact business matches.

PEER_GROUPS = {
    "TECHNOLOGY": [
        "AAPL",
        "MSFT",
        "GOOG",
        "META",
        "ORCL"
    ],

    "SEMICONDUCTORS": [
        "NVDA",
        "AMD",
        "INTC",
        "AVGO",
        "QCOM"
    ],

    "BANKING": [
        "JPM",
        "BAC",
        "WFC",
        "C",
        "GS"
    ],

    "FINANCIAL_SERVICES": [
        "V",
        "MA",
        "AXP",
        "PYPL",
        "COIN"
    ],

    "FOOD_AND_BEVERAGES": [
        "MCD",
        "SBUX",
        "KO",
        "PEP",
        "YUM"
    ],

    "AUTOMOBILE": [
        "TSLA",
        "TM",
        "F",
        "GM",
        "HMC"
    ],

    "E_COMMERCE_AND_RETAIL": [
        "AMZN",
        "WMT",
        "COST",
        "TGT",
        "EBAY"
    ],

    "ENERGY": [
        "XOM",
        "CVX",
        "COP",
        "SLB",
        "EOG"
    ],

    "PHARMACEUTICALS": [
        "JNJ",
        "PFE",
        "MRK",
        "ABBV",
        "LLY"
    ],

    "TELECOMMUNICATIONS": [
        "T",
        "VZ",
        "TMUS"
    ]
}


def get_latest_record(records):
    """
    Return the latest available financial record.
    """

    if not records:
        return {}

    return max(
        records,
        key=lambda record: record.get("year", 0)
    )


def extract_comparison_metrics(report):
    """
    Extract important financial metrics
    from a company's fundamental report.
    """

    revenue = get_latest_record(
        report.get("revenue_analysis", [])
    )

    profitability = get_latest_record(
        report.get("profitability_analysis", [])
    )

    stability = get_latest_record(
        report.get("financial_stability", [])
    )

    valuation = report.get("valuation_analysis", {})

    return {
        "revenue_growth": revenue.get("revenue_growth"),

        "gross_profit_margin": profitability.get(
            "gross_profit_margin"
        ),

        "net_profit_margin": profitability.get(
            "net_profit_margin"
        ),

        "ebitda_margin": profitability.get(
            "ebitda_margin"
        ),

        "debt_to_equity_ratio": stability.get(
            "debt_to_equity_ratio"
        ),

        "current_ratio": stability.get(
            "current_ratio"
        ),

        "pe_ratio": valuation.get("pe_ratio"),

        "pb_ratio": valuation.get("pb_ratio"),

        "roe_percentage": valuation.get(
            "roe_percentage"
        )
    }


def compare_with_peers(ticker: str):
    """
    Compare a company's fundamental metrics
    with its predefined peer companies.
    """

    if not isinstance(ticker, str) or not ticker.strip():
        raise ValueError("Ticker symbol cannot be empty.")

    ticker = ticker.strip().upper()

    # Step 1: Identify the peer group
    category = None
    peer_group = None

    for group_name, companies in PEER_GROUPS.items():

        if ticker in companies:
            category = group_name
            peer_group = companies
            break

    # Step 2: Check whether peers are available
    if peer_group is None:

        return {
            "company": ticker,
            "category": None,
            "peer_comparison_available": False,
            "message": "No predefined peer group available."
        }

    # Step 3: Generate the company's fundamental report
    company_report = generate_fundamental_report(ticker)

    company_metrics = extract_comparison_metrics(
        company_report
    )

    # Step 4: Compare with other companies
    peer_results = []

    for peer_ticker in peer_group:

        if peer_ticker == ticker:
            continue

        try:

            peer_report = generate_fundamental_report(
                peer_ticker
            )

            peer_metrics = extract_comparison_metrics(
                peer_report
            )

            peer_results.append({
                "ticker": peer_ticker,
                "company_name": peer_report.get(
                    "company", {}
                ).get("company_name"),
                "metrics": peer_metrics
            })

        except Exception as error:

            print(
                f"Peer data unavailable for "
                f"{peer_ticker}: {error}"
            )

    # Step 5: Prepare the final comparison report
    if not peer_results:

        return {
            "company": ticker,
            "category": category,
            "peer_comparison_available": False,
            "message": "No peer financial data available."
        }

    return {
        "company": {
            "ticker": ticker,
            "company_name": company_report.get(
                "company", {}
            ).get("company_name"),
            "metrics": company_metrics
        },

        "category": category,

        "peer_comparison_available": True,

        "peers": peer_results
    }
