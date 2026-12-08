"""M4 Technical / Market Behaviour experiment runner (read-only OHLCV from veritas_dev.db)."""
from __future__ import annotations

import json
import math
from pathlib import Path
import sqlite3
import time
from typing import Any

import numpy as np
import pandas as pd

from app.algorithms.common.evaluation import classification_metrics
from app.algorithms.common.preprocessing import LeakageSafePreprocessor
from app.experiments.m3_fundamental.run_uci_bankruptcy import PureNumpyRandomForest
from app.tools import indicators as ind


def load_5y_ohlcv(db_path: Path, limit_tickers: int = 12) -> dict[str, pd.DataFrame]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT symbol, payload FROM market_snapshots "
            "WHERE kind='prices' AND period='5y' ORDER BY symbol"
        ).fetchall()
    finally:
        con.close()

    out: dict[str, pd.DataFrame] = {}
    seen_base: set[str] = set()
    for sym, payload_raw in rows:
        base = sym.removesuffix(".NS").removesuffix(".BO")
        if base in seen_base:
            continue
        payload = json.loads(payload_raw) if isinstance(payload_raw, str) else payload_raw
        data_rows = payload.get("rows") if isinstance(payload, dict) else payload
        if not isinstance(data_rows, list) or len(data_rows) < 400:
            continue
        df = pd.DataFrame(data_rows)
        if not {"date", "open", "high", "low", "close", "volume"}.issubset(df.columns):
            continue
        df = df.dropna(subset=["date", "open", "high", "low", "close", "volume"]).sort_values("date").reset_index(drop=True)
        if len(df) < 400:
            continue
        seen_base.add(base)
        out[sym] = df
        if len(out) >= limit_tickers:
            break
    return out


