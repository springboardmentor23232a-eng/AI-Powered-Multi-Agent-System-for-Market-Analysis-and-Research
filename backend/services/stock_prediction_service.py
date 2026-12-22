
import numpy as np
import pandas as pd

from sklearn.base import clone
from sklearn.ensemble import (
    RandomForestRegressor,
    HistGradientBoostingRegressor
)
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error
)


from services.stock_data_service import collect_stock_data


# =========================================================
# CONFIGURATION
# =========================================================

# Existing primary prediction horizon
FORECAST_HORIZON = 21

# Additional forecast chart horizon
FORECAST_PATH_HORIZON = 100

MINIMUM_RECORDS = 300

TEST_BLOCK_SIZE = 21
BLOCK_STEP_SIZE = 42

FINAL_TEST_RATIO = 0.20
MODEL_SELECTION_RATIO = 0.60

MINIMUM_TRAINING_RECORDS = 100
MAXIMUM_PREDICTED_RETURN = 0.50


# =========================================================
# FEATURE COLUMNS
# =========================================================

def get_feature_columns():

    return [
        # Returns and momentum
        "daily_return",
        "return_lag_1",
        "return_lag_2",
        "return_lag_3",
        "return_lag_5",
        "return_lag_10",
        "return_lag_21",
        "return_lag_50",
        "return_lag_63",
        "return_lag_126",

        "roc_5",
        "roc_10",
        "roc_20",
        "roc_21",
        "roc_50",
        "roc_63",
        "roc_126",

        # SMA
        "price_to_sma10",
        "price_to_sma20",
        "price_to_sma50",
        "price_to_sma100",
        "price_to_sma200",
        "sma20_to_sma50",
        "sma50_to_sma100",

        # EMA
        "price_to_ema10",
        "price_to_ema20",
        "price_to_ema50",
        "price_to_ema100",
        "ema_ratio",
        "ema50_to_ema100",

        # Drawdown
        "drawdown_20",
        "drawdown_50",
        "drawdown_100",

        # Intraday
        "overnight_gap",
        "intraday_range",
        "close_location_value",
        "candle_body_percentage",

        # RSI
        "rsi_14",
        "rsi_change_5",

        # MACD
        "macd_percentage",
        "macd_signal_percentage",
        "macd_histogram_percentage",

        # Bollinger Bands
        "bollinger_percent_b",
        "bollinger_width",

        # ATR
        "atr_percentage",

        # Volatility
        "volatility_5",
        "volatility_10",
        "volatility_20",
        "volatility_60",
        "downside_volatility_20",
        "downside_volatility_60",

        # Volume
        "volume_change",
        "volume_change_5",
        "relative_volume_20",
        "relative_volume_50",
        "volume_volatility_20",

        # Market features
        "market_return",
        "market_return_5d",
        "market_return_21d",
        "market_return_63d",
        "market_volatility_20",
        "market_volatility_60",
        "market_trend",
        "relative_strength_5d",
        "relative_strength_21d",
        "relative_strength_63d"
    ]


# =========================================================
# DATA CLEANING
# =========================================================

def clean_historical_data(
    data,
    required_columns,
    label
):
    """
    Validate and clean historical OHLCV data.
    """

    if not isinstance(data, list) or not data:

        raise ValueError(
            f"No historical {label} data available."
        )

    df = pd.DataFrame(data)

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:

        raise ValueError(
            f"{label} data is missing columns: "
            f"{missing_columns}"
        )

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    numeric_columns = [
        "open",
        "high",
        "low",
        "close",
        "volume"
    ]

    for column in numeric_columns:

        if column in df.columns:

            df[column] = pd.to_numeric(
                df[column],
                errors="coerce"
            )

    df = df.dropna(
        subset=["date", "close"]
    )

    df = df[df["close"] > 0]

    df = (
        df.sort_values("date")
        .drop_duplicates(
            subset=["date"],
            keep="last"
        )
        .reset_index(drop=True)
    )

    if df.empty:

        raise ValueError(
            f"No valid historical {label} records remain."
        )

    return df


# =========================================================
# PREPARE PREDICTION DATA
# =========================================================

