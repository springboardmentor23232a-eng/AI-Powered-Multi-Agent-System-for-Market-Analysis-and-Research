
from pathlib import Path

import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)


# ============================================================
# MARKETMIND AI - FOUR-FOLD RISK MODEL EVALUATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FOLD_DIR = BASE_DIR / "datasets" / "risk_rolling_validation"

OUTPUT_DIR = BASE_DIR / "datasets" / "risk_rolling_evaluation"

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

TARGET_COLUMN = "risk_label"

LABELS = ["Low", "Medium", "High"]

MARKETS = ["ALL", "NSE", "USA"]

CLASS_WEIGHTS = {
    "Low": 1.0,
    "Medium": 1.2,
    "High": 1.5,
}

RANDOM_STATE = 42


def create_model():

    return RandomForestClassifier(
        n_estimators=100,
        max_depth=12,
        min_samples_leaf=5,
        max_features="sqrt",
        class_weight=CLASS_WEIGHTS,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )


def calculate_metrics(y_true, y_pred):

    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "balanced_accuracy": balanced_accuracy_score(
            y_true, y_pred
        ),
        "macro_f1": f1_score(
            y_true,
            y_pred,
            labels=LABELS,
            average="macro",
            zero_division=0,
        ),
        "high_precision": precision_score(
            y_true,
            y_pred,
            labels=["High"],
            average="micro",
            zero_division=0,
        ),
        "high_recall": recall_score(
            y_true,
            y_pred,
            labels=["High"],
            average="micro",
            zero_division=0,
        ),
        "high_f1": f1_score(
            y_true,
            y_pred,
            labels=["High"],
            average="micro",
            zero_division=0,
        ),
    }


def evaluate_market(model, validation_df, market, fold):

    if market == "ALL":
        market_df = validation_df.copy()
    else:
        market_df = validation_df[
            validation_df["market"] == market
        ].copy()

    if market_df.empty:
        print(f"WARNING: No records for {market}")
        return None

    X = market_df[FEATURE_COLUMNS]
    y_true = market_df[TARGET_COLUMN]

    y_pred = model.predict(X)

    metrics = calculate_metrics(y_true, y_pred)

    print(f"\nFOLD {fold} - MARKET: {market}")
    print("-" * 65)

    print("Records:", len(market_df))
    print("Stocks:", market_df["ticker"].nunique())

    print("\nAccuracy:", round(metrics["accuracy"], 4))
    print(
        "Balanced accuracy:",
        round(metrics["balanced_accuracy"], 4),
    )
    print("Macro F1:", round(metrics["macro_f1"], 4))

    print("\nHIGH-RISK PERFORMANCE")
    print("Precision:", round(metrics["high_precision"], 4))
    print("Recall:", round(metrics["high_recall"], 4))
    print("F1:", round(metrics["high_f1"], 4))

    print("\nCLASSIFICATION REPORT")
    print(
        classification_report(
            y_true,
            y_pred,
            labels=LABELS,
            zero_division=0,
        )
    )

    print("CONFUSION MATRIX")
    print("Rows = actual, columns = predicted")
    print("Order:", LABELS)

    print(confusion_matrix(
        y_true,
        y_pred,
        labels=LABELS,
    ))

    result = {
        "fold": fold,
        "market": market,
        "records": len(market_df),
        "stocks": market_df["ticker"].nunique(),
        **metrics,
    }

    return result


def main():

    print("=" * 70)
    print("MARKETMIND AI - FOUR-FOLD RISK MODEL EVALUATION")
    print("=" * 70)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    all_results = []

    # --------------------------------------------------------
    # 1. Evaluate all four folds
    # --------------------------------------------------------

    for fold in range(1, 5):

        print("\n" + "=" * 70)
        print(f"STARTING FOLD {fold}")
        print("=" * 70)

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

        required_columns = (
            FEATURE_COLUMNS
            + [TARGET_COLUMN, "market", "ticker"]
        )

        for name, dataset in [
            ("Training", train_df),
            ("Validation", validation_df),
        ]:

            missing = [
                column
                for column in required_columns
                if column not in dataset.columns
            ]

            if missing:
                raise ValueError(
                    f"{name} fold {fold} missing columns: {missing}"
                )

            if dataset[required_columns].isnull().any().any():
                raise ValueError(
                    f"{name} fold {fold} has missing values."
                )

            if not set(dataset[TARGET_COLUMN]).issubset(LABELS):
                raise ValueError(
                    f"{name} fold {fold} has invalid labels."
                )

        X_train = train_df[FEATURE_COLUMNS]
        y_train = train_df[TARGET_COLUMN]

        print("\nTRAINING INFORMATION")
        print("-" * 65)

        print("Training records:", len(train_df))
        print("Validation records:", len(validation_df))
        print("Training stocks:", train_df["ticker"].nunique())

        print("\nTraining label distribution:")
        print(
            y_train.value_counts(normalize=True)
            .reindex(LABELS, fill_value=0)
            .mul(100)
            .round(2)
        )

        # ----------------------------------------------------
        # 2. Train a fresh model for this fold
        # ----------------------------------------------------

        model = create_model()

        print("\nTraining Random Forest...")

        model.fit(X_train, y_train)

        print("Training completed.")

        # ----------------------------------------------------
        # 3. Evaluate combined and individual markets
        # ----------------------------------------------------

        for market in MARKETS:

            result = evaluate_market(
                model,
                validation_df,
                market,
                fold,
            )

            if result is not None:
                all_results.append(result)

    # --------------------------------------------------------
    # 4. Save results
    # --------------------------------------------------------

    results_df = pd.DataFrame(all_results)

    results_path = (
        OUTPUT_DIR / "risk_rolling_fold_metrics.csv"
    )

    results_df.to_csv(
        results_path,
        index=False,
    )

    # --------------------------------------------------------
    # 5. Combined summary
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("FOUR-FOLD COMBINED PERFORMANCE SUMMARY")
    print("=" * 70)

    combined = results_df[
        results_df["market"] == "ALL"
    ]

    print(
        combined[
            [
                "fold",
                "records",
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
                "high_precision",
                "high_recall",
                "high_f1",
            ]
        ].round(4).to_string(index=False)
    )

    # --------------------------------------------------------
    # 6. Market-wise summary
    # --------------------------------------------------------

    print("\n" + "=" * 70)
    print("MARKET-WISE PERFORMANCE SUMMARY")
    print("=" * 70)

    for market in ["NSE", "USA"]:

        market_results = results_df[
            results_df["market"] == market
        ]

        print(f"\nMARKET: {market}")
        print("-" * 70)

        print(
            market_results[
                [
                    "fold",
                    "records",
                    "macro_f1",
                    "high_precision",
                    "high_recall",
                    "high_f1",
                ]
            ].round(4).to_string(index=False)
        )

    print("\n" + "=" * 70)
    print("AVERAGE PERFORMANCE ACROSS FOLDS")
    print("=" * 70)

    metric_columns = [
        "accuracy",
        "balanced_accuracy",
        "macro_f1",
        "high_precision",
        "high_recall",
        "high_f1",
    ]

    print(
        results_df.groupby("market")[metric_columns]
        .mean()
        .round(4)
        .to_string()
    )

    print("\nResults saved:")
    print(results_path)

    print("\n" + "=" * 70)
    print("FOUR-FOLD EVALUATION COMPLETED")
    print("Existing model and datasets were not overwritten.")
    print("Final test dataset was not used.")
    print("=" * 70)


if __name__ == "__main__":
    main()
