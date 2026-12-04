import logging
import math
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import BDay, CustomBusinessDay
from sklearn.ensemble import ExtraTreesRegressor

from app.routers.stocks import (
    check_exchange_mismatch,
    clean_int,
    clean_num,
    get_fast_info_val,
    provider_symbol,
)

logger = logging.getLogger(__name__)

# Empirical quantiles of 20-trading-day annualized volatility (%) across the 80,930-record
# historical training corpus (Global_Stock_Historical_Data_Cleaned.csv).
UNIVERSE_VOLATILITY_P50_ANNUALIZED = 27.83
UNIVERSE_VOLATILITY_P75_ANNUALIZED = 38.99
TRADING_DAYS_PER_YEAR = 252
MIN_ML_HISTORY_POINTS = 201  # SMA_200 requires 200 bars; Return_Lag_20 uses ret[-21] (22 bars)

SUPPORTED_PERIODS = {
    "1 Month": {"months": 1, "fetch_period": "2y"},
    "3 Months": {"months": 3, "fetch_period": "2y"},
    "6 Months": {"months": 6, "fetch_period": "2y"},
    "1 Year": {"years": 1, "fetch_period": "2y"},
    "5 Years": {"years": 5, "fetch_period": "max"},
    "Max": {"all": True, "fetch_period": "max"},
    "Maximum": {"all": True, "fetch_period": "max"},
}

EXPECTED_FEATURES = [
    "Return_Lag_1",
    "Return_Lag_2",
    "Return_Lag_3",
    "Return_Lag_5",
    "Return_Lag_10",
    "Return_Lag_20",
    "Momentum_5",
    "Volatility_5",
    "Momentum_10",
    "Volatility_10",
    "Momentum_20",
    "Volatility_20",
    "SMA_Ratio_20",
    "SMA_Ratio_50",
    "SMA_Ratio_200",
    "EMA_Ratio_12",
    "EMA_Ratio_26",
    "RSI_14",
    "MACD_Hist_Ratio",
]

STANDARD_DISCLAIMER = (
    "Predicted values are machine-learning estimates based on historical data and are not guaranteed "
    "future stock prices. Actual market prices may differ significantly. Technical indicators describe "
    "historical market conditions and should not be treated as guaranteed predictions or financial advice."
)


def _safe_float(val: Any, decimals: int = 4) -> float | None:
    if val is None:
        return None
    try:
        num = float(val)
        if math.isnan(num) or math.isinf(num):
            return None
        return round(num, decimals)
    except (TypeError, ValueError):
        return None


@dataclass
class CachedEntry:
    expires_at: float
    value: Any


