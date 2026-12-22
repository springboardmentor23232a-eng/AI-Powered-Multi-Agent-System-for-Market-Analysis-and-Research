
from typing import Any
import math

from services.fundamental_analysis_service import (
    generate_fundamental_report
)

from services.peer_discovery_service import (
    discover_peer_candidates
)


# =====================================================
# CONFIGURATION
# =====================================================

MAX_FINAL_PEERS = 5
MINIMUM_VALID_PEERS = 3


# =====================================================
# FINANCIAL RECORD EXTRACTION
# =====================================================

def get_latest_record(records):
    """Return the latest available financial record."""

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


# =====================================================
# FINANCIAL SIMILARITY
# =====================================================

SIMILARITY_WEIGHTS = {
    "revenue_growth": 1.0,
    "gross_profit_margin": 1.0,
    "net_profit_margin": 1.5,
    "ebitda_margin": 1.0,
    "debt_to_equity_ratio": 1.0,
    "current_ratio": 0.5,
    "roe_percentage": 1.5,
}


def calculate_metric_similarity(
    company_metrics: dict,
    peer_metrics: dict
) -> tuple[float, int]:
    """
    Calculate similarity using available financial metrics.

    Each metric is normalized so that one metric does not
    dominate merely because it has a larger numerical scale.

    Returns:
        similarity score between 0 and 100
        number of comparable metrics
    """

    weighted_similarity = 0.0
    total_weight = 0.0
    comparable_metrics = 0

    for metric, weight in SIMILARITY_WEIGHTS.items():

        company_value = company_metrics.get(metric)
        peer_value = peer_metrics.get(metric)

        if company_value is None or peer_value is None:
            continue

        try:

            company_value = float(company_value)
            peer_value = float(peer_value)

        except (TypeError, ValueError):
            continue

        if not math.isfinite(company_value):
            continue

        if not math.isfinite(peer_value):
            continue

        # Relative difference, with protection against
        # division by zero and very small denominators.
        denominator = max(
            abs(company_value),
            abs(peer_value),
            1.0
        )

        difference = abs(
            company_value - peer_value
        ) / denominator

        similarity = 1.0 / (1.0 + difference)

        weighted_similarity += similarity * weight
        total_weight += weight
        comparable_metrics += 1

    if total_weight == 0:

        return 0.0, 0

    score = (
        weighted_similarity / total_weight
    ) * 100

    return round(score, 2), comparable_metrics


def calculate_market_cap_similarity(
    company_market_cap: Any,
    peer_market_cap: Any
) -> float:
    """
    Compare market capitalisations on a logarithmic scale.

    This avoids excessively favouring the largest companies.
    """

    try:

        company_market_cap = float(company_market_cap)
        peer_market_cap = float(peer_market_cap)

    except (TypeError, ValueError):

        return 0.0

    if (
        not math.isfinite(company_market_cap)
        or not math.isfinite(peer_market_cap)
        or company_market_cap <= 0
        or peer_market_cap <= 0
    ):
        return 0.0

    difference = abs(
        math.log(company_market_cap)
        - math.log(peer_market_cap)
    )

    return 1.0 / (1.0 + difference)


# =====================================================
# PEER RANKING
# =====================================================

def rank_peer_candidates(
    target_profile: dict,
    company_metrics: dict,
    candidates: list[dict]
) -> list[dict]:
    """
    Rank discovered peers using market capitalisation.

    Financial similarity is added after fundamental
    reports are retrieved in compare_with_peers().
    """

    ranked = []

    target_market_cap = target_profile.get("market_cap")

    for candidate in candidates:

        peer_market_cap = candidate.get("market_cap")

        market_similarity = calculate_market_cap_similarity(
            target_market_cap,
            peer_market_cap
        )

        ranked.append({
            **candidate,
            "market_cap_similarity": round(
                market_similarity * 100,
                2
            )
        })

    ranked.sort(
        key=lambda item: item["market_cap_similarity"],
        reverse=True
    )

    return ranked


# =====================================================
# MAIN PEER COMPARISON
# =====================================================

