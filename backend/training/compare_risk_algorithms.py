
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.ensemble import (
    RandomForestClassifier,
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
    GradientBoostingClassifier,
)

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    precision_score,
    recall_score,
)

# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FOLD_DIR = BASE_DIR / "datasets" / "risk_rolling_validation"

OUTPUT_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_algorithm_comparison"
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

# ============================================================
# 2. MODEL CONFIGURATIONS
# ============================================================

def create_models():

    return {
        "Random_Forest": RandomForestClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=5,
            max_features="sqrt",
            class_weight={
                "Low": 1.0,
                "Medium": 1.2,
                "High": 1.5,
            },
            random_state=42,
            n_jobs=-1,
        ),

        "Extra_Trees": ExtraTreesClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=5,
            max_features="sqrt",
            class_weight={
                "Low": 1.0,
                "Medium": 1.2,
                "High": 1.5,
            },
            random_state=42,
            n_jobs=-1,
        ),

        "Hist_Gradient_Boosting": HistGradientBoostingClassifier(
            max_iter=100,
            learning_rate=0.08,
            max_leaf_nodes=15,
            min_samples_leaf=30,
            l2_regularization=1.0,
            random_state=42,
        ),

        "Gradient_Boosting": GradientBoostingClassifier(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=3,
            min_samples_leaf=20,
            subsample=0.8,
            random_state=42,
        ),
    }


# ============================================================
# 3. DATA VALIDATION
# ============================================================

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
            f"{dataset_name} missing columns: "
            f"{missing_columns}"
        )

    if dataframe[required_columns].isnull().any().any():
        raise ValueError(
            f"{dataset_name} contains missing values."
        )

    if not set(dataframe[TARGET].unique()).issubset(
        set(CLASSES)
    ):
        raise ValueError(
            f"{dataset_name} contains unexpected labels."
        )

    if not set(dataframe["market"].unique()).issubset(
        set(MARKETS)
    ):
        raise ValueError(
            f"{dataset_name} contains unexpected markets."
        )

    feature_values = dataframe[FEATURES].to_numpy(
        dtype=float
    )

    if not np.isfinite(feature_values).all():
        raise ValueError(
            f"{dataset_name} contains infinite features."
        )


# ============================================================
# 4. EVALUATION METRICS
# ============================================================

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
            y_true, y_pred
        ),

        "balanced_accuracy": balanced_accuracy_score(
            y_true, y_pred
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


# ============================================================
# 5. MARKET-SPECIFIC EVALUATION
# ============================================================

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

    market_predictions = predictions[
        mask.to_numpy()
    ]

    return evaluate_predictions(
        market_validation[TARGET],
        market_predictions,
        fold,
        model_name,
        market_name,
    )


# ============================================================
# 6. MAIN EXPERIMENT
# ============================================================

def main():

    print("=" * 80)
    print("MARKETMIND AI - ALTERNATIVE ML ALGORITHM COMPARISON")
    print("=" * 80)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = []

    # --------------------------------------------------------
    # Process four rolling folds
    # --------------------------------------------------------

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

        validation_df = pd.read_csv(
            validation_path
        )

        validate_dataset(
            train_df,
            "Training dataset",
        )

        validate_dataset(
            validation_df,
            "Validation dataset",
        )

        print(
            f"Training records: {len(train_df)}"
        )

        print(
            f"Validation records: {len(validation_df)}"
        )

        X_train = train_df[FEATURES]
        y_train = train_df[TARGET]

        X_validation = validation_df[FEATURES]
        y_validation = validation_df[TARGET]

        # ----------------------------------------------------
        # Train and evaluate each algorithm
        # ----------------------------------------------------

        models = create_models()

        for model_name, model in models.items():

            print("\n" + "-" * 80)
            print(f"MODEL: {model_name}")
            print("-" * 80)

            print("Training model...")

            model.fit(
                X_train,
                y_train,
            )

            print("Generating predictions...")

            predictions = model.predict(
                X_validation
            )

            overall_result = evaluate_predictions(
                y_validation,
                predictions,
                fold,
                model_name,
                "ALL",
            )

            results.append(overall_result)

            print(
                f"Overall Accuracy: "
                f"{overall_result['accuracy']:.4f}"
            )

            print(
                f"Overall Balanced Accuracy: "
                f"{overall_result['balanced_accuracy']:.4f}"
            )

            print(
                f"Overall Macro F1: "
                f"{overall_result['macro_f1']:.4f}"
            )

            # Evaluate NSE and USA separately

            for market in MARKETS:

                market_result = evaluate_market_subset(
                    validation_df,
                    predictions,
                    fold,
                    model_name,
                    market,
                )

                results.append(market_result)

                print(f"\n{market} RESULTS")

                print(
                    f"Macro F1: "
                    f"{market_result['macro_f1']:.4f}"
                )

                print(
                    f"High Precision: "
                    f"{market_result['high_precision']:.4f}"
                )

                print(
                    f"High Recall: "
                    f"{market_result['high_recall']:.4f}"
                )

                print(
                    f"High F1: "
                    f"{market_result['high_f1']:.4f}"
                )

    # ========================================================
    # 7. SAVE RESULTS
    # ========================================================

    results_df = pd.DataFrame(results)

    metrics_path = (
        OUTPUT_DIR
        / "risk_algorithm_metrics.csv"
    )

    results_df.to_csv(
        metrics_path,
        index=False,
    )

    summary = (
        results_df
        .groupby(["model", "market"])
        .agg(
            average_accuracy=("accuracy", "mean"),
            average_balanced_accuracy=(
                "balanced_accuracy", "mean"
            ),
            average_macro_f1=("macro_f1", "mean"),
            average_weighted_f1=("weighted_f1", "mean"),
            average_high_precision=(
                "high_precision", "mean"
            ),
            average_high_recall=(
                "high_recall", "mean"
            ),
            average_high_f1=("high_f1", "mean"),
        )
        .reset_index()
    )

    summary_path = (
        OUTPUT_DIR
        / "risk_algorithm_summary.csv"
    )

    summary.to_csv(
        summary_path,
        index=False,
    )

    # ========================================================
    # 8. FINAL COMPARISON
    # ========================================================

    print("\n" + "=" * 80)
    print("FINAL ALGORITHM COMPARISON")
    print("=" * 80)

    print(
        summary.round(4).to_string(
            index=False
        )
    )

    print("\n" + "=" * 80)
    print("EXPERIMENT COMPLETED")
    print("=" * 80)

    print("\nSaved files:")
    print(metrics_path)
    print(summary_path)

    print("\nExisting saved model was not modified.")
    print("Final test dataset was not used.")
    print("Existing Risk Agent services were not modified.")


if __name__ == "__main__":
    main()
