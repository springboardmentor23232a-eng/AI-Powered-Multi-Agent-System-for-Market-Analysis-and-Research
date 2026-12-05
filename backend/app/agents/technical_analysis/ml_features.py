"""
Module 4: Technical Analysis Agent — Machine Learning Feature & Target Engineering

Builds strictly causal input features (using only observations <= t) and
forward-looking target variables (using only observations > t, up to t + horizon).
Reuses existing Module 4 deterministic helpers without duplicating indicator formulas.
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple, Any
import math
import numpy as np

from app.shared.schemas.stock import HistoricalDataResponse
from app.agents.technical_analysis.agent import (
    is_valid_price,
    calculate_log_returns,
    calculate_linear_regression,
    _calculate_raw_ema_series,
    calculate_simple_moving_average,
    calculate_relative_strength_index,
    calculate_macd,
    calculate_historical_volatility,
    TREND_THRESHOLD_PCT,
    TRADING_DAYS_PER_YEAR,
)


@dataclass
class TaskDataset:
    """
    Structured, leakage-free dataset for a single ML task.
    - X: 2D array of shape (n_samples, n_features) with strictly causal features at time t
    - y: 1D array of shape (n_samples,) with target labels at t + horizon
    - dates: list of observation timestamps corresponding to each row t
    - feature_names: ordered list of feature column names
    - baseline_preds: 1D array of persistence/naive baseline predictions for each row t
    - latest_X: 2D array of shape (1, n_features) for the most recent observation (for out-of-sample forecasting)
    - latest_date: timestamp string of the most recent observation
    - latest_current_value: optional current observed state/value at latest_date
    - horizon: forecast horizon in trading sessions
    - total_raw_observations: total candles in input
    - valid_feature_rows: rows with complete non-NaN features
    - valid_target_rows: rows with complete non-NaN features AND targets
    """
    task_id: str
    feature_names: List[str]
    X: np.ndarray
    y: np.ndarray
    dates: List[str]
    baseline_preds: np.ndarray
    latest_X: Optional[np.ndarray]
    latest_date: Optional[str]
    latest_current_value: Any
    horizon: int
    total_raw_observations: int
    valid_feature_rows: int
    valid_target_rows: int


def _extract_aligned_ohlcv(historical_data: HistoricalDataResponse) -> Dict[str, Any]:
    """
    Extracts chronologically aligned OHLCV lists from HistoricalDataResponse.
    Invalid/non-positive prices are preserved as None at their original index.
    """
    candles = sorted(historical_data.candles or [], key=lambda c: str(c.date))
    n = len(candles)
    dates: List[str] = []
    opens: List[Optional[float]] = []
    highs: List[Optional[float]] = []
    lows: List[Optional[float]] = []
    closes: List[Optional[float]] = []
    volumes: List[float] = []

    for c in candles:
        dates.append(str(c.date))
        c_val = is_valid_price(c.close)
        o_val = is_valid_price(c.open)
        h_val = is_valid_price(c.high)
        l_val = is_valid_price(c.low)
        v_val = float(c.volume) if (c.volume is not None and not math.isnan(float(c.volume)) and float(c.volume) >= 0) else 0.0

        closes.append(c_val)
        opens.append(o_val)
        highs.append(h_val)
        lows.append(l_val)
        volumes.append(v_val)

    return {
        "n": n,
        "dates": dates,
        "opens": opens,
        "highs": highs,
        "lows": lows,
        "closes": closes,
        "volumes": volumes,
    }


def _safe_div(num: Optional[float], den: Optional[float]) -> Optional[float]:
    if num is None or den is None or den == 0.0:
        return None
    val = num / den
    if math.isnan(val) or math.isinf(val):
        return None
    return val


def _rolling_mean_vol(volumes: List[float], idx: int, window: int = 20) -> Optional[float]:
    if idx < window - 1:
        return None
    sl = volumes[idx - window + 1 : idx + 1]
    mean_v = sum(sl) / float(window)
    return mean_v if mean_v > 0 else None


def _compute_n_day_log_return(closes: List[Optional[float]], idx: int, lag: int) -> Optional[float]:
    if idx < lag:
        return None
    p_curr = closes[idx]
    p_prev = closes[idx - lag]
    if p_curr is None or p_prev is None or p_curr <= 0 or p_prev <= 0:
        return None
    return math.log(p_curr / p_prev)


def _assemble_dataset(
    task_id: str,
    feature_names: List[str],
    feature_rows: List[Optional[List[float]]],
    targets: List[Any],
    baselines: List[Any],
    dates: List[str],
    horizon: int,
    total_raw: int,
    latest_current_value: Any = None,
) -> TaskDataset:
    """
    Filters rows where all features are finite and target/baseline are non-None.
    Also extracts latest_X (the most recent row with valid features, even if target at t+h is unknown).
    """
    n = len(dates)
    X_list: List[List[float]] = []
    y_list: List[Any] = []
    b_list: List[Any] = []
    d_list: List[str] = []

    valid_feature_rows = 0
    latest_X: Optional[np.ndarray] = None
    latest_date: Optional[str] = None

    for i in range(n):
        row = feature_rows[i]
        if row is not None and all(v is not None and math.isfinite(v) for v in row):
            valid_feature_rows += 1
            latest_X = np.array([row], dtype=float)
            latest_date = dates[i]

            if targets[i] is not None and baselines[i] is not None:
                # Ensure target is finite if numeric
                if isinstance(targets[i], (int, float)) and not math.isfinite(float(targets[i])):
                    continue
                X_list.append(row)
                y_list.append(targets[i])
                b_list.append(baselines[i])
                d_list.append(dates[i])

    X_arr = np.array(X_list, dtype=float) if X_list else np.empty((0, len(feature_names)), dtype=float)
    y_arr = np.array(y_list) if y_list else np.empty((0,))
    b_arr = np.array(b_list) if b_list else np.empty((0,))

    return TaskDataset(
        task_id=task_id,
        feature_names=feature_names,
        X=X_arr,
        y=y_arr,
        dates=d_list,
        baseline_preds=b_arr,
        latest_X=latest_X,
        latest_date=latest_date,
        latest_current_value=latest_current_value,
        horizon=horizon,
        total_raw_observations=total_raw,
        valid_feature_rows=valid_feature_rows,
        valid_target_rows=len(X_list),
    )


def build_task1_trend_dataset(historical_data: HistoricalDataResponse, horizon: int = 10) -> TaskDataset:
    """
    Task 1: Forward 10-session trend classification ('Upward Trend', 'Sideways Trend', 'Downward Trend').
    Target rule: forward h-session return >= +2.0% -> Upward; <= -2.0% -> Downward; else Sideways.
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, opens, highs, lows, closes, volumes = (
        ohlcv["n"], ohlcv["dates"], ohlcv["opens"], ohlcv["highs"],
        ohlcv["lows"], ohlcv["closes"], ohlcv["volumes"],
    )

    feature_names = [
        "ret_1d", "ret_5d", "ret_10d", "ret_20d",
        "rolling_slope_10", "rolling_r2_10",
        "intraday_range", "close_open_ret", "volume_ratio_20",
    ]
    feature_rows: List[Optional[List[float]]] = [None] * n
    targets: List[Optional[str]] = [None] * n
    baselines: List[Optional[str]] = [None] * n

    latest_trend_label: Optional[str] = None

    for i in range(n):
        c = closes[i]
        o = opens[i]
        h = highs[i]
        l = lows[i]
        if c is None or o is None or h is None or l is None:
            continue

        r1 = _compute_n_day_log_return(closes, i, 1)
        r5 = _compute_n_day_log_return(closes, i, 5)
        r10 = _compute_n_day_log_return(closes, i, 10)
        r20 = _compute_n_day_log_return(closes, i, 20)
        vol_mean = _rolling_mean_vol(volumes, i, 20)

        if None in (r1, r5, r10, r20, vol_mean) or i < 19:
            continue

        # Strictly causal 10-session OLS slope & R^2
        win_10 = closes[i - 9 : i + 1]
        if any(p is None for p in win_10):
            continue
        slope_10, _, r2_10 = calculate_linear_regression([float(p) for p in win_10])  # type: ignore
        norm_slope_10 = slope_10 / c  # Scale-invariant slope

        intraday_range = (h - l) / c
        close_open_ret = (c - o) / o
        vol_ratio = volumes[i] / vol_mean  # type: ignore

        feature_rows[i] = [
            r1, r5, r10, r20,
            norm_slope_10, r2_10,
            intraday_range, close_open_ret, vol_ratio,
        ]

        # Backward 10-session persistence baseline
        c_back = closes[i - horizon] if i >= horizon else None
        if c_back is not None and c_back > 0:
            back_pct = ((c - c_back) / c_back) * 100.0
            if back_pct >= TREND_THRESHOLD_PCT:
                b_label = "Upward Trend"
            elif back_pct <= -TREND_THRESHOLD_PCT:
                b_label = "Downward Trend"
            else:
                b_label = "Sideways Trend"
            baselines[i] = b_label
            latest_trend_label = b_label

        # Future target at t + horizon
        if i + horizon < n and closes[i + horizon] is not None:
            c_fut = closes[i + horizon]
            fut_pct = ((c_fut - c) / c) * 100.0  # type: ignore
            if fut_pct >= TREND_THRESHOLD_PCT:
                targets[i] = "Upward Trend"
            elif fut_pct <= -TREND_THRESHOLD_PCT:
                targets[i] = "Downward Trend"
            else:
                targets[i] = "Sideways Trend"

    return _assemble_dataset(
        task_id="task1_trend",
        feature_names=feature_names,
        feature_rows=feature_rows,
        targets=targets,
        baselines=baselines,
        dates=dates,
        horizon=horizon,
        total_raw=n,
        latest_current_value=latest_trend_label,
    )


