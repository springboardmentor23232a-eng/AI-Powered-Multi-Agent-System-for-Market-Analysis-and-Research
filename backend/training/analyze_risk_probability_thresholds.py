
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
)


# ============================================================
# MARKETMIND AI - HIGH-RISK PROBABILITY THRESHOLD ANALYSIS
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
    / "risk_probability_analysis"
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

CLASS_WEIGHTS = {
    "Low": 1.0,
    "Medium": 1.2,
    "High": 1.5,
}

THRESHOLDS = [
    0.20,
    0.25,
    0.30,
    0.35,
    0.40,
    0.50,
]

FOLDS = [1, 2, 3, 4]

RANDOM_STATE = 42


# ------------------------------------------------------------
# 1. Create model
# ------------------------------------------------------------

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


# ------------------------------------------------------------
# 2. Apply High-risk probability threshold
# ------------------------------------------------------------

def apply_high_risk_threshold(
    probabilities,
    classes,
    threshold,
):

    class_indices = {
        label: index
        for index, label in enumerate(classes)
    }

    high_index = class_indices["High"]

    high_probabilities = probabilities[:, high_index]

    predictions = []

    for row_index, high_probability in enumerate(
        high_probabilities
    ):

        if high_probability >= threshold:

            predictions.append("High")

        else:

            # Select the more likely class between Low and Medium.
            low_probability = probabilities[
                row_index,
                class_indices["Low"],
            ]

            medium_probability = probabilities[
                row_index,
                class_indices["Medium"],
            ]

            if low_probability >= medium_probability:
                predictions.append("Low")
            else:
                predictions.append("Medium")

    return np.array(predictions), high_probabilities


# ------------------------------------------------------------
# 3. Evaluate threshold
# ------------------------------------------------------------

def evaluate_threshold(
    actual,
    predicted,
):

    high_precision = precision_score(
        actual,
        predicted,
        labels=["High"],
        average="macro",
        zero_division=0,
    )

    high_recall = recall_score(
        actual,
        predicted,
        labels=["High"],
        average="macro",
        zero_division=0,
    )

    high_f1 = f1_score(
        actual,
        predicted,
        labels=["High"],
        average="macro",
        zero_division=0,
    )

    return {
        "accuracy": accuracy_score(actual, predicted),
        "high_precision": high_precision,
        "high_recall": high_recall,
        "high_f1": high_f1,
        "predicted_high": int(
            np.sum(predicted == "High")
        ),
    }


# ------------------------------------------------------------
# 4. Main analysis
# ------------------------------------------------------------