def prepare_prediction_data(stock_data: dict):
    """
    Prepare stock and market features for predicting
    the next 21 trading-session return.
    """

    if not isinstance(stock_data, dict):

        raise ValueError(
            "Stock data must be a dictionary."
        )

    historical_data = stock_data.get(
        "historical_data",
        []
    )

    df = clean_historical_data(
        historical_data,
        ["date", "close", "volume"],
        "stock"
    )

    if len(df) < MINIMUM_RECORDS:

        raise ValueError(
            f"At least {MINIMUM_RECORDS} historical records "
            f"are required. Available: {len(df)}."
        )

    # Fill missing OHLC values conservatively.
    for column in ["open", "high", "low"]:

        if column not in df.columns:

            df[column] = df["close"]

        else:

            df[column] = df[column].fillna(
                df["close"]
            )

    df["volume"] = (
        df["volume"]
        .fillna(0)
        .clip(lower=0)
    )

    close = df["close"]
    open_price = df["open"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]

    # -----------------------------------------------------
    # 1. RETURNS AND MOMENTUM
    # -----------------------------------------------------

    df["daily_return"] = close.pct_change(
        fill_method=None
    )

    for lag in [
        1, 2, 3, 5, 10, 21, 50, 63, 126
    ]:

        df[f"return_lag_{lag}"] = close.pct_change(
            lag,
            fill_method=None
        )

    for window in [
        5, 10, 20, 21, 50, 63, 126
    ]:

        df[f"roc_{window}"] = close.pct_change(
            window,
            fill_method=None
        )

    # -----------------------------------------------------
    # 2. SMA
    # -----------------------------------------------------

    sma_values = {}

    for window in [10, 20, 50, 100, 200]:

        sma_values[window] = close.rolling(
            window=window,
            min_periods=window
        ).mean()

        df[f"price_to_sma{window}"] = (
            close /
            sma_values[window].replace(0, np.nan)
        ) - 1

    df["sma20_to_sma50"] = (
        sma_values[20] /
        sma_values[50].replace(0, np.nan)
    ) - 1

    df["sma50_to_sma100"] = (
        sma_values[50] /
        sma_values[100].replace(0, np.nan)
    ) - 1

    # -----------------------------------------------------
    # 3. EMA
    # -----------------------------------------------------

    ema_values = {}

    for window in [10, 20, 50, 100]:

        ema_values[window] = close.ewm(
            span=window,
            adjust=False
        ).mean()

        df[f"price_to_ema{window}"] = (
            close /
            ema_values[window].replace(0, np.nan)
        ) - 1

    df["ema_ratio"] = (
        ema_values[20] /
        ema_values[50].replace(0, np.nan)
    ) - 1

    df["ema50_to_ema100"] = (
        ema_values[50] /
        ema_values[100].replace(0, np.nan)
    ) - 1

    # -----------------------------------------------------
    # 4. DRAWDOWN
    # -----------------------------------------------------

    for window in [20, 50, 100]:

        rolling_high = close.rolling(
            window=window,
            min_periods=window
        ).max()

        df[f"drawdown_{window}"] = (
            close /
            rolling_high.replace(0, np.nan)
        ) - 1

    # -----------------------------------------------------
    # 5. INTRADAY FEATURES
    # -----------------------------------------------------

    previous_close = close.shift(1)

    df["overnight_gap"] = (
        open_price /
        previous_close.replace(0, np.nan)
    ) - 1

    df["intraday_range"] = (
        (high - low) /
        close.replace(0, np.nan)
    )

    daily_range = (high - low).replace(
        0,
        np.nan
    )

    df["close_location_value"] = (
        (close - low) / daily_range
    )

    df["candle_body_percentage"] = (
        (close - open_price) /
        open_price.replace(0, np.nan)
    )

    # -----------------------------------------------------
    # 6. RSI
    # -----------------------------------------------------

    price_change = close.diff()

    gains = price_change.clip(lower=0)
    losses = -price_change.clip(upper=0)

    average_gain = gains.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    average_loss = losses.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    relative_strength = (
        average_gain /
        average_loss.replace(0, np.nan)
    )

    df["rsi_14"] = (
        100 - (100 / (1 + relative_strength))
    )

    df.loc[
        (average_loss == 0) & (average_gain > 0),
        "rsi_14"
    ] = 100

    df.loc[
        (average_loss == 0) & (average_gain == 0),
        "rsi_14"
    ] = 50

    df["rsi_change_5"] = df["rsi_14"].diff(5)

    # -----------------------------------------------------
    # 7. MACD
    # -----------------------------------------------------

    ema_12 = close.ewm(
        span=12,
        adjust=False
    ).mean()

    ema_26 = close.ewm(
        span=26,
        adjust=False
    ).mean()

    macd = ema_12 - ema_26

    macd_signal = macd.ewm(
        span=9,
        adjust=False
    ).mean()

    df["macd_percentage"] = (
        macd / close.replace(0, np.nan)
    )

    df["macd_signal_percentage"] = (
        macd_signal / close.replace(0, np.nan)
    )

    df["macd_histogram_percentage"] = (
        (macd - macd_signal) /
        close.replace(0, np.nan)
    )

    # -----------------------------------------------------
    # 8. BOLLINGER BANDS
    # -----------------------------------------------------

    bollinger_middle = close.rolling(
        window=20,
        min_periods=20
    ).mean()

    bollinger_std = close.rolling(
        window=20,
        min_periods=20
    ).std()

    bollinger_upper = (
        bollinger_middle + 2 * bollinger_std
    )

    bollinger_lower = (
        bollinger_middle - 2 * bollinger_std
    )

    bollinger_range = (
        bollinger_upper - bollinger_lower
    ).replace(0, np.nan)

    df["bollinger_percent_b"] = (
        (close - bollinger_lower) /
        bollinger_range
    )

    df["bollinger_width"] = (
        bollinger_range /
        bollinger_middle.replace(0, np.nan)
    )

    # -----------------------------------------------------
    # 9. ATR
    # -----------------------------------------------------

    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs()
        ],
        axis=1
    ).max(axis=1)

    atr_14 = true_range.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    df["atr_percentage"] = (
        atr_14 / close.replace(0, np.nan)
    )

    # -----------------------------------------------------
    # 10. HISTORICAL VOLATILITY
    # -----------------------------------------------------

    daily_return = df["daily_return"]

    for window in [5, 10, 20, 60]:

        df[f"volatility_{window}"] = (
            daily_return.rolling(
                window=window,
                min_periods=window
            ).std()
        )

    downside_returns = daily_return.clip(
        upper=0
    )

    df["downside_volatility_20"] = (
        downside_returns.rolling(
            window=20,
            min_periods=20
        ).std()
    )

    df["downside_volatility_60"] = (
        downside_returns.rolling(
            window=60,
            min_periods=60
        ).std()
    )

    # -----------------------------------------------------
    # 11. VOLUME
    # -----------------------------------------------------

    df["volume_change"] = volume.pct_change(
        fill_method=None
    )

    df["volume_change_5"] = volume.pct_change(
        5,
        fill_method=None
    )

    average_volume_20 = volume.rolling(
        window=20,
        min_periods=20
    ).mean()

    average_volume_50 = volume.rolling(
        window=50,
        min_periods=50
    ).mean()

    df["relative_volume_20"] = (
        volume /
        average_volume_20.replace(0, np.nan)
    )

    df["relative_volume_50"] = (
        volume /
        average_volume_50.replace(0, np.nan)
    )

    df["volume_volatility_20"] = (
        volume.pct_change(fill_method=None)
        .rolling(
            window=20,
            min_periods=20
        )
        .std()
    )

    # -----------------------------------------------------
    # 12. MARKET FEATURES
    # -----------------------------------------------------

    ticker = str(
        stock_data.get("ticker", "")
    ).upper()

    is_indian_stock = (
        ticker.endswith(".NS") or
        ticker.endswith(".BO")
    )

    market_columns = [
        "market_return",
        "market_return_5d",
        "market_return_21d",
        "market_return_63d",
        "market_volatility_20",
        "market_volatility_60",
        "market_trend",
        "relative_strength_5d",
        "relative_strength_21d",
        "relative_strength_63d"
    ]

    if is_indian_stock:

        print(
            "Downloading NIFTY 50 historical data..."
        )

        try:

            nifty_data = collect_stock_data(
                ticker="^NSEI",
                market="NSI",
                period="5y"
            )

            if not isinstance(nifty_data, dict):

                raise ValueError(
                    "Invalid NIFTY 50 response."
                )

            nifty_df = clean_historical_data(
                nifty_data.get(
                    "historical_data",
                    []
                ),
                ["date", "close"],
                "NIFTY 50"
            )

            if len(nifty_df) < 100:

                raise ValueError(
                    "Insufficient NIFTY 50 historical data."
                )

            nifty_close = nifty_df["close"]

            nifty_df["market_return"] = (
                nifty_close.pct_change(
                    fill_method=None
                )
            )

            for window in [5, 21, 63]:

                nifty_df[
                    f"market_return_{window}d"
                ] = nifty_close.pct_change(
                    window,
                    fill_method=None
                )

            for window in [20, 60]:

                nifty_df[
                    f"market_volatility_{window}"
                ] = (
                    nifty_df["market_return"].rolling(
                        window=window,
                        min_periods=window
                    ).std()
                )

            nifty_sma_50 = nifty_close.rolling(
                window=50,
                min_periods=50
            ).mean()

            nifty_df["market_trend"] = (
                nifty_close /
                nifty_sma_50.replace(0, np.nan)
            ) - 1

            nifty_features = nifty_df[
                [
                    "date",
                    "market_return",
                    "market_return_5d",
                    "market_return_21d",
                    "market_return_63d",
                    "market_volatility_20",
                    "market_volatility_60",
                    "market_trend"
                ]
            ].copy()

            df = df.merge(
                nifty_features,
                on="date",
                how="left",
                validate="one_to_one"
            )

            df["relative_strength_5d"] = (
                df["return_lag_5"] -
                df["market_return_5d"]
            )

            df["relative_strength_21d"] = (
                df["return_lag_21"] -
                df["market_return_21d"]
            )

            df["relative_strength_63d"] = (
                df["return_lag_63"] -
                df["market_return_63d"]
            )

            if df["market_return"].notna().sum() < 100:

                raise ValueError(
                    "Too few matched NIFTY 50 trading dates."
                )

        except Exception as error:

            raise ValueError(
                "Unable to prepare NIFTY 50 market features: "
                f"{error}"
            ) from error

    else:

        for column in market_columns:
            df[column] = np.nan

    # -----------------------------------------------------
    # 13. PRIMARY 21-SESSION TARGET
    # -----------------------------------------------------

    df["future_return_21d"] = (
        df["close"].shift(-FORECAST_HORIZON) /
        df["close"]
    ) - 1

    # -----------------------------------------------------
    # 14. FINAL CLEANING
    # -----------------------------------------------------

    df = df.replace(
        [np.inf, -np.inf],
        np.nan
    )

    return df


