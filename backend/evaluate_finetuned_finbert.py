
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification
)

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    classification_report,
    confusion_matrix
)


# ============================================================
# MARKETMIND AI - FINE-TUNED FINBERT EVALUATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

TEST_FILE = BASE_DIR / "news_sentiment_test.csv"

MODEL_DIR = BASE_DIR / "finbert_finetuned_model"

PREDICTIONS_FILE = (
    BASE_DIR / "finbert_finetuned_test_predictions.csv"
)

METRICS_JSON_FILE = (
    BASE_DIR / "finbert_finetuned_evaluation_metrics.json"
)

METRICS_TEXT_FILE = (
    BASE_DIR / "finbert_finetuned_evaluation_report.txt"
)

BATCH_SIZE = 8

# Must match the fine-tuning configuration.
MAX_LENGTH = 256

LABELS = ["negative", "neutral", "positive"]

DEVICE = torch.device("cpu")


# ============================================================
# 1. VALIDATE FILES
# ============================================================

print("=" * 70)

print("MARKETMIND AI - FINE-TUNED FINBERT EVALUATION")

print("=" * 70)

if not TEST_FILE.exists():
    raise FileNotFoundError(
        f"Test dataset not found: {TEST_FILE}"
    )

if not MODEL_DIR.exists():
    raise FileNotFoundError(
        f"Fine-tuned model directory not found: {MODEL_DIR}"
    )

if not (MODEL_DIR / "config.json").exists():
    raise FileNotFoundError(
        "Model config.json is missing."
    )

if not (MODEL_DIR / "model.safetensors").exists():
    raise FileNotFoundError(
        "Fine-tuned model weights are missing."
    )


# ============================================================
# 2. LOAD TEST DATASET
# ============================================================

df = pd.read_csv(TEST_FILE)

required_columns = [
    "record_id",
    "company",
    "ticker",
    "text",
    "sentiment"
]

missing_columns = [
    column for column in required_columns
    if column not in df.columns
]

if missing_columns:
    raise ValueError(
        f"Missing columns: {missing_columns}"
    )

if df.empty:
    raise ValueError("Test dataset is empty.")

if df[required_columns].isnull().any().any():
    raise ValueError(
        "Missing values detected in test dataset."
    )

df["sentiment"] = (
    df["sentiment"]
    .astype(str)
    .str.strip()
    .str.lower()
)

invalid_labels = (
    set(df["sentiment"]) - set(LABELS)
)

if invalid_labels:
    raise ValueError(
        f"Invalid sentiment labels: {invalid_labels}"
    )

if df["record_id"].duplicated().any():
    raise ValueError("Duplicate test record IDs detected.")

if len(df) != 56:
    raise ValueError(
        f"Expected 56 test records, found {len(df)}"
    )

print("\nTest records:", len(df))

print("\nActual sentiment distribution:")

print(df["sentiment"].value_counts())


# ============================================================
# 3. LOAD FINE-TUNED MODEL
# ============================================================

print("\n" + "=" * 70)

print("LOADING FINE-TUNED FINBERT")

print("=" * 70)

print("Model directory:", MODEL_DIR)

print("Device:", DEVICE)

start_time = time.time()

tokenizer = AutoTokenizer.from_pretrained(
    str(MODEL_DIR),
    local_files_only=True
)

model = AutoModelForSequenceClassification.from_pretrained(
    str(MODEL_DIR),
    local_files_only=True
)

model.to(DEVICE)

model.eval()

loading_time = time.time() - start_time

print("\nFine-tuned model loaded successfully.")

print("\nModel label mapping:")

print(model.config.id2label)

print(
    f"\nModel loading time: {loading_time:.2f} seconds"
)


# ============================================================
# 4. VALIDATE LABEL MAPPING
# ============================================================

id2label = {
    int(index): str(label).strip().lower()
    for index, label in model.config.id2label.items()
}

expected_mapping = {
    0: "positive",
    1: "negative",
    2: "neutral"
}

if id2label != expected_mapping:
    raise ValueError(
        f"Unexpected model label mapping: {id2label}"
    )

print("\nValidated label mapping:")

print(id2label)


# ============================================================
# 5. PREPARE TEST TEXT
# ============================================================

# IMPORTANT:
# Training used raw news text, without an additional
# company-context prefix. Evaluation uses the same format.

texts = (
    df["text"]
    .astype(str)
    .str.strip()
    .tolist()
)

print("\nPrepared raw news articles.")

print("Maximum sequence length:", MAX_LENGTH)


# ============================================================
# 6. RUN MODEL INFERENCE
# ============================================================

print("\n" + "=" * 70)

print("RUNNING FINE-TUNED FINBERT INFERENCE")

print("=" * 70)

all_probabilities = []

start_time = time.time()

