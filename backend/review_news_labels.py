
import pandas as pd

df = pd.read_csv("yahoo_finance_sentiment_annotation.csv")

# Display the first 25 pending records
batch = df.iloc[75:100]

print("SENTIMENT ANNOTATION - BATCH 1")
print("=" * 80)

for index, row in batch.iterrows():

    print(f"\nRecord ID: {index}")
    print("Company:", row["company"])
    print("Headline:", row["headline"])
    print("Summary:", row["summary"])
    print("Publisher:", row["publisher"])
    print("Current label: PENDING")

print("\nRecords in this batch:", len(batch))