# =========================================================
# CREATE MODELS
# =========================================================

def create_prediction_models():

    random_forest = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="median",
                keep_empty_features=True
            )
        ),
        (
            "model",
            RandomForestRegressor(
                n_estimators=300,
                max_depth=8,
                min_samples_split=15,
                min_samples_leaf=8,
                max_features=0.7,
                random_state=42,
                n_jobs=-1
            )
        )
    ])

    gradient_boosting = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="median",
                keep_empty_features=True
            )
        ),
        (
            "model",
            HistGradientBoostingRegressor(
                max_iter=200,
                learning_rate=0.03,
                max_leaf_nodes=15,
                min_samples_leaf=20,
                l2_regularization=2.0,
                random_state=42
            )
        )
    ])

    return {
        "Random Forest": random_forest,
        "HistGradientBoosting": gradient_boosting
    }


def create_prediction_model():
    """
    Backward-compatible helper.
    """

    return create_prediction_models()["Random Forest"]


# =========================================================
# METRICS
# =========================================================

def calculate_prediction_metrics(
    actual,
    predicted
):

    actual = np.asarray(
        actual,
        dtype=float
    )

    predicted = np.asarray(
        predicted,
        dtype=float
    )

    if (
        len(actual) == 0
        or len(actual) != len(predicted)
    ):

        raise ValueError(
            "Actual and predicted arrays must have equal "
            "non-zero lengths."
        )

    if not np.isfinite(actual).all():

        raise ValueError(
            "Actual values contain invalid numbers."
        )

    if not np.isfinite(predicted).all():

        raise ValueError(
            "Predictions contain invalid numbers."
        )

    mae = mean_absolute_error(
        actual,
        predicted
    )

    rmse = np.sqrt(
        mean_squared_error(
            actual,
            predicted
        )
    )

    if np.allclose(predicted, 0):

        directional_accuracy = None

    else:

        directional_accuracy = float(
            np.mean(
                np.sign(predicted) == np.sign(actual)
            ) * 100
        )

    return {
        "mae": float(mae),
        "rmse": float(rmse),
        "directional_accuracy": directional_accuracy
    }


# =========================================================
# WALK-FORWARD VALIDATION
# =========================================================

