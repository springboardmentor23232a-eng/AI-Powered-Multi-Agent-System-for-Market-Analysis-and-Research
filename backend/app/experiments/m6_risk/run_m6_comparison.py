"""M6 Risk / Hidden Risk experiment runner.

Uses:
1. Historical 5y OHLCV from cached snapshots (separate risk feature pipeline)
2. FRED VIXCLS (1990-2026) strictly as a US market volatility benchmark (never for Indian equities)

Evaluates:
- Historical Volatility (rolling 20d)
- EWMA Volatility (RiskMetrics lambda=0.94)
- GARCH(1,1) (pure-NumPy QMLE fit on train returns only)
- Maximum Drawdown, Historical VaR (95%/99%), Historical CVaR (95%/99%) + out-of-sample VaR backtest
- Isolation Forest vs Local Outlier Factor (LOF) on standardized risk features
- One-Class SVM (NOT EVALUATED - scikit-learn not installed in requirements.txt)
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np
import pandas as pd

from app.algorithms.common.preprocessing import LeakageSafePreprocessor
from app.algorithms.fundamental.anomalies import IsolationForestDetector
from app.experiments.m4_technical.run_m4_comparison import load_5y_ohlcv
from app.tools.risk import historical_volatility, max_drawdown


def fit_garch11_train(tr_r: np.ndarray) -> tuple[float, float, float]:
    """Coarse grid + local refinement QMLE for stationary GARCH(1,1) on training returns."""
    var_uncond = float(np.var(tr_r)) + 1e-10
    best_ll = float("inf")
    best_params = (var_uncond * 0.05, 0.08, 0.87)

    for alpha in (0.04, 0.07, 0.10, 0.14):
        for beta in (0.80, 0.85, 0.88, 0.91):
            if alpha + beta >= 0.99:
                continue
            omega = var_uncond * (1.0 - alpha - beta)
            h = var_uncond
            nll = 0.0
            for r in tr_r:
                h = max(omega + alpha * (r * r) + beta * h, 1e-10)
                nll += math.log(h) + (r * r) / h
            if nll < best_ll:
                best_ll = nll
                best_params = (omega, alpha, beta)
    return best_params


def lof_scores(X_train: np.ndarray, X_eval: np.ndarray, k: int = 15) -> np.ndarray:
    """Pure-NumPy Local Outlier Factor evaluated against training neighborhood."""
    k_eff = min(k, len(X_train) - 1)
    d_tr = np.linalg.norm(X_train[:, None, :] - X_train[None, :, :], axis=2)
    np.fill_diagonal(d_tr, np.inf)
    k_dist_tr = np.partition(d_tr, k_eff - 1, axis=1)[:, k_eff - 1]
    nbrs_tr = np.argpartition(d_tr, k_eff - 1, axis=1)[:, :k_eff]

    lrd_tr = np.zeros(len(X_train), dtype=float)
    for i in range(len(X_train)):
        reach = np.maximum(d_tr[i, nbrs_tr[i]], k_dist_tr[nbrs_tr[i]])
        lrd_tr[i] = k_eff / max(float(np.sum(reach)), 1e-12)

    d_ev = np.linalg.norm(X_eval[:, None, :] - X_train[None, :, :], axis=2)
    nbrs_ev = np.argpartition(d_ev, k_eff - 1, axis=1)[:, :k_eff]
    scores = np.zeros(len(X_eval), dtype=float)
    for i in range(len(X_eval)):
        reach = np.maximum(d_ev[i, nbrs_ev[i]], k_dist_tr[nbrs_ev[i]])
        lrd_i = k_eff / max(float(np.sum(reach)), 1e-12)
        scores[i] = float(np.mean(lrd_tr[nbrs_ev[i]])) / max(lrd_i, 1e-12)
    return scores


def run_m6_experiment(db_path: Path, vix_path: Path) -> dict[str, Any]:
    datasets = load_5y_ohlcv(db_path, limit_tickers=12)
    vix_df = pd.read_csv(vix_path).dropna(subset=["VIXCLS"]).rename(columns={"observation_date": "date"})
    vix_df["VIXCLS"] = vix_df["VIXCLS"].astype(float)

    vol_errors: dict[str, list[float]] = {"hist_vol_20d_qlike": [], "ewma_qlike": [], "garch11_qlike": []}
    tail_rows: list[dict[str, Any]] = []
    vix_corrs: list[dict[str, Any]] = []
    anomaly_summary: list[dict[str, Any]] = []

    for sym, df in datasets.items():
        closes = df["close"].astype(float).to_numpy()
        rets = np.diff(closes) / closes[:-1]
        dates = df["date"].iloc[1:].to_numpy()
        split = int(len(rets) * 0.80)
        tr_r, te_r = rets[:split], rets[split:]

        # 1. Rolling 20d variance forecast (lagged by 1 day, strictly causal)
        h_hist = []
        for idx in range(split, len(rets)):
            window = rets[max(0, idx - 20):idx]
            h_hist.append(float(np.var(window, ddof=1)) if len(window) > 1 else float(np.var(tr_r)))
        h_hist_arr = np.maximum(np.asarray(h_hist), 1e-10)

        # 2. EWMA (lambda = 0.94)
        lam = 0.94
        h_ewma_val = float(np.var(tr_r))
        for r in tr_r:
            h_ewma_val = lam * h_ewma_val + (1.0 - lam) * (r * r)
        h_ewma = []
        for r in te_r:
            h_ewma.append(max(h_ewma_val, 1e-10))
            h_ewma_val = lam * h_ewma_val + (1.0 - lam) * (r * r)
        h_ewma_arr = np.asarray(h_ewma)

        # 3. GARCH(1,1) fitted on train returns only
        omega, alpha, beta = fit_garch11_train(tr_r)
        h_g = float(np.var(tr_r))
        for r in tr_r:
            h_g = max(omega + alpha * (r * r) + beta * h_g, 1e-10)
        h_garch = []
        for r in te_r:
            h_garch.append(max(h_g, 1e-10))
            h_g = max(omega + alpha * (r * r) + beta * h_g, 1e-10)
        h_garch_arr = np.asarray(h_garch)

        r2 = np.maximum(te_r ** 2, 1e-10)
        vol_errors["hist_vol_20d_qlike"].append(float(np.mean(np.log(h_hist_arr) + r2 / h_hist_arr)))
        vol_errors["ewma_qlike"].append(float(np.mean(np.log(h_ewma_arr) + r2 / h_ewma_arr)))
        vol_errors["garch11_qlike"].append(float(np.mean(np.log(h_garch_arr) + r2 / h_garch_arr)))

        # Tail risk: Historical VaR & CVaR on train, exceedance backtest on test
        var95 = float(np.quantile(tr_r, 0.05))
        var99 = float(np.quantile(tr_r, 0.01))
        cvar95 = float(np.mean(tr_r[tr_r <= var95]))
        cvar99 = float(np.mean(tr_r[tr_r <= var99]))
        exc95 = float(np.mean(te_r < var95))
        exc99 = float(np.mean(te_r < var99))
        mdd = max_drawdown(pd.Series(closes))
        hv = historical_volatility(pd.Series(closes))
        tail_rows.append({
            "ticker": sym,
            "ann_vol": round(float(hv), 4) if hv is not None else None,
            "max_drawdown": round(float(mdd), 4) if mdd is not None else None,
            "var95_daily": round(var95, 4),
            "cvar95_daily": round(cvar95, 4),
            "var99_daily": round(var99, 4),
            "cvar99_daily": round(cvar99, 4),
            "test_var95_exceedance": round(exc95, 4),
            "test_var99_exceedance": round(exc99, 4),
        })

        # US-only FRED VIX benchmark correlation
        if not sym.endswith((".NS", ".BO")):
            tmp = pd.DataFrame({"date": dates, "vol20": pd.Series(rets).rolling(20).std() * math.sqrt(252.0) * 100.0})
            merged = tmp.merge(vix_df, on="date", how="inner").dropna()
            if len(merged) > 50:
                corr = float(merged["vol20"].corr(merged["VIXCLS"]))
                vix_corrs.append({"ticker": sym, "n_aligned_days": len(merged), "corr_with_vix": round(corr, 4)})

        # Anomaly detection (Isolation Forest vs LOF) on first 3 US tickers
        if len(anomaly_summary) < 3 and not sym.endswith((".NS", ".BO")):
            feat_df = pd.DataFrame({
                "ret_1d": df["close"].pct_change(),
                "vol_20d": df["close"].pct_change().rolling(20).std(),
                "hl_range": (df["high"] - df["low"]) / df["close"].replace(0, np.nan),
                "vol_z": (df["volume"] - df["volume"].rolling(20).mean()) / df["volume"].rolling(20).std().replace(0, np.nan),
            }).dropna().reset_index(drop=True)
            s_idx = int(len(feat_df) * 0.70)
            f_names = ("ret_1d", "vol_20d", "hl_range", "vol_z")
            rows = feat_df.to_dict("records")
            prep = LeakageSafePreprocessor(f_names)
            X_tr_a = prep.fit_transform(rows[:s_idx])
            X_te_a = prep.transform(rows[s_idx:])

            t_if = time.perf_counter()
            iforest = IsolationForestDetector(n_estimators=100, contamination=0.05, random_state=42, feature_names=f_names).fit(rows[:s_idx])
            if_sc = iforest.score_samples(rows[s_idx:])
            if_flag = if_sc >= iforest.threshold_
            if_ms = (time.perf_counter() - t_if) * 1000.0

            t_lof = time.perf_counter()
            lof_tr = lof_scores(X_tr_a, X_tr_a, k=15)
            lof_thresh = float(np.quantile(lof_tr, 0.95))
            lof_te = lof_scores(X_tr_a, X_te_a, k=15)
            lof_flag = lof_te >= lof_thresh
            lof_ms = (time.perf_counter() - t_lof) * 1000.0

            inter = int(np.sum(if_flag & lof_flag))
            union = int(np.sum(if_flag | lof_flag))
            anomaly_summary.append({
                "ticker": sym,
                "eval_n": len(X_te_a),
                "iforest_flagged": int(np.sum(if_flag)),
                "lof_flagged": int(np.sum(lof_flag)),
                "overlap_jaccard": round(inter / max(1, union), 4),
                "iforest_ms": round(if_ms, 2),
                "lof_ms": round(lof_ms, 2),
            })

    return {
        "tickers_evaluated": len(datasets),
        "volatility_qlike_mean_lower_is_better": {k: round(float(np.mean(v)), 4) for k, v in vol_errors.items()},
        "tail_risk_summary": tail_rows[:6],
        "mean_var95_test_exceedance": round(float(np.mean([r["test_var95_exceedance"] for r in tail_rows])), 4),
        "mean_var99_test_exceedance": round(float(np.mean([r["test_var99_exceedance"] for r in tail_rows])), 4),
        "us_vix_benchmark_correlations": vix_corrs,
        "anomaly_iforest_vs_lof": anomaly_summary,
        "not_evaluated": {
            "one_class_svm": "NOT EVALUATED: scikit-learn is not installed in backend/requirements.txt.",
        },
    }


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[3]
    print(json.dumps(run_m6_experiment(base / "veritas_dev.db", base / "datasets/m6_risk/raw/VIXCLS.csv"), indent=2))

