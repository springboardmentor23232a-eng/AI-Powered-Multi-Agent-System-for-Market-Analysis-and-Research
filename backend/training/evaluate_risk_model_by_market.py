
"""
Evaluate the trained Risk Prediction Model separately
for Indian and US stocks using the validation dataset.

The testing dataset is not used.
"""

from pathlib import Path

import joblib
import pandas as pd

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)


BASE_DIR = Path(__file__).resolve().parent.parent

VALIDATION_PATH = (
    BASE_DIR / "datasets" / "risk_splits" / "risk_validation.csv"
)

MODEL_PATH = BASE_DIR / "models" / "risk_random_forest.joblib"

FEATURE_COLUMNS = [
    "daily_return",
    "return_5d",
    "return_20d",
    "volatility_20d",
    "volatility_60d",
    "rsi_14",
    "sma_20_ratio",
    "sma_50_ratio",
    "volume_ratio_20d",
    "historical_drawdown_63d",
]

RISK_CLASSES = ["Low", "Medium", "High"]


def main():

    print("=" * 70)
    print("MARKETMIND AI - MARKET-WISE RISK MODEL EVALUATION")
    print("=" * 70)

    # --------------------------------------------------
    # 1. LOAD DATA AND MODEL
    # --------------------------------------------------

    validation_data = pd.read_csv(VALIDATION_PATH)
    model = joblib.load(MODEL_PATH)

    required_columns = (
        FEATURE_COLUMNS + ["risk_label", "market"]
    )

    missing_columns = [
        column
        for column in required_columns
        if column not in validation_data.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing validation columns: {missing_columns}"
        )

    print("\nDATASET INFORMATION")
    print("-" * 70)

    print("Validation records:", len(validation_data))
    print(
        "Market categories:",
        validation_data["market"].unique().tolist()
    )

    # --------------------------------------------------
    # 2. PREPARE FEATURES AND PREDICTIONS
    # --------------------------------------------------

    X = validation_data[FEATURE_COLUMNS]
    y = validation_data["risk_label"]

    predictions = model.predict(X)

    validation_data = validation_data.copy()
    validation_data["predicted_risk"] = predictions

    # --------------------------------------------------
    # 3. EVALUATE EACH MARKET
    # --------------------------------------------------

    print("\nMARKET-WISE MODEL PERFORMANCE")
    print("=" * 70)

    for market in sorted(validation_data["market"].dropna().unique()):

        market_data = validation_data[
            validation_data["market"] == market
        ]

        actual = market_data["risk_label"]
        predicted = market_data["predicted_risk"]

        print(f"\nMARKET: {market}")
        print("-" * 70)

        print("Validation records:", len(market_data))

        print("\nActual risk distribution:")
        print(
            actual.value_counts(normalize=True)
            .reindex(RISK_CLASSES, fill_value=0)
            .mul(100)
            .round(2)
            .astype(str)
            + "%"
        )

        print("\nAccuracy:",
              round(accuracy_score(actual, predicted), 4))

        print(
            "Balanced accuracy:",
            round(
                balanced_accuracy_score(actual, predicted),
                4
            )
        )

        print(
            "Macro F1:",
            round(
                f1_score(
                    actual,
                    predicted,
                    labels=RISK_CLASSES,
                    average="macro",
                    zero_division=0,
                ),
                4,
            )
        )

        print("\nClassification report:")

        print(
            classification_report(
                actual,
                predicted,
                labels=RISK_CLASSES,
                target_names=RISK_CLASSES,
                zero_division=0,
            )
        )

        print("Confusion matrix:")
        print(
            pd.DataFrame(
                confusion_matrix(
                    actual,
                    predicted,
                    labels=RISK_CLASSES,
                ),
                index=[
                    f"Actual_{label}"
                    for label in RISK_CLASSES
                ],
                columns=[
                    f"Predicted_{label}"
                    for label in RISK_CLASSES
                ],
            )
        )

    print("\n" + "=" * 70)
    print("MARKET-WISE EVALUATION COMPLETED")
    print("Testing dataset has NOT been used.")
    print("=" * 70)


if __name__ == "__main__":
    main()
