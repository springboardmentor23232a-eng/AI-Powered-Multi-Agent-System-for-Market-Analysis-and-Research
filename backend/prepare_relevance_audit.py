
import pandas as pd

INPUT_FILE = "yahoo_finance_sentiment_annotation.csv"

df = pd.read_csv(INPUT_FILE)

# Validate the existing annotation dataset
if len(df) != 570:
    raise ValueError(
        f"Expected 570 records, but found {len(df)}."
    )

# Add relevance columns without overwriting existing work
if "relevance" not in df.columns:
    df["relevance"] = ""

if "relevance_review_status" not in df.columns:
    df["relevance_review_status"] = "Pending"

# Ensure correct data types
df["relevance"] = (
    df["relevance"]
    .astype("string")
    .fillna("")
)

df["relevance_review_status"] = (
    df["relevance_review_status"]
    .astype("string")
    .fillna("Pending")
)

# Save the updated dataset
df.to_csv(INPUT_FILE, index=False)

print("=" * 65)
print("RELEVANCE AUDIT INITIALIZATION SUCCESSFUL")
print("=" * 65)

print("Total records:", len(df))
print("Sentiment reviewed:", (df["review_status"] == "Reviewed").sum())

print("\nRelevance review status:")
print(df["relevance_review_status"].value_counts())

print("\nExisting sentiment labels preserved:")
print(df["sentiment"].value_counts())

print("\nNew columns:")
print("1. relevance")
print("2. relevance_review_status")

print("\nDataset saved:", INPUT_FILE)
