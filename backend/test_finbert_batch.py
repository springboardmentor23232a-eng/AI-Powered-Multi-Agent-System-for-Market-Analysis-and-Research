
from services.finbert_service import (
    analyze_financial_sentiment_batch
)


news_articles = [
    "The company reported record revenue and strong quarterly profits.",

    "The company reported a significant decline in quarterly earnings.",

    "The company announced its quarterly financial results today.",

    "The company secured a major international business contract.",

    "The company reported unexpected losses during the financial year.",

    "The board announced a dividend payment to shareholders.",

    "The company is scheduled to release its quarterly results next week."
]


print("\n" + "=" * 75)
print("FINBERT BATCH SENTIMENT ANALYSIS")
print("=" * 75)


results = analyze_financial_sentiment_batch(
    news_articles,
    batch_size=16
)


for index, (article, result) in enumerate(
    zip(news_articles, results),
    start=1
):

    print(f"\nARTICLE {index}")
    print("Headline:", article)
    print("Sentiment:", result["sentiment"])
    print("Confidence:", result["confidence"])
    print("Scores:", result["sentiment_scores"])

    print("-" * 75)


print("\nTotal articles:", len(news_articles))
print("Total predictions:", len(results))

print("\nBATCH TEST COMPLETED")
