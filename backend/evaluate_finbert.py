
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from transformers import AutoTokenizer, AutoModelForSequenceClassification
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    classification_report,
    confusion_matrix,
)

# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

TEST_FILE = BASE_DIR / "news_sentiment_test.csv"
PREDICTIONS_FILE = BASE_DIR / "finbert_test_predictions.csv"
METRICS_JSON_FILE = BASE_DIR / "finbert_evaluation_metrics.json"
METRICS_TEXT_FILE = BASE_DIR / "finbert_evaluation_report.txt"

MODEL_NAME = "ProsusAI/finbert"

BATCH_SIZE = 8
MAX_LENGTH = 512

LABELS = ["negative", "neutral", "positive"]

# This environment is configured for CPU inference.
DEVICE = torch.device("cpu")


# ============================================================
# 2. VALIDATE DATASET
# ============================================================

print("=" * 70)
print("MARKETMIND AI - FINBERT SENTIMENT EVALUATION")
print("=" * 70)

if not TEST_FILE.exists():
    raise FileNotFoundError(
        f"Test dataset not found: {TEST_FILE}"
    )

df = pd.read_csv(TEST_FILE)

required_columns = [
    "record_id",
    "company",
    "ticker",
    "text",
    "sentiment",
]

missing_columns = [
    column for column in required_columns
    if column not in df.columns
]

if missing_columns:
    raise ValueError(
        f"Missing required columns: {missing_columns}\n"
        f"Available columns: {list(df.columns)}"
    )

if df.empty:
    raise ValueError("The test dataset is empty.")

df = df.dropna(
    subset=["company", "text", "sentiment"]
).copy()

df["sentiment"] = (
    df["sentiment"]
    .astype(str)
    .str.strip()
    .str.lower()
)

invalid_labels = set(df["sentiment"]) - set(LABELS)

if invalid_labels:
    raise ValueError(
        f"Unexpected sentiment labels: {invalid_labels}"
    )

print(f"\nTest records: {len(df)}")
print("\nActual sentiment distribution:")
print(df["sentiment"].value_counts())


# ============================================================
# 3. LOAD PRETRAINED FINBERT
# ============================================================

print("\n" + "=" * 70)
print("LOADING PRETRAINED FINBERT")
print("=" * 70)

print(f"Model: {MODEL_NAME}")
print(f"Device: {DEVICE}")
print("Downloading/loading model. First run may take some time...")

start_time = time.time()

tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

model = AutoModelForSequenceClassification.from_pretrained(
    MODEL_NAME
)

model.to(DEVICE)
model.eval()

print("\nModel loaded successfully.")

print("Model label mapping:")
print(model.config.id2label)

print(
    f"Loading time: {time.time() - start_time:.2f} seconds"
)


# ============================================================
# 4. NORMALIZE MODEL LABELS
# ============================================================

def normalize_label(label):
    """Convert model labels into standard sentiment names."""

    label = str(label).strip().lower()

    aliases = {
        "positive": "positive",
        "pos": "positive",
        "label_0": "positive",

        "negative": "negative",
        "neg": "negative",
        "label_1": "negative",

        "neutral": "neutral",
        "neu": "neutral",
        "label_2": "neutral",
    }

    if label not in aliases:
        raise ValueError(
            f"Unexpected FinBERT label: {label}"
        )

    return aliases[label]


id2label = {
    int(index): normalize_label(label)
    for index, label in model.config.id2label.items()
}

if set(id2label.values()) != set(LABELS):
    raise ValueError(
        f"Unexpected model labels: {id2label}"
    )

print("\nNormalized model labels:")
print(id2label)


# ============================================================
# 5. PREPARE COMPANY-SPECIFIC NEWS TEXT
# ============================================================

texts = []

for _, row in df.iterrows():

    company = str(row["company"]).strip()
    news_text = str(row["text"]).strip()

    # Add the target company as context.
    combined_text = (
        f"Target company: {company}. "
        f"Determine the financial sentiment toward this company. "
        f"News: {news_text}"
    )

    texts.append(combined_text)


# ============================================================
# 6. RUN FINBERT INFERENCE
# ============================================================

print("\n" + "=" * 70)
print("RUNNING FINBERT INFERENCE")
print("=" * 70)

all_probabilities = []

start_time = time.time()

for start in range(0, len(texts), BATCH_SIZE):

    end = min(start + BATCH_SIZE, len(texts))

    batch_texts = texts[start:end]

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

    with torch.inference_mode():

        outputs = model(**encoded)

        probabilities = torch.softmax(
            outputs.logits,
            dim=1
        )

    all_probabilities.extend(
        probabilities.cpu().numpy()
    )

    print(
        f"Processed {end}/{len(texts)} records"
    )


all_probabilities = np.array(all_probabilities)

inference_time = time.time() - start_time

print(
    f"\nInference completed in {inference_time:.2f} seconds."
)


# ============================================================
# 7. GENERATE PREDICTIONS
# ============================================================

class_probabilities = {}

for class_id, label in id2label.items():

    class_probabilities[label] = (
        all_probabilities[:, class_id]
    )

predicted_sentiments = []

confidence_scores = []

for row_index in range(len(df)):

    probabilities = all_probabilities[row_index]

    predicted_class_id = int(
        np.argmax(probabilities)
    )

    predicted_label = id2label[predicted_class_id]

    predicted_sentiments.append(predicted_label)

    confidence_scores.append(
        float(probabilities[predicted_class_id])
    )


