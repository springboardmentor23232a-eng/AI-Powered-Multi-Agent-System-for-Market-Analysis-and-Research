
import pandas as pd
import shutil
from pathlib import Path

FILE_PATH = Path("yahoo_finance_sentiment_annotation.csv")
BACKUP_PATH = Path("yahoo_finance_sentiment_annotation_backup.csv")

# --------------------------------------------------
# 1. Load dataset
# --------------------------------------------------

if not FILE_PATH.exists():
    raise FileNotFoundError(f"Dataset not found: {FILE_PATH}")

df = pd.read_csv(FILE_PATH)

required_columns = {
    "company",
    "sentiment",
    "relevance",
    "review_status",
    "relevance_review_status",
}

missing = required_columns - set(df.columns)

if missing:
    raise ValueError(f"Missing columns: {missing}")

# --------------------------------------------------
# 2. Verify completed annotation reviews
# --------------------------------------------------

if not df["review_status"].eq("Reviewed").all():
    raise ValueError("Some sentiment annotations are not reviewed.")

if not df["relevance_review_status"].eq("Reviewed").all():
    raise ValueError("Some relevance annotations are not reviewed.")

# --------------------------------------------------
# 3. Verify the excluded record
# --------------------------------------------------

excluded_record_id = 434

if excluded_record_id not in df.index:
    raise ValueError("Record 434 does not exist.")

if df.loc[excluded_record_id, "company"] != "Apple":
    raise ValueError("Record 434 is not the expected Apple record.")

if df.loc[excluded_record_id, "relevance"] != "direct":
    raise ValueError("Record 434 is not direct relevance.")

# --------------------------------------------------
# 4. Create training eligibility statuses
# --------------------------------------------------

# All records are excluded by default.
df["target_sentiment_training_status"] = "ExcludedByRelevance"

# Direct-relevance records are eligible.
direct_mask = df["relevance"].eq("direct")

df.loc[
    direct_mask,
    "target_sentiment_training_status"
] = "Eligible"

# Keep Apple record 434 excluded pending manual review.
df.loc[
    excluded_record_id,
    "target_sentiment_training_status"
] = "ExcludePendingReview"

# --------------------------------------------------
# 5. Validate eligibility counts
# --------------------------------------------------

eligible_mask = df[
    "target_sentiment_training_status"
].eq("Eligible")

eligible = df.loc[eligible_mask]

if len(eligible) != 280:
    raise ValueError(
        f"Expected 280 eligible records, found {len(eligible)}."
    )

if not eligible["relevance"].eq("direct").all():
    raise ValueError("Non-direct records found in eligible dataset.")

if eligible["sentiment"].isna().any():
    raise ValueError("Missing sentiment labels in eligible dataset.")

if not eligible["sentiment"].isin(
    ["positive", "negative", "neutral"]
).all():
    raise ValueError("Invalid sentiment labels found.")

# --------------------------------------------------
# 6. Create backup before saving
# --------------------------------------------------

if not BACKUP_PATH.exists():
    shutil.copy2(FILE_PATH, BACKUP_PATH)
    print(f"Backup created: {BACKUP_PATH}")

# --------------------------------------------------
# 7. Save updated dataset
# --------------------------------------------------

df.to_csv(FILE_PATH, index=False)

# --------------------------------------------------
# 8. Reload and verify
# --------------------------------------------------

verified = pd.read_csv(FILE_PATH)

if len(verified) != 570:
    raise ValueError("Dataset row count verification failed.")

if not verified["review_status"].eq("Reviewed").all():
    raise ValueError("Sentiment review status was not preserved.")

if not verified["relevance_review_status"].eq("Reviewed").all():
    raise ValueError("Relevance review status was not preserved.")

print("\n" + "=" * 65)
print("NEWS TRAINING ELIGIBILITY PREPARATION COMPLETE")
print("=" * 65)

print("\nTraining eligibility:")
print(
    verified["target_sentiment_training_status"]
    .value_counts()
)

print("\nEligible training sentiment distribution:")
print(
    verified.loc[
        verified["target_sentiment_training_status"] == "Eligible",
        "sentiment"
    ].value_counts()
)

print("\nEligible records by company:")
print(
    verified.loc[
        verified["target_sentiment_training_status"] == "Eligible"
    ]["company"].value_counts()
)

print("\nReview verification:")
print("Sentiment reviewed:", verified["review_status"].eq("Reviewed").sum())
print("Relevance reviewed:", verified["relevance_review_status"].eq("Reviewed").sum())

print("\nTotal dataset records:", len(verified))
print("Eligible training records:", len(eligible))
print("Excluded pending review:", excluded_record_id)

print("\nDataset saved successfully.")
