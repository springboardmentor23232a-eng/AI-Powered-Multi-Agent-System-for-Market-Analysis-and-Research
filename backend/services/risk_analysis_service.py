
"""
MarketMind AI - Hybrid ML-Based Risk Analysis Agent

Combines eight individual Risk Analysis components
into one structured assessment.

Seven existing components:
1. Historical volatility
2. Maximum drawdown
3. Financial risk analysis
4. Sector risk analysis
5. Agent conflict detection
6. Data quality analysis
7. Alternative scenario analysis

New ML component:
8. ML-based risk prediction

Handles:
- Service failures
- Insufficient data
- Unsupported sectors
- Different service status conventions
- ML model prediction failures
- Overall component availability
- Market benchmark retrieval and date alignment

IMPORTANT:
- Existing seven services are preserved.
- ML prediction uses the existing trained model.
- The ML model is not retrained here.
- Historical OHLCV data is required for ML prediction.
"""

import math


# =====================================================
# IMPORT EXISTING RISK ANALYSIS SERVICES
# =====================================================

from services.volatility_analysis_service import (
    analyze_historical_volatility
)

from services.stock_data_service import (
    collect_benchmark_data
)

from services.drawdown_analysis_service import (
    analyze_maximum_drawdown
)

from services.financial_risk_service import (
    analyze_financial_risks
)

from services.sector_risk_service import (
    analyze_sector_risks
)

from services.agent_conflict_service import (
    analyze_agent_conflicts
)

from services.data_quality_risk_service import (
    analyze_data_quality
)

from services.scenario_analysis_service import (
    analyze_market_scenarios
)

from services.ml_risk_prediction_service import (
    predict_ml_risk
)


# =====================================================
# ALIGN STOCK AND BENCHMARK PRICES BY DATE
# =====================================================

def _align_stock_and_benchmark_data(
    stock_historical_data: list,
    benchmark_historical_data: list
) -> tuple:
    """
    Align stock and benchmark closing prices by date.

    Only dates available in both datasets are retained.

    Returns:
        (
            stock_prices,
            benchmark_prices,
            matched_dates
        )
    """

    if not isinstance(stock_historical_data, list):
        return [], [], []

    if not isinstance(benchmark_historical_data, list):
        return [], [], []

    stock_by_date = {}
    benchmark_by_date = {}

    # -------------------------------------------------
    # BUILD STOCK CLOSING-PRICE LOOKUP
    # -------------------------------------------------

    for record in stock_historical_data:

        if not isinstance(record, dict):
            continue

        date = record.get("date")
        close = record.get("close")

        if date is None or close is None:
            continue

        try:

            close = float(close)

            if not math.isfinite(close) or close <= 0:
                continue

            stock_by_date[str(date).strip()] = close

        except (TypeError, ValueError):
            continue

    # -------------------------------------------------
    # BUILD BENCHMARK CLOSING-PRICE LOOKUP
    # -------------------------------------------------

    for record in benchmark_historical_data:

        if not isinstance(record, dict):
            continue

        date = record.get("date")
        close = record.get("close")

        if date is None or close is None:
            continue

        try:

            close = float(close)

            if not math.isfinite(close) or close <= 0:
                continue

            benchmark_by_date[str(date).strip()] = close

        except (TypeError, ValueError):
            continue

    # -------------------------------------------------
    # FIND COMMON TRADING DATES
    # -------------------------------------------------

    matched_dates = sorted(
        set(stock_by_date).intersection(
            benchmark_by_date
        )
    )

    stock_prices = [
        stock_by_date[date]
        for date in matched_dates
    ]

    benchmark_prices = [
        benchmark_by_date[date]
        for date in matched_dates
    ]

    return (
        stock_prices,
        benchmark_prices,
        matched_dates
    )


# =====================================================
# HISTORICAL VOLATILITY WITH MARKET BENCHMARK
# =====================================================