class TechnicalAnalysisService:
    """Module 4 Technical Analysis Agent service handling market data, indicators, ML forecasting, and comparisons."""

    def __init__(self, bundle_path: str | None = None, dataset_path: str | None = None):
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        self.bundle_path = bundle_path or os.path.join(base_dir, "ml_models", "technical_analysis_bundle.pkl")
        self.dataset_path = dataset_path or os.path.join(base_dir, "data", "Global_Stock_Historical_Data_Cleaned.csv")

        self.model: ExtraTreesRegressor | None = None
        self.bundle_meta: dict[str, Any] = {}
        self.features: list[str] = list(EXPECTED_FEATURES)
        self.model_status: str = "uninitialized"
        self.model_error: str | None = None
        self._cache: dict[tuple, CachedEntry] = {}
        self._cache_ttl_seconds = 300  # 5-minute TTL to avoid redundant Yahoo requests without serving stale data
        self._cached_cv_summary: dict[str, Any] | None = None

        self._load_and_validate_model()

    # -------------------------------------------------------------------------
    # 1. Model Loading & Compatibility Validation
    # -------------------------------------------------------------------------
    def _load_and_validate_model(self) -> None:
        if not os.path.exists(self.bundle_path):
            self.model_status = "unavailable"
            self.model_error = f"Trained model bundle not found at '{self.bundle_path}'."
            logger.error(self.model_error)
            return

        try:
            bundle = joblib.load(self.bundle_path)
            if not isinstance(bundle, dict) or "model" not in bundle:
                self.model_status = "invalid"
                self.model_error = "Model bundle is malformed or missing 'model' entry."
                logger.error(self.model_error)
                return

            model = bundle["model"]
            if not isinstance(model, ExtraTreesRegressor):
                self.model_status = "incompatible"
                self.model_error = f"Expected ExtraTreesRegressor, found {type(model).__name__}."
                logger.error(self.model_error)
                return

            bundle_features = list(bundle.get("features") or [])
            if bundle_features != EXPECTED_FEATURES:
                self.model_status = "incompatible"
                self.model_error = f"Model feature order mismatch: expected {EXPECTED_FEATURES}, got {bundle_features}."
                logger.error(self.model_error)
                return

            model_features = list(getattr(model, "feature_names_in_", []))
            if model_features and model_features != EXPECTED_FEATURES:
                self.model_status = "incompatible"
                self.model_error = f"Fitted estimator feature names mismatch: {model_features}."
                logger.error(self.model_error)
                return

            if getattr(model, "n_features_in_", 0) != len(EXPECTED_FEATURES):
                self.model_status = "incompatible"
                self.model_error = f"Expected {len(EXPECTED_FEATURES)} input features, got {getattr(model, 'n_features_in_', None)}."
                logger.error(self.model_error)
                return

            # Force single-threaded execution for fast single-row recursive loop
            if hasattr(model, "n_jobs"):
                model.n_jobs = 1

            self.model = model
            self.features = bundle_features
            self.bundle_meta = {
                "model_name": bundle.get("model_name", "Extra Trees Regressor"),
                "target": bundle.get("target", "Target_Next_Day"),
                "price_column": bundle.get("price_column", "Adj Close"),
                "forecast_type": bundle.get("forecast_type", "Recursive Daily Forecasting"),
                "forecast_horizons": bundle.get("forecast_horizons", {"stable": 21, "unstable": 5}),
                "volatility_window": int(bundle.get("volatility_window", 20)),
                "sklearn_version": sklearn.__version__,
                "n_estimators": len(model.estimators_),
                "n_features": len(self.features),
            }
            self.model_status = "ready"
            self.model_error = None
            logger.info("Loaded ExtraTreesRegressor technical bundle cleanly (%s features, sklearn %s).", len(self.features), sklearn.__version__)
        except Exception as exc:
            self.model = None
            self.model_status = "error"
            self.model_error = f"Failed to load model bundle ({type(exc).__name__}): {exc}"
            logger.exception("Error loading technical analysis model bundle")

    def _predict_single_step(self, feature_row: list[float]) -> float:
        """Fast, exact single-row inference across ExtraTreesRegressor estimators (equivalent to model.predict)."""
        if self.model is None:
            raise RuntimeError(self.model_error or "ML forecast model is unavailable.")
        X = np.asarray([feature_row], dtype=np.float32)
        if np.isnan(X).any() or np.isinf(X).any():
            raise ValueError("Computed technical feature vector contains NaN or Inf values.")
        return float(np.mean([est.tree_.predict(X)[0, 0] for est in self.model.estimators_]))

    # -------------------------------------------------------------------------
    # 2. Historical Market Data Retrieval
    # -------------------------------------------------------------------------
    def _cache_get(self, key: tuple) -> Any | None:
        entry = self._cache.get(key)
        if entry and entry.expires_at > time.time():
            return entry.value
        if entry:
            self._cache.pop(key, None)
        return None

    def _cache_set(self, key: tuple, val: Any) -> None:
        if len(self._cache) > 100:
            now = time.time()
            expired = [k for k, v in self._cache.items() if v.expires_at <= now]
            for k in expired:
                self._cache.pop(k, None)
            if len(self._cache) > 100:
                self._cache.clear()
        self._cache[key] = CachedEntry(expires_at=time.time() + self._cache_ttl_seconds, value=val)

    def fetch_historical_data(self, ticker: str, market: str, period: str = "1 Year") -> dict[str, Any]:
        """Retrieve clean chronological OHLCV + Adj Close market data from Yahoo Finance via yfinance."""
        if period not in SUPPORTED_PERIODS:
            raise ValueError(f"Unsupported historical period '{period}'.")

        clean_ticker = ticker.strip().upper()
        market_upper = market.strip().upper()
        symbol = provider_symbol(clean_ticker, market_upper)
        fetch_period = SUPPORTED_PERIODS[period]["fetch_period"]

        cache_key = ("yf_hist", symbol, market_upper, fetch_period)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        import yfinance as yf

        stock = yf.Ticker(symbol)
        fast_info = stock.fast_info
        exchange = get_fast_info_val(fast_info, "exchange")
        mismatch = check_exchange_mismatch(market_upper, exchange, symbol)
        if mismatch:
            raise LookupError(mismatch)

        currency = get_fast_info_val(fast_info, "currency")
        company_name = clean_ticker
        try:
            info = stock.info or {}
            company_name = info.get("longName") or info.get("shortName") or clean_ticker
            currency = currency or info.get("currency")
        except Exception:
            pass

        frame = pd.DataFrame()
        try:
            frame = stock.history(period=fetch_period, auto_adjust=False, actions=False)
        except Exception:
            try:
                frame = yf.download(symbol, period=fetch_period, auto_adjust=False, progress=False)
                if isinstance(frame.columns, pd.MultiIndex):
                    frame.columns = [col[0] if isinstance(col, tuple) else col for col in frame.columns]
            except Exception:
                frame = pd.DataFrame()

        if frame.empty or ("Adj Close" not in frame and "Close" not in frame):
            raise LookupError(f"No historical market data available for '{clean_ticker}' on {market_upper}.")

        # Determine primary price column: prefer Adj Close wherever available
        price_basis = "Adj Close"
        if "Adj Close" in frame and not frame["Adj Close"].dropna().empty:
            frame["_primary_price"] = frame["Adj Close"]
        else:
            frame["_primary_price"] = frame["Close"]
            price_basis = "Close"

        # Filter out invalid/dividend-only/non-positive rows cleanly
        frame = frame.dropna(subset=["_primary_price"])
        frame = frame[frame["_primary_price"] > 0]
        if "Close" in frame:
            frame = frame.dropna(subset=["Close"])
            frame = frame[frame["Close"] > 0]

        if frame.empty:
            raise LookupError(f"No valid positive historical prices found for '{clean_ticker}' on {market_upper}.")

        # Deduplicate date keys cleanly across timezone-aware and naive indices
        date_keys = []
        for idx in frame.index:
            if hasattr(idx, "strftime"):
                date_keys.append(idx.strftime("%Y-%m-%d"))
            else:
                date_keys.append(str(idx).split(" ")[0])

        frame = frame.copy()
        frame["_date_str"] = date_keys
        frame = frame.drop_duplicates(subset=["_date_str"], keep="last")
        frame["_dt"] = pd.to_datetime(frame["_date_str"])
        frame = frame.sort_values("_dt", ascending=True).reset_index(drop=True)

        payload = {
            "ticker": clean_ticker,
            "market": market_upper,
            "provider_symbol": symbol,
            "company_name": company_name,
            "currency": currency,
            "exchange": str(exchange) if exchange else market_upper,
            "price_basis": price_basis,
            "frame": frame,
            "retrieval_timestamp": datetime.now(timezone.utc),
        }
        self._cache_set(cache_key, payload)
        return payload

    # -------------------------------------------------------------------------
    # 3. Technical Indicator Calculation Engine
    # -------------------------------------------------------------------------
    @staticmethod
    def compute_indicator_frame(prices: pd.Series) -> pd.DataFrame:
        """Calculate SMA 20/50/200, EMA 12/26, RSI 14, MACD(12,26,9), and 20D Volatility."""
        p = prices.astype(float)
        df = pd.DataFrame({"price": p})
        df["daily_return_pct"] = p.pct_change() * 100.0

        # Simple Moving Averages
        df["sma_20"] = p.rolling(20).mean()
        df["sma_50"] = p.rolling(50).mean()
        df["sma_200"] = p.rolling(200).mean()

        # Exponential Moving Averages (standard recursive alpha = 2/(N+1), adjust=False)
        df["ema_12"] = p.ewm(span=12, adjust=False).mean()
        df["ema_26"] = p.ewm(span=26, adjust=False).mean()

        # RSI 14
        delta = p.diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100.0 - (100.0 / (1.0 + rs))
        rsi = rsi.where(loss > 0, np.where(gain > 0, 100.0, 50.0))
        rsi.iloc[:14] = np.nan
        df["rsi_14"] = rsi

        # MACD (12, 26, 9)
        df["macd_line"] = df["ema_12"] - df["ema_26"]
        df["macd_signal"] = df["macd_line"].ewm(span=9, adjust=False).mean()
        df["macd_histogram"] = df["macd_line"] - df["macd_signal"]

        # 20-trading-day annualized historical volatility (%)
        df["volatility_20_daily_pct"] = df["daily_return_pct"].rolling(20).std()
        df["volatility_20_annualized"] = df["volatility_20_daily_pct"] * math.sqrt(TRADING_DAYS_PER_YEAR)

        return df

    @staticmethod
    def _detect_macd_crossovers(ind_df: pd.DataFrame, date_strs: pd.Series) -> dict[str, Any]:
        valid = ind_df[["macd_line", "macd_signal"]].dropna()
        if len(valid) < 2:
            return {"latest_crossover": None, "crossovers": []}

        diff = valid["macd_line"] - valid["macd_signal"]
        prev_diff = diff.shift(1)
        crossovers = []
        for idx in valid.index[1:]:
            d_curr = diff.loc[idx]
            d_prev = prev_diff.loc[idx]
            d_date = str(date_strs.loc[idx])
            if d_prev <= 0 < d_curr:
                crossovers.append({"date": d_date, "type": "Bullish Crossover"})
            elif d_prev >= 0 > d_curr:
                crossovers.append({"date": d_date, "type": "Bearish Crossover"})

        latest = crossovers[-1] if crossovers else None
        return {"latest_crossover": latest, "crossovers": crossovers[-5:]}

    # -------------------------------------------------------------------------
    # 4. Data-Driven Historical Volatility & Horizon Selection
    # -------------------------------------------------------------------------
    def classify_volatility_and_horizon(self, vol_series: pd.Series) -> dict[str, Any]:
        """Classify stock stability using empirical universe p75 and the stock's own rolling distribution."""
        clean_vol = vol_series.dropna()
        if clean_vol.empty:
            return {
                "latest_annualized_volatility": None,
                "latest_daily_volatility": None,
                "stock_median_volatility": None,
                "stock_p75_volatility": None,
                "universe_p75_benchmark": UNIVERSE_VOLATILITY_P75_ANNUALIZED,
                "annualization_convention": "20-trading-day rolling std of daily returns * sqrt(252)",
                "classification": "Insufficient Data",
                "is_stable": None,
                "forecast_horizon": 5,
                "reason": "At least 21 trading days are required to compute 20-day rolling historical volatility.",
            }

        latest_ann = float(clean_vol.iloc[-1])
        latest_daily = latest_ann / math.sqrt(TRADING_DAYS_PER_YEAR)
        stock_p50 = float(clean_vol.median())
        stock_p75 = float(clean_vol.quantile(0.75))

        exceeds_universe = latest_ann > UNIVERSE_VOLATILITY_P75_ANNUALIZED
        regime_spike = (
            len(clean_vol) >= 30
            and latest_ann > stock_p75
            and latest_ann >= stock_p50 * 1.25
            and latest_ann >= UNIVERSE_VOLATILITY_P50_ANNUALIZED
        )
        is_unstable = exceeds_universe or regime_spike
        horizon = 5 if is_unstable else 21
        classification = "Unstable / High Volatility" if is_unstable else "Relatively Stable"

        if exceeds_universe:
            reason = (
                f"20-day annualized volatility ({latest_ann:.2f}%) exceeds the empirical 75th percentile "
                f"training-corpus threshold ({UNIVERSE_VOLATILITY_P75_ANNUALIZED:.2f}%), so a shorter "
                f"5-trading-day forecast horizon is selected to contain compounding uncertainty."
            )
        elif regime_spike:
            reason = (
                f"Current 20-day annualized volatility ({latest_ann:.2f}%) is elevated above both this stock's "
                f"own 75th percentile ({stock_p75:.2f}%) and >25% above its historical median ({stock_p50:.2f}%), "
                f"indicating an active volatility expansion; a 5-trading-day horizon is used."
            )
        else:
            reason = (
                f"20-day annualized volatility ({latest_ann:.2f}%) remains within this stock's normal historical "
                f"distribution (75th percentile: {stock_p75:.2f}%) and below the cross-market high-volatility "
                f"benchmark ({UNIVERSE_VOLATILITY_P75_ANNUALIZED:.2f}%), supporting a 21-trading-day horizon."
            )

        return {
            "latest_annualized_volatility": _safe_float(latest_ann, 2),
            "latest_daily_volatility": _safe_float(latest_daily, 3),
            "stock_median_volatility": _safe_float(stock_p50, 2),
            "stock_p75_volatility": _safe_float(stock_p75, 2),
            "universe_p75_benchmark": UNIVERSE_VOLATILITY_P75_ANNUALIZED,
            "annualization_convention": "20-trading-day rolling std of daily returns * sqrt(252)",
            "classification": classification,
            "is_stable": not is_unstable,
            "forecast_horizon": horizon,
            "reason": reason,
        }

    # -------------------------------------------------------------------------
    # 5. Model Feature Extraction & Recursive Daily Forecasting
    # -------------------------------------------------------------------------
    @staticmethod
    def extract_model_features(prices: np.ndarray) -> dict[str, float]:
        """Compute the exact 19 technical features used by technical_analysis_bundle.pkl."""
        if len(prices) < MIN_ML_HISTORY_POINTS:
            raise ValueError(
                f"Insufficient history for model features: {len(prices)} bars provided, need at least {MIN_ML_HISTORY_POINTS}."
            )

        ret = np.diff(prices) / prices[:-1] * 100.0
        p_last = float(prices[-1])

        sma20 = float(np.mean(prices[-20:]))
        sma50 = float(np.mean(prices[-50:]))
        sma200 = float(np.mean(prices[-200:]))

        s = pd.Series(prices, dtype=float)
        ema12_s = s.ewm(span=12, adjust=False).mean()
        ema26_s = s.ewm(span=26, adjust=False).mean()
        ema12 = float(ema12_s.iloc[-1])
        ema26 = float(ema26_s.iloc[-1])

        macd_s = ema12_s - ema26_s
        sig_s = macd_s.ewm(span=9, adjust=False).mean()
        macd_hist = float((macd_s - sig_s).iloc[-1])

        delta = np.diff(prices[-15:])
        gain = float(np.mean(np.maximum(delta, 0.0)))
        loss = float(np.mean(np.maximum(-delta, 0.0)))
        rsi = 100.0 if loss == 0.0 else (100.0 - 100.0 / (1.0 + gain / loss))

        return {
            "Return_Lag_1": float(ret[-2]),
            "Return_Lag_2": float(ret[-3]),
            "Return_Lag_3": float(ret[-4]),
            "Return_Lag_5": float(ret[-6]),
            "Return_Lag_10": float(ret[-11]),
            "Return_Lag_20": float(ret[-21]),
            "Momentum_5": float(np.mean(ret[-5:])),
            "Volatility_5": float(np.std(ret[-5:], ddof=1)),
            "Momentum_10": float(np.mean(ret[-10:])),
            "Volatility_10": float(np.std(ret[-10:], ddof=1)),
            "Momentum_20": float(np.mean(ret[-20:])),
            "Volatility_20": float(np.std(ret[-20:], ddof=1)),
            "SMA_Ratio_20": (p_last - sma20) / sma20,
            "SMA_Ratio_50": (p_last - sma50) / sma50,
            "SMA_Ratio_200": (p_last - sma200) / sma200,
            "EMA_Ratio_12": (p_last - ema12) / ema12,
            "EMA_Ratio_26": (p_last - ema26) / ema26,
            "RSI_14": rsi,
            "MACD_Hist_Ratio": macd_hist / p_last,
        }

    @staticmethod
    def _future_trading_dates(latest_dt: pd.Timestamp, horizon: int, market: str = "US") -> pd.DatetimeIndex:
        """Generate future exchange trading dates excluding weekends and major US/Indian market holidays."""
        mkt = (market or "US").upper()
        if mkt in {"NSE", "BSE", "INDIA", "IN"}:
            # Generate enough weekdays and skip fixed Indian national market holidays
            raw_days = pd.bdate_range(start=latest_dt + BDay(1), periods=horizon + 15)
            in_holidays = {(1, 26), (5, 1), (8, 15), (10, 2), (12, 25)}
            filtered = [d for d in raw_days if (d.month, d.day) not in in_holidays]
            return pd.DatetimeIndex(filtered[:horizon])
        try:
            us_cbd = CustomBusinessDay(calendar=USFederalHolidayCalendar())
            return pd.bdate_range(start=latest_dt + us_cbd, periods=horizon, freq=us_cbd)
        except Exception:
            return pd.bdate_range(start=latest_dt + BDay(1), periods=horizon)

    def _get_cached_model_evaluation(self) -> dict[str, Any] | None:
        if self._cached_cv_summary is not None:
            return self._cached_cv_summary
        try:
            cv = self.run_chronological_validation(sample_stride=50, max_origins_per_ticker=15)
            if isinstance(cv, dict) and cv.get("status") == "completed":
                self._cached_cv_summary = {
                    "methodology": cv.get("methodology"),
                    "summary": cv.get("summary"),
                }
        except Exception:
            self._cached_cv_summary = None
        return self._cached_cv_summary

    def generate_recursive_forecast(
        self,
        prices: np.ndarray,
        latest_trading_date: str,
        horizon: int,
        vol_info: dict[str, Any],
        market: str = "US",
        horizon_mode: str = "auto",
    ) -> dict[str, Any]:
        """Run recursive step-by-step daily price prediction without future data leakage."""
        if self.model is None or self.model_status != "ready":
            return {
                "status": "unavailable",
                "horizon": horizon,
                "message": self.model_error or "Forecasting model is unavailable.",
                "points": [],
            }

        if len(prices) < MIN_ML_HISTORY_POINTS:
            return {
                "status": "insufficient_data",
                "horizon": horizon,
                "message": (
                    f"Only {len(prices)} trading days are available; at least {MIN_ML_HISTORY_POINTS} valid "
                    f"trading days are required to compute SMA-200 and 20-day lagged features for the ML forecast."
                ),
                "points": [],
            }

        last_actual_price = float(prices[-1])
        latest_dt = pd.Timestamp(latest_trading_date)
        future_bdays = self._future_trading_dates(latest_dt, horizon, market=market)

        working_prices = list(float(x) for x in prices[-260:])
        forecast_points: list[dict[str, Any]] = []

        try:
            for step_idx, bdate in enumerate(future_bdays, start=1):
                feat_map = self.extract_model_features(np.asarray(working_prices[-260:], dtype=float))
                feat_vec = [feat_map[name] for name in self.features]
                pred_return_pct = self._predict_single_step(feat_vec)

                # Guard numerical bounds cleanly without fabricating predictions
                prev_price = working_prices[-1]
                next_price = prev_price * (1.0 + pred_return_pct / 100.0)
                if not math.isfinite(next_price) or next_price <= 0:
                    raise ValueError(f"Model produced invalid projected price at step {step_idx}.")

                cum_change_pct = (next_price / last_actual_price - 1.0) * 100.0
                working_prices.append(next_price)

                date_str = bdate.strftime("%Y-%m-%d")
                forecast_points.append({
                    "step": step_idx,
                    "date": date_str,
                    "formatted_date": bdate.strftime("%d %b %Y"),
                    "predicted_price": _safe_float(next_price, 4),
                    "predicted_daily_change_percent": _safe_float(pred_return_pct, 4),
                    "cumulative_change_percent": _safe_float(cum_change_pct, 2),
                    "is_estimated": True,
                })
        except Exception as exc:
            logger.exception("Recursive forecast execution error")
            return {
                "status": "error",
                "horizon": horizon,
                "message": f"Forecast generation failed ({type(exc).__name__}): {exc}",
                "points": [],
            }

        first_pred = forecast_points[0]
        final_pred = forecast_points[-1]
        horizon_desc_map = {
            5: "~1 trading week",
            7: "~1.5 trading weeks",
            21: "~1 trading month",
            30: "~6 trading weeks",
            90: "~1 trading quarter",
        }
        horizon_label = f"{horizon} trading days ({horizon_desc_map.get(horizon, f'{horizon} sessions')})"
        tot_chg = final_pred["cumulative_change_percent"] or 0.0
        if tot_chg >= 0.75:
            forecast_outlook = "Positive"
            expected_direction = f"Upward Estimate (+{tot_chg:.2f}%)"
            dir_phrase = "a modest upward drift"
        elif tot_chg <= -0.75:
            forecast_outlook = "Negative"
            expected_direction = f"Downward Estimate ({tot_chg:.2f}%)"
            dir_phrase = "a modest downward drift"
        else:
            forecast_outlook = "Mixed"
            expected_direction = f"Mixed / Near Current Price ({tot_chg:+.2f}%)"
            dir_phrase = "mixed or mostly steady movement near current prices"

        model_eval = self._get_cached_model_evaluation()

        return {
            "status": "ready",
            "model_name": self.bundle_meta.get("model_name", "Extra Trees Regressor"),
            "price_basis": self.bundle_meta.get("price_column", "Adj Close"),
            "forecast_type": "Recursive Daily Forecasting",
            "horizon": horizon,
            "horizon_mode": horizon_mode,
            "horizon_label": horizon_label,
            "forecast_outlook": forecast_outlook,
            "expected_direction": expected_direction,
            "volatility_classification": vol_info["classification"],
            "volatility_reason": vol_info["reason"],
            "latest_actual_price": _safe_float(last_actual_price, 4),
            "latest_actual_date": latest_trading_date,
            "first_predicted_date": first_pred["date"],
            "first_predicted_price": first_pred["predicted_price"],
            "final_predicted_date": final_pred["date"],
            "final_predicted_price": final_pred["predicted_price"],
            "expected_total_change_percent": final_pred["cumulative_change_percent"],
            "model_evaluation": model_eval,
            "limitations_note": (
                "Recursive daily forecasts compound single-step return predictions derived from historical technical patterns. "
                "Because the training universe exhibits long-run positive drift, projected paths frequently lean modestly upward "
                "and cannot capture sudden earnings surprises, macroeconomic shocks, or regime shifts. Long horizons carry greater uncertainty."
            ),
            "plain_summary": (
                f"Over the next {horizon} trading sessions, historical technical patterns suggest {dir_phrase}. "
                "Forecasts are non-guaranteed statistical estimates rather than promised market returns."
            ),
            "explanation": (
                f"Generated recursively over {horizon} future trading sessions using historical {self.bundle_meta.get('price_column', 'Adj Close')} "
                f"returns and 19 technical features ({'custom horizon' if horizon_mode == 'custom' else f'selected automatically for {vol_info["classification"]} volatility'}). "
                "Values are automated estimates, not guaranteed future prices."
            ),
            "disclaimer": STANDARD_DISCLAIMER,
            "points": forecast_points,
        }

    # -------------------------------------------------------------------------
    # 6. Future Estimated Indicator Outlook
    # -------------------------------------------------------------------------
    def compute_future_indicator_outlook(
        self,
        actual_prices: pd.Series,
        forecast_points: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Derive estimated technical indicators over the predicted price trajectory."""
        if not forecast_points:
            return []

        tail_actual = [float(x) for x in actual_prices.iloc[-250:].tolist()]
        pred_vals = [float(pt["predicted_price"]) for pt in forecast_points]
        combined = pd.Series(tail_actual + pred_vals, dtype=float)
        ind_df = self.compute_indicator_frame(combined)

        offset = len(tail_actual)
        outlook: list[dict[str, Any]] = []
        for idx, pt in enumerate(forecast_points):
            row = ind_df.iloc[offset + idx]
            outlook.append({
                "date": pt["date"],
                "formatted_date": pt["formatted_date"],
                "price": pt["predicted_price"],
                "sma_20": _safe_float(row["sma_20"], 4),
                "sma_50": _safe_float(row["sma_50"], 4),
                "sma_200": _safe_float(row["sma_200"], 4),
                "ema_12": _safe_float(row["ema_12"], 4),
                "ema_26": _safe_float(row["ema_26"], 4),
                "rsi_14": _safe_float(row["rsi_14"], 2),
                "macd_line": _safe_float(row["macd_line"], 4),
                "macd_signal": _safe_float(row["macd_signal"], 4),
                "macd_histogram": _safe_float(row["macd_histogram"], 4),
                "volatility_20_annualized": _safe_float(row["volatility_20_annualized"], 2),
                "is_estimated": True,
                "label": "Estimated Indicator Outlook",
            })
        return outlook

    # -------------------------------------------------------------------------
    # 7. Transparent Rule-Based Technical Signal Engine
    # -------------------------------------------------------------------------
    @staticmethod
    def identify_technical_signals(
        latest_row: pd.Series,
        vol_info: dict[str, Any],
        crossover_info: dict[str, Any],
    ) -> dict[str, Any]:
        """Evaluate multiple indicator conditions and explain trend consensus vs disagreements."""
        bullish: list[str] = []
        bearish: list[str] = []
        warnings: list[str] = []

        price = _safe_float(latest_row.get("price"), 4)
        sma20 = _safe_float(latest_row.get("sma_20"), 4)
        sma50 = _safe_float(latest_row.get("sma_50"), 4)
        sma200 = _safe_float(latest_row.get("sma_200"), 4)
        ema12 = _safe_float(latest_row.get("ema_12"), 4)
        ema26 = _safe_float(latest_row.get("ema_26"), 4)
        rsi = _safe_float(latest_row.get("rsi_14"), 2)
        macd = _safe_float(latest_row.get("macd_line"), 4)
        macd_sig = _safe_float(latest_row.get("macd_signal"), 4)
        macd_hist = _safe_float(latest_row.get("macd_histogram"), 4)

        # 1. Moving average trend alignment
        if sma20 is not None and sma50 is not None:
            if sma20 > sma50:
                bullish.append(f"SMA 20 ({sma20:,.2f}) is above SMA 50 ({sma50:,.2f}), reflecting positive short-to-medium trend alignment.")
            else:
                bearish.append(f"SMA 20 ({sma20:,.2f}) is below SMA 50 ({sma50:,.2f}), signaling weaker near-term trend structure.")

        if price is not None and sma50 is not None:
            if price > sma50:
                above_note = f"Price ({price:,.2f}) trades above SMA 50 ({sma50:,.2f})"
                if sma200 is not None and price > sma200:
                    above_note += f" and SMA 200 ({sma200:,.2f})."
                else:
                    above_note += "."
                bullish.append(above_note)
            else:
                below_note = f"Price ({price:,.2f}) trades below SMA 50 ({sma50:,.2f})"
                if sma200 is not None and price < sma200:
                    below_note += f" and SMA 200 ({sma200:,.2f})."
                else:
                    below_note += "."
                bearish.append(below_note)

        # 2. EMA 12 vs EMA 26
        if ema12 is not None and ema26 is not None:
            if ema12 > ema26:
                bullish.append(f"EMA 12 ({ema12:,.2f}) stands above EMA 26 ({ema26:,.2f}), showing upward exponential momentum.")
            else:
                bearish.append(f"EMA 12 ({ema12:,.2f}) stands below EMA 26 ({ema26:,.2f}), showing downward exponential momentum.")

        # 3. MACD Line, Signal Line, Histogram & Crossovers
        if macd is not None and macd_sig is not None:
            if macd > macd_sig:
                bullish.append(f"MACD Line ({macd:.2f}) is above Signal Line ({macd_sig:.2f}).")
            else:
                bearish.append(f"MACD Line ({macd:.2f}) is below Signal Line ({macd_sig:.2f}).")

        if macd_hist is not None:
            if macd_hist > 0:
                bullish.append(f"Positive MACD Histogram (+{macd_hist:.2f}) indicates expanding bullish momentum.")
            elif macd_hist < 0:
                bearish.append(f"Negative MACD Histogram ({macd_hist:.2f}) indicates downward momentum pressure.")

        latest_cross = crossover_info.get("latest_crossover")
        if latest_cross:
            if "Bullish" in latest_cross["type"]:
                bullish.append(f"Recent Bullish MACD Crossover recorded on {latest_cross['date']}.")
            else:
                bearish.append(f"Recent Bearish MACD Crossover recorded on {latest_cross['date']}.")

        # 4. RSI Conditions
        rsi_state = "Neutral"
        if rsi is not None:
            if rsi > 70:
                rsi_state = "Overbought"
                warnings.append(f"RSI-14 is {rsi:.1f} (> 70 Overbought): elevated upward stretch carries pullback risk.")
            elif rsi < 30:
                rsi_state = "Oversold"
                warnings.append(f"RSI-14 is {rsi:.1f} (< 30 Oversold): sharp selling pressure may precede consolidation.")
            elif rsi >= 52:
                bullish.append(f"RSI-14 ({rsi:.1f}) sits in constructive upward momentum territory (52–70).")
            elif rsi <= 48:
                bearish.append(f"RSI-14 ({rsi:.1f}) reflects subdued or downward momentum (30–48).")

        # 5. Volatility warnings
        if vol_info.get("is_stable") is False:
            warnings.append(
                f"High historical volatility ({vol_info['latest_annualized_volatility']}% annualized): "
                "price swings are elevated and forecast horizon is constrained to 5 trading days."
            )
        elif vol_info.get("is_stable") is True:
            warnings.append(
                f"Low-to-moderate historical volatility ({vol_info['latest_annualized_volatility']}% annualized): "
                "relatively stable regime supports a 21-trading-day horizon."
            )

        # Require multi-indicator consensus (never a single indicator!)
        b_cnt = len(bullish)
        s_cnt = len(bearish)
        total_eval = b_cnt + s_cnt

        if total_eval < 2:
            overall = "Mixed Signals"
            explanation = "Too few historical indicators are available to establish a multi-indicator trend consensus."
        elif b_cnt >= 3 and (b_cnt - s_cnt) >= 2:
            overall = "Upward Trend"
            explanation = (
                f"{b_cnt} of {total_eval} directional signals indicate an Upward Trend across moving averages, "
                f"MACD, and RSI momentum."
            )
            if s_cnt > 0:
                warnings.append(f"Conflicting indicator notice: {s_cnt} bearish condition(s) remain present despite overall upward bias.")
                explanation += f" However, {s_cnt} indicator(s) still show caution."
        elif s_cnt >= 3 and (s_cnt - b_cnt) >= 2:
            overall = "Downward Trend"
            explanation = (
                f"{s_cnt} of {total_eval} directional signals indicate a Downward Trend across moving averages "
                f"and momentum oscillators."
            )
            if b_cnt > 0:
                warnings.append(f"Conflicting indicator notice: {b_cnt} bullish condition(s) diverge from the broader downward trend.")
                explanation += f" Meanwhile, {b_cnt} indicator(s) show partial support."
        else:
            overall = "Mixed Signals"
            if b_cnt > 0 and s_cnt > 0:
                warnings.append(f"Conflicting indicator signals: {b_cnt} bullish vs {s_cnt} bearish conditions active simultaneously.")
            explanation = (
                f"Indicators show Mixed Signals ({b_cnt} bullish vs {s_cnt} bearish conditions). "
                "Trend direction is not uniform across moving averages and momentum oscillators."
            )

        # Build beginner-friendly plain-language summary + structured predefined conditions
        plain_bullish: list[str] = []
        plain_bearish: list[str] = []
        plain_warnings: list[str] = []
        detected_conditions: list[dict[str, str]] = []

        if sma20 is not None and sma50 is not None:
            if sma20 > sma50:
                sma_summary = "The recent price trend is improving compared with prior weeks."
                plain_bullish.append(sma_summary)
                detected_conditions.append({
                    "code": "positive_trend",
                    "category": "Bullish",
                    "title": "Positive Trend Conditions",
                    "meaning": sma_summary,
                })
            else:
                sma_summary = "The recent price trend has weakened compared with prior weeks."
                plain_bearish.append(sma_summary)
                detected_conditions.append({
                    "code": "negative_trend",
                    "category": "Bearish",
                    "title": "Negative Trend Conditions",
                    "meaning": sma_summary,
                })
        else:
            sma_summary = "More historical sessions are needed to compare broader price trends."

        if price is not None and sma50 is not None:
            if price > sma50:
                plain_bullish.append("Current stock prices are holding above recent average trading levels.")
            else:
                plain_bearish.append("Current stock prices remain below recent average trading levels.")

        if ema12 is not None and ema26 is not None:
            if ema12 > ema26:
                ema_summary = "Short-term buying momentum is stronger than recent selling pressure."
                plain_bullish.append(ema_summary)
                detected_conditions.append({
                    "code": "bullish_momentum",
                    "category": "Bullish",
                    "title": "Bullish Short-Term Momentum",
                    "meaning": ema_summary,
                })
            else:
                ema_summary = "Short-term momentum has softened as selling pressure outweighs recent buying."
                plain_bearish.append(ema_summary)
                detected_conditions.append({
                    "code": "bearish_momentum",
                    "category": "Bearish",
                    "title": "Bearish Short-Term Momentum",
                    "meaning": ema_summary,
                })
        else:
            ema_summary = "Short-term momentum comparison is limited on this short window."

        if macd is not None and macd_sig is not None:
            if macd > macd_sig:
                macd_summary = "Momentum indicators suggest buying strength is improving."
                plain_bullish.append("Momentum is strengthening upward.")
            else:
                macd_summary = "Momentum indicators suggest upward momentum is weakening."
                plain_bearish.append("Momentum indicates caution or downward pressure.")
        else:
            macd_summary = "Momentum comparison requires more historical trading days."

        if rsi is not None:
            if rsi > 70:
                rsi_plain = "The stock is showing strong buying pressure (overbought zone), which can lead to a short-term pause."
                plain_warnings.append(rsi_plain)
                detected_conditions.append({
                    "code": "overbought",
                    "category": "Warning",
                    "title": "Overbought Conditions",
                    "meaning": rsi_plain,
                })
            elif rsi < 30:
                rsi_plain = "The stock is showing heavy selling pressure (oversold zone)."
                plain_warnings.append(rsi_plain)
                detected_conditions.append({
                    "code": "oversold",
                    "category": "Warning",
                    "title": "Oversold Conditions",
                    "meaning": rsi_plain,
                })
            elif rsi >= 52:
                rsi_plain = "Buying pressure is steady without appearing stretched."
            elif rsi <= 48:
                rsi_plain = "Buying interest is subdued, reflecting cautious demand."
            else:
                rsi_plain = "Buying and selling pressures appear balanced."
        else:
            rsi_plain = "Buying and selling pressure requires at least 15 trading sessions."

        if vol_info.get("is_stable") is False:
            vol_plain = "The stock price has been fluctuating significantly in recent sessions."
            plain_warnings.append("Recent price swings are noticeably wider than usual.")
        elif vol_info.get("is_stable") is True:
            vol_plain = "The stock price has been relatively stable in recent sessions."
        else:
            vol_plain = "Price stability requires more historical trading days."

        if overall == "Upward Trend":
            display_trend = "Upward Trend"
            trend_summary_plain = "Recent price movement and indicators generally suggest positive momentum."
            if plain_bearish:
                msg = "Conflicting signals: a few caution signs remain alongside the broader upward trend."
                plain_warnings.append(msg)
                detected_conditions.append({
                    "code": "conflicting_signals",
                    "category": "Warning",
                    "title": "Conflicting Indicator Signals",
                    "meaning": msg,
                })
        elif overall == "Downward Trend":
            display_trend = "Downward Trend"
            trend_summary_plain = "Recent price movement and indicators generally suggest negative momentum."
            if plain_bullish:
                msg = "Conflicting signals: some supportive indicators remain despite overall downward pressure."
                plain_warnings.append(msg)
                detected_conditions.append({
                    "code": "conflicting_signals",
                    "category": "Warning",
                    "title": "Conflicting Indicator Signals",
                    "meaning": msg,
                })
        else:
            display_trend = "Mixed Signals"
            trend_summary_plain = "Indicators disagree or do not show a clear direction."
            if plain_bullish and plain_bearish:
                msg = "Conflicting indicator signals are active across trend and momentum checks."
                plain_warnings.append(msg)
                detected_conditions.append({
                    "code": "conflicting_signals",
                    "category": "Warning",
                    "title": "Conflicting Indicator Signals",
                    "meaning": msg,
                })

        if overall == "Upward Trend":
            trend_direction = "Upward trend"
            trend_explanation = (
                f"Identified as an Upward trend because {b_cnt} of {total_eval} directional signals support "
                "higher prices (bullish moving-average alignment and/or positive momentum). "
                "Historical trends can reverse and are not a guarantee of future gains."
            )
        elif overall == "Downward Trend":
            trend_direction = "Downward trend"
            trend_explanation = (
                f"Identified as a Downward trend because {s_cnt} of {total_eval} directional signals reflect "
                "weakening momentum or prices below key moving averages. Past downward pressure does not predict "
                "certain future losses."
            )
        else:
            trend_direction = "Sideways trend"
            trend_explanation = (
                f"Identified as a Sideways trend because signals are balanced or mixed ({b_cnt} bullish vs "
                f"{s_cnt} bearish conditions) without decisive directional consensus."
            )

        supporting_indicators = list(bullish[:3] if trend_direction == "Upward trend" else (bearish[:3] if trend_direction == "Downward trend" else (bullish[:2] + bearish[:2])))
        if not supporting_indicators and explanation:
            supporting_indicators = [explanation]

        return {
            "overall_trend": overall,
            "trend_direction": trend_direction,
            "trend_explanation": trend_explanation,
            "supporting_indicators": supporting_indicators,
            "rsi_condition": rsi_state,
            "bullish_count": b_cnt,
            "bearish_count": s_cnt,
            "bullish_conditions": bullish,
            "bearish_conditions": bearish,
            "warnings": warnings,
            "detected_conditions": detected_conditions,
            "explanation": explanation,
            "plain_language": {
                "display_trend": display_trend,
                "trend_direction": trend_direction,
                "summary": trend_summary_plain,
                "overall_price_trend": trend_summary_plain,
                "moving_average_trend": sma_summary,
                "sma": sma_summary,
                "ema": ema_summary,
                "momentum": ema_summary,
                "macd_signal": macd_summary,
                "overbought_oversold": rsi_plain,
                "rsi": rsi_plain,
                "volatility": vol_plain,
                "positive_reasons": plain_bullish,
                "caution_reasons": plain_bearish,
                "warnings": plain_warnings,
            },
            "disclaimer": STANDARD_DISCLAIMER,
        }

    @staticmethod
    def build_graph_explanations(
        historical_series: list[dict[str, Any]],
        latest_ind_row: pd.Series,
        signals: dict[str, Any],
        vol_info: dict[str, Any],
        currency: str | None = None,
    ) -> dict[str, dict[str, str]]:
        """Generate dynamic explanations tied directly to computed chart and indicator values."""
        curr = f"{currency} " if currency else ""
        start_price = _safe_float(historical_series[0].get("price"), 2) if historical_series else None
        end_price = _safe_float(historical_series[-1].get("price"), 2) if historical_series else None
        sma20 = _safe_float(latest_ind_row.get("sma_20"), 2)
        sma50 = _safe_float(latest_ind_row.get("sma_50"), 2)
        sma200 = _safe_float(latest_ind_row.get("sma_200"), 2)
        ema12 = _safe_float(latest_ind_row.get("ema_12"), 2)
        ema26 = _safe_float(latest_ind_row.get("ema_26"), 2)
        rsi = _safe_float(latest_ind_row.get("rsi_14"), 2)
        macd = _safe_float(latest_ind_row.get("macd_line"), 3)
        macd_sig = _safe_float(latest_ind_row.get("macd_signal"), 3)
        macd_hist = _safe_float(latest_ind_row.get("macd_histogram"), 3)

        # 1. Price Trend
        if start_price and end_price and start_price > 0:
            pct_chg = ((end_price - start_price) / start_price) * 100.0
            direction_word = "risen" if pct_chg > 2.0 else ("declined" if pct_chg < -2.0 else "remained relatively flat")
            price_current = (
                f"Over the selected window, the stock moved from {curr}{start_price:,.2f} to {curr}{end_price:,.2f} "
                f"({pct_chg:+.2f}%, {direction_word}), indicating a {signals.get('trend_direction', 'Sideways trend')}."
            )
        else:
            price_current = f"Current trend is classified as {signals.get('trend_direction', 'Sideways trend')}."

        # 2. Moving Averages
        ma_parts: list[str] = []
        if sma20 is not None and sma50 is not None:
            rel_sma = "above" if sma20 > sma50 else ("below" if sma20 < sma50 else "equal to")
            ma_parts.append(f"SMA 20 ({sma20:,.2f}) is {rel_sma} SMA 50 ({sma50:,.2f})")
        if ema12 is not None and ema26 is not None:
            rel_ema = "above" if ema12 > ema26 else ("below" if ema12 < ema26 else "equal to")
            ma_parts.append(f"EMA 12 ({ema12:,.2f}) is {rel_ema} EMA 26 ({ema26:,.2f})")
        if end_price is not None and sma200 is not None:
            rel_200 = "above" if end_price > sma200 else "below"
            ma_parts.append(f"price trades {rel_200} SMA 200 ({sma200:,.2f})")
        ma_current = (
            "; ".join(ma_parts) + "."
            if ma_parts
            else "Moving-average comparisons require additional trading days for longer windows."
        )

        # 3. RSI
        if rsi is not None:
            if rsi > 70:
                rsi_desc = f"Current RSI (14) is {rsi:.2f}, in the Overbought zone (> 70), signaling stretched buying momentum."
            elif rsi < 30:
                rsi_desc = f"Current RSI (14) is {rsi:.2f}, in the Oversold zone (< 30), indicating heavy recent selling pressure."
            else:
                rsi_desc = f"Current RSI (14) is {rsi:.2f}, within the Neutral zone (30–70), reflecting balanced momentum."
        else:
            rsi_desc = "RSI (14) requires at least 15 trading sessions to compute."

        # 4. MACD
        if macd is not None and macd_sig is not None:
            macd_pos = "above" if macd > macd_sig else "below"
            hist_str = f" with histogram at {macd_hist:+.3f}" if macd_hist is not None else ""
            tone = "bullish momentum bias" if macd > macd_sig else "bearish or softening momentum bias"
            macd_current = (
                f"MACD Line ({macd:.3f}) is currently {macd_pos} Signal Line ({macd_sig:.3f}){hist_str}, "
                f"reflecting a {tone}."
            )
        else:
            macd_current = "MACD values require more historical sessions to stabilize."

        # 5. Volatility
        ann_vol = vol_info.get("latest_annualized_volatility")
        if ann_vol is None:
            ann_vol = vol_info.get("latest_volatility_20_annualized")
        regime = vol_info.get("classification") or vol_info.get("regime") or "Moderate"
        if ann_vol is not None:
            vol_current = (
                f"Latest 20-day annualized volatility is {ann_vol:.2f}% ({regime} regime), "
                f"which {'elevates near-term forecast uncertainty' if not vol_info.get('is_stable') else 'supports tighter short-term price bands'}."
            )
        else:
            vol_current = "Rolling 20-day volatility requires at least 21 trading sessions."

        return {
            "price_trend": {
                "title": "Price Trend & Forecast Trajectory",
                "represents": "Compares historical closing prices (solid line) with the short-term Extra Trees forecast segment (dashed line) relative to the last actual trading session.",
                "current_insight": price_current,
            },
            "moving_average": {
                "title": "Moving Averages (SMA & EMA)",
                "represents": "Tracks smoothed price trends over short (SMA 20, EMA 12), medium (SMA 50, EMA 26), and long-term (SMA 200) windows to highlight trend crossovers and support/resistance.",
                "current_insight": ma_current,
            },
            "rsi": {
                "title": "Relative Strength Index (RSI 14)",
                "represents": "Measures speed and magnitude of recent price changes on a 0–100 scale, flagging potentially Overbought (>70) or Oversold (<30) conditions.",
                "current_insight": rsi_desc,
            },
            "macd": {
                "title": "MACD Momentum Oscillator",
                "represents": "Displays the MACD Line, Signal Line, and Histogram bars to measure shifts in trend strength and directional crossovers.",
                "current_insight": macd_current,
            },
            "volatility": {
                "title": "Rolling 20-Day Volatility",
                "represents": "Shows annualized 20-trading-day price dispersion to gauge market stability versus elevated price swings.",
                "current_insight": vol_current,
            },
        }

    # -------------------------------------------------------------------------
    # 8. Complete Single-Company Technical Analysis Pipeline
    # -------------------------------------------------------------------------
    def analyze_stock(
        self,
        ticker: str,
        market: str,
        period: str = "1 Year",
        forecast_horizon: int | None = None,
    ) -> dict[str, Any]:
        """Execute full historical technical analysis, indicators, volatility, signals, forecast, and outlook."""
        if forecast_horizon is not None and forecast_horizon not in {5, 7, 21, 30, 90}:
            raise ValueError("Unsupported forecast_horizon. Choose 7, 30, or 90 trading days (or leave unset for adaptive 5/21).")
        raw = self.fetch_historical_data(ticker=ticker, market=market, period=period)
        frame: pd.DataFrame = raw["frame"]
        prices = frame["_primary_price"].astype(float)
        ind_df = self.compute_indicator_frame(prices)

        latest_dt: pd.Timestamp = frame["_dt"].iloc[-1]
        latest_date_str = str(frame["_date_str"].iloc[-1])
        latest_formatted = latest_dt.strftime("%d %b %Y")
        latest_price = float(prices.iloc[-1])

        # Slice display window according to selected period
        cfg = SUPPORTED_PERIODS[period]
        if cfg.get("all"):
            start_dt = frame["_dt"].iloc[0]
        elif "months" in cfg:
            start_dt = latest_dt - pd.DateOffset(months=cfg["months"])
        else:
            start_dt = latest_dt - pd.DateOffset(years=cfg["years"])

        display_mask = frame["_dt"] >= start_dt
        if display_mask.sum() < 2 and len(frame) >= 2:
            display_mask = pd.Series([True] * len(frame), index=frame.index)

        historical_series: list[dict[str, Any]] = []
        for idx in frame.index[display_mask]:
            dt_val: pd.Timestamp = frame.loc[idx, "_dt"]
            irow = ind_df.loc[idx]
            historical_series.append({
                "date": str(frame.loc[idx, "_date_str"]),
                "formatted_date": dt_val.strftime("%d %b %Y"),
                "price": _safe_float(frame.loc[idx, "_primary_price"], 4),
                "close": _safe_float(frame.loc[idx, "Close"], 4) if "Close" in frame else _safe_float(frame.loc[idx, "_primary_price"], 4),
                "open": _safe_float(frame.loc[idx, "Open"], 4) if "Open" in frame else None,
                "high": _safe_float(frame.loc[idx, "High"], 4) if "High" in frame else None,
                "low": _safe_float(frame.loc[idx, "Low"], 4) if "Low" in frame else None,
                "volume": clean_int(frame.loc[idx, "Volume"]) if "Volume" in frame else None,
                "sma_20": _safe_float(irow["sma_20"], 4),
                "sma_50": _safe_float(irow["sma_50"], 4),
                "sma_200": _safe_float(irow["sma_200"], 4),
                "ema_12": _safe_float(irow["ema_12"], 4),
                "ema_26": _safe_float(irow["ema_26"], 4),
                "rsi_14": _safe_float(irow["rsi_14"], 2),
                "macd_line": _safe_float(irow["macd_line"], 4),
                "macd_signal": _safe_float(irow["macd_signal"], 4),
                "macd_histogram": _safe_float(irow["macd_histogram"], 4),
                "volatility_20_annualized": _safe_float(irow["volatility_20_annualized"], 2),
                "is_estimated": False,
            })

        vol_info = self.classify_volatility_and_horizon(ind_df["volatility_20_annualized"])
        crossover_info = self._detect_macd_crossovers(ind_df.loc[display_mask], frame.loc[display_mask, "_date_str"])

        latest_ind_row = ind_df.iloc[-1].copy()
        latest_ind_row["price"] = latest_price
        signals = self.identify_technical_signals(latest_ind_row, vol_info, crossover_info)

        chosen_horizon = int(forecast_horizon) if forecast_horizon is not None else vol_info["forecast_horizon"]
        horizon_mode = "custom" if forecast_horizon is not None else "auto"

        forecast = self.generate_recursive_forecast(
            prices=prices.to_numpy(dtype=float),
            latest_trading_date=latest_date_str,
            horizon=chosen_horizon,
            vol_info=vol_info,
            market=raw["market"],
            horizon_mode=horizon_mode,
        )

        future_outlook: list[dict[str, Any]] = []
        if forecast.get("status") == "ready" and forecast.get("points"):
            future_outlook = self.compute_future_indicator_outlook(prices, forecast["points"])

        # Build unified chart series combining actual history + estimated forecast strictly separated
        combined_price_chart = [
            {
                "date": row["date"],
                "formatted_date": row["formatted_date"],
                "actual_price": row["price"],
                "forecast_price": None,
                "sma_20": row["sma_20"],
                "sma_50": row["sma_50"],
                "sma_200": row["sma_200"],
                "ema_12": row["ema_12"],
                "ema_26": row["ema_26"],
                "rsi_14": row["rsi_14"],
                "macd_line": row["macd_line"],
                "macd_signal": row["macd_signal"],
                "macd_histogram": row["macd_histogram"],
                "volatility_20_annualized": row["volatility_20_annualized"],
                "est_sma_20": None,
                "est_sma_50": None,
                "est_sma_200": None,
                "est_ema_12": None,
                "est_ema_26": None,
                "est_rsi_14": None,
                "est_macd_line": None,
                "est_macd_signal": None,
                "est_macd_histogram": None,
                "est_volatility_20_annualized": None,
                "segment": "Actual",
            }
            for row in historical_series
        ]

        # Anchor the dashed forecast & estimated indicator lines at the latest actual point so lines connect cleanly at Today separator
        if combined_price_chart and future_outlook:
            last_pt = combined_price_chart[-1]
            last_pt["forecast_price"] = last_pt["actual_price"]
            last_pt["est_sma_20"] = last_pt["sma_20"]
            last_pt["est_sma_50"] = last_pt["sma_50"]
            last_pt["est_sma_200"] = last_pt["sma_200"]
            last_pt["est_ema_12"] = last_pt["ema_12"]
            last_pt["est_ema_26"] = last_pt["ema_26"]
            last_pt["est_rsi_14"] = last_pt["rsi_14"]
            last_pt["est_macd_line"] = last_pt["macd_line"]
            last_pt["est_macd_signal"] = last_pt["macd_signal"]
            last_pt["est_macd_histogram"] = last_pt["macd_histogram"]
            last_pt["est_volatility_20_annualized"] = last_pt["volatility_20_annualized"]

        for f_row in future_outlook:
            combined_price_chart.append({
                "date": f_row["date"],
                "formatted_date": f_row["formatted_date"],
                "actual_price": None,
                "forecast_price": f_row["price"],
                "sma_20": None,
                "sma_50": None,
                "sma_200": None,
                "ema_12": None,
                "ema_26": None,
                "rsi_14": None,
                "macd_line": None,
                "macd_signal": None,
                "macd_histogram": None,
                "volatility_20_annualized": None,
                "est_sma_20": f_row["sma_20"],
                "est_sma_50": f_row["sma_50"],
                "est_sma_200": f_row["sma_200"],
                "est_ema_12": f_row["ema_12"],
                "est_ema_26": f_row["ema_26"],
                "est_rsi_14": f_row["rsi_14"],
                "est_macd_line": f_row["macd_line"],
                "est_macd_signal": f_row["macd_signal"],
                "est_macd_histogram": f_row["macd_histogram"],
                "est_volatility_20_annualized": f_row["volatility_20_annualized"],
                "segment": "Predicted",
            })

        provider_note = None
        if raw["market"] == "BSE":
            provider_note = (
                f"Yahoo Finance provides limited daily historical depth on BSE ({raw['provider_symbol']}). "
                f"Only genuine exchange trading sessions ({len(frame)} total available) are analyzed without fabrication."
            )

        graph_explanations = self.build_graph_explanations(
            historical_series=historical_series,
            latest_ind_row=latest_ind_row,
            signals=signals,
            vol_info=vol_info,
            currency=raw["currency"],
        )

        return {
            "meta": {
                "ticker": raw["ticker"],
                "market": raw["market"],
                "provider_symbol": raw["provider_symbol"],
                "company_name": raw["company_name"],
                "exchange": raw["exchange"],
                "currency": raw["currency"],
                "period": period,
                "forecast_horizon": chosen_horizon,
                "horizon_mode": horizon_mode,
                "price_basis": raw["price_basis"],
                "latest_trading_date": latest_date_str,
                "latest_trading_date_formatted": latest_formatted,
                "latest_actual_price": _safe_float(latest_price, 4),
                "total_fetched_trading_days": len(frame),
                "displayed_trading_days": len(historical_series),
                "source": "Yahoo Finance",
                "retrieval_timestamp": raw["retrieval_timestamp"].isoformat(),
                "provider_note": provider_note,
                "today_separator_label": f"Today / Last Actual Trading Date ({latest_formatted})",
            },
            "latest_indicators": {
                "sma_20": _safe_float(latest_ind_row["sma_20"], 4),
                "sma_50": _safe_float(latest_ind_row["sma_50"], 4),
                "sma_200": _safe_float(latest_ind_row["sma_200"], 4),
                "ema_12": _safe_float(latest_ind_row["ema_12"], 4),
                "ema_26": _safe_float(latest_ind_row["ema_26"], 4),
                "rsi_14": _safe_float(latest_ind_row["rsi_14"], 2),
                "rsi_condition": signals["rsi_condition"],
                "macd_line": _safe_float(latest_ind_row["macd_line"], 4),
                "macd_signal": _safe_float(latest_ind_row["macd_signal"], 4),
                "macd_histogram": _safe_float(latest_ind_row["macd_histogram"], 4),
                "latest_macd_crossover": crossover_info.get("latest_crossover"),
                "recent_macd_crossovers": crossover_info.get("crossovers", []),
            },
            "volatility": vol_info,
            "technical_signals": signals,
            "graph_explanations": graph_explanations,
            "forecast": forecast,
            "future_indicator_outlook": {
                "label": "Estimated Indicator Outlook",
                "note": "Derived strictly from the Extra Trees recursive price forecast path; not independent model predictions.",
                "points": future_outlook,
            },
            "historical_series": historical_series,
            "combined_chart": combined_price_chart,
            "disclaimer": STANDARD_DISCLAIMER,
        }

    # -------------------------------------------------------------------------
    # 9. Normalized Multi-Company Watchlist Comparison
    # -------------------------------------------------------------------------
    def compare_companies(
        self,
        companies: list[dict[str, str]],
        period: str = "6 Months",
    ) -> dict[str, Any]:
        """Build currency-neutral normalized (Baseline = 100) comparison with individual actual/forecast boundaries."""
        if not companies:
            raise ValueError("Select at least one company to compare.")
        if len(companies) > 10:
            raise ValueError("A maximum of 10 companies can be compared at once.")

        palette = [
            "#8c78ff", "#42d6a0", "#38bdf8", "#f59e0b", "#f472b6",
            "#a3e635", "#fb7185", "#c084fc", "#2dd4bf", "#facc15",
        ]

        results = []
        errors = []
        for idx, comp in enumerate(companies):
            ticker = comp["ticker"].strip().upper()
            market = comp["market"].strip().upper()
            try:
                analysis = self.analyze_stock(ticker=ticker, market=market, period=period)
                results.append((idx, analysis))
            except Exception as exc:
                errors.append({"ticker": ticker, "market": market, "error": str(exc)})

        if not results:
            raise LookupError("Unable to load historical technical data for any of the requested companies.")

        # Determine each company's baseline = 100 at start of its display window
        series_meta: list[dict[str, Any]] = []
        date_rows: dict[str, dict[str, Any]] = {}

        for color_idx, analysis in results:
            meta = analysis["meta"]
            hist = analysis["historical_series"]
            f_pts = analysis["forecast"].get("points", []) if analysis["forecast"].get("status") == "ready" else []
            if not hist:
                continue

            base_price = float(hist[0]["price"])
            base_date = hist[0]["date"]
            key_id = f"{meta['ticker']}_{meta['market']}"
            color = palette[color_idx % len(palette)]

            series_meta.append({
                "key": key_id,
                "ticker": meta["ticker"],
                "market": meta["market"],
                "company_name": meta["company_name"],
                "currency": meta["currency"],
                "color": color,
                "baseline_date": base_date,
                "baseline_price": _safe_float(base_price, 4),
                "latest_trading_date": meta["latest_trading_date"],
                "latest_trading_date_formatted": meta["latest_trading_date_formatted"],
                "latest_actual_price": meta["latest_actual_price"],
                "latest_index": _safe_float((meta["latest_actual_price"] / base_price) * 100.0, 2),
                "overall_trend": analysis["technical_signals"]["overall_trend"],
                "volatility_classification": analysis["volatility"]["classification"],
                "latest_annualized_volatility": analysis["volatility"]["latest_annualized_volatility"],
                "forecast_status": analysis["forecast"]["status"],
                "forecast_horizon": analysis["forecast"].get("horizon"),
                "final_predicted_price": analysis["forecast"].get("final_predicted_price"),
                "final_predicted_index": _safe_float(
                    (analysis["forecast"]["final_predicted_price"] / base_price) * 100.0, 2
                ) if analysis["forecast"].get("final_predicted_price") else None,
            })

            for h in hist:
                d = h["date"]
                row = date_rows.setdefault(d, {"date": d, "formatted_date": h["formatted_date"]})
                idx_val = _safe_float((float(h["price"]) / base_price) * 100.0, 2)
                row[f"{key_id}__actual"] = idx_val
                row[f"{key_id}__raw_actual"] = h["price"]

            if f_pts:
                # Connect forecast line seamlessly from this company's own latest actual date
                last_d = hist[-1]["date"]
                date_rows[last_d][f"{key_id}__forecast"] = date_rows[last_d][f"{key_id}__actual"]
                for fp in f_pts:
                    fd = fp["date"]
                    row = date_rows.setdefault(fd, {"date": fd, "formatted_date": fp["formatted_date"]})
                    idx_val = _safe_float((float(fp["predicted_price"]) / base_price) * 100.0, 2)
                    row[f"{key_id}__forecast"] = idx_val
                    row[f"{key_id}__raw_forecast"] = fp["predicted_price"]

        merged_timeline = [date_rows[d] for d in sorted(date_rows.keys())]

        return {
            "period": period,
            "normalization_note": (
                "Each stock is normalized independently to Baseline = 100 at the start of its comparison window "
                "using its own native currency. Each company transitions from Actual (solid) to Predicted (dashed) "
                "at its own latest exchange trading date."
            ),
            "series": series_meta,
            "timeline": merged_timeline,
            "errors": errors,
            "disclaimer": STANDARD_DISCLAIMER,
        }

    # -------------------------------------------------------------------------
    # 10. Chronological, Leakage-Free Recursive Multi-Day Validation
    # -------------------------------------------------------------------------
    def run_chronological_validation(self, sample_stride: int = 40, max_origins_per_ticker: int = 25) -> dict[str, Any]:
        """Validate 1-day, 5-day, and 21-day recursive forecasts chronologically on out-of-sample test windows."""
        if self.model is None:
            return {"status": "unavailable", "message": self.model_error}
        if not os.path.exists(self.dataset_path):
            return {"status": "unavailable", "message": f"Validation dataset not found at '{self.dataset_path}'."}

        df = pd.read_csv(self.dataset_path)
        df["Date"] = pd.to_datetime(df["Date"])
        df = df.sort_values(["Ticker", "Date"]).reset_index(drop=True)

        horizon_metrics = {h: {"abs_pct_err": [], "sq_pct_err": [], "dir_hits": []} for h in (1, 5, 21)}
        per_ticker: dict[str, Any] = {}

        for ticker, g in df.groupby("Ticker"):
            prices = g.sort_values("Date")["Adj Close"].astype(float).tolist()
            n = len(prices)
            # Strict chronological out-of-sample last 20% slice
            test_start = max(MIN_ML_HISTORY_POINTS + 50, int(n * 0.80))
            if test_start >= n - 22:
                continue

            origins = list(range(test_start, n - 22, sample_stride))[:max_origins_per_ticker]
            t_5, t_21 = [], []
            for origin in origins:
                cur = list(prices[origin - 260 : origin + 1])
                base_p = cur[-1]
                for step in range(1, 22):
                    feat_map = self.extract_model_features(np.asarray(cur[-260:], dtype=float))
                    pred_ret = self._predict_single_step([feat_map[f] for f in self.features])
                    next_p = cur[-1] * (1.0 + pred_ret / 100.0)
                    cur.append(next_p)

                    if step in horizon_metrics:
                        actual_p = prices[origin + step]
                        pct_err = ((next_p - actual_p) / actual_p) * 100.0
                        horizon_metrics[step]["abs_pct_err"].append(abs(pct_err))
                        horizon_metrics[step]["sq_pct_err"].append(pct_err ** 2)
                        horizon_metrics[step]["dir_hits"].append(1.0 if (next_p > base_p) == (actual_p > base_p) else 0.0)
                        if step == 5:
                            t_5.append(abs(pct_err))
                        elif step == 21:
                            t_21.append(abs(pct_err))

            per_ticker[str(ticker)] = {
                "origins_evaluated": len(origins),
                "mape_5d_percent": round(float(np.mean(t_5)), 2) if t_5 else None,
                "mape_21d_percent": round(float(np.mean(t_21)), 2) if t_21 else None,
            }

        summary = {}
        for h, buckets in horizon_metrics.items():
            if buckets["abs_pct_err"]:
                summary[f"horizon_{h}d"] = {
                    "samples": len(buckets["abs_pct_err"]),
                    "mape_percent": round(float(np.mean(buckets["abs_pct_err"])), 4),
                    "rmse_percent": round(float(np.sqrt(np.mean(buckets["sq_pct_err"]))), 4),
                    "directional_accuracy_percent": round(float(np.mean(buckets["dir_hits"])) * 100.0, 2),
                }

        return {
            "status": "completed",
            "methodology": "Strict chronological out-of-sample recursive rollout (last 20% slice per ticker, zero future leakage)",
            "summary": summary,
            "per_ticker": per_ticker,
        }


_technical_service_instance: TechnicalAnalysisService | None = None


def get_technical_service() -> TechnicalAnalysisService:
    global _technical_service_instance
    if _technical_service_instance is None:
        _technical_service_instance = TechnicalAnalysisService()
    return _technical_service_instance
