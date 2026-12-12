
import pandas as pd
from pathlib import Path
from sklearn.metrics import confusion_matrix


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

PREDICTIONS_FILE = (
    BASE_DIR / "finbert_pretrained_comparable_predictions.csv"
)

TEST_FILE = BASE_DIR / "news_sentiment_test.csv"

OUTPUT_FILE = (
    BASE_DIR / "finbert_pretrained_error_analysis.csv"
)

LABELS = ["negative", "neutral", "positive"]


# ============================================================
# LOAD DATA
# ============================================================

print("=" * 75)
print("PRETRAINED FINBERT - ERROR ANALYSIS")
print("=" * 75)

if not PREDICTIONS_FILE.exists():
    raise FileNotFoundError(
        f"Prediction file not found: {PREDICTIONS_FILE}"
    )

if not TEST_FILE.exists():
    raise FileNotFoundError(
        f"Test dataset not found: {TEST_FILE}"
    )

predictions = pd.read_csv(PREDICTIONS_FILE)
test_data = pd.read_csv(TEST_FILE)

print(f"\nPrediction records: {len(predictions)}")
print(f"Test records:       {len(test_data)}")


# ============================================================
# VALIDATE REQUIRED COLUMNS
# ============================================================

required_prediction_columns = [
    "record_id",
    "company",
    "ticker",
    "sentiment",
    "predicted_sentiment",
    "confidence",
    "negative_probability",
    "neutral_probability",
    "positive_probability",
]

required_test_columns = [
    "record_id",
    "headline",
    "summary",
    "text",
]

for column in required_prediction_columns:

    if column not in predictions.columns:
        raise ValueError(
            f"Missing prediction column: {column}"
        )

for column in required_test_columns:

    if column not in test_data.columns:
        raise ValueError(
            f"Missing test dataset column: {column}"
        )


# ============================================================
# VALIDATE RECORD IDs
# ============================================================

if predictions["record_id"].duplicated().any():
    raise ValueError(
        "Duplicate record IDs in predictions."
    )

if test_data["record_id"].duplicated().any():
    raise ValueError(
        "Duplicate record IDs in test data."
    )

if set(predictions["record_id"]) != set(test_data["record_id"]):
    raise ValueError(
        "Prediction and test record IDs do not match."
    )

if predictions.empty or test_data.empty:
    raise ValueError("Prediction or test dataset is empty.")


# ============================================================
# VALIDATE SENTIMENT LABELS
# ============================================================

if not set(predictions["sentiment"].unique()).issubset(set(LABELS)):
    raise ValueError(
        "Unexpected actual sentiment labels found."
    )

if not set(
    predictions["predicted_sentiment"].unique()
).issubset(set(LABELS)):
    raise ValueError(
        "Unexpected predicted sentiment labels found."
    )


# ============================================================
# VALIDATE PROBABILITY VALUES
# ============================================================

probability_columns = [
    "negative_probability",
    "neutral_probability",
    "positive_probability",
]

for column in probability_columns:

    predictions[column] = pd.to_numeric(
        predictions[column],
        errors="coerce"
    )

    if predictions[column].isnull().any():
        raise ValueError(
            f"Invalid or missing probability values: {column}"
        )

    if (
        (predictions[column] < 0)
        | (predictions[column] > 1)
    ).any():

        raise ValueError(
            f"Probability outside [0, 1]: {column}"
        )

probability_sums = predictions[probability_columns].sum(axis=1)

if not (
    (probability_sums - 1.0).abs() <= 1e-4
).all():

    raise ValueError(
        "Some prediction probability rows do not sum to 1."
    )


# ============================================================
# MERGE PREDICTIONS WITH ORIGINAL NEWS DATA
# ============================================================

# Keep company and ticker from predictions.
# Retrieve only headline, summary and text from test_data.
# This prevents company_x/company_y and ticker_x/ticker_y.

merged = predictions.merge(
    test_data[
        [
            "record_id",
            "headline",
            "summary",
            "text",
        ]
    ],
    on="record_id",
    how="inner",
    validate="one_to_one",
)

