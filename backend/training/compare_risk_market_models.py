
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    precision_score,
    recall_score,
)


# ============================================================
# MARKETMIND AI - MARKET-SPECIFIC MODEL COMPARISON
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FOLD_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_rolling_validation"
)

OUTPUT_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_market_model_comparison"
)

FOLDS = [1, 2, 3, 4]

MARKETS = ["NSE", "USA"]

FEATURES = [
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

TARGET = "risk_label"

CLASSES = ["Low", "Medium", "High"]

# Same configuration as the previously selected model.
MODEL_PARAMETERS = {
    "n_estimators": 100,
    "max_depth": 12,
    "min_samples_leaf": 5,
    "max_features": "sqrt",
    "class_weight": {
        "Low": 1.0,
        "Medium": 1.2,
        "High": 1.5,
    },
    "random_state": 42,
    "n_jobs": -1,
}


# ------------------------------------------------------------
# 1. Create a fresh Random Forest model
# ------------------------------------------------------------

def create_model():

    return RandomForestClassifier(
        **MODEL_PARAMETERS
    )


# ------------------------------------------------------------
# 2. Validate datasets
# ------------------------------------------------------------

def validate_dataset(dataframe, dataset_name):

    required_columns = (
        FEATURES
        + [TARGET, "market", "ticker", "date"]
    )

    missing_columns = [
        column
        for column in required_columns
        if column not in dataframe.columns
    ]

    if missing_columns:
        raise ValueError(
            f"{dataset_name} is missing columns: "
            f"{missing_columns}"
        )

    if dataframe[required_columns].isnull().any().any():
        raise ValueError(
            f"{dataset_name} contains missing required values."
        )

    if not set(dataframe[TARGET].unique()).issubset(
        set(CLASSES)
    ):
        raise ValueError(
            f"{dataset_name} contains unexpected risk labels."
        )

    if not set(dataframe["market"].unique()).issubset(
        set(MARKETS)
    ):
        raise ValueError(
            f"{dataset_name} contains unexpected markets."
        )

    if not np.isfinite(
        dataframe[FEATURES].to_numpy(dtype=float)
    ).all():
        raise ValueError(
            f"{dataset_name} contains infinite feature values."
        )


# ------------------------------------------------------------
# 3. Calculate evaluation metrics
# ------------------------------------------------------------

def evaluate_predictions(
    y_true,
    y_pred,
    fold,
    model_name,
    market_name,
):

    return {
        "fold": fold,
        "model": model_name,
        "market": market_name,
        "records": len(y_true),

        "accuracy": accuracy_score(
            y_true,
            y_pred,
        ),

        "balanced_accuracy": balanced_accuracy_score(
            y_true,
            y_pred,
        ),

        "macro_f1": f1_score(
            y_true,
            y_pred,
            labels=CLASSES,
            average="macro",
            zero_division=0,
        ),

        "weighted_f1": f1_score(
            y_true,
            y_pred,
            labels=CLASSES,
            average="weighted",
            zero_division=0,
        ),

        "high_precision": precision_score(
            y_true,
            y_pred,
            labels=["High"],
            average="macro",
            zero_division=0,
        ),

        "high_recall": recall_score(
            y_true,
            y_pred,
            labels=["High"],
            average="macro",
            zero_division=0,
        ),

        "high_f1": f1_score(
            y_true,
            y_pred,
            labels=["High"],
            average="macro",
            zero_division=0,
        ),
    }


# ------------------------------------------------------------
# 4. Evaluate one trained model on a market subset
# ------------------------------------------------------------

def evaluate_market_subset(
    validation_df,
    predictions,
    fold,
    model_name,
    market_name,
):

    mask = (
        validation_df["market"] == market_name
    )

    market_validation = validation_df.loc[mask]

    market_predictions = predictions[mask.to_numpy()]

    return evaluate_predictions(
        market_validation[TARGET],
        market_predictions,
        fold,
        model_name,
        market_name,
    )


# ------------------------------------------------------------
# 5. Main experiment
# ------------------------------------------------------------

def main():

    print("=" * 80)
    print("MARKETMIND AI - MARKET-SPECIFIC MODEL COMPARISON")
    print("=" * 80)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = []

    for fold in FOLDS:

        print("\n" + "=" * 80)
        print(f"FOLD {fold}")
        print("=" * 80)

        train_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_train.csv"
        )

        validation_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_validation.csv"
        )

        if not train_path.exists():
            raise FileNotFoundError(train_path)

        if not validation_path.exists():
            raise FileNotFoundError(validation_path)

        train_df = pd.read_csv(train_path)
        validation_df = pd.read_csv(validation_path)

        validate_dataset(
            train_df,
            "Training dataset",
        )

        validate_dataset(
            validation_df,
            "Validation dataset",
        )

        print(
            f"\nTraining records: {len(train_df)}"
        )

        print(
            f"Validation records: {len(validation_df)}"
        )

        # ====================================================
        # EXPERIMENT A
        # One combined model without market identifier
        # ====================================================

        print("\n" + "-" * 80)
        print("EXPERIMENT A: COMBINED MODEL")
        print("-" * 80)

        combined_model = create_model()

        combined_model.fit(
            train_df[FEATURES],
            train_df[TARGET],
        )

        combined_predictions = combined_model.predict(
            validation_df[FEATURES]
        )

        # Overall performance
        result = evaluate_predictions(
            validation_df[TARGET],
            combined_predictions,
            fold,
            "Combined",
            "ALL",
        )

        results.append(result)

        print(
            f"Overall Macro F1: "
            f"{result['macro_f1']:.4f}"
        )

        # Market-specific performance using
        # the SAME combined model.

        for market in MARKETS:

            market_result = evaluate_market_subset(
                validation_df,
                combined_predictions,
                fold,
                "Combined",
                market,
            )

            results.append(market_result)

            print(
                f"{market} Macro F1: "
                f"{market_result['macro_f1']:.4f}"
            )

        # ====================================================
        # EXPERIMENT B
        # Separate model for each market
        # ====================================================

        print("\n" + "-" * 80)
        print("EXPERIMENT B: SEPARATE MARKET MODELS")
        print("-" * 80)

        for market in MARKETS:

            train_market = train_df[
                train_df["market"] == market
            ].copy()

            validation_market = validation_df[
                validation_df["market"] == market
            ].copy()

            print(
                f"\n{market} training records: "
                f"{len(train_market)}"
            )

            print(
                f"{market} validation records: "
                f"{len(validation_market)}"
            )

            model = create_model()

            model.fit(
                train_market[FEATURES],
                train_market[TARGET],
            )

            predictions = model.predict(
                validation_market[FEATURES]
            )

            result = evaluate_predictions(
                validation_market[TARGET],
                predictions,
                fold,
                "Separate",
                market,
            )

            results.append(result)

            print(
                f"{market} Macro F1: "
                f"{result['macro_f1']:.4f}"
            )

            print(
                f"{market} High Precision: "
                f"{result['high_precision']:.4f}"
            )

            print(
                f"{market} High Recall: "
                f"{result['high_recall']:.4f}"
            )

            print(
                f"{market} High F1: "
                f"{result['high_f1']:.4f}"
            )

        # ====================================================
        # EXPERIMENT C
        # Combined model with market identifier
        # ====================================================

        print("\n" + "-" * 80)
        print(
            "EXPERIMENT C: COMBINED MODEL WITH MARKET FEATURE"
        )
        print("-" * 80)

        train_features = train_df[
            FEATURES
        ].copy()

        validation_features = validation_df[
            FEATURES
        ].copy()

        # Numerical market encoding:
        # NSE = 0
        # USA = 1

        train_features["market_code"] = (
            train_df["market"].map({
                "NSE": 0,
                "USA": 1,
            })
        )

        validation_features["market_code"] = (
            validation_df["market"].map({
                "NSE": 0,
                "USA": 1,
            })
        )

        market_model = create_model()

        market_model.fit(
            train_features,
            train_df[TARGET],
        )

        market_predictions = market_model.predict(
            validation_features
        )

        # Overall performance
        result = evaluate_predictions(
            validation_df[TARGET],
            market_predictions,
            fold,
            "Combined_With_Market",
            "ALL",
        )

        results.append(result)

        print(
            f"Overall Macro F1: "
            f"{result['macro_f1']:.4f}"
        )

        # Market-specific performance using
        # the SAME market-aware combined model.

        for market in MARKETS:

            market_result = evaluate_market_subset(
                validation_df,
                market_predictions,
                fold,
                "Combined_With_Market",
                market,
            )

            results.append(market_result)

            print(
                f"{market} Macro F1: "
                f"{market_result['macro_f1']:.4f}"
            )

    # ========================================================
    # SAVE RESULTS
    # ========================================================

    results_df = pd.DataFrame(results)

    metrics_path = (
        OUTPUT_DIR
        / "risk_market_model_metrics.csv"
    )

    results_df.to_csv(
        metrics_path,
        index=False,
    )

    # ========================================================
    # FINAL SUMMARY
    # ========================================================

    summary = (
        results_df.groupby(
            ["model", "market"]
        )
        .agg(
            average_accuracy=(
                "accuracy",
                "mean",
            ),

            average_balanced_accuracy=(
                "balanced_accuracy",
                "mean",
            ),

            average_macro_f1=(
                "macro_f1",
                "mean",
            ),

            average_weighted_f1=(
                "weighted_f1",
                "mean",
            ),

            average_high_precision=(
                "high_precision",
                "mean",
            ),

            average_high_recall=(
                "high_recall",
                "mean",
            ),

            average_high_f1=(
                "high_f1",
                "mean",
            ),
        )
        .reset_index()
    )

    summary_path = (
        OUTPUT_DIR
        / "risk_market_model_summary.csv"
    )

    summary.to_csv(
        summary_path,
        index=False,
    )

    # ========================================================
    # DISPLAY FINAL COMPARISON
    # ========================================================

    print("\n" + "=" * 80)
    print("FINAL MODEL COMPARISON")
    print("=" * 80)

    print(
        summary.round(4).to_string(index=False)
    )

    print("\n" + "=" * 80)
    print("EXPERIMENT COMPLETED")
    print("=" * 80)

    print("\nSaved files:")

    print(metrics_path)

    print(summary_path)

    print("\nExisting saved model was not modified.")

    print("Final test dataset was not used.")

    print("No existing Risk Agent service was modified.")


if __name__ == "__main__":
    main()
