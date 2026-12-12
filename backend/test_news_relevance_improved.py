
from services.news_relevance_service import (
    analyze_company_relevance
)


COMPANY_NAME = "Tata Consultancy Services"

TICKER = "TCS.NS"

ALIASES = [
    "TCS",
    "Tata Consultancy Services Limited"
]


test_cases = [

    {
        "name": "Full company name",

        "article": {
            "headline": (
                "Tata Consultancy Services reports strong earnings."
            ),
            "summary": (
                "The company reported increased revenue."
            )
        },

        "expected": "relevant"
    },

    {
        "name": "TransConnect Services false positive",

        "article": {
            "headline": (
                "TransConnect Services (TCS) achieves "
                "world-class client loyalty."
            ),
            "summary": (
                "The fuel card earned a Net Promoter Score of 78."
            )
        },

        "expected": "uncertain"
    },

    {
        "name": "Thoroughbred Championship Series false positive",

        "article": {
            "headline": (
                "Thoroughbred Championship Series expands "
                "its competition."
            ),
            "summary": (
                "The TCS series will include a new division."
            )
        },

        "expected": "uncertain"
    },

    {
        "name": "Ambiguous TCS abbreviation",

        "article": {
            "headline": (
                "TCS announces a new business initiative."
            ),
            "summary": (
                "The organization plans further expansion."
            )
        },

        "expected": "uncertain"
    },

    {
        "name": "Explicit NSE ticker",

        "article": {
            "headline": (
                "NSE:TCS shares rise following earnings."
            ),
            "summary": (
                "Investors reacted positively."
            )
        },

        "expected": "relevant"
    },

    {
        "name": "Explicit dollar ticker",

        "article": {
            "headline": (
                "$TCS stock gains after quarterly results."
            ),
            "summary": (
                "The company reported improved revenue."
            )
        },

        "expected": "relevant"
    },

    {
        "name": "Unrelated Microsoft article",

        "article": {
            "headline": (
                "Microsoft announces new AI developments."
            ),
            "summary": (
                "The technology company expands its services."
            )
        },

        "expected": "uncertain"
    }

]


print("\n" + "=" * 85)

print("IMPROVED COMPANY RELEVANCE REGRESSION TEST")

print("=" * 85)


passed = 0

failed = 0


for index, test in enumerate(test_cases, start=1):

    result = analyze_company_relevance(

        article=test["article"],

        company_name=COMPANY_NAME,

        ticker=TICKER,

        aliases=ALIASES

    )

    actual = result["relevance"]

    expected = test["expected"]

    success = actual == expected

    if success:
        passed += 1
    else:
        failed += 1

    print("\nTEST:", index)

    print("Name:", test["name"])

    print("Expected:", expected)

    print("Actual:", actual)

    print(
        "Matching method:",
        result["matching_method"]
    )

    print("Matched terms:", result["matched_terms"])

    print(
        "Result:",
        "PASS" if success else "FAIL"
    )


print("\n" + "=" * 85)

print("TOTAL TESTS:", len(test_cases))

print("PASSED:", passed)

print("FAILED:", failed)

print("=" * 85)


assert failed == 0, (
    "Some company relevance regression tests failed."
)

print("\nALL RELEVANCE REGRESSION TESTS PASSED.")
