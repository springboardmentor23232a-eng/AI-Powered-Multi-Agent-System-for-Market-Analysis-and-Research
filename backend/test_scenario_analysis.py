
from services.scenario_analysis_service import analyze_market_scenarios


def create_sample_report(
    technical_trend,
    forecast_direction,
    model_beats_baseline,
    revenue_latest,
    revenue_previous,
    income_latest,
    income_previous,
    margin_latest,
    margin_previous,
    debt_latest,
    debt_previous,
    current_ratio,
    free_cash_flow,
    positive_news,
    negative_news,
    neutral_news
):
    return {
        "technical_analysis_data": {
            "trend": technical_trend,
            "bullish_conditions": 3 if technical_trend == "Bullish" else 0,
            "bearish_conditions": 3 if technical_trend == "Bearish" else 0
        },

        "fundamental_analysis": {
            "revenue_analysis": [
                {"year": 2025, "revenue": revenue_previous},
                {"year": 2026, "revenue": revenue_latest}
            ],

            "profitability_analysis": [
                {
                    "year": 2025,
                    "net_income": income_previous,
                    "net_profit_margin": margin_previous
                },
                {
                    "year": 2026,
                    "net_income": income_latest,
                    "net_profit_margin": margin_latest
                }
            ],

            "financial_stability": [
                {
                    "year": 2025,
                    "debt_to_equity_ratio": debt_previous,
                    "current_ratio": current_ratio
                },
                {
                    "year": 2026,
                    "debt_to_equity_ratio": debt_latest,
                    "current_ratio": current_ratio
                }
            ],

            "cash_flow_analysis": [
                {
                    "year": 2025,
                    "free_cash_flow": free_cash_flow
                },
                {
                    "year": 2026,
                    "free_cash_flow": free_cash_flow
                }
            ]
        },

        "prediction_analysis": {
            "forecast_direction": forecast_direction,
            "predicted_return_percentage": 2.5,
            "model_beats_baseline": model_beats_baseline
        },

        "news_sentiment_analysis": {
            "sentiment_distribution": {
                "positive": positive_news,
                "negative": negative_news,
                "neutral": neutral_news
            }
        }
    }


# =====================================================
# TEST 1: BULLISH MARKET
# =====================================================

bullish_report = create_sample_report(
    technical_trend="Bullish",
    forecast_direction="Bullish",
    model_beats_baseline=True,

    revenue_latest=120,
    revenue_previous=100,

    income_latest=60,
    income_previous=50,

    margin_latest=25,
    margin_previous=20,

    debt_latest=0.20,
    debt_previous=0.30,

    current_ratio=1.6,
    free_cash_flow=40,

    positive_news=8,
    negative_news=1,
    neutral_news=1
)


# =====================================================
# TEST 2: BEARISH MARKET
# =====================================================

bearish_report = create_sample_report(
    technical_trend="Bearish",
    forecast_direction="Bearish",
    model_beats_baseline=True,

    revenue_latest=80,
    revenue_previous=100,

    income_latest=30,
    income_previous=50,

    margin_latest=10,
    margin_previous=20,

    debt_latest=0.80,
    debt_previous=0.30,

    current_ratio=0.8,
    free_cash_flow=-20,

    positive_news=1,
    negative_news=8,
    neutral_news=1
)


# =====================================================
# TEST 3: NEUTRAL MARKET
# =====================================================

neutral_report = create_sample_report(
    technical_trend="Neutral",
    forecast_direction="Neutral",
    model_beats_baseline=False,

    revenue_latest=100,
    revenue_previous=100,

    income_latest=50,
    income_previous=50,

    margin_latest=20,
    margin_previous=20,

    debt_latest=0.30,
    debt_previous=0.30,

    current_ratio=1.5,
    free_cash_flow=30,

    positive_news=3,
    negative_news=3,
    neutral_news=4
)


# =====================================================
# DISPLAY RESULTS
# =====================================================

def display_result(title, result):

    print("\n" + "=" * 55)
    print(title)
    print("=" * 55)

    print("Analysis Status:", result["analysis_status"])
    print("Overall Direction:", result["overall_direction"])
    print("Scenario Support:", result["scenario_support"])

    print("\nEvidence Summary:")

    for key, value in result["evidence_summary"].items():
        print(f"{key}: {value}")

    print("\nScenario Details:")

    for scenario in result["scenarios"]:

        print("\nScenario:", scenario["scenario"])

        print("Supporting Evidence:")

        for evidence in scenario["supporting_evidence"]:
            print("-", evidence)

        print("Key Risks:")

        for risk in scenario["key_risks"]:
            print("-", risk)


# =====================================================
# RUN TESTS
# =====================================================

test_cases = [
    ("TEST 1 - BULLISH MARKET", bullish_report, "bullish"),
    ("TEST 2 - BEARISH MARKET", bearish_report, "bearish"),
    ("TEST 3 - NEUTRAL MARKET", neutral_report, "mixed")
]

for title, report, expected_direction in test_cases:

    result = analyze_market_scenarios(report)

    display_result(title, result)

    assert result["analysis_status"] == "completed"

    assert result["overall_direction"] == expected_direction, (
        f"{title} failed. "
        f"Expected {expected_direction}, "
        f"got {result['overall_direction']}"
    )

    assert len(result["scenarios"]) == 3


print("\n" + "=" * 55)
print("ALL SCENARIO TESTS PASSED SUCCESSFULLY")
print("=" * 55)