def _run_historical_volatility_analysis(
    closing_prices: list,
    historical_data: list,
    market: str,
    analysis_period: str
) -> dict:
    """
    Run historical volatility analysis.

    Fetches benchmark prices and aligns them with
    stock prices by trading date.

    If benchmark collection fails, historical
    volatility is still calculated without Beta.
    """

    # -------------------------------------------------
    # VALIDATE STOCK PRICE DATA
    # -------------------------------------------------

    if not isinstance(closing_prices, list):
        closing_prices = []

    # -------------------------------------------------
    # BENCHMARK INFORMATION
    # -------------------------------------------------

    benchmark_info = {
        "benchmark_available": False,
        "benchmark_ticker": None,
        "matched_trading_days": 0,
        "matched_dates": [],
        "beta_available": False
    }

    # -------------------------------------------------
    # CHECK REQUIRED BENCHMARK INPUTS
    # -------------------------------------------------

    if (
        not isinstance(historical_data, list)
        or not historical_data
    ):

        result = analyze_historical_volatility(
            closing_prices
        )

        result["benchmark"] = benchmark_info

        result["benchmark_message"] = (
            "Date-indexed stock history was unavailable. "
            "Volatility was calculated without benchmark Beta."
        )

        return result

    if (
        not isinstance(market, str)
        or not market.strip()
        or not isinstance(analysis_period, str)
        or not analysis_period.strip()
    ):

        result = analyze_historical_volatility(
            closing_prices
        )

        result["benchmark"] = benchmark_info

        result["benchmark_message"] = (
            "Market or analysis period was not supplied. "
            "Volatility was calculated without benchmark Beta."
        )

        return result

    # -------------------------------------------------
    # FETCH MARKET BENCHMARK
    # -------------------------------------------------

    try:

        benchmark_result = collect_benchmark_data(
            market=market,
            period=analysis_period
        )

        if not isinstance(benchmark_result, dict):
            raise ValueError(
                "Benchmark service returned an invalid result."
            )

        benchmark_historical_data = benchmark_result.get(
            "historical_data",
            []
        )

        benchmark_ticker = benchmark_result.get(
            "benchmark_ticker"
        )

        if not isinstance(benchmark_historical_data, list):
            raise ValueError(
                "Benchmark historical data is invalid."
            )

        # -------------------------------------------------
        # ALIGN STOCK AND BENCHMARK DATA
        # -------------------------------------------------

        (
            aligned_stock_prices,
            aligned_benchmark_prices,
            matched_dates
        ) = _align_stock_and_benchmark_data(
            historical_data,
            benchmark_historical_data
        )

        # -------------------------------------------------
        # CHECK MATCHED DATA
        # -------------------------------------------------

        if len(aligned_stock_prices) < 3:

            result = analyze_historical_volatility(
                closing_prices
            )

            benchmark_info.update({

                "benchmark_ticker": benchmark_ticker,

                "matched_trading_days": len(
                    matched_dates
                ),

                "matched_dates": matched_dates

            })

            result["benchmark"] = benchmark_info

            result["benchmark_message"] = (
                "Insufficient common trading dates were "
                "available to calculate Beta. "
                "Stock-only volatility was calculated."
            )

            return result

        # -------------------------------------------------
        # RUN VOLATILITY AND BETA ANALYSIS
        # -------------------------------------------------

        result = analyze_historical_volatility(
            aligned_stock_prices,
            aligned_benchmark_prices
        )

        # -------------------------------------------------
        # ADD BENCHMARK METADATA
        # -------------------------------------------------

        beta = result.get("beta")

        benchmark_info.update({

            "benchmark_available": True,

            "benchmark_ticker": benchmark_ticker,

            "matched_trading_days": len(
                matched_dates
            ),

            "matched_dates": matched_dates,

            "beta_available": beta is not None

        })

        result["benchmark"] = benchmark_info

        if beta is None:

            result["benchmark_message"] = (
                "Benchmark data was aligned successfully, "
                "but Beta could not be calculated."
            )

        else:

            result["benchmark_message"] = (
                "Stock and benchmark prices were aligned "
                "successfully by trading date."
            )

        return result

    except Exception as error:

        # -------------------------------------------------
        # BENCHMARK FAILURE FALLBACK
        # -------------------------------------------------

        result = analyze_historical_volatility(
            closing_prices
        )

        result["benchmark"] = benchmark_info

        result["benchmark_message"] = (
            "Benchmark retrieval or alignment failed. "
            "Stock-only volatility was calculated. "
            f"Reason: {str(error)}"
        )

        return result


