
from services.news_summarization_service import (
    summarize_financial_news
)


# --------------------------------------------------
# TEST ARTICLES
# --------------------------------------------------

test_articles = [

    {
        "headline": "TCS reports strong quarterly earnings.",

        "summary": (
            "Tata Consultancy Services reported strong financial "
            "performance during the quarter. Revenue increased "
            "compared with the previous year. Net profit also "
            "improved, supported by growth in international markets. "
            "The company expects continued demand for its technology "
            "services."
        )
    },

    {
        "headline": "Company announces acquisition of technology business.",

        "summary": (
            "The company announced an acquisition to expand its "
            "technology operations. The transaction is expected "
            "to strengthen its international presence. The company "
            "plans to integrate the acquired business into its "
            "existing operations."
        )
    },

    {
        "headline": "Company declares interim dividend.",

        "summary": (
            "The board approved an interim dividend of Rs. 10 "
            "per share. Eligible shareholders will receive the "
            "payment according to the announced record date."
        )
    },

    {
        "headline": "Company faces regulatory penalty.",

        "summary": (
            "The regulator imposed a financial penalty of Rs. 5 crore "
            "following a compliance investigation. The company "
            "stated that it is reviewing the regulatory order."
        )
    },

    {
        "headline": "Company wins international technology contract.",

        "summary": (
            "The company secured a major international contract "
            "worth Rs. 500 crore. The project will involve technology "
            "services and implementation support. The contract is "
            "expected to contribute to future business growth."
        )
    },

    {
        "headline": "Company announces a new office location.",

        "summary": (
            "The company opened a new office to support its "
            "expanding workforce and business operations."
        )
    }
]


# --------------------------------------------------
# RUN TESTS
# --------------------------------------------------

print("\n" + "=" * 80)

print("NEWS SUMMARIZATION TEST")

print("=" * 80)


for index, article in enumerate(
    test_articles,
    start=1
):

    result = summarize_financial_news(article)

    print(f"\nARTICLE {index}")

    print("Headline:", article["headline"])

    print("Generated Summary:")

    print(result["summary"])

    print(
        "Summary Available:",
        result["summary_available"]
    )

    print(
        "Sentences Considered:",
        result.get("sentences_considered", 0)
    )

    print(
        "Sentences Selected:",
        result.get("sentences_selected", 0)
    )

    print("-" * 80)


# --------------------------------------------------
# EMPTY ARTICLE TEST
# --------------------------------------------------

print("\nEMPTY ARTICLE TEST")

empty_result = summarize_financial_news({})

print("Result:", empty_result)


# --------------------------------------------------
# COMPLETION
# --------------------------------------------------

print("\nTOTAL ARTICLES:", len(test_articles))

print("\nNEWS SUMMARIZATION TEST COMPLETED")
