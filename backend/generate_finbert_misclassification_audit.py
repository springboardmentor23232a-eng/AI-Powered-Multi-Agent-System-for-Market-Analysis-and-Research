
import pandas as pd
from pathlib import Path

# ============================================================
# MARKETMIND AI - FINBERT MISCLASSIFICATION AUDIT
# ============================================================

PREDICTION_FILE = "finbert_test_predictions.csv"
ANNOTATION_FILE = "yahoo_finance_sentiment_annotation.csv"

OUTPUT_FILE = "finbert_misclassification_audit.csv"

print("=" * 75)
print("MARKETMIND AI - GENERATING FINBERT MISCLASSIFICATION AUDIT")
print("=" * 75)

# ------------------------------------------------------------
# 1. Load prediction and original annotation datasets
# ------------------------------------------------------------

if not Path(PREDICTION_FILE).exists():
    raise FileNotFoundError(f"Missing file: {PREDICTION_FILE}")

if not Path(ANNOTATION_FILE).exists():
    raise FileNotFoundError(f"Missing file: {ANNOTATION_FILE}")

predictions = pd.read_csv(PREDICTION_FILE)
annotations = pd.read_csv(ANNOTATION_FILE)

print("\nPrediction records:", len(predictions))
print("Annotation records:", len(annotations))

# ------------------------------------------------------------
# 2. Validate prediction columns
# ------------------------------------------------------------

required_prediction_columns = [
    "record_id",
    "company",
    "ticker",
    "actual_sentiment",
    "predicted_sentiment",
    "confidence",
    "negative_probability",
    "neutral_probability",
    "positive_probability",
    "correct"
]

missing = [
    column for column in required_prediction_columns
    if column not in predictions.columns
]

if missing:
    raise ValueError(f"Missing prediction columns: {missing}")

# ------------------------------------------------------------
# 3. Recover original annotation record IDs
# ------------------------------------------------------------

# The original annotation CSV uses its DataFrame index
# as the record ID in the prepared training/test datasets.

annotations = annotations.reset_index()
annotations = annotations.rename(columns={"index": "record_id"})

annotation_columns = [
    "record_id",
    "headline",
    "summary",
    "publisher",
    "relevance",
    "sentiment",
    "review_status",
    "relevance_review_status",
    "target_sentiment_training_status"
]

missing = [
    column for column in annotation_columns
    if column not in annotations.columns
]

if missing:
    raise ValueError(f"Missing annotation columns: {missing}")

annotations = annotations[annotation_columns]

# ------------------------------------------------------------
# 4. Identify incorrect predictions
# ------------------------------------------------------------

# Recalculate correctness from actual and predicted labels.
# This avoids depending on how the CSV stores Boolean values.

predictions["correct"] = (
    predictions["actual_sentiment"].astype(str).str.lower()
    ==
    predictions["predicted_sentiment"].astype(str).str.lower()
)

incorrect = predictions[predictions["correct"] == False].copy()

print("\nTotal test records:", len(predictions))
print("Correct predictions:", predictions["correct"].sum())
print("Incorrect predictions:", len(incorrect))

# ------------------------------------------------------------
# 5. Join incorrect predictions with original annotations
# ------------------------------------------------------------

audit = incorrect.merge(
    annotations,
    on="record_id",
    how="left",
    validate="one_to_one"
)

if audit["headline"].isna().any():
    missing_ids = audit.loc[
        audit["headline"].isna(), "record_id"
    ].tolist()

    raise ValueError(
        f"Could not find original annotations for record IDs: {missing_ids}"
    )

# ------------------------------------------------------------
# 6. Add error analysis information
# ------------------------------------------------------------

audit["error_type"] = (
    audit["actual_sentiment"].astype(str)
    + " -> "
    + audit["predicted_sentiment"].astype(str)
)

audit["confidence_level"] = pd.cut(
    audit["confidence"],
    bins=[-0.001, 0.60, 0.80, 1.001],
    labels=["Low", "Medium", "High"]
)

# Sort by confidence, highest first.
audit = audit.sort_values(
    by="confidence",
    ascending=False
)

# ------------------------------------------------------------
# 7. Select final audit columns
# ------------------------------------------------------------

final_columns = [
    "record_id",
    "company",
    "ticker",
    "headline",
    "summary",
    "actual_sentiment",
    "predicted_sentiment",
    "error_type",
    "confidence",
    "confidence_level",
    "negative_probability",
    "neutral_probability",
    "positive_probability",
    "relevance",
    "review_status",
    "relevance_review_status",
    "target_sentiment_training_status",
    "publisher"
]

audit = audit[final_columns]

# ------------------------------------------------------------
# 8. Save audit file
# ------------------------------------------------------------

audit.to_csv(OUTPUT_FILE, index=False)

print("\n" + "=" * 75)
print("MISCLASSIFICATION AUDIT GENERATED SUCCESSFULLY")
print("=" * 75)

print("\nTotal misclassified articles:", len(audit))

print("\nError type distribution:")
print(audit["error_type"].value_counts().to_string())

print("\nCompany-wise misclassification count:")
print(audit["company"].value_counts().to_string())

print("\nConfidence-level distribution:")
print(audit["confidence_level"].value_counts().to_string())

print("\nMisclassified records:")
print(
    audit[
        [
            "record_id",
            "company",
            "actual_sentiment",
            "predicted_sentiment",
            "confidence"
        ]
    ].to_string(index=False)
)

print("\nOutput file:", OUTPUT_FILE)

print("\nNext step: manually review the misclassified articles.")
print("=" * 75)