for start in range(0, len(texts), BATCH_SIZE):

    end = min(
        start + BATCH_SIZE,
        len(texts)
    )

    batch_texts = texts[start:end]

    encoded = tokenizer(
        batch_texts,
        padding=True,
        truncation=True,
        max_length=MAX_LENGTH,
        return_tensors="pt"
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


all_probabilities = np.array(
    all_probabilities
)

inference_time = time.time() - start_time

print(
    f"\nInference completed in {inference_time:.2f} seconds."
)


# ============================================================
# 7. GENERATE SENTIMENT PREDICTIONS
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

    predicted_label = id2label[
        predicted_class_id
    ]

    predicted_sentiments.append(
        predicted_label
    )

    confidence_scores.append(
        float(probabilities[predicted_class_id])
    )


# ============================================================
# 8. CREATE PREDICTION RESULTS
# ============================================================

results = pd.DataFrame({

    "record_id": df["record_id"].values,

    "company": df["company"].values,

    "ticker": df["ticker"].values,

    "actual_sentiment": df["sentiment"].values,

    "predicted_sentiment": predicted_sentiments,

    "confidence": confidence_scores,

    "negative_probability": (
        class_probabilities["negative"]
    ),

    "neutral_probability": (
        class_probabilities["neutral"]
    ),

    "positive_probability": (
        class_probabilities["positive"]
    )
})


results["correct"] = (
    results["actual_sentiment"]
    == results["predicted_sentiment"]
)


results.to_csv(
    PREDICTIONS_FILE,
    index=False
)

print("\nPredictions saved:")

print(PREDICTIONS_FILE.name)


# ============================================================
# 9. CALCULATE EVALUATION METRICS
# ============================================================

y_true = results["actual_sentiment"]

y_pred = results["predicted_sentiment"]


accuracy = accuracy_score(
    y_true,
    y_pred
)


macro_precision = precision_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="macro",
    zero_division=0
)


macro_recall = recall_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="macro",
    zero_division=0
)


macro_f1 = f1_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="macro",
    zero_division=0
)


weighted_f1 = f1_score(
    y_true,
    y_pred,
    labels=LABELS,
    average="weighted",
    zero_division=0
)


report = classification_report(
    y_true,
    y_pred,
    labels=LABELS,
    target_names=LABELS,
    output_dict=True,
    zero_division=0
)


matrix = confusion_matrix(
    y_true,
    y_pred,
    labels=LABELS
)


# ============================================================
# 10. DISPLAY RESULTS
# ============================================================

print("\n" + "=" * 70)

print("FINE-TUNED FINBERT EVALUATION RESULTS")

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
        zero_division=0
    )
)


print("\nCONFUSION MATRIX")

print("-" * 70)

print("Label order:", LABELS)

print(matrix)


print("\nPREDICTION DISTRIBUTION")

print("-" * 70)

print(
    results["predicted_sentiment"].value_counts()
)


print("\nACTUAL VS PREDICTED")

print("-" * 70)

print(
    pd.crosstab(
        results["actual_sentiment"],
        results["predicted_sentiment"],
        rownames=["Actual"],
        colnames=["Predicted"]
    )
)


# ============================================================
# 11. SAVE EVALUATION METRICS
# ============================================================

metrics = {

    "model": str(MODEL_DIR.name),

    "evaluation_type": "Fine-tuned FinBERT",

    "device": str(DEVICE),

    "test_records": int(len(results)),

    "max_sequence_length": MAX_LENGTH,

    "accuracy": float(accuracy),

    "macro_precision": float(macro_precision),

    "macro_recall": float(macro_recall),

    "macro_f1": float(macro_f1),

    "weighted_f1": float(weighted_f1),

    "labels": LABELS,

    "confusion_matrix": matrix.tolist(),

    "classification_report": report,

    "model_loading_time_seconds": float(loading_time),

    "inference_time_seconds": float(inference_time)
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


# ============================================================
# 12. SAVE HUMAN-READABLE REPORT
# ============================================================

with open(
    METRICS_TEXT_FILE,
    "w",
    encoding="utf-8"
) as file:

    file.write(
        "MARKETMIND AI - FINE-TUNED FINBERT EVALUATION\n"
    )

    file.write("=" * 65 + "\n\n")

    file.write(
        f"Model: {MODEL_DIR.name}\n"
    )

    file.write(
        f"Test records: {len(results)}\n"
    )

    file.write(
        f"Maximum sequence length: {MAX_LENGTH}\n"
    )

    file.write(
        f"Accuracy: {accuracy:.4f}\n"
    )

    file.write(
        f"Macro Precision: {macro_precision:.4f}\n"
    )

    file.write(
        f"Macro Recall: {macro_recall:.4f}\n"
    )

    file.write(
        f"Macro F1: {macro_f1:.4f}\n"
    )

    file.write(
        f"Weighted F1: {weighted_f1:.4f}\n"
    )

    file.write("\nCLASSIFICATION REPORT\n")

    file.write("-" * 65 + "\n")

    file.write(
        classification_report(
            y_true,
            y_pred,
            labels=LABELS,
            target_names=LABELS,
            zero_division=0
        )
    )

    file.write("\nCONFUSION MATRIX\n")

    file.write("-" * 65 + "\n")

    file.write(str(matrix))


# ============================================================
# 13. COMPLETION
# ============================================================

print("\n" + "=" * 70)

print("FINE-TUNED FINBERT EVALUATION COMPLETED")

print("=" * 70)

print("\nGenerated files:")

print("1.", PREDICTIONS_FILE.name)

print("2.", METRICS_JSON_FILE.name)

print("3.", METRICS_TEXT_FILE.name)

print("\nAll original pretrained baseline files remain untouched.")

print("\nEvaluation completed successfully!")

print("=" * 70)
