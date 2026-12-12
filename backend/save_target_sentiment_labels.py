
import pandas as pd
from pathlib import Path

FILE_PATH = Path("yahoo_finance_sentiment_annotation.csv")

# All approved target-specific sentiment corrections.
# Each record includes its original and approved sentiment.
corrections = {
    209: {"old": "positive", "new": "neutral"},
    249: {"old": "positive", "new": "neutral"},
    331: {"old": "neutral", "new": "positive"},
    338: {"old": "neutral", "new": "positive"},
    343: {"old": "positive", "new": "neutral"},
    371: {"old": "negative", "new": "neutral"},
    389: {"old": "neutral", "new": "negative"},
    505: {"old": "positive", "new": "neutral"},
    564: {"old": "positive", "new": "neutral"},
    569: {"old": "neutral", "new": "negative"},
}

# Record 434 is excluded from sentiment training pending review.
excluded_record_id = 434

if not FILE_PATH.exists():
    raise FileNotFoundError(f"Dataset not found: {FILE_PATH}")

df = pd.read_csv(FILE_PATH)

required_columns = {"sentiment", "relevance"}
missing_columns = required_columns - set(df.columns)

if missing_columns:
    raise ValueError(f"Missing required columns: {missing_columns}")

# Validate all corrections before modifying anything.
for record_id, labels in corrections.items():

    if record_id not in df.index:
        raise ValueError(f"Record ID {record_id} does not exist.")

    if df.loc[record_id, "relevance"] != "direct":
        raise ValueError(
            f"Record {record_id} is not labelled direct. "
            "No changes have been saved."
        )

    current_label = str(df.loc[record_id, "sentiment"]).strip()

    if current_label not in {labels["old"], labels["new"]}:
        raise ValueError(
            f"Unexpected sentiment for record {record_id}: "
            f"{current_label}. Expected {labels['old']} "
            f"or {labels['new']}. No changes have been saved."
        )

if excluded_record_id not in df.index:
    raise ValueError("Record 434 does not exist.")

if df.loc[excluded_record_id, "relevance"] != "direct":
    raise ValueError("Record 434 is not labelled direct.")

# Create a separate training eligibility column.
# This preserves the existing sentiment and relevance review statuses.
if "target_sentiment_training_status" not in df.columns:
    df["target_sentiment_training_status"] = "NotReviewed"

# Apply approved corrections.
updated_count = 0
already_correct_count = 0

for record_id, labels in corrections.items():

    current_label = str(df.loc[record_id, "sentiment"]).strip()

    if current_label == labels["new"]:
        already_correct_count += 1
        continue

    df.loc[record_id, "sentiment"] = labels["new"]
    updated_count += 1

    print(
        f"Record {record_id}: "
        f"{labels['old']} -> {labels['new']}"
    )

# Exclude record 434 from sentiment training pending manual review.
df.loc[
    excluded_record_id,
    "target_sentiment_training_status"
] = "ExcludePendingReview"

# Save the updated dataset.
df.to_csv(FILE_PATH, index=False)

# Reload and verify the saved dataset.
verified = pd.read_csv(FILE_PATH)

for record_id, labels in corrections.items():
    actual = str(verified.loc[record_id, "sentiment"]).strip()

    if actual != labels["new"]:
        raise ValueError(
            f"Verification failed for record {record_id}."
        )

if (
    verified.loc[
        excluded_record_id,
        "target_sentiment_training_status"
    ] != "ExcludePendingReview"
):
    raise ValueError("Record 434 exclusion verification failed.")

print("\n" + "=" * 65)
print("TARGET-SPECIFIC SENTIMENT CORRECTIONS SAVED SUCCESSFULLY")
print("=" * 65)

print(f"Newly updated records: {updated_count}")
print(f"Already-correct records: {already_correct_count}")
print(f"Record excluded pending review: {excluded_record_id}")
print(f"Total dataset records: {len(verified)}")

print("\nUpdated sentiment distribution:")
print(verified["sentiment"].value_counts(dropna=False))

print("\nRecord 434 training status:")
print(verified.loc[
    excluded_record_id,
    "target_sentiment_training_status"
])

print("\nExisting review-status columns have been preserved.")
