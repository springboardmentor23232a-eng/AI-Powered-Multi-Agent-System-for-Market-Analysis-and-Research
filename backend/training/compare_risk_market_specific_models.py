
import warnings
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

warnings.filterwarnings("ignore")


# ============================================================
# 1. PATHS AND CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FOLD_DIR = BASE_DIR / "datasets" / "risk_rolling_validation"

OUTPUT_DIR = BASE_DIR / "datasets" / "risk_market_specific_comparison"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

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

MARKETS = ["NSE", "USA"]

LABELS = ["Low", "Medium", "High"]

FOLDS = [1, 2, 3, 4]


# ============================================================
# 2. COST-SENSITIVE WEIGHT STRATEGIES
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
# 3. MODEL CONFIGURATIONS
# ============================================================

def create_model(model_name):

    if model_name == "Random_Forest":

        return RandomForestClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=5,
            max_features="sqrt",
            class_weight=None,
            random_state=42,
            n_jobs=-1,
        )

    elif model_name == "Extra_Trees":

        return ExtraTreesClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=5,
            max_features="sqrt",
            class_weight=None,
            random_state=42,
            n_jobs=-1,
        )

    elif model_name == "Hist_Gradient_Boosting":

        return HistGradientBoostingClassifier(
            max_iter=100,
            learning_rate=0.08,
            max_leaf_nodes=15,
            min_samples_leaf=30,
            l2_regularization=1.0,
            random_state=42,
        )

    elif model_name == "Gradient_Boosting":

        return GradientBoostingClassifier(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=3,
            min_samples_leaf=20,
            subsample=0.8,
            random_state=42,
        )

    else:
        raise ValueError(f"Unknown model: {model_name}")


MODEL_NAMES = [
    "Random_Forest",
    "Extra_Trees",
    "Hist_Gradient_Boosting",
    "Gradient_Boosting",
]


# ============================================================
# 4. DATA VALIDATION
# ============================================================

def validate_dataset(df, dataset_name):

    required_columns = FEATURES + [TARGET, "market"]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"{dataset_name} is missing columns: {missing_columns}"
        )

    if df[required_columns].isnull().any().any():
        raise ValueError(
            f"{dataset_name} contains missing required values."
        )

    if not np.isfinite(
        df[FEATURES].to_numpy(dtype=float)
    ).all():
        raise ValueError(
            f"{dataset_name} contains infinite feature values."
        )

    invalid_labels = set(df[TARGET].unique()) - set(LABELS)

    if invalid_labels:
        raise ValueError(
            f"Unexpected risk labels: {invalid_labels}"
        )

    invalid_markets = set(df["market"].unique()) - set(MARKETS)

    if invalid_markets:
        raise ValueError(
            f"Unexpected markets: {invalid_markets}"
        )


# ============================================================
# 5. GENERATE SAMPLE WEIGHTS
# ============================================================

def generate_sample_weights(y, weight_strategy):

    class_weights = WEIGHT_STRATEGIES[weight_strategy]

    return np.array([
        class_weights[label]
        for label in y
    ])


# ============================================================
# 6. EVALUATION
# ============================================================

def evaluate_model(model, X_validation, y_validation):

    predictions = model.predict(X_validation)

    high_precision = precision_score(
        y_validation,
        predictions,
        labels=["High"],
        average=None,
        zero_division=0,
    )[0]

    high_recall = recall_score(
        y_validation,
        predictions,
        labels=["High"],
        average=None,
        zero_division=0,
    )[0]

    high_f1 = f1_score(
        y_validation,
        predictions,
        labels=["High"],
        average=None,
        zero_division=0,
    )[0]

    return {
        "accuracy": accuracy_score(
            y_validation,
            predictions,
        ),

        "balanced_accuracy": balanced_accuracy_score(
            y_validation,
            predictions,
        ),

        "macro_f1": f1_score(
            y_validation,
            predictions,
            labels=LABELS,
            average="macro",
            zero_division=0,
        ),

        "weighted_f1": f1_score(
            y_validation,
            predictions,
            labels=LABELS,
            average="weighted",
            zero_division=0,
        ),

        "high_precision": high_precision,
        "high_recall": high_recall,
        "high_f1": high_f1,
    }


# ============================================================
# 7. MAIN EXPERIMENT
# ============================================================