def compare_with_peers(ticker: str):
    """
    Dynamically discover, rank and compare peer companies.

    Existing Supervisor interface is preserved.
    """

    if not isinstance(ticker, str) or not ticker.strip():

        raise ValueError(
            "Ticker symbol cannot be empty."
        )

    ticker = ticker.strip().upper()

    # -------------------------------------------------
    # STEP 1: DISCOVER PEER CANDIDATES
    # -------------------------------------------------

    discovery = discover_peer_candidates(ticker)

    if not discovery.get("available"):

        return {
            "company": ticker,
            "category": discovery.get("industry"),
            "peer_comparison_available": False,
            "peer_discovery_method": "dynamic",
            "message": discovery.get(
                "message",
                "Unable to discover suitable peers."
            )
        }

    target_profile = discovery.get(
        "target_profile",
        {}
    )

    candidates = discovery.get("peers", [])

    # -------------------------------------------------
    # STEP 2: GENERATE TARGET FUNDAMENTAL REPORT
    # -------------------------------------------------

    try:

        company_report = generate_fundamental_report(
            ticker
        )

        company_metrics = extract_comparison_metrics(
            company_report
        )

    except Exception as error:

        print(
            f"Company fundamental report failed "
            f"for {ticker}: {error}"
        )

        return {
            "company": ticker,
            "category": discovery.get("industry"),
            "peer_comparison_available": False,
            "peer_discovery_method": "dynamic",
            "message": "Unable to generate company financial data."
        }

    # -------------------------------------------------
    # STEP 3: RANK CANDIDATES
    # -------------------------------------------------

    ranked_candidates = rank_peer_candidates(
        target_profile,
        company_metrics,
        candidates
    )

    # -------------------------------------------------
    # STEP 4: GENERATE PEER FINANCIAL REPORTS
    # -------------------------------------------------

    peer_results = []

    for candidate in ranked_candidates:

        if len(peer_results) >= MAX_FINAL_PEERS:
            break

        peer_ticker = candidate.get("ticker")

        if not peer_ticker or peer_ticker == ticker:
            continue

        try:

            peer_report = generate_fundamental_report(
                peer_ticker
            )

            peer_metrics = extract_comparison_metrics(
                peer_report
            )

            financial_similarity, comparable_metrics = (
                calculate_metric_similarity(
                    company_metrics,
                    peer_metrics
                )
            )

            peer_results.append({
                "ticker": peer_ticker,

                "company_name": peer_report.get(
                    "company", {}
                ).get(
                    "company_name",
                    candidate.get("company_name")
                ),

                "metrics": peer_metrics,

                "market_cap": candidate.get(
                    "market_cap"
                ),

                "market_cap_similarity": candidate.get(
                    "market_cap_similarity"
                ),

                "financial_similarity": financial_similarity,

                "comparable_metrics": comparable_metrics
            })

        except Exception as error:

            print(
                f"Peer financial data unavailable for "
                f"{peer_ticker}: {error}"
            )

    # -------------------------------------------------
    # STEP 5: RANK USING FINANCIAL SIMILARITY
    # -------------------------------------------------

    peer_results.sort(
        key=lambda peer: (
            peer["financial_similarity"],
            peer["market_cap_similarity"]
        ),
        reverse=True
    )

    # -------------------------------------------------
    # STEP 6: CHECK FINAL RESULTS
    # -------------------------------------------------

    if len(peer_results) < MINIMUM_VALID_PEERS:

        return {
            "company": {
                "ticker": ticker,
                "company_name": company_report.get(
                    "company", {}
                ).get("company_name"),
                "metrics": company_metrics
            },

            "category": discovery.get("industry"),

            "peer_comparison_available": False,

            "peer_discovery_method": "dynamic",

            "peer_count": len(peer_results),

            "message": (
                "Insufficient peer financial reports "
                "were available for a reliable comparison."
            )
        }

    # -------------------------------------------------
    # STEP 7: FINAL REPORT
    # -------------------------------------------------

    return {
        "company": {
            "ticker": ticker,

            "company_name": company_report.get(
                "company", {}
            ).get("company_name"),

            "metrics": company_metrics
        },

        "category": discovery.get("industry"),

        "peer_comparison_available": True,

        "peer_discovery_method": "dynamic",

        "peer_discovery_details": {
            "sector": discovery.get("sector"),
            "industry": discovery.get("industry"),
            "exchange": discovery.get("exchange"),
            "currency": discovery.get("currency"),
            "candidates_discovered": discovery.get(
                "peer_count"
            ),
            "new_profiles_checked": discovery.get(
                "new_profiles_checked"
            )
        },

        "peer_count": len(peer_results),

        "peers": peer_results
    }
