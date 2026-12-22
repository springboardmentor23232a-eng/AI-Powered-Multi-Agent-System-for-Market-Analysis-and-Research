
"""
MarketMind AI - Hybrid ML Risk Agent
Random Forest Model Training

Purpose:
Predict future stock risk levels:
Low, Medium, High

Training:
risk_train.csv

Model selection:
risk_validation.csv

Testing:
Kept untouched for final evaluation.
"""

from pathlib import Path
import json

import joblib
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestClassifier

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score
)


# --------------------------------------------------
# 1. CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

SPLIT_DIR = (
    BASE_DIR
    / "datasets"
    / "risk_splits"
)

MODEL_DIR = BASE_DIR / "models"

MODEL_DIR.mkdir(
    parents=True,
    exist_ok=True
)

TRAIN_FILE = SPLIT_DIR / "risk_train.csv"

VALIDATION_FILE = (
    SPLIT_DIR
    / "risk_validation.csv"
)

MODEL_FILE = (
    MODEL_DIR
    / "risk_random_forest.joblib"
)

METADATA_FILE = (
    MODEL_DIR
    / "risk_random_forest_metadata.json"
)

RANDOM_STATE = 42


# --------------------------------------------------
# 2. MODEL FEATURES
# --------------------------------------------------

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
    "historical_drawdown_63d"
]

TARGET_COLUMN = "risk_label"

CLASS_NAMES = [
    "Low",
    "Medium",
    "High"
]


# --------------------------------------------------
# 3. RANDOM FOREST CONFIGURATIONS
# --------------------------------------------------

MODEL_CONFIGURATIONS = [

    {
        "name": "RF_No_Class_Weight",

        "n_estimators": 100,

        "max_depth": 12,

        "min_samples_leaf": 5,

        "max_features": "sqrt",

        "class_weight": None
    },

    {
        "name": "RF_Balanced",

        "n_estimators": 100,

        "max_depth": 12,

        "min_samples_leaf": 5,

        "max_features": "sqrt",

        "class_weight": "balanced"
    },

    {
        "name": "RF_Balanced_Subsample",

        "n_estimators": 100,

        "max_depth": 12,

        "min_samples_leaf": 5,

        "max_features": "sqrt",

        "class_weight": "balanced_subsample"
    },

    {
        "name": "RF_Custom_Weights",

        "n_estimators": 100,

        "max_depth": 12,

        "min_samples_leaf": 5,

        "max_features": "sqrt",

        "class_weight": {
            "Low": 1.0,
            "Medium": 1.2,
            "High": 1.5
        }
    }

]


# --------------------------------------------------
# 4. LOAD DATASETS
# --------------------------------------------------

def load_datasets():

    print("=" * 70)

    print("MARKETMIND AI - RISK MODEL TRAINING")

    print("=" * 70)

    if not TRAIN_FILE.exists():

        raise FileNotFoundError(
            f"Training dataset not found: {TRAIN_FILE}"
        )

    if not VALIDATION_FILE.exists():

        raise FileNotFoundError(
            f"Validation dataset not found: {VALIDATION_FILE}"
        )

    train_df = pd.read_csv(
        TRAIN_FILE
    )

    validation_df = pd.read_csv(
        VALIDATION_FILE
    )

    if train_df.empty or validation_df.empty:

        raise ValueError(
            "Training or validation dataset is empty."
        )

    print("\nDATASET INFORMATION")

    print("-" * 70)

    print(
        "Training records:",
        len(train_df)
    )

    print(
        "Validation records:",
        len(validation_df)
    )

    print(
        "Training stocks:",
        train_df["ticker"].nunique()
    )

    print(
        "Validation stocks:",
        validation_df["ticker"].nunique()
    )

    return train_df, validation_df


# --------------------------------------------------
# 5. PREPARE FEATURES AND TARGETS
# --------------------------------------------------

