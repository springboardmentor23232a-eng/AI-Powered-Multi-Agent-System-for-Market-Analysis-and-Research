
"""
Analyze feature importance of the selected Random Forest Risk Model.

Uses the already-trained model and its existing feature columns.
Does not retrain or modify the model.
"""

from pathlib import Path

import joblib
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_PATH = (
    BASE_DIR / "models" / "risk_random_forest.joblib"
)

METADATA_PATH = (
    BASE_DIR / "models" / "risk_random_forest_metadata.json"
)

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


def main():

    print("=" * 70)
    print("MARKETMIND AI - RISK MODEL FEATURE IMPORTANCE")
    print("=" * 70)

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model not found: {MODEL_PATH}"
        )

    model = joblib.load(MODEL_PATH)

    if not hasattr(model, "feature_importances_"):
        raise TypeError(
            "Loaded model does not support feature_importances_."
        )

    importances = model.feature_importances_

    if len(importances) != len(FEATURE_COLUMNS):
        raise ValueError(
            "Feature count does not match the expected "
            "feature list. Check the model metadata."
        )

    results = pd.DataFrame({
        "feature": FEATURE_COLUMNS,
        "importance": importances,
    })

    results = results.sort_values(
        "importance",
        ascending=False
    ).reset_index(drop=True)

    results["importance_percentage"] = (
        results["importance"] * 100
    ).round(2)

    print("\nFEATURE IMPORTANCE RANKING")
    print("-" * 70)

    print(
        results[
            ["feature", "importance", "importance_percentage"]
        ].to_string(index=False)
    )

    print("\nTOP 5 FEATURES")
    print("-" * 70)

    for index, row in results.head(5).iterrows():

        print(
            f"{index + 1}. {row['feature']}: "
            f"{row['importance_percentage']:.2f}%"
        )

    print("\n" + "=" * 70)
    print("FEATURE IMPORTANCE ANALYSIS COMPLETED")
    print("No model or dataset was modified.")
    print("=" * 70)


if __name__ == "__main__":
    main()