# =====================================================
# SERVICE EXECUTION HELPER
# =====================================================

def _run_analysis(function, *args):
    """
    Executes an individual service safely.

    Preserves the original service status in
    service_status and normalizes analysis_status.

    Supported normalized statuses:
    - completed
    - completed_with_warnings
    - completed_with_errors
    - unavailable
    - failed
    """

    try:

        result = function(*args)

        if not isinstance(result, dict):

            return {
                "analysis_status": "failed",
                "service_status": "invalid_result",
                "analysis_available": False,
                "message": (
                    "Service returned an invalid result."
                )
            }

        result = dict(result)

        service_status = result.get(
            "analysis_status",
            result.get("status", "unknown")
        )

        result["service_status"] = service_status

        # -------------------------------------------------
        # NORMALIZE SERVICE STATUS
        # -------------------------------------------------

        if service_status in (
            "success",
            "completed"
        ):

            normalized_status = "completed"

        elif service_status in (
            "unsupported_sector",
            "unavailable"
        ):

            normalized_status = "unavailable"

        elif service_status in (
            "insufficient_data",
            "invalid_data",
            "completed_with_warnings"
        ):

            normalized_status = "completed_with_warnings"

        elif service_status in (
            "failed",
            "error",
            "invalid_result"
        ):

            normalized_status = "failed"

        elif service_status == "completed_with_errors":

            normalized_status = "completed_with_errors"

        else:

            normalized_status = "completed_with_warnings"

        result["analysis_status"] = normalized_status

        return result

    except Exception as error:

        return {
            "analysis_status": "failed",
            "service_status": "exception",
            "analysis_available": False,
            "message": str(error)
        }


# =====================================================
# MAIN RISK ANALYSIS FUNCTION
# =====================================================

