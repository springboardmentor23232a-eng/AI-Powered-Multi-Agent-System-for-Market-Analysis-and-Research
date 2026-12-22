
"""
Analyze the continuous future maximum drawdown distribution.

Investigates:
1. Numerical future drawdown distribution by market.
2. Distribution of future drawdowns in training and validation.
3. High-risk label counts by individual stock in validation.
4. Whether risk labels match the configured thresholds.

This is diagnostic only. It does not modify datasets or models.
The testing dataset is deliberately not loaded.
"""

from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent
SPLIT_DIR = BASE_DIR / "datasets" / "risk_splits"

FILES = {
    "Training": SPLIT_DIR / "risk_train.csv",
    "Validation": SPLIT_DIR / "risk_validation.csv",
}

TARGET_COLUMN = "future_max_drawdown_63d"

RISK_CLASSES = ["Low", "Medium", "High"]

REQUIRED_COLUMNS = [
    "date",
    "ticker",
    "market",
    TARGET_COLUMN,
    "risk_label",
]


def load_dataset(name, path):

    print("\n" + "=" * 75)
    print(f"LOADING {name.upper()} DATASET")
    print("=" * 75)

    df = pd.read_csv(path)

    missing = [
        column
        for column in REQUIRED_COLUMNS
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing columns in {name}: {missing}"
        )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    df[TARGET_COLUMN] = pd.to_numeric(
        df[TARGET_COLUMN],
        errors="coerce"
    )

    invalid = df[
        df["date"].isna()
        | df[TARGET_COLUMN].isna()
    ]

    if not invalid.empty:
        raise ValueError(
            f"{name} contains {len(invalid)} invalid "
            "date or future drawdown records."
        )

    return df


def analyze_market_drawdowns(name, df):

    print("\n" + "=" * 75)
    print(f"{name.upper()} - FUTURE DRAWDOWN BY MARKET")
    print("=" * 75)

    for market in sorted(df["market"].unique()):

        market_df = df[
            df["market"] == market
        ]

        values = market_df[TARGET_COLUMN]

        print("\n" + "-" * 75)
        print(f"MARKET: {market}")
        print("-" * 75)

        print("Records:", len(market_df))
        print("Unique stocks:", market_df["ticker"].nunique())

        print("\nFuture maximum drawdown statistics:")

        print(
            values.describe(
                percentiles=[
                    0.01,
                    0.05,
                    0.10,
                    0.25,
                    0.50,
                    0.75,
                    0.90,
                    0.95,
                    0.99,
                ]
            ).round(4).to_string()
        )

        print("\nDrawdown threshold counts:")

        thresholds = {
            "Drawdown > -10%": values > -0.10,
            "-20% < Drawdown <= -10%": (
                (values > -0.20) & (values <= -0.10)
            ),
            "Drawdown <= -20%": values <= -0.20,
        }

        for label, condition in thresholds.items():

            count = int(condition.sum())
            percentage = count / len(market_df) * 100

            print(
                f"{label}: {count} "
                f"({percentage:.2f}%)"
            )


def analyze_validation_by_stock(df):

    print("\n" + "=" * 75)
    print("VALIDATION - STOCK-WISE HIGH-RISK DISTRIBUTION")
    print("=" * 75)

    for market in sorted(df["market"].unique()):

        market_df = df[
            df["market"] == market
        ]

        stock_summary = (
            market_df.groupby("ticker")
            .agg(
                records=("risk_label", "size"),
                high_risk_count=(
                    "risk_label",
                    lambda values: (values == "High").sum()
                ),
                high_risk_percentage=(
                    "risk_label",
                    lambda values: (
                        (values == "High").mean() * 100
                    )
                ),
                worst_future_drawdown=(
                    TARGET_COLUMN,
                    "min"
                ),
                median_future_drawdown=(
                    TARGET_COLUMN,
                    "median"
                ),
            )
            .sort_values(
                by="high_risk_percentage",
                ascending=False
            )
        )

        print("\n" + "-" * 75)
        print(f"MARKET: {market}")
        print("-" * 75)

        print(
            "Stocks with at least one High-risk record:",
            int((stock_summary["high_risk_count"] > 0).sum())
        )

        print(
            "Stocks with zero High-risk records:",
            int((stock_summary["high_risk_count"] == 0).sum())
        )

        print("\nStock-wise summary:")

        print(
            stock_summary.round(4).to_string()
        )


def validate_labels(df, name):

    print("\n" + "=" * 75)
    print(f"{name.upper()} - LABEL VALIDATION")
    print("=" * 75)

    drawdown = df[TARGET_COLUMN]

    expected_labels = pd.Series(
        index=df.index,
        dtype="object"
    )

    expected_labels.loc[drawdown > -0.10] = "Low"

    expected_labels.loc[
        (drawdown > -0.20) & (drawdown <= -0.10)
    ] = "Medium"

    expected_labels.loc[drawdown <= -0.20] = "High"

    mismatches = (
        expected_labels != df["risk_label"]
    )

    print("Total records:", len(df))
    print("Label mismatches:", int(mismatches.sum()))

    if mismatches.any():

        print("\nFirst mismatched records:")

        columns = [
            "date",
            "ticker",
            "market",
            TARGET_COLUMN,
            "risk_label",
        ]

        print(
            df.loc[mismatches, columns]
            .head(20)
            .to_string(index=False)
        )

    else:

        print("All labels match the configured thresholds.")


def main():

    print("=" * 75)
    print("MARKETMIND AI - FUTURE DRAWDOWN DIAGNOSTICS")
    print("=" * 75)

    datasets = {}

    for name, path in FILES.items():

        if not path.exists():
            raise FileNotFoundError(
                f"Dataset not found: {path}"
            )

        datasets[name] = load_dataset(name, path)

    # Analyze numerical drawdown distributions.
    for name, df in datasets.items():

        analyze_market_drawdowns(name, df)

        validate_labels(df, name)

    # Inspect individual stocks in validation.
    analyze_validation_by_stock(
        datasets["Validation"]
    )

    print("\n" + "=" * 75)
    print("FUTURE DRAWDOWN DIAGNOSTICS COMPLETED")
    print("Training and validation datasets only.")
    print("No datasets or models were modified.")
    print("=" * 75)


if __name__ == "__main__":
    main()
