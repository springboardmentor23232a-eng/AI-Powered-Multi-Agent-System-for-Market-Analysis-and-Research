
import pandas as pd

# Load collected Yahoo Finance news
df = pd.read_csv("yahoo_finance_multi_company_news.csv")

# Keep records with usable headlines
df = df.dropna(subset=["headline"]).copy()

df["headline"] = df["headline"].astype(str).str.strip()

# Remove exact duplicate records while preserving
# separate company coverage and source information
df = df.drop_duplicates(
    subset=["ticker", "headline", "source_url"]
)

# Create an empty sentiment annotation column
df["sentiment"] = ""

# Add a review status
df["review_status"] = "Pending"

# Reorder columns
columns = [
    "company",
    "ticker",
    "headline",
    "summary",
    "publisher",
    "published_datetime_utc",
    "source_url",
    "sentiment",
    "review_status"
]

df = df[columns]

# Save annotation dataset
df.to_csv(
    "yahoo_finance_sentiment_annotation.csv",
    index=False
)

print("SENTIMENT ANNOTATION DATASET")
print("=" * 60)

print("Total records:", len(df))
print("Pending labels:", len(df))

print("\nSentiment distribution:")
print(df["sentiment"].value_counts())

print("\nSample records:")
print(
    df[["company", "headline", "sentiment"]]
    .head(10)
    .to_string(index=False)
)

print("\nSaved: yahoo_finance_sentiment_annotation.csv")
