
from services.finbert_service import analyze_financial_sentiment


test_news = [
    "The company reported record revenue and strong quarterly profits.",

    "The company reported a significant decline in quarterly earnings.",

    "The company announced its quarterly financial results today."
]


print("\n" + "=" * 70)
print("FINBERT SENTIMENT ANALYSIS TEST")
print("=" * 70)


for index, news in enumerate(test_news, start=1):

    result = analyze_financial_sentiment(news)

    print("\nTest:", index)
    print("News:", news)
    print("Sentiment:", result["sentiment"])
    print("Confidence:", result["confidence"])
    print("All sentiment scores:", result["sentiment_scores"])
    print("Model:", result["model_name"])

    print("-" * 70)