results = pd.DataFrame({
    "record_id": df["record_id"].values,
    "company": df["company"].values,
    "ticker": df["ticker"].values,
    "actual_sentiment": df["sentiment"].values,
    "predicted_sentiment": predicted_sentiments,
    "confidence": confidence_scores,
    "negative_probability": class_probabilities["negative"],
    "neutral_probability": class_probabilities["neutral"],
    "positive_probability": class_probabilities["positive"],
})

results["correct"] = (
    results["actual_sentiment"]
    == results["predicted_sentiment"]
)

results.to_csv(
    PREDICTIONS_FILE,
    index=False
)

print(f"\nPredictions saved: {PREDICTIONS_FILE}")


# ============================================================
# 8. CALCULATE EVALUATION METRICS
# ============================================================

y_true = results["actual_sentiment"]
y_pred = results["predicted_sentiment"]

accuracy = accuracy_score(y_true, y_pred)

macro_precision = precision_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="macro",
    zero_division=0,
)

macro_recall = recall_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="macro",
    zero_division=0,
)

macro_f1 = f1_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="macro",
    zero_division=0,
)

weighted_f1 = f1_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="weighted",
    zero_division=0,
)

report = classification_report(
    y_true,
    y_pred,
    labels=LABELS,
    target_names=LABELS,
    output_dict=True,
    zero_division=0,
)

matrix = confusion_matrix(
    y_true,
    y_pred,
    labels=LABELS,
)


# ============================================================
# 9. DISPLAY RESULTS
# ============================================================

print("\n" + "=" * 70)
print("FINBERT EVALUATION RESULTS")
print("=" * 70)

print(f"\nTest records:       {len(results)}")
print(f"Accuracy:           {accuracy:.4f}")
print(f"Macro Precision:    {macro_precision:.4f}")
print(f"Macro Recall:       {macro_recall:.4f}")
print(f"Macro F1-score:     {macro_f1:.4f}")
print(f"Weighted F1-score:  {weighted_f1:.4f}")

print("\nCLASSIFICATION REPORT")
print("-" * 70)

print(
    classification_report(
        y_true,
        y_pred,
        labels=LABELS,
        target_names=LABELS,
        zero_division=0,
    )
)

print("\nCONFUSION MATRIX")
print("-" * 70)
print("Label order:", LABELS)
print(matrix)

print("\nPREDICTION DISTRIBUTION")
print("-" * 70)
print(results["predicted_sentiment"].value_counts())

print("\nACTUAL VS PREDICTED")
print("-" * 70)

print(
    pd.crosstab(
        results["actual_sentiment"],
        results["predicted_sentiment"],
        rownames=["Actual"],
        colnames=["Predicted"],
    )
)


# ============================================================
# 10. SAVE METRICS
# ============================================================

metrics = {
    "model": MODEL_NAME,
    "evaluation_type": "Pretrained FinBERT baseline",
    "device": str(DEVICE),
    "test_records": int(len(results)),
    "accuracy": float(accuracy),
    "macro_precision": float(macro_precision),
    "macro_recall": float(macro_recall),
    "macro_f1": float(macro_f1),
    "weighted_f1": float(weighted_f1),
    "labels": LABELS,
    "confusion_matrix": matrix.tolist(),
    "classification_report": report,
    "inference_time_seconds": float(inference_time),
}

with open(
    METRICS_JSON_FILE,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        metrics,
        file,
        indent=4
    )


with open(
    METRICS_TEXT_FILE,
    "w",
    encoding="utf-8"
) as file:

    file.write(
        "MARKETMIND AI - FINBERT EVALUATION REPORT\n"
    )

    file.write("=" * 60 + "\n\n")

    file.write(f"Model: {MODEL_NAME}\n")
    file.write(f"Test records: {len(results)}\n")
    file.write(f"Accuracy: {accuracy:.4f}\n")
    file.write(f"Macro Precision: {macro_precision:.4f}\n")
    file.write(f"Macro Recall: {macro_recall:.4f}\n")
    file.write(f"Macro F1: {macro_f1:.4f}\n")
    file.write(f"Weighted F1: {weighted_f1:.4f}\n")

    file.write("\nCLASSIFICATION REPORT\n")
    file.write("-" * 60 + "\n")

    file.write(
        classification_report(
            y_true,
            y_pred,
            labels=LABELS,
            target_names=LABELS,
            zero_division=0,
        )
    )

    file.write("\nCONFUSION MATRIX\n")
    file.write("-" * 60 + "\n")
    file.write(str(matrix))


# ============================================================
# 11. COMPLETION
# ============================================================

print("\n" + "=" * 70)
print("FINBERT BASELINE EVALUATION COMPLETED")
print("=" * 70)

print("\nGenerated files:")

print(f"1. {PREDICTIONS_FILE.name}")
print(f"2. {METRICS_JSON_FILE.name}")
print(f"3. {METRICS_TEXT_FILE.name}")

print("\nImportant:")
print(
    "This is a pretrained-model baseline, not a fine-tuned model."
)

print(
    "The company context is supplied in the input text, "
    "but does not guarantee entity-specific sentiment understanding."
)

print(
    "Interpret the metrics cautiously because the test set "
    "contains only 56 articles."
)

print("\nNext step: review the evaluation results before fine-tuning.")