def build_task2_sma_dataset(historical_data: HistoricalDataResponse, horizon: int = 5) -> TaskDataset:
    """
    Task 2: Predict whether closing price will be above SMA20 after 5 trading sessions.
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, closes = ohlcv["n"], ohlcv["dates"], ohlcv["closes"]

    # Reuse Task 2 SMA calculation for 20 and 50 on contiguous cleaned closes
    # To preserve strict index alignment, compute rolling SMA on aligned closes where valid
    sma20: List[Optional[float]] = [None] * n
    sma50: List[Optional[float]] = [None] * n
    for i in range(n):
        if i >= 19 and all(closes[j] is not None for j in range(i - 19, i + 1)):
            sma20[i] = sum(float(closes[j]) for j in range(i - 19, i + 1)) / 20.0  # type: ignore
        if i >= 49 and all(closes[j] is not None for j in range(i - 49, i + 1)):
            sma50[i] = sum(float(closes[j]) for j in range(i - 49, i + 1)) / 50.0  # type: ignore

    feature_names = [
        "dist_sma20", "dist_sma50", "sma20_slope_5",
        "sma20_50_spread", "consec_above_sma20",
    ]
    feature_rows: List[Optional[List[float]]] = [None] * n
    targets: List[Optional[int]] = [None] * n
    baselines: List[Optional[int]] = [None] * n

    consec = 0
    latest_state: Optional[int] = None

    for i in range(n):
        c = closes[i]
        s20 = sma20[i]
        s50 = sma50[i]
        if c is not None and s20 is not None:
            if c > s20:
                consec = consec + 1 if consec > 0 else 1
            elif c < s20:
                consec = consec - 1 if consec < 0 else -1
            else:
                consec = 0
        else:
            consec = 0

        if c is None or s20 is None or s50 is None or i < 5 or sma20[i - 5] is None:
            continue

        dist_20 = _safe_div(c - s20, s20)
        dist_50 = _safe_div(c - s50, s50)
        slope_5 = _safe_div(s20 - sma20[i - 5], sma20[i - 5])  # type: ignore
        spread = _safe_div(s20 - s50, s50)

        if None in (dist_20, dist_50, slope_5, spread):
            continue

        feature_rows[i] = [dist_20, dist_50, slope_5, spread, float(consec)]
        b_val = 1 if c > s20 else 0
        baselines[i] = b_val
        latest_state = b_val

        if i + horizon < n and closes[i + horizon] is not None and sma20[i + horizon] is not None:
            targets[i] = 1 if closes[i + horizon] > sma20[i + horizon] else 0  # type: ignore

    return _assemble_dataset(
        task_id="task2_sma",
        feature_names=feature_names,
        feature_rows=feature_rows,
        targets=targets,
        baselines=baselines,
        dates=dates,
        horizon=horizon,
        total_raw=n,
        latest_current_value=latest_state,
    )


def build_task3_ema_dataset(historical_data: HistoricalDataResponse, horizon: int = 5) -> TaskDataset:
    """
    Task 3: Predict whether after 5 sessions: C_{t+5} > C_t AND C_{t+5} > EMA20_{t+5}.
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, closes, volumes = ohlcv["n"], ohlcv["dates"], ohlcv["closes"], ohlcv["volumes"]

    # Reuse Task 3 EMA helper on valid prices (aligned only if no gaps; if gaps exist, compute cleanly)
    clean_pairs = [(i, float(closes[i])) for i in range(n) if closes[i] is not None]
    ema12: List[Optional[float]] = [None] * n
    ema20: List[Optional[float]] = [None] * n
    ema26: List[Optional[float]] = [None] * n

    if clean_pairs:
        c_vals = [p[1] for p in clean_pairs]
        e12_raw = _calculate_raw_ema_series(c_vals, 12)
        e20_raw = _calculate_raw_ema_series(c_vals, 20)
        e26_raw = _calculate_raw_ema_series(c_vals, 26)
        for idx_pos, (orig_i, _) in enumerate(clean_pairs):
            ema12[orig_i] = e12_raw[idx_pos]
            ema20[orig_i] = e20_raw[idx_pos]
            ema26[orig_i] = e26_raw[idx_pos]

    feature_names = [
        "dist_ema12", "dist_ema26", "ema20_slope_5",
        "ema20_accel_5", "ema12_26_spread", "volume_ratio_20",
    ]
    feature_rows: List[Optional[List[float]]] = [None] * n
    targets: List[Optional[int]] = [None] * n
    baselines: List[Optional[int]] = [None] * n
    latest_state: Optional[int] = None

    for i in range(n):
        c = closes[i]
        e12, e20, e26 = ema12[i], ema20[i], ema26[i]
        vol_mean = _rolling_mean_vol(volumes, i, 20)

        if i < 10 or None in (c, e12, e20, e26, vol_mean, ema20[i - 5], ema20[i - 10]):
            continue

        dist_12 = _safe_div(c - e12, e12)  # type: ignore
        dist_26 = _safe_div(c - e26, e26)  # type: ignore
        slope_now = _safe_div(e20 - ema20[i - 5], ema20[i - 5])  # type: ignore
        slope_prev = _safe_div(ema20[i - 5] - ema20[i - 10], ema20[i - 10])  # type: ignore
        accel = (slope_now - slope_prev) if (slope_now is not None and slope_prev is not None) else None
        spread = _safe_div(e12 - e26, e26)  # type: ignore
        vol_ratio = volumes[i] / vol_mean  # type: ignore

        if None in (dist_12, dist_26, slope_now, accel, spread):
            continue

        feature_rows[i] = [dist_12, dist_26, slope_now, accel, spread, vol_ratio]
        b_val = 1 if c > e20 else 0  # type: ignore
        baselines[i] = b_val
        latest_state = b_val

        if i + horizon < n and closes[i + horizon] is not None and ema20[i + horizon] is not None:
            c_fut = closes[i + horizon]
            e20_fut = ema20[i + horizon]
            targets[i] = 1 if (c_fut > c and c_fut > e20_fut) else 0  # type: ignore

    return _assemble_dataset(
        task_id="task3_ema",
        feature_names=feature_names,
        feature_rows=feature_rows,
        targets=targets,
        baselines=baselines,
        dates=dates,
        horizon=horizon,
        total_raw=n,
        latest_current_value=latest_state,
    )


