
import pandas as pd
from pathlib import Path

# ============================================================
# COMPANY-WISE SENTIMENT DISTRIBUTION AUDIT
# ============================================================

FILE_PATH = Path("yahoo_finance_sentiment_annotation.csv")

if not FILE_PATH.exists():
    raise FileNotFoundError(f"Dataset not found: {FILE_PATH}")

df = pd.read_csv(FILE_PATH)

# ------------------------------------------------------------
# 1. VALIDATE DATASET
# ------------------------------------------------------------

required_columns = [
    "company",
    "ticker",
    "sentiment",
    "relevance",
    "relevance_review_status",
    "review_status"
]

missing = [col for col in required_columns if col not in df.columns]

if missing:
    raise ValueError(f"Missing columns: {missing}")

if len(df) != 570:
    raise ValueError(f"Expected 570 records, found {len(df)}")

if not df["relevance_review_status"].eq("Reviewed").all():
    raise ValueError("Some relevance records are not reviewed.")

if not df["review_status"].eq("Reviewed").all():
    raise ValueError("Some sentiment records are not reviewed.")

# ------------------------------------------------------------
# 2. SELECT DIRECT-RELEVANCE RECORDS
# ------------------------------------------------------------

direct_df = df[df["relevance"] == "direct"].copy()

if len(direct_df) != 281:
    raise ValueError(
        f"Expected 281 direct records, found {len(direct_df)}"
    )

# ------------------------------------------------------------
# 3. COMPANY-WISE SENTIMENT COUNTS
# ------------------------------------------------------------

sentiment_order = ["positive", "negative", "neutral"]

counts = pd.crosstab(
    direct_df["company"],
    direct_df["sentiment"]
).reindex(columns=sentiment_order, fill_value=0)

counts["total"] = counts.sum(axis=1)

# ------------------------------------------------------------
# 4. COMPANY-WISE SENTIMENT PERCENTAGES
# ------------------------------------------------------------

percentages = (
    counts[sentiment_order]
    .div(counts["total"], axis=0)
    .mul(100)
    .round(2)
)

percentages.columns = [
    f"{col}_pct" for col in percentages.columns
]

report = pd.concat([counts, percentages], axis=1)

# ------------------------------------------------------------
# 5. OVERALL DISTRIBUTION
# ------------------------------------------------------------

print("\n" + "=" * 75)
print("COMPANY-WISE SENTIMENT DISTRIBUTION — DIRECT NEWS")
print("=" * 75)

print(f"\nTotal dataset records: {len(df)}")
print(f"Direct-relevance records: {len(direct_df)}")
print(f"Companies represented: {direct_df['company'].nunique()}")

print("\nCompany-wise sentiment counts and percentages:\n")
print(report.to_string())

print("\n" + "=" * 75)
print("OVERALL DIRECT-RELEVANCE SENTIMENT DISTRIBUTION")
print("=" * 75)

print("\nCounts:")
print(direct_df["sentiment"].value_counts().reindex(
    sentiment_order, fill_value=0
))

print("\nPercentages:")
print(
    direct_df["sentiment"]
    .value_counts(normalize=True)
    .reindex(sentiment_order, fill_value=0)
    .mul(100)
    .round(2)
)

# ------------------------------------------------------------
# 6. IDENTIFY SMALL OR IMBALANCED COMPANIES
# ------------------------------------------------------------

print("\n" + "=" * 75)
print("COMPANY DATA ADEQUACY CHECK")
print("=" * 75)

for company, row in counts.iterrows():
    total = int(row["total"])
    represented_classes = sum(row[col] > 0 for col in sentiment_order)

    if total < 20:
        status = "LOW DATA"
    elif represented_classes < 3:
        status = "MISSING SENTIMENT CLASS"
    else:
        status = "INITIAL REVIEW REQUIRED"

    print(
        f"{company}: {total} records | "
        f"{represented_classes}/3 sentiment classes | {status}"
    )

# ------------------------------------------------------------
# 7. SAVE AUDIT REPORT
# ------------------------------------------------------------

report.to_csv("company_sentiment_distribution_audit.csv")

print("\nAudit report saved:")
print("company_sentiment_distribution_audit.csv")

print("\n" + "=" * 75)
print("AUDIT COMPLETED")
print("=" * 75)