def _run_walk_forward_validation(
    model_data,
    feature_columns,
    model_templates
):
    """
    Blocked chronological validation.

    Training observations are separated from each
    validation block by the forecast horizon to prevent
    forward-return labels from overlapping the block.
    """

    X = model_data[feature_columns]

    y = model_data[
        "future_return_21d"
    ].astype(float)

    first_test_index = max(
        int(len(model_data) * MODEL_SELECTION_RATIO),
        MINIMUM_TRAINING_RECORDS + FORECAST_HORIZON
    )

    block_starts = range(
        first_test_index,
        len(model_data),
        BLOCK_STEP_SIZE
    )

    predictions = {
        name: []
        for name in model_templates
    }

    baselines = {
        "Zero Return": [],
        "Historical Average": [],
        "Momentum": []
    }

    actual_values = []
    validation_dates = []
    block_sizes = []
    training_sizes = []

    for block_number, block_start in enumerate(
        block_starts,
        start=1
    ):

        train_end = (
            block_start - FORECAST_HORIZON
        )

        if train_end < MINIMUM_TRAINING_RECORDS:
            continue

        test_end = min(
            block_start + TEST_BLOCK_SIZE,
            len(model_data)
        )

        test_indices = np.arange(
            block_start,
            test_end
        )

        if len(test_indices) == 0:
            continue

        X_train = X.iloc[:train_end]
        y_train = y.iloc[:train_end]

        X_test = X.iloc[test_indices]
        y_test = y.iloc[test_indices]

        if len(X_train) < MINIMUM_TRAINING_RECORDS:
            continue

        training_sizes.append(
            len(X_train)
        )

        block_sizes.append(
            len(test_indices)
        )

        # -------------------------------------------------
        # BASELINE 1: ZERO RETURN
        # -------------------------------------------------

        baselines["Zero Return"].extend(
            np.zeros(
                len(test_indices)
            ).tolist()
        )

        # -------------------------------------------------
        # BASELINE 2: HISTORICAL AVERAGE
        # -------------------------------------------------

        historical_average = float(
            y_train.mean()
        )

        baselines["Historical Average"].extend(
            np.full(
                len(test_indices),
                historical_average
            ).tolist()
        )

        # -------------------------------------------------
        # BASELINE 3: MOMENTUM
        # -------------------------------------------------

        momentum = model_data.iloc[
            test_indices
        ]["return_lag_21"].to_numpy(
            dtype=float
        )

        momentum = np.nan_to_num(
            momentum,
            nan=0.0,
            posinf=0.0,
            neginf=0.0
        )

        baselines["Momentum"].extend(
            momentum.tolist()
        )

        # -------------------------------------------------
        # MACHINE LEARNING MODELS
        # -------------------------------------------------

        for model_name, template in model_templates.items():

            model = clone(template)

            model.fit(
                X_train,
                y_train
            )

            predicted = np.asarray(
                model.predict(X_test),
                dtype=float
            )

            if not np.isfinite(predicted).all():

                raise ValueError(
                    f"{model_name} generated invalid predictions "
                    f"in validation block {block_number}."
                )

            predictions[model_name].extend(
                predicted.tolist()
            )

        actual_values.extend(
            y_test.to_numpy(
                dtype=float
            ).tolist()
        )

        validation_dates.extend(
            model_data.iloc[
                test_indices
            ]["date"].dt.strftime(
                "%Y-%m-%d"
            ).tolist()
        )

    if len(actual_values) < 5:

        raise ValueError(
            "Insufficient walk-forward validation observations."
        )

    actual_array = np.asarray(
        actual_values,
        dtype=float
    )

    all_predictions = {
        **predictions,
        **baselines
    }

    for name, values in all_predictions.items():

        if len(values) != len(actual_array):

            raise ValueError(
                f"Prediction count mismatch for {name}."
            )

    model_metrics = {
        name: calculate_prediction_metrics(
            actual_array,
            values
        )
        for name, values in predictions.items()
    }

    baseline_metrics = {
        name: calculate_prediction_metrics(
            actual_array,
            values
        )
        for name, values in baselines.items()
    }

    return {
        "actual_values": actual_array,
        "model_predictions": predictions,
        "baseline_predictions": baselines,
        "model_comparison": model_metrics,
        "baseline_comparison": baseline_metrics,
        "validation_dates": validation_dates,
        "validation_block_sizes": block_sizes,
        "training_sizes": training_sizes
    }


# =========================================================
# MODEL EVALUATION
# =========================================================

