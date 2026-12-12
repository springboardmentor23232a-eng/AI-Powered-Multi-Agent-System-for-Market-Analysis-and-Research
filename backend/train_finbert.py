
import os

# Avoid unnecessary tokenizer parallelism warnings.
os.environ["TOKENIZERS_PARALLELISM"] = "false"

import json
import random
import numpy as np
import pandas as pd
import torch

from pathlib import Path
from datetime import datetime

from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    Trainer,
    TrainingArguments,
    DataCollatorWithPadding,
    set_seed
)

from torch.utils.data import Dataset


# ============================================================
# MARKETMIND AI - FINBERT FINE-TUNING
# DISK-SPACE OPTIMIZED VERSION
# ============================================================

MODEL_NAME = "ProsusAI/finbert"

TRAIN_FILE = "news_sentiment_train.csv"

OUTPUT_DIR = "finbert_finetuned_model"
RESULTS_DIR = "finbert_training_results"

MAX_LENGTH = 256
BATCH_SIZE = 4
EPOCHS = 3
LEARNING_RATE = 2e-5
WEIGHT_DECAY = 0.01
SEED = 42

LABEL2ID = {
    "positive": 0,
    "negative": 1,
    "neutral": 2
}

ID2LABEL = {
    0: "positive",
    1: "negative",
    2: "neutral"
}


# ============================================================
# 1. REPRODUCIBILITY
# ============================================================

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)
set_seed(SEED)

Path(OUTPUT_DIR).mkdir(exist_ok=True)
Path(RESULTS_DIR).mkdir(exist_ok=True)

print("=" * 70)
print("MARKETMIND AI - FINBERT FINE-TUNING")
print("=" * 70)

print("\nDevice: CPU")
print("Model:", MODEL_NAME)
print("Training epochs:", EPOCHS)
print("Batch size:", BATCH_SIZE)
print("Maximum sequence length:", MAX_LENGTH)
print("Intermediate checkpoint saving: DISABLED")


# ============================================================
# 2. LOAD TRAINING DATASET
# ============================================================

if not Path(TRAIN_FILE).exists():
    raise FileNotFoundError(
        f"Training dataset not found: {TRAIN_FILE}"
    )

train_df = pd.read_csv(TRAIN_FILE)

required_columns = [
    "record_id",
    "company",
    "sentiment",
    "text"
]

for column in required_columns:
    if column not in train_df.columns:
        raise ValueError(
            f"Missing required column: {column}"
        )

if train_df[required_columns].isnull().any().any():
    raise ValueError(
        "Missing values detected in required columns."
    )

if train_df["record_id"].duplicated().any():
    raise ValueError(
        "Duplicate record IDs found."
    )

train_df["sentiment"] = (
    train_df["sentiment"]
    .astype(str)
    .str.strip()
    .str.lower()
)

unknown_labels = (
    set(train_df["sentiment"]) - set(LABEL2ID)
)

if unknown_labels:
    raise ValueError(
        f"Unknown sentiment labels: {unknown_labels}"
    )

if len(train_df) != 224:
    raise ValueError(
        f"Expected 224 training records, found {len(train_df)}"
    )

print("\nTraining records:", len(train_df))

print("\nTraining sentiment distribution:")
print(train_df["sentiment"].value_counts())


# ============================================================
# 3. LOAD PRETRAINED FINBERT
# ============================================================

print("\nLoading pretrained FinBERT...")

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_NAME
)

model = AutoModelForSequenceClassification.from_pretrained(
    MODEL_NAME,
    num_labels=3,
    id2label=ID2LABEL,
    label2id=LABEL2ID
)

model.to(torch.device("cpu"))

print("FinBERT loaded successfully.")


# ============================================================
# 4. TOKENIZE TRAINING DATA
# ============================================================

print("\nTokenizing training articles...")


class NewsSentimentDataset(Dataset):

    def __init__(self, dataframe, tokenizer):

        self.texts = (
            dataframe["text"].astype(str).tolist()
        )

        self.labels = [
            LABEL2ID[label]
            for label in dataframe["sentiment"]
        ]

        self.encodings = tokenizer(
            self.texts,
            truncation=True,
            max_length=MAX_LENGTH,
            padding=False
        )

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, index):

        item = {
            key: torch.tensor(
                value[index],
                dtype=torch.long
            )
            for key, value in self.encodings.items()
        }

        item["labels"] = torch.tensor(
            self.labels[index],
            dtype=torch.long
        )

        return item