def prepare_data(
    train_df,
    validation_df
):

    print("\nFEATURE PREPARATION")

    print("-" * 70)

    required_columns = (
        FEATURE_COLUMNS
        + [TARGET_COLUMN]
    )

    for column in required_columns:

        if column not in train_df.columns:

            raise ValueError(
                f"Missing training column: {column}"
            )

        if column not in validation_df.columns:

            raise ValueError(
                f"Missing validation column: {column}"
            )

    # Explicitly select only the ten approved features.

    X_train = train_df[
        FEATURE_COLUMNS
    ].copy()

    y_train = train_df[
        TARGET_COLUMN
    ].copy()

    X_validation = validation_df[
        FEATURE_COLUMNS
    ].copy()

    y_validation = validation_df[
        TARGET_COLUMN
    ].copy()

    # Convert features to numeric values.

    X_train = X_train.apply(
        pd.to_numeric,
        errors="coerce"
    )

    X_validation = X_validation.apply(
        pd.to_numeric,
        errors="coerce"
    )

    # Check missing values.

    if X_train.isna().any().any():

        raise ValueError(
            "Missing or non-numeric training features detected."
        )

    if X_validation.isna().any().any():

        raise ValueError(
            "Missing or non-numeric validation features detected."
        )

    # Check infinite values.

    if not np.isfinite(
        X_train.to_numpy(dtype=float)
    ).all():

        raise ValueError(
            "Infinite training feature values detected."
        )

    if not np.isfinite(
        X_validation.to_numpy(dtype=float)
    ).all():

        raise ValueError(
            "Infinite validation feature values detected."
        )

    # Check target labels.

    if set(y_train.unique()) != set(CLASS_NAMES):

        raise ValueError(
            "Training dataset must contain all three risk classes."
        )

    if set(y_validation.unique()) != set(CLASS_NAMES):

        raise ValueError(
            "Validation dataset must contain all three risk classes."
        )

    print(
        "Selected features:",
        len(FEATURE_COLUMNS)
    )

    print(
        "Target:",
        TARGET_COLUMN
    )

    print(
        "Training feature shape:",
        X_train.shape
    )

    print(
        "Validation feature shape:",
        X_validation.shape
    )

    print(
        "Risk classes:",
        CLASS_NAMES
    )

    print("\nTRAINING CLASS DISTRIBUTION")

    print(
        y_train.value_counts()
        .reindex(CLASS_NAMES)
    )

    print("\nVALIDATION CLASS DISTRIBUTION")

    print(
        y_validation.value_counts()
        .reindex(CLASS_NAMES)
    )

    return (
        X_train,
        y_train,
        X_validation,
        y_validation
    )


# --------------------------------------------------
# 6. TRAIN AND EVALUATE MODELS
# --------------------------------------------------

def train_and_compare_models(
    X_train,
    y_train,
    X_validation,
    y_validation
):

    results = []

    best_model = None

    best_configuration = None

    best_score = -1

    print("\nMODEL TRAINING")

    print("=" * 70)

    for configuration in MODEL_CONFIGURATIONS:

        print(
            "\nTraining:",
            configuration["name"]
        )

        model = RandomForestClassifier(

            n_estimators=configuration[
                "n_estimators"
            ],

            max_depth=configuration[
                "max_depth"
            ],

            min_samples_leaf=configuration[
                "min_samples_leaf"
            ],

            max_features=configuration[
                "max_features"
            ],

            class_weight=configuration[
                "class_weight"
            ],

            random_state=RANDOM_STATE,

            n_jobs=-1
        )

        # Train using training data only.

        model.fit(
            X_train,
            y_train
        )

        # Evaluate using validation data.

        predictions = model.predict(
            X_validation
        )

        accuracy = accuracy_score(
            y_validation,
            predictions
        )

        balanced_accuracy = (
            balanced_accuracy_score(
                y_validation,
                predictions
            )
        )

        macro_f1 = f1_score(
            y_validation,
            predictions,
            labels=CLASS_NAMES,
            average="macro",
            zero_division=0
        )

        weighted_f1 = f1_score(
            y_validation,
            predictions,
            labels=CLASS_NAMES,
            average="weighted",
            zero_division=0
        )

        high_precision = precision_score(
            y_validation,
            predictions,
            labels=["High"],
            average="macro",
            zero_division=0
        )

        high_recall = recall_score(
            y_validation,
            predictions,
            labels=["High"],
            average="macro",
            zero_division=0
        )

        high_f1 = f1_score(
            y_validation,
            predictions,
            labels=["High"],
            average="macro",
            zero_division=0
        )

        print(
            "Accuracy:",
            round(accuracy, 4)
        )

        print(
            "Balanced accuracy:",
            round(balanced_accuracy, 4)
        )

        print(
            "Macro F1:",
            round(macro_f1, 4)
        )

        print(
            "Weighted F1:",
            round(weighted_f1, 4)
        )

        print(
            "High-risk precision:",
            round(high_precision, 4)
        )

        print(
            "High-risk recall:",
            round(high_recall, 4)
        )

        print(
            "High-risk F1:",
            round(high_f1, 4)
        )

        results.append({

            "configuration": configuration["name"],

            "accuracy": float(accuracy),

            "balanced_accuracy": float(
                balanced_accuracy
            ),

            "macro_f1": float(macro_f1),

            "weighted_f1": float(weighted_f1),

            "high_precision": float(
                high_precision
            ),

            "high_recall": float(
                high_recall
            ),

            "high_f1": float(high_f1)

        })

        # Select using macro F1.

        if macro_f1 > best_score:

            best_score = macro_f1

            best_model = model

            best_configuration = configuration

    if best_model is None:

        raise RuntimeError(
            "No Random Forest model was successfully trained."
        )

    return (
        best_model,
        best_configuration,
        results
    )