def evaluate_prediction_model(
    df,
    feature_columns
):
    """
    Select a model on the development period.

    Evaluate the selected model on a later chronological
    holdout period.
    """

    model_data = df.dropna(
        subset=[
            "future_return_21d",
            "date"
        ]
    ).copy()

    model_data = (
        model_data.replace(
            [np.inf, -np.inf],
            np.nan
        )
        .sort_values("date")
        .reset_index(drop=True)
    )

    if len(model_data) < MINIMUM_RECORDS:

        raise ValueError(
            "Not enough usable records for model evaluation. "
            f"Required: {MINIMUM_RECORDS}; "
            f"available: {len(model_data)}."
        )

    missing_features = [
        column
        for column in feature_columns
        if column not in model_data.columns
    ]

    if missing_features:

        raise ValueError(
            f"Missing prediction features: {missing_features}"
        )

    if model_data[feature_columns].isna().all(axis=1).all():

        raise ValueError(
            "All prediction feature rows are empty."
        )

    if not np.isfinite(
        model_data["future_return_21d"].to_numpy(
            dtype=float
        )
    ).all():

        raise ValueError(
            "Future return target contains invalid values."
        )

    model_templates = create_prediction_models()

    # -----------------------------------------------------
    # 1. CHRONOLOGICAL SPLIT
    # -----------------------------------------------------

    final_test_start = int(
        len(model_data) * (1 - FINAL_TEST_RATIO)
    )

    development_data = model_data.iloc[
        :final_test_start
    ].copy()

    final_test_data = model_data.iloc[
        final_test_start:
    ].copy()

    if len(development_data) < MINIMUM_RECORDS:

        raise ValueError(
            "Insufficient development data after final "
            "holdout split."
        )

    if len(final_test_data) < 30:

        raise ValueError(
            "Insufficient final chronological holdout data."
        )

    # -----------------------------------------------------
    # 2. MODEL SELECTION
    # -----------------------------------------------------

    development_results = _run_walk_forward_validation(
        development_data,
        feature_columns,
        model_templates
    )

    selected_model_name = min(
        development_results["model_comparison"],
        key=lambda name: development_results[
            "model_comparison"
        ][name]["mae"]
    )

    # -----------------------------------------------------
    # 3. FINAL CHRONOLOGICAL HOLDOUT
    # -----------------------------------------------------

    final_train_end = (
        len(development_data) - FORECAST_HORIZON
    )

    if final_train_end < MINIMUM_TRAINING_RECORDS:

        raise ValueError(
            "Insufficient training data for final holdout."
        )

    X_train = development_data[
        feature_columns
    ].iloc[:final_train_end]

    y_train = development_data[
        "future_return_21d"
    ].iloc[:final_train_end]

    X_test = final_test_data[
        feature_columns
    ]

    y_test = final_test_data[
        "future_return_21d"
    ].to_numpy(dtype=float)

    selected_model = clone(
        model_templates[selected_model_name]
    )

    selected_model.fit(
        X_train,
        y_train
    )

    final_predictions = np.asarray(
        selected_model.predict(X_test),
        dtype=float
    )

    if not np.isfinite(final_predictions).all():

        raise ValueError(
            "Selected model generated invalid holdout predictions."
        )

    # -----------------------------------------------------
    # 4. FINAL HOLDOUT BASELINES
    # -----------------------------------------------------

    zero_predictions = np.zeros(
        len(final_test_data),
        dtype=float
    )

    historical_average = float(
        y_train.mean()
    )

    historical_average_predictions = np.full(
        len(final_test_data),
        historical_average,
        dtype=float
    )

    momentum_predictions = final_test_data[
        "return_lag_21"
    ].to_numpy(dtype=float)

    momentum_predictions = np.nan_to_num(
        momentum_predictions,
        nan=0.0,
        posinf=0.0,
        neginf=0.0
    )

    final_baseline_predictions = {
        "Zero Return": zero_predictions,
        "Historical Average": historical_average_predictions,
        "Momentum": momentum_predictions
    }

    # -----------------------------------------------------
    # 5. FINAL METRICS
    # -----------------------------------------------------

    final_model_metrics = calculate_prediction_metrics(
        y_test,
        final_predictions
    )

    final_baseline_comparison = {
        name: calculate_prediction_metrics(
            y_test,
            values
        )
        for name, values in final_baseline_predictions.items()
    }

    best_baseline_name = min(
        final_baseline_comparison,
        key=lambda name: final_baseline_comparison[
            name
        ]["mae"]
    )

    best_baseline_metrics = (
        final_baseline_comparison[
            best_baseline_name
        ]
    )

    model_beats_all_baselines = all(
        final_model_metrics["mae"] < metrics["mae"]
        and final_model_metrics["rmse"] < metrics["rmse"]
        for metrics in final_baseline_comparison.values()
    )

    # -----------------------------------------------------
    # 6. DEVELOPMENT METRICS
    # -----------------------------------------------------

    development_model_comparison = (
        development_results["model_comparison"]
    )

    development_baseline_comparison = (
        development_results["baseline_comparison"]
    )

    # -----------------------------------------------------
    # 7. PRODUCTION MODEL REFIT
    # -----------------------------------------------------

    production_model = clone(
        model_templates[selected_model_name]
    )

    production_model.fit(
        model_data[feature_columns],
        model_data["future_return_21d"]
    )

    # -----------------------------------------------------
    # 8. HOLDOUT RESIDUALS
    # -----------------------------------------------------

    residuals = (
        y_test - final_predictions
    )

    absolute_errors = np.abs(
        residuals
    )

    return {
        "model": production_model,

        "selected_model": selected_model_name,

        "metrics": final_model_metrics,

        "baseline": {
            "name": best_baseline_name,
            "mae": best_baseline_metrics["mae"],
            "rmse": best_baseline_metrics["rmse"],
            "directional_accuracy": (
                best_baseline_metrics[
                    "directional_accuracy"
                ]
            )
        },

        "baseline_comparison": final_baseline_comparison,

        "model_beats_baseline": bool(
            model_beats_all_baselines
        ),

        "model_comparison": {
            selected_model_name: final_model_metrics
        },

        "development_model_comparison": (
            development_model_comparison
        ),

        "development_baseline_comparison": (
            development_baseline_comparison
        ),

        "training_samples": int(len(X_train)),

        "development_samples": int(
            len(development_data)
        ),

        "test_samples": int(
            len(final_test_data)
        ),

        "validation_folds": int(
            len(
                development_results[
                    "validation_block_sizes"
                ]
            )
        ),

        "validation_block_size": TEST_BLOCK_SIZE,

        "validation_block_step": BLOCK_STEP_SIZE,

        "validation_block_sizes": (
            development_results[
                "validation_block_sizes"
            ]
        ),

        "minimum_validation_training_samples": int(
            min(
                development_results["training_sizes"]
            )
        ),

        "maximum_validation_training_samples": int(
            max(
                development_results["training_sizes"]
            )
        ),

        "validation_dates": (
            development_results["validation_dates"]
        ),

        "final_test_dates": (
            final_test_data["date"]
            .dt.strftime("%Y-%m-%d")
            .tolist()
        ),

        "out_of_fold_residuals": residuals.tolist(),

        "absolute_errors": absolute_errors.tolist(),

        "actual_values": y_test.tolist(),

        "out_of_fold_predictions": (
            final_predictions.tolist()
        ),

        "validation_note": (
            "Model selection used only the development period. "
            "Final performance was measured on a later chronological "
            "holdout period. A 21-observation gap separates training "
            "labels from the holdout. Consecutive observations in "
            "the holdout have overlapping forward-return targets, "
            "so they are not statistically independent."
        )
    }


