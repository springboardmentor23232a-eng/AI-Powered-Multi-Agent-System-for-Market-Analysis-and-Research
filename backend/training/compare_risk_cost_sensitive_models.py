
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
    / "risk_cost_sensitive_comparison"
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
# 2. SAMPLE-WEIGHTING STRATEGIES
# ============================================================

WEIGHT_STRATEGIES = {
    "Unweighted": {
        "Low": 1.0,
        "Medium": 1.0,
        "High": 1.0,
    },

    "Mild": {
        "Low": 1.0,
        "Medium": 1.2,
        "High": 2.0,
    },

    "Moderate": {
        "Low": 1.0,
        "Medium": 1.2,
        "High": 3.0,
    },

    "Strong": {
        "Low": 1.0,
        "Medium": 1.2,
        "High": 5.0,
    },
}


# ============================================================
# 3. MODEL FACTORY
# ============================================================

def create_models():

    return {
        "Random_Forest": RandomForestClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=5,
            max_features="sqrt",
            class_weight=None,
            random_state=42,
            n_jobs=-1,
        ),

        "Extra_Trees": ExtraTreesClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=5,
            max_features="sqrt",
            class_weight=None,
            random_state=42,
            n_jobs=-1,
        ),

        "Hist_Gradient_Boosting":
            HistGradientBoostingClassifier(
                max_iter=100,
                learning_rate=0.08,
                max_leaf_nodes=15,
                min_samples_leaf=30,
                l2_regularization=1.0,
                random_state=42,
            ),

        "Gradient_Boosting":
            GradientBoostingClassifier(
                n_estimators=100,
                learning_rate=0.05,
                max_depth=3,
                min_samples_leaf=20,
                subsample=0.8,
                random_state=42,
            ),
    }


# ============================================================
# 4. DATA VALIDATION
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

    if not set(CLASSES).issubset(
        set(dataframe[TARGET].unique())
    ):
        raise ValueError(
            f"{dataset_name} does not contain all three "
            "risk classes."
        )


# ============================================================
# 5. GENERATE SAMPLE WEIGHTS
# ============================================================

def generate_sample_weights(labels, strategy):

    weights = labels.map(strategy)

    if weights.isnull().any():
        raise ValueError(
            "Unable to generate weights for every training label."
        )

    return weights.to_numpy(dtype=float)


# ============================================================
# 6. EVALUATION METRICS
# ============================================================

def evaluate_predictions(
    y_true,
    y_pred,
    fold,
    model_name,
    strategy_name,
    market_name,
):

    return {
        "fold": fold,
        "model": model_name,
        "weight_strategy": strategy_name,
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
# 7. MARKET-SPECIFIC EVALUATION
# ============================================================

def evaluate_market_subset(
    validation_df,
    predictions,
    fold,
    model_name,
    strategy_name,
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
        strategy_name,
        market_name,
    )


# ============================================================
# 8. MAIN EXPERIMENT
# ============================================================

def main():

    print("=" * 85)
    print("MARKETMIND AI - COST-SENSITIVE MODEL COMPARISON")
    print("=" * 85)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = []

    # --------------------------------------------------------
    # Process all four chronological folds
    # --------------------------------------------------------

    for fold in FOLDS:

        print("\n" + "=" * 85)
        print(f"FOLD {fold}")
        print("=" * 85)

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

        X_train = train_df[FEATURES]

        y_train = train_df[TARGET]

        X_validation = validation_df[FEATURES]

        y_validation = validation_df[TARGET]

        print(
            f"Training records: {len(train_df)}"
        )

        print(
            f"Validation records: {len(validation_df)}"
        )

        # ----------------------------------------------------
        # Test each sample-weighting strategy
        # ----------------------------------------------------

        for strategy_name, strategy in (
            WEIGHT_STRATEGIES.items()
        ):

            print("\n" + "-" * 85)
            print(
                f"WEIGHT STRATEGY: {strategy_name}"
            )
            print("-" * 85)

            print(
                f"Class weights: {strategy}"
            )

            sample_weights = generate_sample_weights(
                y_train,
                strategy,
            )

            # New model instances for each experiment.
            models = create_models()

            for model_name, model in models.items():

                print(
                    f"\nTraining {model_name}..."
                )

                model.fit(
                    X_train,
                    y_train,
                    sample_weight=sample_weights,
                )

                predictions = model.predict(
                    X_validation
                )

                overall_result = evaluate_predictions(
                    y_validation,
                    predictions,
                    fold,
                    model_name,
                    strategy_name,
                    "ALL",
                )

                results.append(overall_result)

                print(
                    f"Overall Macro F1: "
                    f"{overall_result['macro_f1']:.4f}"
                )

                # Evaluate each market separately.
                for market in MARKETS:

                    market_result = evaluate_market_subset(
                        validation_df,
                        predictions,
                        fold,
                        model_name,
                        strategy_name,
                        market,
                    )

                    results.append(market_result)

                    print(
                        f"{market} | "
                        f"Macro F1: "
                        f"{market_result['macro_f1']:.4f} | "
                        f"High P: "
                        f"{market_result['high_precision']:.4f} | "
                        f"High R: "
                        f"{market_result['high_recall']:.4f} | "
                        f"High F1: "
                        f"{market_result['high_f1']:.4f}"
                    )

    # ========================================================
    # 9. SAVE DETAILED RESULTS
    # ========================================================

    results_df = pd.DataFrame(results)

    metrics_path = (
        OUTPUT_DIR
        / "risk_cost_sensitive_metrics.csv"
    )

    results_df.to_csv(
        metrics_path,
        index=False,
    )

    # ========================================================
    # 10. CREATE SUMMARY
    # ========================================================

    summary = (
        results_df
        .groupby(
            ["model", "weight_strategy", "market"]
        )
        .agg(
            average_accuracy=("accuracy", "mean"),

            average_balanced_accuracy=(
                "balanced_accuracy",
                "mean",
            ),

            average_macro_f1=("macro_f1", "mean"),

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

            average_high_f1=("high_f1", "mean"),
        )
        .reset_index()
    )

    summary_path = (
        OUTPUT_DIR
        / "risk_cost_sensitive_summary.csv"
    )

    summary.to_csv(
        summary_path,
        index=False,
    )

    # ========================================================
    # 11. BEST CONFIGURATIONS BY HIGH-RISK F1
    # ========================================================

    print("\n" + "=" * 85)
    print("BEST CONFIGURATIONS BY HIGH-RISK F1")
    print("=" * 85)

    for market in MARKETS:

        market_summary = summary[
            summary["market"] == market
        ].sort_values(
            by="average_high_f1",
            ascending=False,
        )

        print(f"\n{market}")

        print(
            market_summary[
                [
                    "model",
                    "weight_strategy",
                    "average_macro_f1",
                    "average_high_precision",
                    "average_high_recall",
                    "average_high_f1",
                ]
            ]
            .round(4)
            .to_string(index=False)
        )

    # ========================================================
    # 12. FINAL SUMMARY
    # ========================================================

    print("\n" + "=" * 85)
    print("FINAL COST-SENSITIVE MODEL COMPARISON")
    print("=" * 85)

    print(
        summary.round(4).to_string(
            index=False
        )
    )

    print("\n" + "=" * 85)
    print("EXPERIMENT COMPLETED")
    print("=" * 85)

    print("\nSaved files:")
    print(metrics_path)
    print(summary_path)

    print("\nExisting saved model was not modified.")
    print("Final test dataset was not used.")
    print("Existing Risk Agent services were not modified.")


if __name__ == "__main__":
    main()