def analyze_risk(
    combined_report: dict,
    closing_prices: list,
    sector: str,
    historical_data: list = None,
    market: str = None,
    analysis_period: str = None
) -> dict:

    """
    Runs all eight Risk Analysis components.

    Parameters:
        combined_report:
            Combined MarketMind AI research report.

        closing_prices:
            Historical stock closing prices.

        sector:
            Company industry sector.

        historical_data:
            Historical OHLCV records returned by
            collect_stock_data().

        market:
            Stock exchange or market identifier.

        analysis_period:
            Historical data collection period.

    Returns:
        Combined Risk Analysis report.
    """

    # -------------------------------------------------
    # 1. VALIDATE INPUT
    # -------------------------------------------------

    if not isinstance(combined_report, dict):

        return {
            "analysis_status": "failed",
            "risk_analysis_available": False,
            "message": (
                "Invalid combined research report."
            )
        }

    if not isinstance(closing_prices, list):

        closing_prices = []

    if not isinstance(historical_data, list):

        historical_data = None

    fundamental_analysis = combined_report.get(
        "fundamental_analysis",
        {}
    )

    if not isinstance(fundamental_analysis, dict):

        fundamental_analysis = {}

    # -------------------------------------------------
    # 2. NORMALIZE SECTOR
    # -------------------------------------------------

    if isinstance(sector, str) and sector.strip():

        sector = sector.strip()

    else:

        sector = "unknown"

    # -------------------------------------------------
    # 3. HISTORICAL VOLATILITY
    # -------------------------------------------------

    volatility_result = _run_analysis(
        _run_historical_volatility_analysis,
        closing_prices,
        historical_data,
        market,
        analysis_period
    )

    # -------------------------------------------------
    # 4. MAXIMUM DRAWDOWN
    # -------------------------------------------------

    drawdown_result = _run_analysis(
        analyze_maximum_drawdown,
        closing_prices
    )

    # -------------------------------------------------
    # 5. FINANCIAL RISK ANALYSIS
    # -------------------------------------------------

    financial_risk_result = _run_analysis(
        analyze_financial_risks,
        fundamental_analysis
    )

    # -------------------------------------------------
    # 6. SECTOR RISK ANALYSIS
    # -------------------------------------------------

    sector_risk_result = _run_analysis(
        analyze_sector_risks,
        sector
    )

    # -------------------------------------------------
    # 7. AGENT CONFLICT DETECTION
    # -------------------------------------------------

    conflict_result = _run_analysis(
        analyze_agent_conflicts,
        combined_report
    )

    # -------------------------------------------------
    # 8. DATA QUALITY ANALYSIS
    # -------------------------------------------------

    data_quality_result = _run_analysis(
        analyze_data_quality,
        combined_report
    )

    # -------------------------------------------------
    # 9. ALTERNATIVE SCENARIO ANALYSIS
    # -------------------------------------------------

    scenario_result = _run_analysis(
        analyze_market_scenarios,
        combined_report
    )

    # -------------------------------------------------
    # 10. ML-BASED RISK PREDICTION
    # -------------------------------------------------

    if historical_data:

        ml_risk_result = _run_analysis(
            predict_ml_risk,
            historical_data
        )

    else:

        ml_risk_result = {
            "analysis_status": "unavailable",
            "service_status": "missing_historical_data",
            "analysis_available": False,
            "message": (
                "Historical OHLCV data was not supplied "
                "to the ML Risk Prediction Service."
            )
        }

    # -------------------------------------------------
    # 11. COLLECT ALL EIGHT RESULTS
    # -------------------------------------------------

    analyses = {

        "historical_volatility": volatility_result,

        "maximum_drawdown": drawdown_result,

        "financial_risks": financial_risk_result,

        "sector_risks": sector_risk_result,

        "agent_conflicts": conflict_result,

        "data_quality": data_quality_result,

        "alternative_scenarios": scenario_result,

        "ml_risk_prediction": ml_risk_result

    }

    # -------------------------------------------------
    # 12. CALCULATE EXECUTION SUMMARY
    # -------------------------------------------------

    failed_analyses = [
        name
        for name, result in analyses.items()
        if result.get("analysis_status") == "failed"
    ]

    unavailable_analyses = [
        name
        for name, result in analyses.items()
        if result.get("analysis_status") == "unavailable"
    ]

    warning_analyses = [
        name
        for name, result in analyses.items()
        if result.get("analysis_status")
        == "completed_with_warnings"
    ]

    successful_analyses = [
        name
        for name, result in analyses.items()
        if result.get("analysis_status") == "completed"
    ]

    # -------------------------------------------------
    # 13. DETERMINE OVERALL EXECUTION STATUS
    # -------------------------------------------------

    if failed_analyses:

        overall_status = "completed_with_errors"

    elif unavailable_analyses or warning_analyses:

        overall_status = "completed_with_warnings"

    else:

        overall_status = "completed"

    # -------------------------------------------------
    # 14. DETERMINE ACTUAL AVAILABILITY
    # -------------------------------------------------

    usable_components = (
        successful_analyses
        + warning_analyses
    )

    risk_analysis_available = len(
        usable_components
    ) > 0

    # -------------------------------------------------
    # 15. RETURN COMBINED RISK REPORT
    # -------------------------------------------------

    return {

        "analysis_status": overall_status,

        "risk_analysis_available": (
            risk_analysis_available
        ),

        "sector": sector,

        "analyses": analyses,

        "summary": {

            "total_components": len(analyses),

            "successful_components": len(
                successful_analyses
            ),

            "failed_components": len(
                failed_analyses
            ),

            "warning_components": len(
                warning_analyses
            ),

            "unavailable_components": len(
                unavailable_analyses
            ),

            "failed_analysis_names": (
                failed_analyses
            ),

            "warning_analysis_names": (
                warning_analyses
            ),

            "unavailable_analysis_names": (
                unavailable_analyses
            )

        },

        "disclaimer": (
            "This Hybrid ML-Based Risk Analysis combines "
            "historical indicators, rule-based assessments "
            "and machine-learning predictions. "
            "ML class scores are model estimates, not "
            "guaranteed probabilities of future losses. "
            "The analysis does not guarantee future stock "
            "performance or constitute personalized "
            "investment advice."
        )

    }
