
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from transformers import AutoTokenizer, AutoModelForSequenceClassification
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    classification_report,
    confusion_matrix,
)


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

TEST_FILE = BASE_DIR / "news_sentiment_test.csv"

MODEL_NAME = "ProsusAI/finbert"

PREDICTIONS_FILE = (
    BASE_DIR / "finbert_pretrained_comparable_predictions.csv"
)

METRICS_FILE = (
    BASE_DIR / "finbert_pretrained_comparable_metrics.json"
)

REPORT_FILE = (
    BASE_DIR / "finbert_pretrained_comparable_report.txt"
)

BATCH_SIZE = 8
MAX_LENGTH = 256

LABELS = ["negative", "neutral", "positive"]

DEVICE = torch.device("cpu")


# ============================================================
# LOAD TEST DATASET
# ============================================================

print("=" * 70)
print("PRETRAINED FINBERT - CONTROLLED EVALUATION")
print("=" * 70)

df = pd.read_csv(TEST_FILE)

required_columns = [
    "record_id",
    "company",
    "ticker",
    "text",
    "sentiment",
]

missing_columns = [
    col for col in required_columns if col not in df.columns
]

if missing_columns:
    raise ValueError(f"Missing columns: {missing_columns}")

if len(df) != 56:
    raise ValueError(
        f"Expected 56 test records, found {len(df)}"
    )

if df[required_columns].isnull().any().any():
    raise ValueError("Dataset contains missing required values.")

if df["record_id"].duplicated().any():
    raise ValueError("Duplicate record IDs found.")

if not set(df["sentiment"].unique()).issubset(set(LABELS)):
    raise ValueError("Unexpected sentiment labels found.")

print(f"\nTest records: {len(df)}")

print("\nActual sentiment distribution:")
print(df["sentiment"].value_counts())


# ============================================================
# LOAD ORIGINAL PRETRAINED FINBERT
# ============================================================

print("\n" + "=" * 70)
print("LOADING ORIGINAL PRETRAINED FINBERT")
print("=" * 70)

start_time = time.time()

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_NAME
)

model = AutoModelForSequenceClassification.from_pretrained(
    MODEL_NAME
)

model.to(DEVICE)
model.eval()

print("\nModel loaded successfully.")

print("\nModel label mapping:")
print(model.config.id2label)

print(
    f"\nModel loading time: "
    f"{time.time() - start_time:.2f} seconds"
)


# ============================================================
# VALIDATE LABEL MAPPING
# ============================================================

id2label = {
    int(key): value.lower()
    for key, value in model.config.id2label.items()
}

expected_mapping = {
    0: "positive",
    1: "negative",
    2: "neutral",
}

if id2label != expected_mapping:
    raise ValueError(
        f"Unexpected model label mapping: {id2label}"
    )

print("\nValidated label mapping:")
print(id2label)


# ============================================================
# PREPARE RAW NEWS TEXT
# ============================================================

texts = df["text"].astype(str).tolist()

print("\nPrepared raw news articles.")
print(f"Maximum sequence length: {MAX_LENGTH}")


# ============================================================
# RUN INFERENCE
# ============================================================

print("\n" + "=" * 70)
print("RUNNING PRETRAINED FINBERT INFERENCE")
print("=" * 70)

all_probabilities = []

inference_start = time.time()

for start in range(0, len(texts), BATCH_SIZE):

    batch_texts = texts[start:start + BATCH_SIZE]

    encoded = tokenizer(
        batch_texts,
        padding=True,
        truncation=True,
        max_length=MAX_LENGTH,
        return_tensors="pt",
    )

    encoded = {
        key: value.to(DEVICE)
        for key, value in encoded.items()
    }

    with torch.no_grad():

        outputs = model(**encoded)

        probabilities = torch.softmax(
            outputs.logits,
            dim=1
        )

    all_probabilities.extend(
        probabilities.cpu().numpy()
    )

    processed = min(
        start + BATCH_SIZE,
        len(texts)
    )

    print(
        f"Processed {processed}/{len(texts)} records"
    )


print(
    f"\nInference completed in "
    f"{time.time() - inference_start:.2f} seconds."
)


# ============================================================
# GENERATE PREDICTIONS
# ============================================================

probabilities = np.array(all_probabilities)

predicted_ids = np.argmax(probabilities, axis=1)

predicted_labels = [
    id2label[int(index)]
    for index in predicted_ids
]

