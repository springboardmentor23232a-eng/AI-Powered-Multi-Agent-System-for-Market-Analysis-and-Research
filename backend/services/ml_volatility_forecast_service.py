
"""
MarketMind AI - ML Volatility Forecasting Service

Uses the existing trained HistGradientBoostingRegressor
to forecast annualized realized volatility over the next
20 trading sessions.

IMPORTANT:
- Uses exactly the ten training features.
- Does not use future prices.
- Does not retrain or modify the model.
- Returns annualized volatility as a percentage.
- Forecast is experimental and not a guaranteed outcome.
"""

import json
import logging

from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd


logger = logging.getLogger(__name__)


# ==================================================
# PATHS AND CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

MODEL_FILE = (
    BASE_DIR
    / "models"
    / "volatility_forecast_model.joblib"
)

METADATA_FILE = (
    BASE_DIR
    / "models"
    / "volatility_forecast_metadata.json"
)

TRADING_DAYS_PER_YEAR = 252

FORECAST_HORIZON = 20

MINIMUM_REQUIRED_RECORDS = 100


# ==================================================
# FEATURE CONFIGURATION
# ==================================================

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


# ==================================================
# LOAD MODEL AND METADATA
# ==================================================

@lru_cache(maxsize=1)
def load_volatility_model():

    """
    Loads the already-trained volatility regression model.

    The model is loaded only once per Python process.
    """

    if not MODEL_FILE.exists():
        raise FileNotFoundError(
            f"Volatility model not found: {MODEL_FILE}"
        )

    if not METADATA_FILE.exists():
        raise FileNotFoundError(
            f"Volatility model metadata not found: {METADATA_FILE}"
        )

    model = joblib.load(MODEL_FILE)

    with open(
        METADATA_FILE,
        "r",
        encoding="utf-8"
    ) as file:
        metadata = json.load(file)

    if metadata.get("model_name") != "HistGradientBoosting":
        raise ValueError(
            "Unexpected volatility model type."
        )

    if metadata.get("target") != "future_volatility_20d":
        raise ValueError(
            "Unexpected volatility prediction target."
        )

    if metadata.get("feature_columns") != FEATURE_COLUMNS:
        raise ValueError(
            "Model feature order does not match "
            "the prediction service."
        )

    if metadata.get(
        "forecast_horizon_trading_sessions"
    ) != FORECAST_HORIZON:
        raise ValueError(
            "Unexpected volatility forecast horizon."
        )

    if not hasattr(model, "predict"):
        raise ValueError(
            "Loaded model does not support regression prediction."
        )

    model_features = getattr(
        model,
        "n_features_in_",
        None
    )

    if model_features != len(FEATURE_COLUMNS):
        raise ValueError(
            "Loaded volatility model has an unexpected "
            "number of input features."
        )

    logger.info(
        "MarketMind ML Volatility Forecast model loaded."
    )

    return model, metadata


# ==================================================
# VALIDATE HISTORICAL STOCK DATA
# ==================================================

def validate_historical_data(stock_data):

    """
    Accepts historical_data returned by collect_stock_data().

    Expected columns:
        date, close, volume
    """

    if not isinstance(stock_data, list):
        return {
            "valid": False,
            "message": "Historical data must be a list."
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
                f"Missing required columns: {missing_columns}"
            )
        }

    df = df.rename(
        columns={
            "close": "Close",
            "volume": "Volume"
        }
    )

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

    df = df.dropna(
        subset=[
            "date",
            "Close",
            "Volume"
        ]
    ).copy()

    df = df.sort_values(
        "date"
    ).reset_index(drop=True)

    if df.empty:
        return {
            "valid": False,
            "message": "No valid historical records available."
        }

    if df["date"].duplicated().any():
        return {
            "valid": False,
            "message": "Duplicate historical dates detected."
        }

    if (df["Close"] <= 0).any():
        return {
            "valid": False,
            "message": "Closing prices must be positive."
        }

    if (df["Volume"] < 0).any():
        return {
            "valid": False,
            "message": "Trading volume cannot be negative."
        }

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


# ==================================================
# RSI CALCULATION
# ==================================================

def calculate_rsi(close_prices, period=14):

    price_changes = close_prices.diff()

    gains = price_changes.clip(lower=0)

    losses = -price_changes.clip(upper=0)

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

    rsi = rsi.mask(
        (average_loss == 0) & (average_gain > 0),
        100
    )

    rsi = rsi.mask(
        (average_loss == 0) & (average_gain == 0),
        50
    )

    return rsi


# ==================================================
# CALCULATE VOLATILITY MODEL FEATURES
# ==================================================

