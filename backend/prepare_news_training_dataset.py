
import pandas as pd
from pathlib import Path
from sklearn.model_selection import train_test_split

# --------------------------------------------------
# 1. File paths
# --------------------------------------------------

SOURCE_FILE = Path("yahoo_finance_sentiment_annotation.csv")

FULL_DATASET = Path("news_sentiment_training_dataset.csv")
TRAIN_FILE = Path("news_sentiment_train.csv")
TEST_FILE = Path("news_sentiment_test.csv")

# --------------------------------------------------
# 2. Load the reviewed dataset
# --------------------------------------------------

if not SOURCE_FILE.exists():
    raise FileNotFoundError(f"Missing file: {SOURCE_FILE}")

df = pd.read_csv(SOURCE_FILE)

# --------------------------------------------------
# 3. Select eligible records only
# --------------------------------------------------

eligible = df[
    df["target_sentiment_training_status"] == "Eligible"
].copy()

if len(eligible) != 280:
    raise ValueError(
        f"Expected 280 eligible records, found {len(eligible)}."
    )

# --------------------------------------------------
# 4. Validate sentiment labels
# --------------------------------------------------

valid_labels = {"positive", "negative", "neutral"}

if eligible["sentiment"].isna().any():
    raise ValueError("Missing sentiment labels detected.")

if not set(eligible["sentiment"].unique()).issubset(valid_labels):
    raise ValueError("Unexpected sentiment labels detected.")

# --------------------------------------------------
# 5. Prepare model input text
# --------------------------------------------------

eligible["headline"] = eligible["headline"].fillna("").astype(str)
eligible["summary"] = eligible["summary"].fillna("").astype(str)

eligible["text"] = (
    "Headline: " + eligible["headline"].str.strip()
    + "\nSummary: " + eligible["summary"].str.strip()
).str.strip()

if eligible["text"].str.len().eq(0).any():
    raise ValueError("Empty article text detected.")

# Keep the original record ID for traceability.
eligible.insert(
    0,
    "record_id",
    eligible.index
)

# --------------------------------------------------
# 6. Check class distribution
# --------------------------------------------------

print("\nFULL DATASET SENTIMENT DISTRIBUTION")
print(eligible["sentiment"].value_counts())

# --------------------------------------------------
# 7. Create stratified 80:20 split
# --------------------------------------------------

train_df, test_df = train_test_split(
    eligible,
    test_size=0.20,
    random_state=42,
    stratify=eligible["sentiment"]
)

# Reset indexes for clean CSV files.
train_df = train_df.reset_index(drop=True)
test_df = test_df.reset_index(drop=True)

# --------------------------------------------------
# 8. Verify split
# --------------------------------------------------

if len(train_df) + len(test_df) != len(eligible):
    raise ValueError("Training/test split count mismatch.")

if set(train_df["record_id"]) & set(test_df["record_id"]):
    raise ValueError("Data leakage: overlapping record IDs detected.")

for label in valid_labels:
    if label not in set(train_df["sentiment"]):
        raise ValueError(f"Training set is missing class: {label}")

    if label not in set(test_df["sentiment"]):
        raise ValueError(f"Test set is missing class: {label}")

# --------------------------------------------------
# 9. Save datasets
# --------------------------------------------------

eligible.to_csv(FULL_DATASET, index=False)
train_df.to_csv(TRAIN_FILE, index=False)
test_df.to_csv(TEST_FILE, index=False)

# --------------------------------------------------
# 10. Final verification
# --------------------------------------------------

print("\n" + "=" * 65)
print("NEWS SENTIMENT DATASET PREPARATION COMPLETE")
print("=" * 65)

print(f"\nFull dataset: {len(eligible)} records")
print(f"Training dataset: {len(train_df)} records")
print(f"Test dataset: {len(test_df)} records")

print("\nTRAINING SENTIMENT DISTRIBUTION")
print(train_df["sentiment"].value_counts())

print("\nTEST SENTIMENT DISTRIBUTION")
print(test_df["sentiment"].value_counts())

print("\nCOMPANY DISTRIBUTION IN TRAINING DATA")
print(train_df["company"].value_counts())

print("\nCOMPANY DISTRIBUTION IN TEST DATA")
print(test_df["company"].value_counts())

print("\nSaved files:")
print(FULL_DATASET)
print(TRAIN_FILE)
print(TEST_FILE)

print("\nOriginal annotation dataset remains unchanged.")