if len(merged) != len(test_data):
    raise ValueError(
        "Some test records were not matched."
    )


# ============================================================
# IDENTIFY CORRECT AND INCORRECT PREDICTIONS
# ============================================================

merged["correct"] = (
    merged["sentiment"]
    == merged["predicted_sentiment"]
)

errors = merged[
    ~merged["correct"]
].copy()

errors = errors.sort_values(
    by="confidence",
    ascending=False
)


# ============================================================
# OVERALL ERROR SUMMARY
# ============================================================

print("\n" + "=" * 75)
print("OVERALL ERROR SUMMARY")
print("=" * 75)

total_records = len(merged)

correct_records = int(
    merged["correct"].sum()
)

incorrect_records = len(errors)

accuracy = correct_records / total_records

print(f"\nTotal records:         {total_records}")
print(f"Correct predictions:   {correct_records}")
print(f"Incorrect predictions: {incorrect_records}")

print(f"Accuracy:               {accuracy:.4f}")


# ============================================================
# ERROR DISTRIBUTION
# ============================================================

print("\n" + "=" * 75)
print("ERROR DISTRIBUTION BY ACTUAL SENTIMENT")
print("=" * 75)

error_distribution = (
    errors["sentiment"]
    .value_counts()
    .reindex(LABELS, fill_value=0)
)

print(error_distribution)


# ============================================================
# ACTUAL VS PREDICTED FOR INCORRECT RECORDS
# ============================================================

print("\nACTUAL VS PREDICTED FOR INCORRECT RECORDS")

error_table = pd.crosstab(
    errors["sentiment"],
    errors["predicted_sentiment"],
).reindex(
    index=LABELS,
    columns=LABELS,
    fill_value=0,
)

print(error_table)


# ============================================================
# COMPLETE CONFUSION MATRIX
# ============================================================

print("\n" + "=" * 75)
print("COMPLETE CONFUSION MATRIX")
print("=" * 75)

matrix = confusion_matrix(
    merged["sentiment"],
    merged["predicted_sentiment"],
    labels=LABELS,
)

print(f"Label order: {LABELS}")
print(matrix)


# ============================================================
# DISPLAY EACH INCORRECT PREDICTION
# ============================================================

print("\n" + "=" * 75)
print("DETAILED MISCLASSIFICATION AUDIT")
print("=" * 75)

if errors.empty:

    print("\nNo incorrect predictions found.")

else:

    for _, row in errors.iterrows():

        print("\n" + "-" * 75)

        print(f"RECORD ID: {row['record_id']}")
        print(f"COMPANY: {row['company']}")
        print(f"TICKER: {row['ticker']}")

        print(f"\nACTUAL SENTIMENT: {row['sentiment']}")

        print(
            f"PREDICTED SENTIMENT: "
            f"{row['predicted_sentiment']}"
        )

        print(
            f"CONFIDENCE: "
            f"{float(row['confidence']):.4f}"
        )

        print("\nHEADLINE:")
        print(row["headline"])

        print("\nSUMMARY:")
        print(row["summary"])

        print("\nCLASS PROBABILITIES:")

        print(
            f"Negative: "
            f"{float(row['negative_probability']):.4f}"
        )

        print(
            f"Neutral:  "
            f"{float(row['neutral_probability']):.4f}"
        )

        print(
            f"Positive: "
            f"{float(row['positive_probability']):.4f}"
        )


# ============================================================
# SAVE ERROR ANALYSIS
# ============================================================

errors.to_csv(
    OUTPUT_FILE,
    index=False
)


# ============================================================
# FINAL SUMMARY
# ============================================================

print("\n" + "=" * 75)
print("ERROR ANALYSIS COMPLETED SUCCESSFULLY")
print("=" * 75)

print(f"\nTotal test records: {total_records}")
print(f"Incorrect records:  {len(errors)}")

print("\nGenerated file:")
print(OUTPUT_FILE.name)

print("\nOriginal dataset and prediction files remain untouched.")

print("=" * 75)