def bollinger_bands(close: pd.Series, window: int = 20, num_std: float = 2.0) -> pd.DataFrame:
    mid = close.rolling(window).mean()
    std = close.rolling(window).std(ddof=0)
    return pd.DataFrame({"mid": mid, "upper": mid + num_std * std, "lower": mid - num_std * std})


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    prev_close = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_close).abs(),
        (df["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    up = df["high"].diff()
    down = -df["low"].diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    atr_s = atr(df, period)
    plus_di = 100.0 * pd.Series(plus_dm, index=df.index).ewm(alpha=1.0 / period, adjust=False).mean() / atr_s.replace(0, np.nan)
    minus_di = 100.0 * pd.Series(minus_dm, index=df.index).ewm(alpha=1.0 / period, adjust=False).mean() / atr_s.replace(0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def silhouette_score(X: np.ndarray, labels: np.ndarray) -> float:
    unique = np.unique(labels)
    if len(unique) < 2 or len(X) <= len(unique):
        return 0.0
    dists = np.linalg.norm(X[:, None, :] - X[None, :, :], axis=2)
    scores = []
    for i in range(len(X)):
        c = labels[i]
        same = labels == c
        a = float(np.mean(dists[i, same & (np.arange(len(X)) != i)])) if np.sum(same) > 1 else 0.0
        b = min(float(np.mean(dists[i, labels == oc])) for oc in unique if oc != c)
        scores.append((b - a) / max(a, b, 1e-12))
    return float(np.mean(scores))


def davies_bouldin_index(X: np.ndarray, labels: np.ndarray) -> float:
    unique = np.unique(labels)
    if len(unique) < 2:
        return 0.0
    centers = np.array([np.mean(X[labels == c], axis=0) for c in unique])
    scatters = np.array([float(np.mean(np.linalg.norm(X[labels == c] - centers[idx], axis=1))) for idx, c in enumerate(unique)])
    db_vals = []
    for i in range(len(unique)):
        ratios = [
            (scatters[i] + scatters[j]) / max(float(np.linalg.norm(centers[i] - centers[j])), 1e-12)
            for j in range(len(unique)) if i != j
        ]
        db_vals.append(max(ratios))
    return float(np.mean(db_vals))


def fit_kmeans(X: np.ndarray, k: int = 3, seed: int = 42, max_iter: int = 50) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    centers = X[rng.choice(len(X), size=k, replace=False)].copy()
    labels = np.zeros(len(X), dtype=int)
    for _ in range(max_iter):
        dists = np.linalg.norm(X[:, None, :] - centers[None, :, :], axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for c in range(k):
            if np.any(labels == c):
                centers[c] = np.mean(X[labels == c], axis=0)
    return centers, labels


def fit_gmm_diag(X: np.ndarray, k: int = 3, seed: int = 42, max_iter: int = 40) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    centers, init_labels = fit_kmeans(X, k=k, seed=seed, max_iter=15)
    n, d = X.shape
    means = centers.copy()
    vars_ = np.array([np.var(X[init_labels == c], axis=0) + 1e-3 if np.any(init_labels == c) else np.ones(d) for c in range(k)])
    weights = np.array([max(1e-3, float(np.mean(init_labels == c))) for c in range(k)])
    weights /= np.sum(weights)

    for _ in range(max_iter):
        log_prob = np.zeros((n, k), dtype=float)
        for c in range(k):
            log_det = float(np.sum(np.log(vars_[c])))
            quad = np.sum(((X - means[c]) ** 2) / vars_[c], axis=1)
            log_prob[:, c] = math.log(max(weights[c], 1e-12)) - 0.5 * (d * math.log(2.0 * math.pi) + log_det + quad)
        max_lp = np.max(log_prob, axis=1, keepdims=True)
        resp = np.exp(log_prob - max_lp)
        resp /= np.sum(resp, axis=1, keepdims=True)
        nk = np.sum(resp, axis=0) + 1e-8
        weights = nk / n
        means = (resp.T @ X) / nk[:, None]
        for c in range(k):
            diff = X - means[c]
            vars_[c] = (resp[:, c] @ (diff ** 2)) / nk[c] + 1e-3
    return weights, means, vars_


def predict_gmm_diag(X: np.ndarray, weights: np.ndarray, means: np.ndarray, vars_: np.ndarray) -> np.ndarray:
    k = len(weights)
    d = X.shape[1]
    log_prob = np.zeros((len(X), k), dtype=float)
    for c in range(k):
        log_det = float(np.sum(np.log(vars_[c])))
        quad = np.sum(((X - means[c]) ** 2) / vars_[c], axis=1)
        log_prob[:, c] = math.log(max(weights[c], 1e-12)) - 0.5 * (d * math.log(2.0 * math.pi) + log_det + quad)
    return np.argmax(log_prob, axis=1)


def run_m4_experiment(db_path: Path) -> dict[str, Any]:
    datasets = load_5y_ohlcv(db_path, limit_tickers=12)
    forecast_metrics: dict[str, list[dict[str, float]]] = {"naive_rw": [], "exp_smoothing": [], "ar1_returns": []}
    regime_results: list[dict[str, Any]] = []
    rf_metrics_all: list[dict[str, Any]] = []

    t_ind0 = time.perf_counter()
    sample_df = next(iter(datasets.values()))
    _ = ind.sma(sample_df["close"], 20)
    _ = ind.ema(sample_df["close"], 20)
    _ = ind.rsi(sample_df["close"], 14)
    _ = ind.macd(sample_df["close"])
    _ = bollinger_bands(sample_df["close"])
    _ = atr(sample_df)
    _ = adx(sample_df)
    ind_ms = (time.perf_counter() - t_ind0) * 1000.0

    for sym, df in datasets.items():
        closes = df["close"].astype(float).to_numpy()
        rets = np.diff(closes) / closes[:-1]
        split = int(len(rets) * 0.80)
        tr_r, te_r = rets[:split], rets[split:]
        te_prev_close = closes[split:-1]
        te_actual_close = closes[split + 1:]

        # 1. Naive Random Walk (pred return = 0)
        pred_rw = te_prev_close.copy()
        forecast_metrics["naive_rw"].append({
            "mae": float(np.mean(np.abs(te_actual_close - pred_rw))),
            "rmse": float(np.sqrt(np.mean((te_actual_close - pred_rw) ** 2))),
        })

        # 2. Simple Exponential Smoothing on returns (alpha=0.15, causal)
        alpha = 0.15
        level = float(np.mean(tr_r))
        for r in tr_r:
            level = alpha * r + (1.0 - alpha) * level
        ses_preds = []
        ses_dir = []
        for idx, r in enumerate(te_r):
            ses_preds.append(te_prev_close[idx] * (1.0 + level))
            ses_dir.append(int((level >= 0) == (r >= 0)))
            level = alpha * r + (1.0 - alpha) * level
        ses_arr = np.asarray(ses_preds)
        forecast_metrics["exp_smoothing"].append({
            "mae": float(np.mean(np.abs(te_actual_close - ses_arr))),
            "rmse": float(np.sqrt(np.mean((te_actual_close - ses_arr) ** 2))),
            "dir_acc": float(np.mean(ses_dir)),
        })

        # 3. AR(1) on daily returns (OLS fitted on train only)
        X_ar = np.column_stack([np.ones(len(tr_r) - 1), tr_r[:-1]])
        beta, *_ = np.linalg.lstsq(X_ar, tr_r[1:], rcond=None)
        prev_r = np.concatenate(([tr_r[-1]], te_r[:-1]))
        ar_pred_r = beta[0] + beta[1] * prev_r
        ar_preds = te_prev_close * (1.0 + ar_pred_r)
        forecast_metrics["ar1_returns"].append({
            "mae": float(np.mean(np.abs(te_actual_close - ar_preds))),
            "rmse": float(np.sqrt(np.mean((te_actual_close - ar_preds) ** 2))),
            "dir_acc": float(np.mean((ar_pred_r >= 0) == (te_r >= 0))),
        })

        # Regime clustering & RF direction on first 3 tickers to keep runtime fast
        if len(regime_results) < 3:
            feat_df = pd.DataFrame({
                "ret_5d": df["close"].pct_change(5),
                "ret_20d": df["close"].pct_change(20),
                "vol_20d": df["close"].pct_change().rolling(20).std() * math.sqrt(252.0),
                "vol_ratio": df["volume"] / df["volume"].rolling(20).mean(),
            }).dropna().reset_index(drop=True)
            reg_split = int(len(feat_df) * 0.70)
            f_names = ("ret_5d", "ret_20d", "vol_20d", "vol_ratio")
            rows = feat_df.to_dict("records")
            prep = LeakageSafePreprocessor(f_names)
            X_tr_reg = prep.fit_transform(rows[:reg_split])
            X_te_reg = prep.transform(rows[reg_split:])

            km_centers, km_tr = fit_kmeans(X_tr_reg, k=3, seed=42)
            km_te = np.argmin(np.linalg.norm(X_te_reg[:, None, :] - km_centers[None, :, :], axis=2), axis=1)
            gmm_w, gmm_m, gmm_v = fit_gmm_diag(X_tr_reg, k=3, seed=42)
            gmm_tr = predict_gmm_diag(X_tr_reg, gmm_w, gmm_m, gmm_v)
            gmm_te = predict_gmm_diag(X_te_reg, gmm_w, gmm_m, gmm_v)

            regime_results.append({
                "ticker": sym,
                "train_n": len(X_tr_reg),
                "test_n": len(X_te_reg),
                "kmeans_test_silhouette": round(silhouette_score(X_te_reg, km_te), 4),
                "kmeans_test_dbi": round(davies_bouldin_index(X_te_reg, km_te), 4),
                "gmm_test_silhouette": round(silhouette_score(X_te_reg, gmm_te), 4),
                "gmm_test_dbi": round(davies_bouldin_index(X_te_reg, gmm_te), 4),
            })

            # Supervised RF next-5-day positive return classification (chronological split)
            target_5d = (df["close"].shift(-5) > df["close"]).astype(float)
            rf_df = pd.DataFrame({
                "ret_5d": df["close"].pct_change(5),
                "ret_20d": df["close"].pct_change(20),
                "rsi14": ind.rsi(df["close"], 14),
                "vol_20d": df["close"].pct_change().rolling(20).std(),
                "y": target_5d,
            }).dropna().reset_index(drop=True)
            s_rf = int(len(rf_df) * 0.70)
            rf_cols = ["ret_5d", "ret_20d", "rsi14", "vol_20d"]
            X_rf_tr = rf_df[rf_cols].iloc[:s_rf].to_numpy()
            y_rf_tr = rf_df["y"].iloc[:s_rf].to_numpy(dtype=int)
            X_rf_te = rf_df[rf_cols].iloc[s_rf:].to_numpy()
            y_rf_te = rf_df["y"].iloc[s_rf:].to_numpy(dtype=int)
            rf = PureNumpyRandomForest(n_estimators=20, max_depth=4, random_state=42).fit(X_rf_tr, y_rf_tr)
            rf_p = rf.predict_proba(X_rf_te)
            rf_m = classification_metrics(y_rf_te, (rf_p >= 0.5).astype(int), rf_p)
            rf_m["ticker"] = sym
            rf_metrics_all.append(rf_m)

    summary_fc = {}
    for k, items in forecast_metrics.items():
        summary_fc[k] = {
            "mean_mae": round(float(np.mean([x["mae"] for x in items])), 4),
            "mean_rmse": round(float(np.mean([x["rmse"] for x in items])), 4),
            "mean_dir_acc": round(float(np.mean([x["dir_acc"] for x in items])), 4) if "dir_acc" in items[0] else None,
        }

    return {
        "tickers_evaluated": list(datasets.keys()),
        "indicator_suite_runtime_ms": round(ind_ms, 2),
        "time_series_forecasting": summary_fc,
        "regime_clustering": regime_results,
        "rf_5d_direction_baseline": rf_metrics_all,
        "not_evaluated": {
            "lstm": "NOT EVALUATED: PyTorch/TensorFlow not installed in requirements.txt and ~1,200 daily bars per equity is insufficient for deep sequence generalization.",
        },
    }


if __name__ == "__main__":
    db = Path(__file__).resolve().parents[3] / "veritas_dev.db"
    print(json.dumps(run_m4_experiment(db), indent=2))
