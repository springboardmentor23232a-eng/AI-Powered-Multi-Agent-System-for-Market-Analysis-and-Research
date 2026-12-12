
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent

ANNOTATION_FILE = BASE_DIR / "yahoo_finance_sentiment_annotation.csv"
FULL_DATASET_FILE = BASE_DIR / "news_sentiment_training_dataset.csv"
TEST_FILE = BASE_DIR / "news_sentiment_test.csv"

RECORD_ID = 491
OLD_LABEL = "positive"
NEW_LABEL = "neutral"

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")


def create_backup(file_path):
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    backup_path = file_path.with_name(
        f"{file_path.stem}_backup_{timestamp}{file_path.suffix}"
    )

    shutil.copy2(file_path, backup_path)
    print(f"Backup created: {backup_path.name}")


def update_record(file_path, use_index=False):
    df = pd.read_csv(file_path)

    if use_index:
        matching_rows = df.index[df.index == RECORD_ID].tolist()
    else:
        if "record_id" not in df.columns:
            raise ValueError(
                f"'record_id' column missing from {file_path.name}"
            )

        matching_rows = df.index[
            df["record_id"] == RECORD_ID
        ].tolist()

    if len(matching_rows) != 1:
        raise ValueError(
            f"Expected exactly one record {RECORD_ID} "
            f"in {file_path.name}; found {len(matching_rows)}"
        )

    row_index = matching_rows[0]

    if "sentiment" not in df.columns:
        raise ValueError(
            f"'sentiment' column missing from {file_path.name}"
        )

    current_label = str(
        df.at[row_index, "sentiment"]
    ).strip().lower()

    if current_label != OLD_LABEL:
        raise ValueError(
            f"Unexpected label in {file_path.name}: "
            f"{current_label!r}. Expected {OLD_LABEL!r}."
        )

    df.at[row_index, "sentiment"] = NEW_LABEL

    df.to_csv(file_path, index=False)

    print(
        f"Updated {file_path.name}: "
        f"record {RECORD_ID}, {OLD_LABEL} -> {NEW_LABEL}"
    )


def main():
    print("=" * 70)
    print("APPROVED FINBERT AUDIT CORRECTION")
    print("=" * 70)

    # Confirm that the record belongs to the expected company.
    annotation = pd.read_csv(ANNOTATION_FILE)

    if RECORD_ID not in annotation.index:
        raise ValueError("Record 491 not found in annotation dataset.")

    record = annotation.loc[RECORD_ID]

    if str(record["company"]).strip() != "Microsoft":
        raise ValueError("Record 491 is not Microsoft.")

    if str(record["sentiment"]).strip().lower() != OLD_LABEL:
        raise ValueError("Original annotation label is not Positive.")

    if str(record["relevance"]).strip().lower() != "direct":
        raise ValueError("Record 491 is not marked direct.")

    if str(record["review_status"]).strip().lower() != "reviewed":
        raise ValueError("Record 491 has not been reviewed.")

    # Back up all three affected datasets before changing anything.
    for file_path in [
        ANNOTATION_FILE,
        FULL_DATASET_FILE,
        TEST_FILE,
    ]:
        create_backup(file_path)

    # Update the main annotation file.
    update_record(ANNOTATION_FILE, use_index=True)

    # Update the combined eligible dataset.
    update_record(FULL_DATASET_FILE)

    # Update the held-out test label for the corrected evaluation.
    update_record(TEST_FILE)

    print("\n" + "=" * 70)
    print("CORRECTION COMPLETED")
    print("=" * 70)

    print(f"Record ID: {RECORD_ID}")
    print("Company: Microsoft")
    print("Old sentiment: Positive")
    print("New sentiment: Neutral")

    print("\nReview status and relevance were not changed.")
    print("The training split was not changed.")

    print("\nAll original affected files have timestamped backups.")


if __name__ == "__main__":
    main()
