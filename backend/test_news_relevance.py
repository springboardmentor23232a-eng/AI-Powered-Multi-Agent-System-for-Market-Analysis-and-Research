
from services.news_relevance_service import (
    analyze_company_relevance
)


COMPANY_NAME = "Tata Consultancy Services"
TICKER = "TCS.NS"

ALIASES = [
    "TCS",
    "Tata Consultancy Services Limited"
]


test_articles = [

    {
        "headline": "Tata Consultancy Services reports strong quarterly revenue.",
        "summary": "The company reported growth in its IT services business."
    },

    {
        "headline": "TCS.NS shares rise following strong earnings.",
        "summary": "Investors reacted positively to the company's results."
    },

    {
        "headline": "Microsoft announces new artificial intelligence products.",
        "summary": "The company plans to expand its AI business."
    },

    {
        "headline": "Global technology companies report quarterly results.",
        "summary": "Several companies announced their financial performance."
    },

    {
        "headline": "TCS wins a major international technology contract.",
        "summary": "The company announced a new business agreement."
    },

    {
        "headline": "Apple reports record quarterly revenue.",
        "summary": "The iPhone manufacturer announced its latest results."
    }

]


def main():

    print("\n" + "=" * 75)

    print("MARKETMIND AI - COMPANY RELEVANCE TEST")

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

    print("\nCOMPANY RELEVANCE TEST COMPLETED")


if __name__ == "__main__":

    main()