# =========================================================
# HISTORICAL VOLATILITY CHART DATA
# =========================================================


# =========================================================
# HISTORICAL VOLATILITY CHART DATA
# =========================================================

def prepare_historical_volatility_data(df):
    """
    Prepare annualized historical volatility values
    for the frontend.

    Original feature calculations remain unchanged.
    Annualization is applied only to chart output.
    """

    volatility_columns = [
        "date",
        "volatility_20",
        "volatility_60"
    ]

    volatility_df = df[
        volatility_columns
    ].copy()

    volatility_df["date"] = pd.to_datetime(
        volatility_df["date"],
        errors="coerce"
    )

    for column in ["volatility_20", "volatility_60"]:
        volatility_df[column] = pd.to_numeric(
            volatility_df[column],
            errors="coerce"
        )

    volatility_df = volatility_df.dropna(
        subset=["date"]
    )

    volatility_df = volatility_df.dropna(
        subset=["volatility_20", "volatility_60"],
        how="all"
    )

    volatility_df = (
        volatility_df
        .sort_values("date")
        .reset_index(drop=True)
    )

    historical_volatility_data = []

    annualization_factor = np.sqrt(252)

    for _, row in volatility_df.iterrows():

        volatility_20 = (
            round(
                float(row["volatility_20"])
                * annualization_factor
                * 100,
                3
            )
            if pd.notna(row["volatility_20"])
            else None
        )

        volatility_60 = (
            round(
                float(row["volatility_60"])
                * annualization_factor
                * 100,
                3
            )
            if pd.notna(row["volatility_60"])
            else None
        )

        historical_volatility_data.append({
            "date": row["date"].strftime("%Y-%m-%d"),
            "volatility_20": volatility_20,
            "volatility_60": volatility_60
        })

    return historical_volatility_data

# =========================================================
# HISTORICAL PRICE CHART DATA
# =========================================================

def prepare_historical_price_data(df):
    """
    Prepare historical prices for the frontend price chart.
    """

    historical_chart_data = []

    price_df = df[
        ["date", "close"]
    ].copy()

    price_df["date"] = pd.to_datetime(
        price_df["date"],
        errors="coerce"
    )

    price_df["close"] = pd.to_numeric(
        price_df["close"],
        errors="coerce"
    )

    price_df = price_df.dropna(
        subset=["date", "close"]
    )

    price_df = price_df[
        price_df["close"] > 0
    ]

    price_df = (
        price_df
        .sort_values("date")
        .reset_index(drop=True)
    )

    for _, row in price_df.iterrows():

        historical_chart_data.append({
            "date": row["date"].strftime("%Y-%m-%d"),
            "actual_price": round(
                float(row["close"]),
                2
            )
        })

    return historical_chart_data


# =========================================================
# GENERATE 100-SESSION FORECAST PATH
# =========================================================