result_df = df[
    ["record_id", "company", "ticker", "sentiment"]
].copy()

result_df["predicted_sentiment"] = predicted_labels

result_df["confidence"] = probabilities.max(axis=1)

result_df["negative_probability"] = probabilities[:, 1]

result_df["neutral_probability"] = probabilities[:, 2]

result_df["positive_probability"] = probabilities[:, 0]

result_df["correct"] = (
    result_df["sentiment"]
    == result_df["predicted_sentiment"]
)

result_df.to_csv(
    PREDICTIONS_FILE,
    index=False
)

print("\nPredictions saved:")
print(PREDICTIONS_FILE.name)


# ============================================================
# CALCULATE EVALUATION METRICS
# ============================================================

y_true = df["sentiment"].tolist()

y_pred = predicted_labels

accuracy = accuracy_score(
    y_true,
    y_pred
)

precision, recall, f1, support = (
    precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=LABELS,
        zero_division=0,
    )
)

macro_precision = float(np.mean(precision))
macro_recall = float(np.mean(recall))
macro_f1 = float(np.mean(f1))

weighted_f1 = precision_recall_fscore_support(
    y_true,
    y_pred,
    labels=LABELS,
    average="weighted",
    zero_division=0,
)[2]

report = classification_report(
    y_true,
    y_pred,
    labels=LABELS,
    target_names=LABELS,
    zero_division=0,
)

matrix = confusion_matrix(
    y_true,
    y_pred,
    labels=LABELS,
)

metrics = {
    "model": MODEL_NAME,
    "evaluation_type": "controlled_pretrained_baseline",
    "test_records": len(df),
    "max_length": MAX_LENGTH,
    "batch_size": BATCH_SIZE,
    "input_format": "raw_news_text_without_company_prefix",
    "accuracy": float(accuracy),
    "macro_precision": macro_precision,
    "macro_recall": macro_recall,
    "macro_f1": macro_f1,
    "weighted_f1": float(weighted_f1),
    "labels": LABELS,
    "confusion_matrix": matrix.tolist(),
    "classification_report": report,
}


# ============================================================
# SAVE METRICS
# ============================================================

with open(
    METRICS_FILE,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        metrics,
        file,
        indent=4
    )


report_text = f"""
MARKETMIND AI - CONTROLLED PRETRAINED FINBERT EVALUATION

Test records: {len(df)}
Input format: Raw news text without company prefix
Maximum sequence length: {MAX_LENGTH}

Accuracy: {accuracy:.4f}
Macro Precision: {macro_precision:.4f}
Macro Recall: {macro_recall:.4f}
Macro F1-score: {macro_f1:.4f}
Weighted F1-score: {weighted_f1:.4f}

CLASSIFICATION REPORT
{report}

CONFUSION MATRIX
Label order: {LABELS}
{matrix}

PREDICTION DISTRIBUTION
{result_df['predicted_sentiment'].value_counts().to_string()}
"""

with open(
    REPORT_FILE,
    "w",
    encoding="utf-8"
) as file:

    file.write(report_text)


# ============================================================
# DISPLAY RESULTS
# ============================================================

print("\n" + "=" * 70)
print("CONTROLLED PRETRAINED FINBERT RESULTS")
print("=" * 70)

print(f"\nTest records:       {len(df)}")
print(f"Accuracy:           {accuracy:.4f}")
print(f"Macro Precision:    {macro_precision:.4f}")
print(f"Macro Recall:       {macro_recall:.4f}")
print(f"Macro F1-score:     {macro_f1:.4f}")
print(f"Weighted F1-score:  {weighted_f1:.4f}")

print("\nCLASSIFICATION REPORT")
print("-" * 70)
print(report)

print("\nCONFUSION MATRIX")
print("-" * 70)
print(f"Label order: {LABELS}")
print(matrix)

print("\nPREDICTION DISTRIBUTION")
print("-" * 70)
print(result_df["predicted_sentiment"].value_counts())

print("\n" + "=" * 70)
print("CONTROLLED EVALUATION COMPLETED SUCCESSFULLY")
print("=" * 70)

print("\nGenerated files:")
print(f"1. {PREDICTIONS_FILE.name}")
print(f"2. {METRICS_FILE.name}")
print(f"3. {REPORT_FILE.name}")

print("\nOriginal evaluation files remain untouched.")
print("=" * 70)
