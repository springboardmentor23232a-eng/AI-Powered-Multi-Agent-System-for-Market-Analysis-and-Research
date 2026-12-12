
from services.news_relevance_service import (
    analyze_company_relevance
)


COMPANY_NAME = "Marvell Technology"
TICKER = "MRVL"

ALIASES = [
    "Marvell",
    "Marvell Technology Inc"
]


test_articles = [

    {
        "headline": "Marvell Technology reports quarterly revenue growth.",
        "summary": "The semiconductor company reported improved financial performance."
    },

    {
        "headline": "MRVL shares rise following strong earnings.",
        "summary": "Investors reacted positively to the latest earnings results."
    },

    {
        "headline": "Semiconductor companies report strong demand.",
        "summary": "The chip industry continues to experience increasing demand."
    },

    {
        "headline": "Apple announces a new iPhone.",
        "summary": "The company introduced its latest smartphone."
    },

    {
        "headline": "Marvell CEO discusses data center demand.",
        "summary": "The semiconductor company expects continued growth in data center infrastructure."
    }

]


def main():

    print("\n" + "=" * 75)
    print("MARKETMIND AI - MRVL COMPANY RELEVANCE TEST")
    print("=" * 75)

    for index, article in enumerate(test_articles, start=1):

        result = analyze_company_relevance(
            article=article,
            company_name=COMPANY_NAME,
            ticker=TICKER,
            aliases=ALIASES
        )

        print(f"\nARTICLE {index}")

        print("Headline:", article["headline"])
        print("Relevance:", result["relevance"])
        print("Company Mentioned:", result["company_mentioned"])
        print("Company Specific:", result["company_specific"])
        print("Matched Terms:", result["matched_terms"])
        print("Matched Context:", result["matched_context"])
        print("Matching Method:", result["matching_method"])
        print("Reason:", result["reason"])

        print("-" * 75)

    print("\nMRVL COMPANY RELEVANCE TEST COMPLETED")


if __name__ == "__main__":
    main()
