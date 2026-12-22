
"""
Compare training and validation risk distributions
for each individual stock.

Testing data is deliberately excluded.
No model or dataset is modified.
"""

from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent
SPLIT_DIR = BASE_DIR / "datasets" / "risk_splits"

TRAIN_PATH = SPLIT_DIR / "risk_train.csv"
VALIDATION_PATH = SPLIT_DIR / "risk_validation.csv"

RISK_CLASSES = ["Low", "Medium", "High"]


def load_data(path, split_name):

    df = pd.read_csv(path)

    required = [
        "date",
        "ticker",
        "market",
        "risk_label",
        "future_max_drawdown_63d",
    ]

    missing = [
        column for column in required
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"{split_name} is missing columns: {missing}"
        )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    if df["date"].isna().any():
        raise ValueError(
            f"{split_name} contains invalid dates."
        )

    return df


def create_stock_summary(df, split_name):

    summary = (
        df.groupby(["market", "ticker"])
        .agg(
            records=("risk_label", "size"),
            low_count=(
                "risk_label",
                lambda x: (x == "Low").sum()
            ),
            medium_count=(
                "risk_label",
                lambda x: (x == "Medium").sum()
            ),
            high_count=(
                "risk_label",
                lambda x: (x == "High").sum()
            ),
            high_percentage=(
                "risk_label",
                lambda x: (x == "High").mean() * 100
            ),
            median_drawdown=(
                "future_max_drawdown_63d",
                "median"
            ),
            worst_drawdown=(
                "future_max_drawdown_63d",
                "min"
            ),
        )
    )

    summary = summary.add_suffix(f"_{split_name}")

    return summary


def main():

    print("=" * 75)
    print("MARKETMIND AI - STOCK-WISE RISK DISTRIBUTION COMPARISON")
    print("=" * 75)

    # Load training and validation only.
    train = load_data(TRAIN_PATH, "Training")
    validation = load_data(
        VALIDATION_PATH,
        "Validation"
    )

    print("\nDATASET INFORMATION")
    print("-" * 75)

    print("Training records:", len(train))
    print("Validation records:", len(validation))

    train_summary = create_stock_summary(
        train,
        "train"
    )

    validation_summary = create_stock_summary(
        validation,
        "validation"
    )

    comparison = train_summary.join(
        validation_summary,
        how="outer"
    )

    comparison = comparison.fillna(0)

    comparison["high_percentage_change"] = (
        comparison["high_percentage_validation"]
        - comparison["high_percentage_train"]
    )

    comparison["median_drawdown_change"] = (
        comparison["median_drawdown_validation"]
        - comparison["median_drawdown_train"]
    )

    # --------------------------------------------------
    # Market-wise summary
    # --------------------------------------------------

    for market in sorted(
        comparison.index.get_level_values("market").unique()
    ):

        market_data = comparison.xs(
            market,
            level="market"
        ).copy()

        print("\n" + "=" * 75)
        print(f"MARKET: {market}")
        print("=" * 75)

        print(
            "Stocks compared:",
            len(market_data)
        )

        print("\nSTOCK-WISE HIGH-RISK COMPARISON")

        columns = [
            "records_train",
            "high_count_train",
            "high_percentage_train",
            "records_validation",
            "high_count_validation",
            "high_percentage_validation",
            "high_percentage_change",
        ]

        print(
            market_data[columns]
            .sort_values(
                "high_percentage_change",
                ascending=True
            )
            .round(2)
            .to_string()
        )

        print("\nMEDIAN DRAWDOWN COMPARISON")

        drawdown_columns = [
            "median_drawdown_train",
            "median_drawdown_validation",
            "median_drawdown_change",
            "worst_drawdown_train",
            "worst_drawdown_validation",
        ]

        print(
            market_data[drawdown_columns]
            .sort_values(
                "median_drawdown_change",
                ascending=False
            )
            .round(4)
            .to_string()
        )

        print("\nHIGH-RISK STOCK COUNTS")

        print(
            "Training:",
            int(
                (market_data["high_count_train"] > 0).sum()
            )
        )

        print(
            "Validation:",
            int(
                (
                    market_data["high_count_validation"] > 0
                ).sum()
            )
        )

    print("\n" + "=" * 75)
    print("STOCK-WISE COMPARISON COMPLETED")
    print("Only training and validation data were used.")
    print("No datasets or models were modified.")
    print("=" * 75)


if __name__ == "__main__":
    main()