def _rsi_category(val: float) -> str:
    if val <= 30.0:
        return "Oversold"
    if val >= 70.0:
        return "Overbought"
    return "Neutral"


def build_task4_rsi_dataset(historical_data: HistoricalDataResponse, horizon: int = 5) -> TaskDataset:
    """
    Task 4: Predict RSI category ('Oversold', 'Neutral', 'Overbought') after 5 sessions.
    Boundary: Oversold <= 30.0; 30.0 < Neutral < 70.0; Overbought >= 70.0.
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, closes = ohlcv["n"], ohlcv["dates"], ohlcv["closes"]

    # Compute RSI(14) and Volatility(20) using existing Task 4 & Task 6 helpers
    rsi_res = calculate_relative_strength_index(
        prices=[c if c is not None else None for c in closes],
        window=14,
        dates=dates,
    )
    vol_res = calculate_historical_volatility(
        prices=closes,
        rolling_window=20,
        dates=dates,
    )

    # Map date -> rsi, date -> vol
    rsi_map = {pt.date: pt.rsi for pt in rsi_res.series}
    vol_map = {pt.date: pt.rolling_volatility for pt in vol_res.series}

    rsi_arr: List[Optional[float]] = [rsi_map.get(d) for d in dates]
    vol_arr: List[Optional[float]] = [vol_map.get(d) for d in dates]

    feature_names = [
        "rsi_14", "rsi_lag1", "rsi_lag3", "rsi_lag5",
        "rsi_velocity_3", "rsi_min_5", "rsi_max_5",
        "ret_1d", "vol_20",
    ]
    feature_rows: List[Optional[List[float]]] = [None] * n
    targets: List[Optional[str]] = [None] * n
    baselines: List[Optional[str]] = [None] * n
    latest_tier: Optional[str] = None

    for i in range(n):
        if i < 5:
            continue
        r0, r1, r3, r5 = rsi_arr[i], rsi_arr[i - 1], rsi_arr[i - 3], rsi_arr[i - 5]
        ret_1 = _compute_n_day_log_return(closes, i, 1)
        v20 = vol_arr[i]

        win5_rsi = [rsi_arr[j] for j in range(i - 4, i + 1)]
        if None in (r0, r1, r3, r5, ret_1, v20) or any(x is None for x in win5_rsi):
            continue

        rsi_vel = r0 - r3  # type: ignore
        rsi_min5 = min(float(x) for x in win5_rsi)  # type: ignore
        rsi_max5 = max(float(x) for x in win5_rsi)  # type: ignore

        feature_rows[i] = [
            float(r0), float(r1), float(r3), float(r5),
            float(rsi_vel), rsi_min5, rsi_max5,
            float(ret_1), float(v20),
        ]
        b_cat = _rsi_category(float(r0))  # type: ignore
        baselines[i] = b_cat
        latest_tier = b_cat

        if i + horizon < n and rsi_arr[i + horizon] is not None:
            targets[i] = _rsi_category(float(rsi_arr[i + horizon]))  # type: ignore

    return _assemble_dataset(
        task_id="task4_rsi",
        feature_names=feature_names,
        feature_rows=feature_rows,
        targets=targets,
        baselines=baselines,
        dates=dates,
        horizon=horizon,
        total_raw=n,
        latest_current_value=latest_tier,
    )


def build_task5_macd_dataset(historical_data: HistoricalDataResponse, horizon: int = 5) -> TaskDataset:
    """
    Task 5: Predict whether MACD histogram > 0 at t+5 OR a bullish MACD crossover occurs in t+1..t+5.
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, closes = ohlcv["n"], ohlcv["dates"], ohlcv["closes"]

    macd_res = calculate_macd(prices=closes, fast_window=12, slow_window=26, signal_window=9, dates=dates)
    rsi_res = calculate_relative_strength_index(prices=closes, window=14, dates=dates)
    vol_res = calculate_historical_volatility(prices=closes, rolling_window=20, dates=dates)

    macd_map = {pt.date: pt for pt in macd_res.series}
    rsi_map = {pt.date: pt.rsi for pt in rsi_res.series}
    vol_map = {pt.date: pt.rolling_volatility for pt in vol_res.series}

    macd_arr = [macd_map[d].macd if d in macd_map else None for d in dates]
    sig_arr = [macd_map[d].signal if d in macd_map else None for d in dates]
    hist_arr = [macd_map[d].histogram if d in macd_map else None for d in dates]
    rsi_arr = [rsi_map.get(d) for d in dates]
    vol_arr = [vol_map.get(d) for d in dates]

    feature_names = [
        "macd_norm", "signal_norm", "hist_norm",
        "hist_delta_1", "hist_delta_3", "dist_zero_norm",
        "rsi_14", "vol_20",
    ]
    feature_rows: List[Optional[List[float]]] = [None] * n
    targets: List[Optional[int]] = [None] * n
    baselines: List[Optional[int]] = [None] * n
    latest_state: Optional[int] = None

    for i in range(n):
        if i < 3:
            continue
        c = closes[i]
        m0, s0, h0 = macd_arr[i], sig_arr[i], hist_arr[i]
        h1, h3 = hist_arr[i - 1], hist_arr[i - 3]
        r0, v20 = rsi_arr[i], vol_arr[i]

        if None in (c, m0, s0, h0, h1, h3, r0, v20) or c <= 0:  # type: ignore
            continue

        feature_rows[i] = [
            float(m0) / float(c),
            float(s0) / float(c),
            float(h0) / float(c),
            float(h0 - h1) / float(c),  # type: ignore
            float(h0 - h3) / float(c),  # type: ignore
            abs(float(m0)) / float(c),
            float(r0),
            float(v20),
        ]
        b_val = 1 if float(h0) > 0.0 else 0  # type: ignore
        baselines[i] = b_val
        latest_state = b_val

        if i + horizon < n and hist_arr[i + horizon] is not None:
            hist_pos_at_h = float(hist_arr[i + horizon]) > 0.0  # type: ignore
            bull_cross = False
            for k in range(i + 1, i + horizon + 1):
                if (
                    macd_arr[k - 1] is not None and sig_arr[k - 1] is not None
                    and macd_arr[k] is not None and sig_arr[k] is not None
                ):
                    if macd_arr[k - 1] <= sig_arr[k - 1] and macd_arr[k] > sig_arr[k]:  # type: ignore
                        bull_cross = True
                        break
            targets[i] = 1 if (hist_pos_at_h or bull_cross) else 0

    return _assemble_dataset(
        task_id="task5_macd",
        feature_names=feature_names,
        feature_rows=feature_rows,
        targets=targets,
        baselines=baselines,
        dates=dates,
        horizon=horizon,
        total_raw=n,
        latest_current_value=latest_state,
    )