def calculate_volatility_features(stock_data):

    """
    Calculates exactly the ten features used during
    volatility model training.

    All features use historical observations only.
    """

    validation = validate_historical_data(stock_data)

    if not validation["valid"]:
        raise ValueError(validation["message"])

    df = validation["data"].copy()

    close = df["Close"]

    volume = df["Volume"]

    # 1. Daily return
    df["daily_return"] = close.pct_change()

    # 2. Five-day return
    df["return_5d"] = (
        close / close.shift(5)
    ) - 1

    # 3. Twenty-day return
    df["return_20d"] = (
        close / close.shift(20)
    ) - 1

    # 4. Twenty-day annualized volatility
    df["volatility_20d"] = (
        df["daily_return"]
        .rolling(
            window=20,
            min_periods=20
        )
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # 5. Sixty-day annualized volatility
    df["volatility_60d"] = (
        df["daily_return"]
        .rolling(
            window=60,
            min_periods=60
        )
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # 6. RSI
    df["rsi_14"] = calculate_rsi(
        close,
        period=14
    )

    # 7. Twenty-day SMA ratio
    sma_20 = close.rolling(
        window=20,
        min_periods=20
    ).mean()

    df["sma_20_ratio"] = (
        close / sma_20
    ) - 1

    # 8. Fifty-day SMA ratio
    sma_50 = close.rolling(
        window=50,
        min_periods=50
    ).mean()

    df["sma_50_ratio"] = (
        close / sma_50
    ) - 1

    # 9. Twenty-day volume ratio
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
        / previous_average_volume.replace(0, np.nan)
    )

    # 10. Historical 63-day drawdown
    historical_peak = close.rolling(
        window=63,
        min_periods=63
    ).max()

    df["historical_drawdown_63d"] = (
        close / historical_peak
    ) - 1

    df = df.replace(
        [np.inf, -np.inf],
        np.nan
    )

    return df


# ==================================================
# PREDICT FUTURE VOLATILITY
# ==================================================

def predict_ml_volatility(stock_data):

    """
    Generates an experimental annualized volatility
    forecast for the next 20 trading sessions.

    Returns forecast as a percentage.
    """

    try:

        # STEP 1: Load trained model
        model, metadata = load_volatility_model()

        # STEP 2: Calculate historical features
        features_df = calculate_volatility_features(
            stock_data
        )

        # STEP 3: Select latest complete observation
        valid_features = features_df.dropna(
            subset=FEATURE_COLUMNS
        )

        if valid_features.empty:
            return {
                "analysis_status": "insufficient_data",
                "analysis_available": False,
                "message": (
                    "Unable to calculate all ten "
                    "volatility model features."
                )
            }

        latest_row = valid_features.iloc[-1]

        # STEP 4: Prepare model input
        feature_input = pd.DataFrame(
            [
                latest_row[FEATURE_COLUMNS].to_dict()
            ],
            columns=FEATURE_COLUMNS
        )

        if not np.isfinite(
            feature_input.to_numpy(dtype=float)
        ).all():
            return {
                "analysis_status": "invalid_data",
                "analysis_available": False,
                "message": (
                    "Non-finite volatility feature values detected."
                )
            }

        # STEP 5: Generate prediction
        predicted_volatility = float(
            model.predict(feature_input)[0]
        )

        if not np.isfinite(predicted_volatility):
            return {
                "analysis_status": "prediction_error",
                "analysis_available": False,
                "message": (
                    "The model generated an invalid forecast."
                )
            }

        if predicted_volatility < 0:
            return {
                "analysis_status": "prediction_error",
                "analysis_available": False,
                "message": (
                    "The model generated a negative volatility forecast."
                )
            }

        # Model output is decimal annualized volatility.
        predicted_percent = predicted_volatility * 100

        latest_historical_volatility = float(
            latest_row["volatility_20d"] * 100
        )

        return {
            "analysis_status": "success",
            "analysis_available": True,
            "forecast_type": "experimental_ml_regression",
            "model_name": metadata["model_name"],
            "target": metadata["target"],
            "forecast_horizon_trading_sessions": (
                FORECAST_HORIZON
            ),
            "feature_date": (
                latest_row["date"].strftime("%Y-%m-%d")
            ),
            "predicted_annualized_volatility_percent": round(
                predicted_percent,
                2
            ),
            "historical_20d_volatility_percent": round(
                latest_historical_volatility,
                2
            ),
            "display_unit": "percentage",
            "target_unit": "decimal_annualized_volatility",
            "deployment_ready": metadata.get(
                "deployment_ready",
                False
            ),
            "validation_metrics": metadata.get(
                "metrics",
                {}
            ),
            "limitations": [
                (
                    "Experimental model; further validation "
                    "is required."
                ),
                (
                    "High-volatility conditions may be "
                    "underestimated."
                ),
                (
                    "Forecast is an estimate, not a guaranteed "
                    "future outcome."
                ),
                (
                    "Annualized realized-volatility estimate, "
                    "not a predicted stock-price return."
                )
            ]
        }

    except FileNotFoundError:
        logger.exception(
            "Volatility forecasting model files are missing."
        )

        return {
            "analysis_status": "model_unavailable",
            "analysis_available": False,
            "message": (
                "ML volatility forecasting model is unavailable."
            )
        }

    except ValueError as error:
        logger.warning(
            "Volatility forecasting validation error: %s",
            error
        )

        return {
            "analysis_status": "invalid_data",
            "analysis_available": False,
            "message": str(error)
        }

    except Exception:
        logger.exception(
            "Unexpected ML volatility forecasting error."
        )

        return {
            "analysis_status": "prediction_error",
            "analysis_available": False,
            "message": (
                "An unexpected error occurred during "
                "volatility forecasting."
            )
        }