def generate_future_forecast_path(
    df,
    feature_columns,
    current_price,
    horizon=FORECAST_PATH_HORIZON
):
    """
    Generate a model-based cumulative-return forecast
    for every horizon from 1 to 100 trading sessions.

    A single multi-output Random Forest model predicts
    all horizons simultaneously.

    Every predicted price is calculated relative to
    the same current market price.

    This is NOT a recursive daily price simulation.
    """

    if horizon < 1:

        raise ValueError(
            "Forecast horizon must be at least 1."
        )

    if (
        not np.isfinite(current_price)
        or current_price <= 0
    ):

        raise ValueError(
            "Current price must be a valid positive number."
        )

    missing_features = [
        column
        for column in feature_columns
        if column not in df.columns
    ]

    if missing_features:

        raise ValueError(
            f"Missing forecast features: {missing_features}"
        )

    if "close" not in df.columns or "date" not in df.columns:

        raise ValueError(
            "Forecast data must contain date and close columns."
        )

    # -----------------------------------------------------
    # 1. BUILD MULTI-OUTPUT TARGETS
    # -----------------------------------------------------

    forecast_df = df.copy()

    target_columns = []

    for session in range(1, horizon + 1):

        target_column = (
            f"_future_return_{session}d"
        )

        forecast_df[target_column] = (
            forecast_df["close"].shift(-session) /
            forecast_df["close"]
        ) - 1

        target_columns.append(
            target_column
        )

    # -----------------------------------------------------
    # 2. CLEAN TRAINING DATA
    # -----------------------------------------------------

    forecast_df = forecast_df.replace(
        [np.inf, -np.inf],
        np.nan
    )

    forecast_training_data = forecast_df.dropna(
        subset=target_columns
    ).copy()

    if len(forecast_training_data) < MINIMUM_TRAINING_RECORDS:

        raise ValueError(
            "Insufficient historical records for the "
            f"{horizon}-session forecast path. "
            f"Available: {len(forecast_training_data)}."
        )

    X_train = forecast_training_data[
        feature_columns
    ]

    y_train = forecast_training_data[
        target_columns
    ].astype(float)

    if not np.isfinite(
        y_train.to_numpy(dtype=float)
    ).all():

        raise ValueError(
            "Forecast training targets contain invalid values."
        )

    # -----------------------------------------------------
    # 3. LATEST FEATURE ROW
    # -----------------------------------------------------

    latest_features = df.iloc[
        [-1]
    ][feature_columns]

    if latest_features.empty:

        raise ValueError(
            "Latest feature row is unavailable."
        )

    if latest_features.notna().sum(axis=1).iloc[0] < 5:

        raise ValueError(
            "Too few usable features for future forecasting."
        )

    # -----------------------------------------------------
    # 4. MULTI-OUTPUT RANDOM FOREST
    # -----------------------------------------------------

    # RandomForestRegressor supports multi-output regression
    # natively, so this requires only one model fit.

    forecast_model = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="median",
                keep_empty_features=True
            )
        ),
        (
            "model",
            RandomForestRegressor(
                n_estimators=300,
                max_depth=8,
                min_samples_split=15,
                min_samples_leaf=8,
                max_features=0.7,
                random_state=42,
                n_jobs=-1
            )
        )
    ])

    forecast_model.fit(
        X_train,
        y_train
    )

    # -----------------------------------------------------
    # 5. PREDICT ALL HORIZONS
    # -----------------------------------------------------

    predicted_returns = np.asarray(
        forecast_model.predict(
            latest_features
        ),
        dtype=float
    ).reshape(-1)

    if len(predicted_returns) != horizon:

        raise ValueError(
            "Forecast model returned an unexpected "
            "number of horizon predictions."
        )

    if not np.isfinite(predicted_returns).all():

        raise ValueError(
            "Forecast model generated invalid predictions."
        )

    predicted_returns = np.clip(
        predicted_returns,
        -MAXIMUM_PREDICTED_RETURN,
        MAXIMUM_PREDICTED_RETURN
    )

    # -----------------------------------------------------
    # 6. GENERATE FUTURE DATES
    # -----------------------------------------------------

    latest_date = pd.to_datetime(
        df["date"].iloc[-1]
    )

    future_dates = pd.bdate_range(
        start=latest_date + pd.offsets.BDay(1),
        periods=horizon
    )

    # Note:
    # Business days exclude weekends but do not automatically
    # exclude NSE, BSE, or other exchange holidays.

    # -----------------------------------------------------
    # 7. CREATE FORECAST RECORDS
    # -----------------------------------------------------

    future_predictions = []

    for index, predicted_return in enumerate(
        predicted_returns
    ):

        session = index + 1

        predicted_future_price = (
            current_price *
            (1 + float(predicted_return))
        )

        future_predictions.append({
            "session": session,

            "date": future_dates[index].strftime(
                "%Y-%m-%d"
            ),

            "predicted_return_percentage": round(
                float(predicted_return) * 100,
                4
            ),

            "predicted_price": round(
                float(predicted_future_price),
                2
            )
        })

    return future_predictions


# =========================================================
# GENERATE STOCK PREDICTION
# =========================================================