def main():

    print("=" * 85)
    print("MARKETMIND AI - MARKET-SPECIFIC RISK MODEL COMPARISON")
    print("=" * 85)

    results = []

    total_experiments = (
        len(FOLDS)
        * len(MARKETS)
        * len(MODEL_NAMES)
        * len(WEIGHT_STRATEGIES)
    )

    experiment_number = 0

    print(f"\nTotal model experiments: {total_experiments}")

    for fold in FOLDS:

        print("\n" + "=" * 85)
        print(f"FOLD {fold}")
        print("=" * 85)

        train_path = (
            FOLD_DIR / f"risk_fold_{fold}_train.csv"
        )

        validation_path = (
            FOLD_DIR / f"risk_fold_{fold}_validation.csv"
        )

        if not train_path.exists():
            raise FileNotFoundError(train_path)

        if not validation_path.exists():
            raise FileNotFoundError(validation_path)

        train_df = pd.read_csv(train_path)

        validation_df = pd.read_csv(validation_path)

        validate_dataset(train_df, f"Fold {fold} training")
        validate_dataset(validation_df, f"Fold {fold} validation")

        print(f"Combined training records: {len(train_df)}")
        print(f"Combined validation records: {len(validation_df)}")

        # ----------------------------------------------------
        # TRAIN ONE SET OF MODELS PER MARKET
        # ----------------------------------------------------

        for market in MARKETS:

            print("\n" + "-" * 85)
            print(f"MARKET: {market}")
            print("-" * 85)

            market_train = train_df[
                train_df["market"] == market
            ].copy()

            market_validation = validation_df[
                validation_df["market"] == market
            ].copy()

            market_train = market_train.sort_values("date")
            market_validation = market_validation.sort_values("date")

            print(
                f"Training records: {len(market_train)}"
            )

            print(
                f"Validation records: {len(market_validation)}"
            )

            print(
                f"Training stocks: {market_train['ticker'].nunique()}"
            )

            print(
                f"Validation stocks: {market_validation['ticker'].nunique()}"
            )

            if market_train.empty or market_validation.empty:
                raise ValueError(
                    f"Missing records for {market} in fold {fold}"
                )

            if set(market_train[TARGET].unique()) != set(LABELS):
                raise ValueError(
                    f"Training data does not contain all labels "
                    f"for {market}, fold {fold}"
                )

            if set(market_validation[TARGET].unique()) != set(LABELS):
                raise ValueError(
                    f"Validation data does not contain all labels "
                    f"for {market}, fold {fold}"
                )

            X_train = market_train[FEATURES]
            y_train = market_train[TARGET]

            X_validation = market_validation[FEATURES]
            y_validation = market_validation[TARGET]

            # ------------------------------------------------
            # TEST EACH WEIGHT STRATEGY
            # ------------------------------------------------

            for weight_strategy in WEIGHT_STRATEGIES:

                class_weights = WEIGHT_STRATEGIES[
                    weight_strategy
                ]

                print("\n" + "." * 75)

                print(
                    f"WEIGHT STRATEGY: {weight_strategy}"
                )

                print(f"Class weights: {class_weights}")

                sample_weights = generate_sample_weights(
                    y_train,
                    weight_strategy,
                )

                for model_name in MODEL_NAMES:

                    experiment_number += 1

                    print(
                        f"\n[{experiment_number}/{total_experiments}] "
                        f"Training {model_name}..."
                    )

                    model = create_model(model_name)

                    # Sample weighting is applied only to
                    # training observations.
                    model.fit(
                        X_train,
                        y_train,
                        sample_weight=sample_weights,
                    )

                    metrics = evaluate_model(
                        model,
                        X_validation,
                        y_validation,
                    )

                    print(
                        f"Macro F1: {metrics['macro_f1']:.4f} | "
                        f"High P: {metrics['high_precision']:.4f} | "
                        f"High R: {metrics['high_recall']:.4f} | "
                        f"High F1: {metrics['high_f1']:.4f}"
                    )

                    results.append({
                        "fold": fold,
                        "market": market,
                        "model": model_name,
                        "weight_strategy": weight_strategy,
                        "training_records": len(market_train),
                        "validation_records": len(market_validation),
                        **metrics,
                    })

    # ========================================================
    # 8. SAVE DETAILED RESULTS
    # ========================================================

    results_df = pd.DataFrame(results)

    metrics_path = (
        OUTPUT_DIR / "risk_market_specific_metrics.csv"
    )

    results_df.to_csv(metrics_path, index=False)

    # ========================================================
    # 9. SUMMARY ACROSS FOUR FOLDS
    # ========================================================

    metric_columns = [
        "accuracy",
        "balanced_accuracy",
        "macro_f1",
        "weighted_f1",
        "high_precision",
        "high_recall",
        "high_f1",
    ]

    summary = (
        results_df
        .groupby(
            ["market", "model", "weight_strategy"]
        )[metric_columns]
        .mean()
        .reset_index()
    )

    summary = summary.rename(
        columns={
            column: f"average_{column}"
            for column in metric_columns
        }
    )

    summary = summary.sort_values(
        ["market", "average_high_f1"],
        ascending=[True, False],
    )

    summary_path = (
        OUTPUT_DIR / "risk_market_specific_summary.csv"
    )

    summary.to_csv(summary_path, index=False)

    # ========================================================
    # 10. BEST CONFIGURATIONS
    # ========================================================

    print("\n" + "=" * 85)
    print("BEST MARKET-SPECIFIC CONFIGURATIONS BY HIGH-RISK F1")
    print("=" * 85)

    for market in MARKETS:

        print(f"\n{market}")

        market_summary = summary[
            summary["market"] == market
        ]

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
            ].to_string(index=False)
        )

    # ========================================================
    # 11. FINAL SUMMARY
    # ========================================================

    print("\n" + "=" * 85)
    print("FINAL MARKET-SPECIFIC MODEL COMPARISON")
    print("=" * 85)

    print(summary.to_string(index=False))

    print("\n" + "=" * 85)
    print("EXPERIMENT COMPLETED")
    print("=" * 85)

    print("\nSaved files:")
    print(metrics_path)
    print(summary_path)

    print("\nFinal test dataset was not used.")
    print("Existing saved model was not modified.")
    print("Existing Risk Agent services were not modified.")


if __name__ == "__main__":
    main()
