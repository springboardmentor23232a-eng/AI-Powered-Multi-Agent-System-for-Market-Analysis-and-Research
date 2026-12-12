
import pandas as pd
from pathlib import Path

# ============================================================
# FINAL BATCH: SAVE APPROVED RELEVANCE LABELS
# Records: 500–569
# ============================================================

FILE_PATH = Path("yahoo_finance_sentiment_annotation.csv")

START_ID = 500
END_ID = 569

# ------------------------------------------------------------
# 1. APPROVED RELEVANCE CLASSIFICATIONS
# ------------------------------------------------------------

direct = [
    500, 505, 507, 511, 512, 516, 518, 521, 523, 524,
    525, 526, 527, 530, 533, 535, 537, 539, 541, 542,
    543, 544, 547, 549, 559, 561, 564, 565, 569
]

indirect = [
    522
]

unrelated = [
    501, 502, 503, 504, 506, 508, 509, 510,
    513, 514, 515, 517, 519, 520, 528, 529,
    531, 532, 534, 536, 538, 540, 545, 546,
    548, 550, 551, 552, 553, 554, 555, 556,
    557, 558, 560, 562, 563, 566, 567, 568
]

# ------------------------------------------------------------
# 2. CHECK INPUT FILE
# ------------------------------------------------------------

if not FILE_PATH.exists():
    raise FileNotFoundError(
        f"Dataset not found: {FILE_PATH}"
    )

df = pd.read_csv(FILE_PATH)

required_columns = [
    "sentiment",
    "review_status",
    "relevance",
    "relevance_review_status"
]

missing_columns = [
    col for col in required_columns
    if col not in df.columns
]

if missing_columns:
    raise ValueError(
        f"Missing required columns: {missing_columns}"
    )

if len(df) != 570:
    raise ValueError(
        f"Expected 570 records, found {len(df)}"
    )

# ------------------------------------------------------------
# 3. VALIDATE APPROVED RECORD IDs
# ------------------------------------------------------------

all_ids = direct + indirect + unrelated
expected_ids = set(range(START_ID, END_ID + 1))

if len(all_ids) != 70:
    raise ValueError(
        f"Expected 70 classifications, found {len(all_ids)}"
    )

if len(set(all_ids)) != len(all_ids):
    raise ValueError(
        "Duplicate record IDs found."
    )

if set(all_ids) != expected_ids:
    missing = sorted(expected_ids - set(all_ids))
    extra = sorted(set(all_ids) - expected_ids)

    raise ValueError(
        f"Record ID mismatch. Missing: {missing}, Extra: {extra}"
    )

# ------------------------------------------------------------
# 4. CHECK CURRENT BATCH STATUS
# ------------------------------------------------------------

batch = df.iloc[START_ID:END_ID + 1]

if len(batch) != 70:
    raise ValueError(
        "Final batch does not contain exactly 70 records."
    )

if not (
    batch["relevance_review_status"]
    .fillna("")
    .eq("Pending")
    .all()
):
    raise ValueError(
        "Some records in the final batch are not Pending. "
        "Saving cancelled to prevent accidental overwriting."
    )

# Preserve existing sentiment information
original_sentiment = df["sentiment"].copy(deep=True)
original_review_status = df["review_status"].copy(deep=True)

# ------------------------------------------------------------
# 5. CREATE RELEVANCE MAPPING
# ------------------------------------------------------------

label_mapping = {}

for record_id in direct:
    label_mapping[record_id] = "direct"

for record_id in indirect:
    label_mapping[record_id] = "indirect"

for record_id in unrelated:
    label_mapping[record_id] = "unrelated"

# ------------------------------------------------------------
# 6. APPLY APPROVED LABELS
# ------------------------------------------------------------

for record_id, relevance_label in label_mapping.items():
    df.at[record_id, "relevance"] = relevance_label
    df.at[record_id, "relevance_review_status"] = "Reviewed"

# ------------------------------------------------------------
# 7. VALIDATE BEFORE SAVING
# ------------------------------------------------------------

if not df["sentiment"].equals(original_sentiment):
    raise ValueError(
        "Sentiment labels changed unexpectedly."
    )

if not df["review_status"].equals(original_review_status):
    raise ValueError(
        "Sentiment review statuses changed unexpectedly."
    )

saved_batch = df.iloc[START_ID:END_ID + 1]

if saved_batch["relevance"].isna().any():
    raise ValueError(
        "Missing relevance labels detected."
    )

if not (
    saved_batch["relevance_review_status"]
    .eq("Reviewed")
    .all()
):
    raise ValueError(
        "Not all final batch records are marked Reviewed."
    )

# ------------------------------------------------------------
# 8. SAVE DATASET
# ------------------------------------------------------------

df.to_csv(FILE_PATH, index=False)

# ------------------------------------------------------------
# 9. DISPLAY VERIFICATION REPORT
# ------------------------------------------------------------

print("=" * 65)
print("FINAL RELEVANCE AUDIT BATCH SAVED SUCCESSFULLY")
print("=" * 65)

print(f"\nRecords labelled: {len(saved_batch)}")
print(f"Record range: {START_ID}–{END_ID}")

print("\nFinal batch relevance distribution:")
print(
    saved_batch["relevance"]
    .value_counts()
    .reindex(["direct", "indirect", "unrelated"], fill_value=0)
)

print("\nOverall relevance distribution:")
print(
    df["relevance"]
    .value_counts()
    .reindex(["direct", "indirect", "unrelated"], fill_value=0)
)

print("\nOverall relevance review status:")
print(df["relevance_review_status"].value_counts(dropna=False))

print("\nOverall sentiment distribution:")
print(df["sentiment"].value_counts(dropna=False))

print("\nSentiment review status:")
print(df["review_status"].value_counts(dropna=False))

print(f"\nDataset shape: {df.shape}")

print("\nValidation:")
print("✓ All 70 approved IDs classified exactly once")
print("✓ Sentiment labels preserved")
print("✓ Sentiment review statuses preserved")
print("✓ All final batch relevance labels saved")
print("✓ All final batch statuses marked Reviewed")

print("\n" + "=" * 65)