def generate_stock_prediction(stock_data: dict):
    """
    Generate:

    1. Existing 21-session prediction
    2. 100-session model-based forecast path
    3. Historical price chart data
    4. Historical volatility chart data
    5. Backtesting and reliability metrics

    This is an experimental forecasting system.
    """

    # -----------------------------------------------------
    # 1. PREPARE FEATURES
    # -----------------------------------------------------

    df = prepare_prediction_data(
        stock_data
    )

    feature_columns = get_feature_columns()

    # -----------------------------------------------------
    # 2. EVALUATE EXISTING 21-SESSION MODEL
    # -----------------------------------------------------

    evaluation = evaluate_prediction_model(
        df,
        feature_columns
    )

    model = evaluation["model"]

    # -----------------------------------------------------
    # 3. LATEST FEATURE ROW
    # -----------------------------------------------------

    latest_features = df.iloc[
        [-1]
    ][feature_columns]

    if latest_features.empty:

        raise ValueError(
            "No latest feature row is available."
        )

    usable_feature_count = int(
        latest_features.notna().sum(axis=1).iloc[0]
    )

    if usable_feature_count < 5:

        raise ValueError(
            "Too few usable features are available "
            "for prediction."
        )

    # -----------------------------------------------------
    # 4. GENERATE EXISTING 21-SESSION PREDICTION
    # -----------------------------------------------------

    predicted_return = float(
        model.predict(
            latest_features
        )[0]
    )

    if not np.isfinite(predicted_return):

        raise ValueError(
            "The model returned an invalid forecast."
        )

    predicted_return = float(
        np.clip(
            predicted_return,
            -MAXIMUM_PREDICTED_RETURN,
            MAXIMUM_PREDICTED_RETURN
        )
    )

    # -----------------------------------------------------
    # 5. CURRENT PRICE
    # -----------------------------------------------------

    current_price = float(
        stock_data.get(
            "current_price",
            np.nan
        )
    )

    if (
        not np.isfinite(current_price)
        or current_price <= 0
    ):

        raise ValueError(
            "Current stock price must be a valid positive number."
        )

    predicted_price = (
        current_price * (1 + predicted_return)
    )

    # -----------------------------------------------------
    # 6. HISTORICAL HOLDOUT ERROR RANGE
    # -----------------------------------------------------

    absolute_errors = np.asarray(
        evaluation["absolute_errors"],
        dtype=float
    )

    if len(absolute_errors) < 5:

        raise ValueError(
            "Not enough final holdout errors "
            "to estimate uncertainty."
        )

    uncertainty = float(
        np.quantile(
            absolute_errors,
            0.90
        )
    )

    uncertainty = min(
        uncertainty,
        MAXIMUM_PREDICTED_RETURN
    )

    lower_return = max(
        predicted_return - uncertainty,
        -MAXIMUM_PREDICTED_RETURN
    )

    upper_return = min(
        predicted_return + uncertainty,
        MAXIMUM_PREDICTED_RETURN
    )

    lower_price = (
        current_price * (1 + lower_return)
    )

    upper_price = (
        current_price * (1 + upper_return)
    )

    # -----------------------------------------------------
    # 7. FORECAST DIRECTION
    # -----------------------------------------------------

    if predicted_return >= 0.01:

        forecast_direction = "Bullish"

    elif predicted_return <= -0.01:

        forecast_direction = "Bearish"

    else:

        forecast_direction = "Neutral"

    # -----------------------------------------------------
    # 8. RELIABILITY
    # -----------------------------------------------------

    model_beats_baseline = evaluation[
        "model_beats_baseline"
    ]

    if model_beats_baseline:

        reliability_status = (
            "The selected machine-learning model outperformed "
            "all three baselines on both MAE and RMSE during the "
            "final chronological holdout. This does not guarantee "
            "future accuracy."
        )

    else:

        reliability_status = (
            "The selected machine-learning model did not "
            "outperform every baseline on both MAE and RMSE "
            "during the final chronological holdout. Forecast "
            "reliability is limited."
        )

    # -----------------------------------------------------
    # 9. BACKTESTING REPORT
    # -----------------------------------------------------

    selected_metrics = evaluation["metrics"]

    baseline_metrics = evaluation["baseline"]

    directional_accuracy = (
        selected_metrics["directional_accuracy"]
    )

    backtesting = {
        "mae": float(
            selected_metrics["mae"]
        ),

        "rmse": float(
            selected_metrics["rmse"]
        ),

        "directional_accuracy_percentage": (
            float(directional_accuracy)
            if directional_accuracy is not None
            else None
        ),

        "baseline_name": baseline_metrics["name"],

        "baseline_mae": float(
            baseline_metrics["mae"]
        ),

        "baseline_rmse": float(
            baseline_metrics["rmse"]
        ),

        "baseline_directional_accuracy_percentage": (
            baseline_metrics["directional_accuracy"]
        ),

        "training_samples": evaluation["training_samples"],

        "development_samples": evaluation["development_samples"],

        "test_samples": evaluation["test_samples"],

        "validation_folds": evaluation["validation_folds"],

        "validation_block_size": (
            evaluation["validation_block_size"]
        ),

        "validation_block_step": (
            evaluation["validation_block_step"]
        ),

        "validation_block_sizes": (
            evaluation["validation_block_sizes"]
        ),

        "minimum_validation_training_samples": (
            evaluation[
                "minimum_validation_training_samples"
            ]
        ),

        "maximum_validation_training_samples": (
            evaluation[
                "maximum_validation_training_samples"
            ]
        ),

        "validation_dates": evaluation["validation_dates"],

        "final_test_dates": evaluation["final_test_dates"],

        "validation_note": evaluation["validation_note"]
    }

    # -----------------------------------------------------
    # 10. HISTORICAL CHART DATA
    # -----------------------------------------------------

    historical_volatility_data = (
        prepare_historical_volatility_data(df)
    )

    historical_chart_data = (
        prepare_historical_price_data(df)
    )

    # -----------------------------------------------------
    # 11. GENERATE 100-SESSION FORECAST PATH
    # -----------------------------------------------------

    future_predictions = generate_future_forecast_path(
        df=df,
        feature_columns=feature_columns,
        current_price=current_price,
        horizon=FORECAST_PATH_HORIZON
    )

    # -----------------------------------------------------
    # 12. FINAL REPORT
    # -----------------------------------------------------

    return {
        "ticker": stock_data.get("ticker"),

        "company_name": stock_data.get("company_name"),

        "currency": stock_data.get("currency"),

        "current_price": round(
            current_price,
            2
        ),

        # Existing prediction horizon
        "forecast_horizon_trading_days": FORECAST_HORIZON,

        # New chart forecast horizon
        "forecast_path_horizon_trading_days": (
            FORECAST_PATH_HORIZON
        ),

        # Historical price chart
        "historical_chart_data": historical_chart_data,

        # Historical volatility chart
        "historical_volatility_data": historical_volatility_data,

        # New 100-session future chart data
        "future_predictions": future_predictions,

        # Existing 21-session prediction
        "predicted_return_percentage": round(
            predicted_return * 100,
            2
        ),

        "predicted_price": round(
            predicted_price,
            2
        ),

        "estimated_lower_price": round(
            lower_price,
            2
        ),

        "estimated_upper_price": round(
            upper_price,
            2
        ),

        "forecast_direction": forecast_direction,

        "selected_model": evaluation["selected_model"],

        "model_beats_baseline": model_beats_baseline,

        "reliability_status": reliability_status,

        "backtesting": backtesting,

        "model_comparison": (
            evaluation["model_comparison"]
        ),

        "development_model_comparison": (
            evaluation["development_model_comparison"]
        ),

        "baseline_comparison": (
            evaluation["baseline_comparison"]
        ),

        "development_baseline_comparison": (
            evaluation["development_baseline_comparison"]
        ),

        "uncertainty": {
            "method": (
                "90th percentile of absolute errors on the "
                "final chronological holdout"
            ),

            "estimated_return_error_percentage": round(
                uncertainty * 100,
                2
            ),

            "interpretation": (
                "This is a historical holdout error estimate, "
                "not a calibrated confidence interval or guarantee. "
                "The holdout contains overlapping 21-session "
                "forward-return targets. This uncertainty estimate "
                "applies to the 21-session prediction and should "
                "not be interpreted as a 100-session forecast band."
            )
        },

        "forecast_path_method": (
            "A multi-output Random Forest estimates cumulative "
            "returns for each horizon from 1 to 100 sessions. "
            "Each predicted price is calculated relative to the "
            "same current market price. This is a model-based "
            "horizon curve, not a recursive daily simulation."
        ),

        "disclaimer": (
            "This forecast is generated using historical market "
            "data and experimental machine-learning models. "
            "It is not a guaranteed prediction, personalized "
            "investment recommendation, or assurance of future "
            "performance. Actual market prices may differ "
            "substantially from the estimated range."
        )
    }
