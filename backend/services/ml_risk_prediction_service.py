
"""
MarketMind AI - ML Risk Prediction Service

Uses the existing trained Random Forest model to predict
Low, Medium or High risk from historical stock data.

IMPORTANT:
- Uses exactly the ten training features.
- Does not use future prices.
- Does not retrain the model.
- Class scores are model estimates, not guaranteed probabilities.
- Accepts historical_data returned by collect_stock_data().
"""

import json
import logging

from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd


logger = logging.getLogger(__name__)


# --------------------------------------------------
# PATHS AND CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_FILE = (
    BASE_DIR
    / "models"
    / "risk_random_forest.joblib"
)

METADATA_FILE = (
    BASE_DIR
    / "models"
    / "risk_random_forest_metadata.json"
)

TRADING_DAYS_PER_YEAR = 252

MINIMUM_REQUIRED_RECORDS = 63


# --------------------------------------------------
# FEATURE CONFIGURATION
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

EXPECTED_CLASSES = [
    "Low",
    "Medium",
    "High"
]


# --------------------------------------------------
# LOAD MODEL AND METADATA
# --------------------------------------------------

@lru_cache(maxsize=1)
def load_risk_model():

    """
    Loads the already trained Random Forest model
    and validates its metadata.

    The model is loaded only once per Python process.
    """

    if not MODEL_FILE.exists():

        raise FileNotFoundError(
            f"Risk model not found: {MODEL_FILE}"
        )

    if not METADATA_FILE.exists():

        raise FileNotFoundError(
            f"Risk model metadata not found: {METADATA_FILE}"
        )

    model = joblib.load(MODEL_FILE)

    with open(
        METADATA_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        metadata = json.load(file)

    # Validate feature order
    metadata_features = metadata.get("features")

    if metadata_features != FEATURE_COLUMNS:

        raise ValueError(
            "Model metadata feature order does not "
            "match the prediction service."
        )

    # Validate class definitions
    metadata_classes = metadata.get("classes")

    if metadata_classes != EXPECTED_CLASSES:

        raise ValueError(
            "Unexpected risk classes in model metadata."
        )

    # Validate prediction methods
    if not hasattr(model, "predict"):

        raise ValueError(
            "Loaded model does not support prediction."
        )

    if not hasattr(model, "predict_proba"):

        raise ValueError(
            "Loaded model does not support class-score prediction."
        )

    # Validate number of model features
    model_features = getattr(
        model,
        "n_features_in_",
        None
    )

    if model_features != len(FEATURE_COLUMNS):

        raise ValueError(
            "Loaded model has an unexpected number of features."
        )

    # Validate model classes
    model_classes = list(model.classes_)

    if set(model_classes) != set(EXPECTED_CLASSES):

        raise ValueError(
            "Loaded model classes do not match "
            "the expected risk classes."
        )

    logger.info(
        "MarketMind ML Risk model loaded successfully."
    )

    return model, metadata


# --------------------------------------------------
# VALIDATE AND CONVERT HISTORICAL DATA
# --------------------------------------------------

def validate_historical_data(stock_data):

    """
    Accepts the historical_data list returned by
    collect_stock_data().

    Expected input format:

    [
        {
            "date": "2026-12-15",
            "open": 100.0,
            "high": 105.0,
            "low": 99.0,
            "close": 103.0,
            "volume": 1500000
        }
    ]

    Converts lowercase close and volume columns
    into the format used by the training pipeline.
    """

    if not isinstance(stock_data, list):

        return {
            "valid": False,
            "message": (
                "Historical data must be a list of dictionaries."
            )
        }

    if not stock_data:

        return {
            "valid": False,
            "message": "Historical stock data is empty."
        }

    if not all(
        isinstance(record, dict)
        for record in stock_data
    ):

        return {
            "valid": False,
            "message": (
                "Every historical record must be a dictionary."
            )
        }

    df = pd.DataFrame(stock_data)

    required_columns = [
        "date",
        "close",
        "volume"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:

        return {
            "valid": False,
            "message": (
                f"Missing required historical columns: "
                f"{missing_columns}"
            )
        }

    # Convert data to training-compatible column names.
    df = df.rename(
        columns={
            "close": "Close",
            "volume": "Volume"
        }
    )

    # Convert data types.
    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    df["Close"] = pd.to_numeric(
        df["Close"],
        errors="coerce"
    )

    df["Volume"] = pd.to_numeric(
        df["Volume"],
        errors="coerce"
    )

    # Remove records without required values.
    df = df.dropna(
        subset=[
            "date",
            "Close",
            "Volume"
        ]
    ).copy()

    # Sort chronologically.
    df = df.sort_values(
        "date"
    ).reset_index(drop=True)

    if df.empty:

        return {
            "valid": False,
            "message": (
                "No valid historical records available."
            )
        }

    # Check duplicate dates.
    if df["date"].duplicated().any():

        return {
            "valid": False,
            "message": (
                "Duplicate historical dates detected."
            )
        }

    # Validate closing prices.
    if (df["Close"] <= 0).any():

        return {
            "valid": False,
            "message": (
                "Historical closing prices must be positive."
            )
        }

    # Validate trading volume.
    if (df["Volume"] < 0).any():

        return {
            "valid": False,
            "message": (
                "Historical volume cannot be negative."
            )
        }

    # Check minimum historical observations.
    if len(df) < MINIMUM_REQUIRED_RECORDS:

        return {
            "valid": False,
            "message": (
                f"At least {MINIMUM_REQUIRED_RECORDS} "
                "valid historical records are required."
            )
        }

    return {
        "valid": True,
        "data": df
    }


# --------------------------------------------------
# RSI CALCULATION
# --------------------------------------------------

def calculate_rsi(close_prices, period=14):

    """
    Calculates RSI using the exact EWMA formula
    used during model training.
    """

    price_changes = close_prices.diff()

    gains = price_changes.clip(
        lower=0
    )

    losses = -price_changes.clip(
        upper=0
    )

    average_gain = gains.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False
    ).mean()

    relative_strength = (
        average_gain
        / average_loss.replace(0, np.nan)
    )

    rsi = 100 - (
        100 / (1 + relative_strength)
    )

    # No losses but some gains.
    rsi = rsi.mask(
        (average_loss == 0) & (average_gain > 0),
        100
    )

    # No gains and no losses.
    rsi = rsi.mask(
        (average_loss == 0) & (average_gain == 0),
        50
    )

    return rsi


# --------------------------------------------------
# CALCULATE HISTORICAL FEATURES
# --------------------------------------------------

def calculate_risk_features(stock_data):

    """
    Calculates exactly the ten features used
    by the trained Random Forest model.

    No future observations are used.
    """

    validation = validate_historical_data(
        stock_data
    )

    if not validation["valid"]:

        raise ValueError(
            validation["message"]
        )

    df = validation["data"].copy()

    close = df["Close"]

    volume = df["Volume"]

    # --------------------------------------------------
    # 1. DAILY RETURN
    # --------------------------------------------------

    df["daily_return"] = close.pct_change()

    # --------------------------------------------------
    # 2. FIVE-DAY RETURN
    # --------------------------------------------------

    df["return_5d"] = (
        close / close.shift(5)
    ) - 1

    # --------------------------------------------------
    # 3. TWENTY-DAY RETURN
    # --------------------------------------------------

    df["return_20d"] = (
        close / close.shift(20)
    ) - 1

    # --------------------------------------------------
    # 4. TWENTY-DAY ANNUALIZED VOLATILITY
    # --------------------------------------------------

    df["volatility_20d"] = (
        df["daily_return"]
        .rolling(
            window=20,
            min_periods=20
        )
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # --------------------------------------------------
    # 5. SIXTY-DAY ANNUALIZED VOLATILITY
    # --------------------------------------------------

    df["volatility_60d"] = (
        df["daily_return"]
        .rolling(
            window=60,
            min_periods=60
        )
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # --------------------------------------------------
    # 6. RELATIVE STRENGTH INDEX
    # --------------------------------------------------

    df["rsi_14"] = calculate_rsi(
        close,
        period=14
    )

    # --------------------------------------------------
    # 7. TWENTY-DAY MOVING AVERAGE RATIO
    # --------------------------------------------------

    sma_20 = close.rolling(
        window=20,
        min_periods=20
    ).mean()

    df["sma_20_ratio"] = (
        close / sma_20
    ) - 1

    # --------------------------------------------------
    # 8. FIFTY-DAY MOVING AVERAGE RATIO
    # --------------------------------------------------

    sma_50 = close.rolling(
        window=50,
        min_periods=50
    ).mean()

    df["sma_50_ratio"] = (
        close / sma_50
    ) - 1

    # --------------------------------------------------
    # 9. TWENTY-DAY VOLUME RATIO
    # --------------------------------------------------

    previous_average_volume = (
        volume.shift(1)
        .rolling(
            window=20,
            min_periods=20
        )
        .mean()
    )

    df["volume_ratio_20d"] = (
        volume
        / previous_average_volume.replace(
            0,
            np.nan
        )
    )

    # --------------------------------------------------
    # 10. HISTORICAL SIXTY-THREE-DAY DRAWDOWN
    # --------------------------------------------------

    historical_peak = close.rolling(
        window=63,
        min_periods=63
    ).max()

    df["historical_drawdown_63d"] = (
        close / historical_peak
    ) - 1

    # Replace infinite values.
    df = df.replace(
        [np.inf, -np.inf],
        np.nan
    )

    return df


# --------------------------------------------------
# PREDICT ML RISK
# --------------------------------------------------

def predict_ml_risk(stock_data):

    """
    Predicts Low, Medium or High risk using
    the existing trained Random Forest model.

    Parameters:
        stock_data:
            historical_data list returned by
            collect_stock_data().

    Returns:
        Dictionary containing prediction,
        class scores, feature information and status.
    """

    try:

        # --------------------------------------------------
        # STEP 1: LOAD EXISTING MODEL
        # --------------------------------------------------

        model, metadata = load_risk_model()

        # --------------------------------------------------
        # STEP 2: CALCULATE HISTORICAL FEATURES
        # --------------------------------------------------

        features_df = calculate_risk_features(
            stock_data
        )

        # --------------------------------------------------
        # STEP 3: SELECT LATEST COMPLETE OBSERVATION
        # --------------------------------------------------

        valid_features = features_df.dropna(
            subset=FEATURE_COLUMNS
        )

        if valid_features.empty:

            return {
                "analysis_status": "insufficient_data",
                "analysis_available": False,
                "message": (
                    "Insufficient historical data to calculate "
                    "all ten ML risk features."
                )
            }

        latest_row = valid_features.iloc[-1]

        # --------------------------------------------------
        # STEP 4: PREPARE MODEL INPUT
        # --------------------------------------------------

        feature_input = pd.DataFrame(
            [
                latest_row[FEATURE_COLUMNS].to_dict()
            ],
            columns=FEATURE_COLUMNS
        )

        # Ensure all feature values are finite.
        if not np.isfinite(
            feature_input.to_numpy(
                dtype=float
            )
        ).all():

            return {
                "analysis_status": "invalid_data",
                "analysis_available": False,
                "message": (
                    "Non-finite ML feature values detected."
                )
            }

        # --------------------------------------------------
        # STEP 5: PREDICT RISK CATEGORY
        # --------------------------------------------------

        predicted_class = model.predict(
            feature_input
        )[0]

        # --------------------------------------------------
        # STEP 6: CALCULATE MODEL CLASS SCORES
        # --------------------------------------------------

        raw_scores = model.predict_proba(
            feature_input
        )[0]

        class_scores = {
            str(class_name): round(
                float(score),
                6
            )
            for class_name, score in zip(
                model.classes_,
                raw_scores
            )
        }

        # Keep output order consistent.
        class_scores = {
            label: class_scores[label]
            for label in EXPECTED_CLASSES
        }

        # --------------------------------------------------
        # STEP 7: PREPARE OUTPUT
        # --------------------------------------------------

        return {

            "analysis_status": "completed",

            "analysis_available": True,

            "model_name": metadata.get(
                "model_name",
                "MarketMind Risk Model"
            ),

            "algorithm": metadata.get(
                "algorithm",
                "RandomForestClassifier"
            ),

            "predicted_risk": str(
                predicted_class
            ),

            "class_scores": class_scores,

            "score_interpretation": (
                "Model-estimated class scores. "
                "These are not calibrated or guaranteed "
                "probabilities of future losses."
            ),

            "prediction_horizon_trading_sessions": (
                metadata.get(
                    "risk_horizon_trading_sessions",
                    63
                )
            ),

            "risk_label_thresholds": metadata.get(
                "risk_label_thresholds",
                {}
            ),

            "feature_date": (
                latest_row["date"].strftime(
                    "%Y-%m-%d"
                )
            ),

            "features_used": FEATURE_COLUMNS.copy(),

            "input_features": {
                feature: round(
                    float(latest_row[feature]),
                    6
                )
                for feature in FEATURE_COLUMNS
            },

            "limitations": [
                (
                    "The model uses historical price "
                    "and volume features."
                ),
                (
                    "The model does not guarantee "
                    "future stock performance."
                ),
                (
                    "Model-estimated class scores are "
                    "not calibrated probabilities."
                ),
                (
                    "The model's validation performance "
                    "is limited, particularly for NSE "
                    "High-risk predictions."
                )
            ]

        }

    except ValueError as error:

        logger.warning(
            "ML Risk prediction validation error: %s",
            str(error)
        )

        return {
            "analysis_status": "invalid_data",
            "analysis_available": False,
            "message": str(error)
        }

    except Exception as error:

        logger.exception(
            "ML Risk prediction failed."
        )

        return {
            "analysis_status": "failed",
            "analysis_available": False,
            "message": str(error)
        }