# --------------------------------------------------
# 7. DISPLAY BEST MODEL PERFORMANCE
# --------------------------------------------------

def display_best_model(
    model,
    X_validation,
    y_validation,
    configuration
):

    print("\n" + "=" * 70)

    print("BEST MODEL VALIDATION RESULTS")

    print("=" * 70)

    predictions = model.predict(
        X_validation
    )

    print(
        "\nSelected configuration:",
        configuration["name"]
    )

    print(
        "\nClassification Report:"
    )

    print(
        classification_report(
            y_validation,
            predictions,
            labels=CLASS_NAMES,
            zero_division=0
        )
    )

    print(
        "Confusion Matrix:"
    )

    matrix = confusion_matrix(
        y_validation,
        predictions,
        labels=CLASS_NAMES
    )

    print(
        pd.DataFrame(
            matrix,
            index=[
                f"Actual_{label}"
                for label in CLASS_NAMES
            ],
            columns=[
                f"Predicted_{label}"
                for label in CLASS_NAMES
            ]
        )
    )


# --------------------------------------------------
# 8. SAVE BEST MODEL AND METADATA
# --------------------------------------------------

def save_model(
    model,
    configuration,
    results
):

    print("\nMODEL SAVING")

    print("-" * 70)

    # Save trained model.

    joblib.dump(
        model,
        MODEL_FILE
    )

    # Convert custom class-weight dictionaries safely.

    selected_class_weight = (
        configuration["class_weight"]
    )

    metadata = {

        "model_name": "MarketMind Risk Random Forest",

        "algorithm": "RandomForestClassifier",

        "selected_configuration": configuration,

        "features": FEATURE_COLUMNS,

        "target": TARGET_COLUMN,

        "classes": CLASS_NAMES,

        "class_weight": selected_class_weight,

        "selection_metric": "validation_macro_f1",

        "validation_results": results,

        "training_dataset": str(TRAIN_FILE),

        "validation_dataset": str(VALIDATION_FILE),

        "testing_dataset_used": False,

        "random_state": RANDOM_STATE,

        "risk_horizon_trading_sessions": 63,

        "risk_label_thresholds": {

            "Low": "future maximum drawdown > -10%",

            "Medium": (
                "-20% < future maximum drawdown <= -10%"
            ),

            "High": "future maximum drawdown <= -20%"

        },

        "probability_note": (
            "Classifier probabilities are model estimates "
            "and are not guaranteed probabilities of future losses."
        )

    }

    with open(
        METADATA_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            metadata,
            file,
            indent=4
        )

    print(
        "Model saved:",
        MODEL_FILE
    )

    print(
        "Metadata saved:",
        METADATA_FILE
    )


# --------------------------------------------------
# 9. MAIN EXECUTION
# --------------------------------------------------

def main():

    train_df, validation_df = load_datasets()

    (
        X_train,
        y_train,
        X_validation,
        y_validation
    ) = prepare_data(
        train_df,
        validation_df
    )

    (
        best_model,
        best_configuration,
        results
    ) = train_and_compare_models(
        X_train,
        y_train,
        X_validation,
        y_validation
    )

    print("\nMODEL COMPARISON")

    print("-" * 70)

    comparison = pd.DataFrame(results)

    print(
        comparison.to_string(
            index=False
        )
    )

    display_best_model(
        best_model,
        X_validation,
        y_validation,
        best_configuration
    )

    save_model(
        best_model,
        best_configuration,
        results
    )

    print("\n" + "=" * 70)

    print("RISK MODEL TRAINING COMPLETED")

    print("=" * 70)

    print(
        "Selected model:",
        best_configuration["name"]
    )

    print(
        "Selected validation Macro F1:",
        round(
            max(
                result["macro_f1"]
                for result in results
            ),
            4
        )
    )

    print(
        "Testing dataset has NOT been used."
    )


if __name__ == "__main__":

    main()