def build_task6_volatility_dataset(historical_data: HistoricalDataResponse, horizon: int = 20) -> TaskDataset:
    """
    Task 6: Forecast forward 20-session realized annualized volatility.
    Target uses ONLY consecutive valid future log returns r_{t+1..t+20}; gaps are never bridged.
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, highs, lows, closes, volumes = (
        ohlcv["n"], ohlcv["dates"], ohlcv["highs"],
        ohlcv["lows"], ohlcv["closes"], ohlcv["volumes"],
    )

    aligned_returns = calculate_log_returns(closes, include_initial=True)
    vol20_res = calculate_historical_volatility(prices=closes, rolling_window=20, dates=dates)
    vol5_res = calculate_historical_volatility(prices=closes, rolling_window=5, dates=dates)

    vol20_arr = [pt.rolling_volatility for pt in vol20_res.series]
    vol5_arr = [pt.rolling_volatility for pt in vol5_res.series]

    feature_names = [
        "vol_20", "vol_5", "vol_lag5", "vol_lag10",
        "abs_ret_1d", "downside_ret_1d", "parkinson_range", "volume_shock_20",
    ]
    feature_rows: List[Optional[List[float]]] = [None] * n
    targets: List[Optional[float]] = [None] * n
    baselines: List[Optional[float]] = [None] * n
    latest_vol: Optional[float] = None
    sqrt_252 = math.sqrt(TRADING_DAYS_PER_YEAR)

    for i in range(n):
        if i < 10:
            continue
        v20, v5 = vol20_arr[i], vol5_arr[i]
        v_lag5, v_lag10 = vol20_arr[i - 5], vol20_arr[i - 10]
        r1 = aligned_returns[i]
        h, l = highs[i], lows[i]
        vol_mean = _rolling_mean_vol(volumes, i, 20)

        if None in (v20, v5, v_lag5, v_lag10, r1, h, l, vol_mean) or l <= 0 or h < l:  # type: ignore
            continue

        abs_r = abs(float(r1))
        downside_r = min(float(r1), 0.0)
        parkinson = math.log(float(h) / float(l))
        vol_shock = volumes[i] / float(vol_mean)

        feature_rows[i] = [
            float(v20), float(v5), float(v_lag5), float(v_lag10),
            abs_r, downside_r, parkinson, vol_shock,
        ]
        baselines[i] = float(v20)
        latest_vol = float(v20)

        # Forward 20 consecutive valid returns r_{i+1 .. i+20}
        if i + horizon < n:
            fut_rets = aligned_returns[i + 1 : i + horizon + 1]
            if len(fut_rets) == horizon and all(r is not None for r in fut_rets):
                vals = [float(r) for r in fut_rets]  # type: ignore
                mean_f = sum(vals) / float(horizon)
                var_f = sum((r - mean_f) ** 2 for r in vals) / float(horizon - 1)
                std_f = math.sqrt(max(0.0, var_f))
                targets[i] = round(std_f * sqrt_252 * 100.0, 4)

    return _assemble_dataset(
        task_id="task6_volatility",
        feature_names=feature_names,
        feature_rows=feature_rows,
        targets=targets,
        baselines=baselines,
        dates=dates,
        horizon=horizon,
        total_raw=n,
        latest_current_value=latest_vol,
    )


def build_task8_conditions_datasets(
    historical_data: HistoricalDataResponse,
    horizon: int = 5,
) -> Dict[str, TaskDataset]:
    """
    Task 8: Builds binary forward-condition datasets (horizon=5) for supported predefined conditions:
    - price_above_sma
    - price_above_ema
    - macd_positive_histogram
    - rsi_oversold
    - rsi_overbought
    - volatility_high
    - upward_trend
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, closes, volumes = ohlcv["n"], ohlcv["dates"], ohlcv["closes"], ohlcv["volumes"]

    sma_res = calculate_simple_moving_average(prices=closes, window=20, dates=dates)
    ema_res = calculate_exponential_moving_average_aligned(closes)
    rsi_res = calculate_relative_strength_index(prices=closes, window=14, dates=dates)
    macd_res = calculate_macd(prices=closes, fast_window=12, slow_window=26, signal_window=9, dates=dates)
    vol_res = calculate_historical_volatility(prices=closes, rolling_window=20, dates=dates)

    sma_map = {pt.date: pt.sma for pt in sma_res.series}
    rsi_map = {pt.date: pt.rsi for pt in rsi_res.series}
    macd_map = {pt.date: pt for pt in macd_res.series}
    vol_map = {pt.date: pt.rolling_volatility for pt in vol_res.series}

    sma_arr = [sma_map.get(d) for d in dates]
    rsi_arr = [rsi_map.get(d) for d in dates]
    macd_arr = [macd_map[d].macd if d in macd_map else None for d in dates]
    sig_arr = [macd_map[d].signal if d in macd_map else None for d in dates]
    hist_arr = [macd_map[d].histogram if d in macd_map else None for d in dates]
    vol_arr = [vol_map.get(d) for d in dates]

    feature_names = [
        "dist_sma20", "dist_ema20", "rsi_14",
        "macd_norm", "signal_norm", "hist_norm",
        "vol_20", "rolling_slope_10", "rolling_r2_10",
        "volume_ratio_20", "rsi_delta_1", "hist_delta_1",
    ]

    supported_conditions = [
        "price_above_sma",
        "price_above_ema",
        "macd_positive_histogram",
        "rsi_oversold",
        "rsi_overbought",
        "volatility_high",
        "upward_trend",
    ]

    feature_rows: List[Optional[List[float]]] = [None] * n
    cond_states: Dict[str, List[Optional[int]]] = {c: [None] * n for c in supported_conditions}

    for i in range(n):
        c = closes[i]
        s20 = sma_arr[i]
        e20 = ema_res[i]
        r14 = rsi_arr[i]
        m0, sig0, h0 = macd_arr[i], sig_arr[i], hist_arr[i]
        v20 = vol_arr[i]

        # Track condition state at index i whenever indicator is available
        if c is not None and s20 is not None:
            cond_states["price_above_sma"][i] = 1 if c > s20 else 0
        if c is not None and e20 is not None:
            cond_states["price_above_ema"][i] = 1 if c > e20 else 0
        if h0 is not None:
            cond_states["macd_positive_histogram"][i] = 1 if h0 > 0.0 else 0
        if r14 is not None:
            cond_states["rsi_oversold"][i] = 1 if r14 <= 30.0 else 0
            cond_states["rsi_overbought"][i] = 1 if r14 >= 70.0 else 0
        if v20 is not None:
            cond_states["volatility_high"][i] = 1 if (30.0 <= v20 <= 50.0) else 0
        if i >= 9 and all(closes[j] is not None for j in range(i - 9, i + 1)):
            win10 = [float(closes[j]) for j in range(i - 9, i + 1)]  # type: ignore
            pct10 = ((win10[-1] - win10[0]) / win10[0]) * 100.0
            sl10, _, _ = calculate_linear_regression(win10)
            cond_states["upward_trend"][i] = 1 if (pct10 >= TREND_THRESHOLD_PCT and sl10 > 0.0) else 0

        if i < 19:
            continue
        r_prev = rsi_arr[i - 1]
        h_prev = hist_arr[i - 1]
        vol_mean = _rolling_mean_vol(volumes, i, 20)

        if None in (c, s20, e20, r14, m0, sig0, h0, v20, r_prev, h_prev, vol_mean) or c <= 0:  # type: ignore
            continue

        win10_f = closes[i - 9 : i + 1]
        if any(p is None for p in win10_f):
            continue
        sl_10, _, r2_10 = calculate_linear_regression([float(p) for p in win10_f])  # type: ignore

        dist_s = _safe_div(c - s20, s20)  # type: ignore
        dist_e = _safe_div(c - e20, e20)  # type: ignore
        if None in (dist_s, dist_e):
            continue

        feature_rows[i] = [
            float(dist_s),  # type: ignore
            float(dist_e),  # type: ignore
            float(r14),
            float(m0) / float(c),
            float(sig0) / float(c),
            float(h0) / float(c),
            float(v20),
            sl_10 / float(c),
            r2_10,
            volumes[i] / float(vol_mean),
            float(r14 - r_prev),  # type: ignore
            float(h0 - h_prev) / float(c),  # type: ignore
        ]

    datasets: Dict[str, TaskDataset] = {}
    for cond_id in supported_conditions:
        states = cond_states[cond_id]
        targets: List[Optional[int]] = [None] * n
        baselines: List[Optional[int]] = [None] * n
        latest_state: Optional[int] = None

        for i in range(n):
            if states[i] is not None:
                baselines[i] = states[i]
                latest_state = states[i]
            if i + horizon < n and states[i + horizon] is not None:
                targets[i] = states[i + horizon]

        datasets[cond_id] = _assemble_dataset(
            task_id=f"task8_{cond_id}",
            feature_names=feature_names,
            feature_rows=feature_rows,
            targets=targets,
            baselines=baselines,
            dates=dates,
            horizon=horizon,
            total_raw=n,
            latest_current_value=latest_state,
        )

    return datasets