def main():

    print("=" * 75)
    print("MARKETMIND AI - HIGH-RISK PROBABILITY THRESHOLD ANALYSIS")
    print("=" * 75)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    all_metrics = []
    all_probabilities = []

    # --------------------------------------------------------
    # Process each rolling fold
    # --------------------------------------------------------

    for fold in FOLDS:

        print("\n" + "=" * 75)
        print(f"FOLD {fold}")
        print("=" * 75)

        train_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_train.csv"
        )

        validation_path = (
            FOLD_DIR
            / f"risk_fold_{fold}_validation.csv"
        )

        train_df = pd.read_csv(train_path)

        validation_df = pd.read_csv(validation_path)

        X_train = train_df[FEATURE_COLUMNS]

        y_train = train_df["risk_label"]

        X_validation = validation_df[FEATURE_COLUMNS]

        y_validation = validation_df["risk_label"]

        # ----------------------------------------------------
        # Train fresh model
        # ----------------------------------------------------

        model = create_model()

        model.fit(
            X_train,
            y_train,
        )

        probabilities = model.predict_proba(
            X_validation
        )

        classes = model.classes_

        print("Training records:", len(train_df))
        print("Validation records:", len(validation_df))

        print("Model classes:", list(classes))

        # ----------------------------------------------------
        # Store probability-level observations
        # ----------------------------------------------------

        probability_df = validation_df[
            ["date", "ticker", "market", "risk_label"]
        ].copy()

        probability_df["fold"] = fold

        probability_df["low_probability"] = (
            probabilities[
                :,
                list(classes).index("Low")
            ]
        )

        probability_df["medium_probability"] = (
            probabilities[
                :,
                list(classes).index("Medium")
            ]
        )

        probability_df["high_probability"] = (
            probabilities[
                :,
                list(classes).index("High")
            ]
        )

        all_probabilities.append(probability_df)

        # ----------------------------------------------------
        # Evaluate thresholds by market
        # ----------------------------------------------------

        for threshold in THRESHOLDS:

            predictions, high_probabilities = (
                apply_high_risk_threshold(
                    probabilities,
                    classes,
                    threshold,
                )
            )

            for market in ["ALL", "NSE", "USA"]:

                if market == "ALL":

                    mask = np.ones(
                        len(validation_df),
                        dtype=bool,
                    )

                else:

                    mask = (
                        validation_df["market"].values
                        == market
                    )

                actual_market = (
                    y_validation.values[mask]
                )

                predicted_market = predictions[mask]

                metrics = evaluate_threshold(
                    actual_market,
                    predicted_market,
                )

                actual_high = int(
                    np.sum(actual_market == "High")
                )

                detected_high = int(
                    np.sum(
                        (actual_market == "High")
                        & (predicted_market == "High")
                    )
                )

                false_negatives = (
                    actual_high - detected_high
                )

                false_positives = int(
                    np.sum(
                        (actual_market != "High")
                        & (predicted_market == "High")
                    )
                )

                result = {
                    "fold": fold,
                    "market": market,
                    "threshold": threshold,
                    "actual_high": actual_high,
                    "detected_high": detected_high,
                    "false_negatives": false_negatives,
                    "false_positives": false_positives,
                    **metrics,
                }

                all_metrics.append(result)

        # ----------------------------------------------------
        # Display fold probability distributions
        # ----------------------------------------------------

        print("\nHIGH-RISK PROBABILITY DISTRIBUTION")

        for label in ["Low", "Medium", "High"]:

            mask = (
                probability_df["risk_label"] == label
            )

            values = probability_df.loc[
                mask,
                "high_probability",
            ]

            if len(values) == 0:
                continue

            print(f"\nActual {label} records:")

            print(
                values.describe()[
                    ["mean", "50%", "75%", "max"]
                ].round(4).to_string()
            )

    # --------------------------------------------------------
    # 5. Combine results
    # --------------------------------------------------------

    metrics_df = pd.DataFrame(all_metrics)

    probability_df = pd.concat(
        all_probabilities,
        ignore_index=True,
    )

    # --------------------------------------------------------
    # 6. Average threshold performance
    # --------------------------------------------------------

    print("\n" + "=" * 75)
    print("AVERAGE THRESHOLD PERFORMANCE")
    print("=" * 75)

    average_results = (
        metrics_df.groupby(
            ["market", "threshold"]
        )
        .agg(
            accuracy=("accuracy", "mean"),
            high_precision=("high_precision", "mean"),
            high_recall=("high_recall", "mean"),
            high_f1=("high_f1", "mean"),
            predicted_high=("predicted_high", "mean"),
            false_positives=("false_positives", "mean"),
            false_negatives=("false_negatives", "mean"),
        )
        .reset_index()
    )

    print(
        average_results.round(4).to_string(index=False)
    )

    # --------------------------------------------------------
    # 7. Save outputs
    # --------------------------------------------------------

    metrics_df.to_csv(
        OUTPUT_DIR / "risk_threshold_fold_metrics.csv",
        index=False,
    )

    average_results.to_csv(
        OUTPUT_DIR / "risk_threshold_average_metrics.csv",
        index=False,
    )

    probability_df.to_csv(
        OUTPUT_DIR / "risk_high_probability_observations.csv",
        index=False,
    )

    print("\n" + "=" * 75)
    print("PROBABILITY THRESHOLD ANALYSIS COMPLETED")
    print("=" * 75)

    print("Saved files:")
    print(
        OUTPUT_DIR / "risk_threshold_fold_metrics.csv"
    )
    print(
        OUTPUT_DIR / "risk_threshold_average_metrics.csv"
    )
    print(
        OUTPUT_DIR / "risk_high_probability_observations.csv"
    )

    print("\nExisting model was not modified.")
    print("Final test dataset was not used.")


if __name__ == "__main__":
    main()
