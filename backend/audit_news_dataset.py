
import pandas as pd

FILE = "yahoo_finance_sentiment_annotation.csv"

df = pd.read_csv(FILE)

print("=" * 70)
print("YAHOO FINANCE NEWS SENTIMENT DATASET - QUALITY AUDIT")
print("=" * 70)

# 1. Dataset dimensions
print("\n1. DATASET DIMENSIONS")
print("Rows:", len(df))
print("Columns:", len(df.columns))
print("Column names:", df.columns.tolist())

# 2. Missing values
print("\n2. MISSING VALUES")
print(df.isnull().sum())

# 3. Review status
print("\n3. REVIEW STATUS")
print(df["review_status"].value_counts(dropna=False))

# 4. Sentiment distribution
print("\n4. SENTIMENT DISTRIBUTION")
print(df["sentiment"].value_counts(dropna=False))

# 5. Sentiment percentages
print("\n5. SENTIMENT PERCENTAGES")
print(
    (df["sentiment"].value_counts(normalize=True) * 100)
    .round(2)
)

# 6. Company distribution
print("\n6. RECORDS PER COMPANY")
print(df["company"].value_counts())

# 7. Sentiment distribution by company
print("\n7. SENTIMENT DISTRIBUTION BY COMPANY")
print(
    pd.crosstab(
        df["company"],
        df["sentiment"]
    )
)

# 8. Duplicate complete rows
print("\n8. DUPLICATE COMPLETE ROWS")
print(df.duplicated().sum())

# 9. Duplicate headlines
normalized_headlines = (
    df["headline"]
    .fillna("")
    .astype(str)
    .str.lower()
    .str.strip()
    .str.replace(r"\s+", " ", regex=True)
)

print("\n9. DUPLICATE HEADLINES")
print("Duplicate headline records:",
      normalized_headlines.duplicated().sum())

# 10. Duplicate source URLs
if "source_url" in df.columns:
    urls = df["source_url"].fillna("").astype(str).str.strip()
    valid_urls = urls[urls != ""]
    print("\n10. DUPLICATE SOURCE URLS")
    print("Duplicate URLs:", valid_urls.duplicated().sum())

# 11. Invalid sentiment labels
valid_labels = {"positive", "negative", "neutral"}

invalid_labels = (
    set(df["sentiment"].dropna().astype(str).str.lower())
    - valid_labels
)

print("\n11. INVALID SENTIMENT LABELS")
print(invalid_labels if invalid_labels else "None")

# 12. Required field validation
required_columns = [
    "company",
    "ticker",
    "headline",
    "sentiment",
    "review_status"
]

print("\n12. EMPTY REQUIRED FIELDS")

for column in required_columns:
    empty_count = (
        df[column].isna()
        | df[column].astype(str).str.strip().eq("")
    ).sum()

    print(f"{column}: {empty_count}")

print("\n" + "=" * 70)
print("DATASET QUALITY AUDIT COMPLETED")
print("=" * 70)