train_dataset = NewsSentimentDataset(
    train_df,
    tokenizer
)

data_collator = DataCollatorWithPadding(
    tokenizer=tokenizer
)

print("Tokenization completed.")


# ============================================================
# 5. TRAINING CONFIGURATION
# ============================================================

training_args = TrainingArguments(

    output_dir=OUTPUT_DIR,

    num_train_epochs=EPOCHS,

    per_device_train_batch_size=BATCH_SIZE,

    learning_rate=LEARNING_RATE,

    weight_decay=WEIGHT_DECAY,

    warmup_ratio=0.1,

    logging_strategy="epoch",

    # IMPORTANT:
    # Do not save intermediate checkpoints.
    # This prevents large optimizer.pt files.
    save_strategy="no",

    report_to="none",

    seed=SEED,

    data_seed=SEED,

    use_cpu=True,

    dataloader_num_workers=0,

    fp16=False,

    bf16=False,

    optim="adamw_torch",

    remove_unused_columns=True
)


# ============================================================
# 6. INITIALIZE TRAINER
# ============================================================

trainer = Trainer(

    model=model,

    args=training_args,

    train_dataset=train_dataset,

    data_collator=data_collator,

    tokenizer=tokenizer
)


# ============================================================
# 7. START FINE-TUNING
# ============================================================

print("\n" + "=" * 70)
print("STARTING FINBERT FINE-TUNING")
print("=" * 70)

print("\nExpected training steps:", (len(train_dataset) // BATCH_SIZE) * EPOCHS)

print("Please do not close the terminal during training.")

start_time = datetime.now()

train_result = trainer.train()

end_time = datetime.now()

training_duration = (
    end_time - start_time
).total_seconds()


# ============================================================
# 8. SAVE FINAL MODEL ONLY
# ============================================================

print("\n" + "=" * 70)
print("TRAINING COMPLETED")
print("=" * 70)

print("\nSaving final fine-tuned model...")

# This saves the final model weights and configuration.
# It does not save intermediate optimizer checkpoints.
trainer.save_model(OUTPUT_DIR)

# Save tokenizer files.
tokenizer.save_pretrained(OUTPUT_DIR)

print("Final model saved successfully.")


# ============================================================
# 9. SAVE TRAINING METRICS
# ============================================================

training_metrics = train_result.metrics

training_metrics["training_duration_seconds"] = (
    training_duration
)

training_metrics["training_duration_minutes"] = (
    round(training_duration / 60, 2)
)

training_metrics["training_records"] = len(train_df)

training_metrics["epochs"] = EPOCHS

training_metrics["batch_size"] = BATCH_SIZE

training_metrics["learning_rate"] = LEARNING_RATE

training_metrics["model_name"] = MODEL_NAME

training_metrics["device"] = "CPU"

training_metrics["intermediate_checkpoints_saved"] = False

metrics_path = (
    Path(RESULTS_DIR) /
    "finbert_training_metrics.json"
)

with open(metrics_path, "w") as file:

    json.dump(
        training_metrics,
        file,
        indent=4
    )


# ============================================================
# 10. SAVE TRAINING HISTORY
# ============================================================

history = trainer.state.log_history

history_df = pd.DataFrame(history)

history_path = (
    Path(RESULTS_DIR) /
    "finbert_training_history.csv"
)

history_df.to_csv(
    history_path,
    index=False
)


# ============================================================
# 11. FINAL SUMMARY
# ============================================================

print("\n" + "=" * 70)
print("FINBERT FINE-TUNING SUMMARY")
print("=" * 70)

print("\nTraining records:", len(train_df))

print("Training epochs:", EPOCHS)

print(
    "Training duration:",
    round(training_duration / 60, 2),
    "minutes"
)

print("\nTraining metrics:")

for key, value in training_metrics.items():

    print(f"{key}: {value}")

print("\nFinal model directory:", OUTPUT_DIR)

print("Metrics directory:", RESULTS_DIR)

print("\nFine-tuning completed successfully!")
print("=" * 70)