def calculate_exponential_moving_average_aligned(closes: List[Optional[float]], window: int = 20) -> List[Optional[float]]:
    """
    Computes EMA(window) on valid prices and maps back to original indices.
    """
    n = len(closes)
    out: List[Optional[float]] = [None] * n
    clean_pairs = [(i, float(closes[i])) for i in range(n) if closes[i] is not None]
    if not clean_pairs:
        return out
    ema_raw = _calculate_raw_ema_series([p[1] for p in clean_pairs], window)
    for pos, (orig_i, _) in enumerate(clean_pairs):
        out[orig_i] = ema_raw[pos]
    return out


def build_price_forecast_dataset(historical_data: HistoricalDataResponse, horizon: int = 5) -> TaskDataset:
    """
    Causal feature dataset for forecasting forward h-session log return ln(C_{t+h} / C_t),
    which maps to predicted closing price P_{t+h} = P_t * exp(r_hat).
    """
    ohlcv = _extract_aligned_ohlcv(historical_data)
    n, dates, closes, volumes = ohlcv["n"], ohlcv["dates"], ohlcv["closes"], ohlcv["volumes"]

    sma_res = calculate_simple_moving_average(prices=closes, window=20, dates=dates)
    ema_arr = calculate_exponential_moving_average_aligned(closes, window=20)
    rsi_res = calculate_relative_strength_index(prices=closes, window=14, dates=dates)
    vol_res = calculate_historical_volatility(prices=closes, rolling_window=20, dates=dates)

    sma_map = {pt.date: pt.sma for pt in sma_res.series}
    rsi_map = {pt.date: pt.rsi for pt in rsi_res.series}
    vol_map = {pt.date: pt.rolling_volatility for pt in vol_res.series}

    feature_names = [
        "ret_1d", "ret_5d", "ret_10d", "dist_sma20",
        "dist_ema20", "rsi_14", "vol_20", "rolling_slope_10", "volume_ratio_20",
    ]
    feature_rows: List[Optional[List[float]]] = [None] * n
    targets: List[Optional[float]] = [None] * n
    baselines: List[Optional[float]] = [None] * n
    latest_close: Optional[float] = None

    for i in range(n):
        c = closes[i]
        if c is None or c <= 0:
            continue
        latest_close = float(c)
        if i < 19:
            continue

        r1 = _compute_n_day_log_return(closes, i, 1)
        r5 = _compute_n_day_log_return(closes, i, 5)
        r10 = _compute_n_day_log_return(closes, i, 10)
        s20 = sma_map.get(dates[i])
        e20 = ema_arr[i]
        r14 = rsi_map.get(dates[i])
        v20 = vol_map.get(dates[i])
        vol_mean = _rolling_mean_vol(volumes, i, 20)

        if None in (r1, r5, r10, s20, e20, r14, v20, vol_mean):
            continue

        win10 = closes[i - 9 : i + 1]
        if any(p is None for p in win10):
            continue
        sl10, _, _ = calculate_linear_regression([float(p) for p in win10])  # type: ignore

        dist_s = _safe_div(c - s20, s20)  # type: ignore
        dist_e = _safe_div(c - e20, e20)  # type: ignore
        if None in (dist_s, dist_e):
            continue

        feature_rows[i] = [
            float(r1), float(r5), float(r10), float(dist_s),  # type: ignore
            float(dist_e), float(r14), float(v20), sl10 / float(c), volumes[i] / float(vol_mean),  # type: ignore
        ]
        baselines[i] = 0.0  # Random-walk persistence baseline (0 expected log return)

        if i + horizon < n and closes[i + horizon] is not None and closes[i + horizon] > 0:  # type: ignore
            targets[i] = math.log(float(closes[i + horizon]) / float(c))  # type: ignore

    return _assemble_dataset(
        task_id=f"price_forecast_{horizon}d",
        feature_names=feature_names,
        feature_rows=feature_rows,
        targets=targets,
        baselines=baselines,
        dates=dates,
        horizon=horizon,
        total_raw=n,
        latest_current_value=latest_close,
    )
