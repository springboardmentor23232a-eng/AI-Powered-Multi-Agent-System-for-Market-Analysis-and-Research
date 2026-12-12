
import pandas as pd

INPUT_FILE = "yahoo_finance_sentiment_annotation.csv"

df = pd.read_csv(INPUT_FILE)

df["sentiment"] = df["sentiment"].astype("string").fillna("")
df["review_status"] = df["review_status"].astype("string").fillna("Pending")

approved_labels = {
    525: "neutral",
    526: "positive",
    527: "positive",
    528: "neutral",
    529: "neutral",
    530: "negative",
    531: "neutral",
    532: "neutral",
    533: "negative",
    534: "neutral",
    535: "positive",
    536: "neutral",
    537: "neutral",
    538: "neutral",
    539: "neutral",
    540: "neutral",
    541: "negative",
    542: "neutral",
    543: "negative",
    544: "negative",
    545: "neutral",
    546: "neutral",
    547: "neutral",
    548: "neutral",
    549: "positive",
    550: "positive",
    551: "neutral",
    552: "neutral",
    553: "neutral",
    554: "positive",
    555: "neutral",
    556: "neutral",
    557: "neutral",
    558: "neutral",
    559: "positive",
    560: "neutral",
    561: "neutral",
    562: "neutral",
    563: "neutral",
    564: "positive",
    565: "negative",
    566: "neutral",
    567: "neutral",
    568: "neutral",
    569: "neutral"
}

# Validate the final batch
expected_ids = set(range(525, 570))

if set(approved_labels.keys()) != expected_ids:
    raise ValueError("Batch 9 labels are incomplete or contain unexpected IDs.")

if len(df) < 570:
    raise ValueError("The annotation dataset has fewer than 570 records.")

for record_id, sentiment in approved_labels.items():
    df.at[record_id, "sentiment"] = sentiment
    df.at[record_id, "review_status"] = "Reviewed"

df.to_csv(INPUT_FILE, index=False)

# Verify final batch
batch = df.iloc[525:570]

print("BATCH 9 SAVED SUCCESSFULLY")
print("=" * 60)

print("Records labelled:", len(approved_labels))
print("Record range: 525–569")

print("\nBatch sentiment distribution:")
print(batch["sentiment"].value_counts())

print("\nOverall review status:")
print(df["review_status"].value_counts())

print("\nOverall sentiment distribution:")
print(df["sentiment"].value_counts())
