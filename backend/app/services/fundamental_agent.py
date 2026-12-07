from concurrent.futures import ThreadPoolExecutor
import importlib
import json
import pathlib
import time
from typing import Any
import joblib
import numpy as np
import pandas as pd

from app.services.market_data import _get_profile_and_financials, _resolve_symbol_with_fallback

BASE_DIR = pathlib.Path(__file__).resolve().parents[2]
CSV_CANDIDATES = [
    BASE_DIR / "data" / "Financial_Statements_Filtered.csv",
    BASE_DIR / "data" / "Financial_Statements_Cleaned.csv",
    BASE_DIR / "data" / "Financial Statements.csv",
]
MODELS_DIR = BASE_DIR / "models"


def _load_full_csv() -> pd.DataFrame | None:
    global _CSV_DF_CACHE
    if _CSV_DF_CACHE is not None:
        return _CSV_DF_CACHE
    for path in CSV_CANDIDATES:
        if path.exists():
            df = pd.read_csv(path)
            df.columns = [c.strip() for c in df.columns]
            df["Company"] = df["Company"].astype(str).str.strip()
            df["Category"] = df["Category"].astype(str).str.strip().replace(
                {"BANK": "Bank", "FOOD": "Food", "ELEC": "Electronics", "LOGI": "Logistics"}
            )
            df = df.drop_duplicates().drop_duplicates(subset=["Year", "Company"], keep="first")
            _CSV_DF_CACHE = df
            return df
    return None


def _load_csv_company(ticker: str) -> tuple[pd.DataFrame | None, pd.DataFrame | None, list[str]]:
    clean = ticker.strip().upper().split(".")[0]
    alias_map = {"GOOGL": "GOOG"}
    lookup = alias_map.get(clean, clean)

    raw_df = _load_full_csv()
    if raw_df is None:
        return None, None, []

    sub_raw = raw_df[raw_df["Company"].str.upper() == lookup].sort_values("Year")
    if sub_raw.empty:
        return None, raw_df, []

    data_issues: list[str] = []
    for col in sub_raw.columns:
        na_years = sub_raw.loc[sub_raw[col].isna(), "Year"].tolist()
        if na_years:
            data_issues.append(f"Missing '{col}' in year(s) {na_years} (imputed via company backfill).")

    if (sub_raw["EBITDA"] == 1).any():
        data_issues.append("Inconsistent/placeholder EBITDA = 1 detected (standard for Bank category in dataset).")
    if (sub_raw["Share Holder Equity"] < 0).any():
        neg_years = sub_raw.loc[sub_raw["Share Holder Equity"] < 0, "Year"].tolist()
        data_issues.append(f"Negative Shareholder Equity in year(s) {neg_years}; P/B ratio marked N/A.")

    sub = sub_raw.copy()
    num_cols = sub.select_dtypes(include="number").columns
    sub[num_cols] = sub[num_cols].bfill().ffill()
    return sub, raw_df, data_issues


def _pct_change(latest: float | None, prev: float | None) -> float | None:
    if latest is None or prev is None or prev == 0:
        return None
    return round(((latest - prev) / abs(prev)) * 100.0, 2)


def _find_metric(rows: list[dict[str, Any]], candidates: list[str]) -> tuple[float | None, float | None, list[tuple[str, float]]]:
    for row in rows:
        name = row.get("metric", "").lower().replace(" ", "")
        for cand in candidates:
            if cand.lower().replace(" ", "") in name:
                vals = row.get("values") or {}
                parsed = [(k, float(v)) for k, v in vals.items() if v is not None]
                parsed.sort(key=lambda x: x[0], reverse=True)
                if parsed:
                    return parsed[0][1], (parsed[1][1] if len(parsed) > 1 else None), parsed
    return None, None, []


def _predict_with_trained_models(features_dict: dict[str, float | None]) -> dict[str, Any]:
    global _SKLEARN_BUNDLE, _KERAS_MODEL, _MODEL_METRICS
    pkl_path = MODELS_DIR / "fundamental_sklearn.pkl"
    keras_path = MODELS_DIR / "fundamental_nn.keras"
    metrics_path = MODELS_DIR / "model_metrics.json"

    if not pkl_path.exists():
        return {"status": "untrained", "note": "Place trained models in backend/models/ to enable AI predictions."}

    if _SKLEARN_BUNDLE is None:
        try:
            _SKLEARN_BUNDLE = joblib.load(pkl_path)
        except Exception as exc:
            return {"status": "error", "note": f"Could not load model bundle: {exc}"}
    bundle = _SKLEARN_BUNDLE
    scaler = bundle["scaler"]
    le = bundle["label_encoder"]
    feature_cols = bundle["feature_cols"]
    sklearn_models = bundle["models"]

    skewed = {"Market Cap(in B USD)", "Revenue", "Gross Profit", "Net Income", "EBITDA"}
    vals = []
    for c in feature_cols:
        v = float(features_dict.get(c) or 0.0)
        if c in skewed:
            v = float(np.sign(v) * np.log1p(np.abs(v)))
        vals.append(v)
    scaled = scaler.transform(np.array([vals]))

    predictions: dict[str, str] = {}
    for name, clf in sklearn_models.items():
        pred_idx = int(clf.predict(scaled)[0])
        predictions[name] = str(le.inverse_transform([pred_idx])[0])

    keras_pred = None
    keras_conf = None
    if keras_path.exists():
        try:
            if _KERAS_MODEL is None:
                keras = importlib.import_module("tensorflow.keras")
                _KERAS_MODEL = keras.models.load_model(keras_path)
            probs = _KERAS_MODEL.predict(scaled, verbose=0)[0]
            top_idx = int(np.argmax(probs))
            keras_pred = str(le.inverse_transform([top_idx])[0])
            keras_conf = round(float(probs[top_idx]) * 100, 1)
            predictions["Keras_DNN (.keras)"] = f"{keras_pred} ({keras_conf}%)"
        except Exception:
            pass

    if _MODEL_METRICS is None:
        if metrics_path.exists():
            try:
                _MODEL_METRICS = json.loads(metrics_path.read_text(encoding="utf-8"))
            except Exception:
                _MODEL_METRICS = {}
        else:
            _MODEL_METRICS = {}
    model_metrics = _MODEL_METRICS

    return {
        "status": "trained",
        "keras_prediction": keras_pred,
        "keras_confidence_pct": keras_conf,
        "knn_prediction": predictions.get("KNN"),
        "all_model_predictions": predictions,
        "training_summary": model_metrics,
    }


def _build_csv_peers(raw_df: pd.DataFrame, target_ticker: str, target_category: str) -> list[dict[str, Any]]:
    peers_df = raw_df[(raw_df["Category"] == target_category) & (raw_df["Company"] != target_ticker)]
    if peers_df.empty:
        # Compare against major dataset peers if category has only 1 company
        peers_df = raw_df[raw_df["Company"].isin(["AAPL", "MSFT", "GOOG", "NVDA", "AMZN"]) & (raw_df["Company"] != target_ticker)]

    latest_peers = peers_df.sort_values("Year").groupby("Company", as_index=False).last()
    out = []
    for _, r in latest_peers.iterrows():
        ni = float(r["Net Income"])
        mcap_m = float(r["Market Cap(in B USD)"]) * 1000.0 if pd.notna(r["Market Cap(in B USD)"]) else None
        out.append({
            "ticker": str(r["Company"]),
            "category": str(r["Category"]),
            "year": int(r["Year"]),
            "revenue": round(float(r["Revenue"]), 2),
            "net_margin_pct": round(float(r["Net Profit Margin"]), 2),
            "roe_pct": round(float(r["ROE"]), 2),
            "debt_to_equity": round(float(r["Debt/Equity Ratio"]), 2),
            "pe_ratio": round(mcap_m / ni, 2) if (mcap_m and ni > 0) else None,
        })
    return out



PEER_GROUPS = {
    "NSE_IT": ["TCS", "INFY", "WIPRO", "HCLTECH"],
    "NSE_BANK": ["HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK"],
    "NSE_DEFAULT": ["RELIANCE", "TCS", "HDFCBANK", "INFY"],
    "BSE_DEFAULT": ["RELIANCE", "TCS", "HDFCBANK", "INFY"],
    "US_TECH": ["AAPL", "MSFT", "GOOGL", "NVDA"],
    "US_FINANCE": ["JPM", "BAC", "V", "MA"],
    "US_DEFAULT": ["AAPL", "MSFT", "JPM", "WMT"],
}



_PEER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_RESULT_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 600
_SKLEARN_BUNDLE: dict[str, Any] | None = None
_KERAS_MODEL: Any = None
_MODEL_METRICS: dict[str, Any] | None = None
_CSV_DF_CACHE: pd.DataFrame | None = None


def _fetch_single_peer(sym: str, mkt: str) -> dict[str, Any] | None:
    cache_key = f"{sym}:{mkt}"
    now = time.time()
    if cache_key in _PEER_CACHE:
        ts, cached = _PEER_CACHE[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            return cached
    try:
        yf_sym, _, _ = _resolve_symbol_with_fallback(sym, mkt, "5d")
        p_info, p_stmts = _get_profile_and_financials(yf_sym)
        p_inc = p_stmts.get("income_statement") or []
        p_bal = p_stmts.get("balance_sheet") or []
        p_rev, _, _ = _find_metric(p_inc, ["Total Revenue", "TotalRevenue", "Operating Revenue", "Revenue"])
        p_ni, _, _ = _find_metric(p_inc, ["Net Income", "NetIncome", "Net Income Common Stockholders"])
        p_eq, _, _ = _find_metric(p_bal, ["Stockholders Equity", "StockholdersEquity", "Total Equity", "Common Stock Equity"])
        p_de_raw, _, _ = _find_metric(p_bal, ["Total Debt", "TotalDebt", "Long Term Debt"])

        p_margin = round((p_ni / p_rev) * 100.0, 2) if (p_ni is not None and p_rev) else None
        p_roe = (
            round((p_ni / p_eq) * 100.0, 2)
            if (p_ni is not None and p_eq and p_eq > 0)
            else (round(float(p_info["returnOnEquity"]) * 100.0, 2) if p_info.get("returnOnEquity") else None)
        )
        p_de = (
            round(p_de_raw / p_eq, 2)
            if (p_de_raw is not None and p_eq and p_eq > 0)
            else (round(float(p_info["debtToEquity"]) / 100.0, 2) if p_info.get("debtToEquity") is not None else None)
        )
        p_pe = round(float(p_info["trailingPE"]), 2) if p_info.get("trailingPE") else None

        if p_rev is not None or p_pe is not None:
            row = {
                "ticker": sym,
                "category": p_info.get("sector") or mkt,
                "year": "Live",
                "revenue": round(p_rev / 1e6, 2) if p_rev is not None else None,
                "net_margin_pct": p_margin,
                "roe_pct": p_roe,
                "debt_to_equity": p_de,
                "pe_ratio": p_pe,
            }
            _PEER_CACHE[cache_key] = (now, row)
            return row
    except Exception:
        return None
    return None


def _build_yf_peers(ticker: str, market: str, sector: str | None, raw_df: pd.DataFrame | None) -> list[dict[str, Any]]:
    clean = ticker.strip().upper().split(".")[0]
    mkt = market.upper()
    sec = (sector or "").lower()

    if mkt == "NSE":
        if clean in PEER_GROUPS["NSE_IT"] or "tech" in sec:
            candidates = PEER_GROUPS["NSE_IT"]
        elif clean in PEER_GROUPS["NSE_BANK"] or "financ" in sec or "bank" in sec:
            candidates = PEER_GROUPS["NSE_BANK"]
        else:
            candidates = PEER_GROUPS["NSE_DEFAULT"]
    elif mkt == "BSE":
        candidates = PEER_GROUPS["BSE_DEFAULT"]
    else:
        if clean in PEER_GROUPS["US_TECH"] or "tech" in sec or "comm" in sec:
            candidates = PEER_GROUPS["US_TECH"]
        elif clean in PEER_GROUPS["US_FINANCE"] or "financ" in sec or "bank" in sec:
            candidates = PEER_GROUPS["US_FINANCE"]
        else:
            candidates = PEER_GROUPS["US_DEFAULT"]

    targets = [sym for sym in candidates if sym != clean][:3]
    peers: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for res in pool.map(lambda s: _fetch_single_peer(s, mkt), targets):
            if res is not None:
                peers.append(res)

    if not peers and raw_df is not None:
        return _build_csv_peers(raw_df, clean, "IT")
    return peers


def run_fundamental_analysis(ticker: str, market: str = "NSE") -> dict[str, Any]:
    """Fundamental Analysis Agent: Revenue & Earnings, Profitability, Debt & Stability, Valuation, Historical Comparison, Peer Comparison, and Data Quality Audit."""
    cache_key = f"{ticker.strip().upper()}:{market.upper()}"
    now = time.time()
    if cache_key in _RESULT_CACHE:
        ts, cached_res = _RESULT_CACHE[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            return cached_res

    csv_df, raw_df, data_issues = _load_csv_company(ticker)

    if csv_df is not None and raw_df is not None:
        latest = csv_df.iloc[-1]
        prev = csv_df.iloc[-2] if len(csv_df) > 1 else None
        first = csv_df.iloc[0]

        rev_latest = float(latest["Revenue"])
        rev_prev = float(prev["Revenue"]) if prev is not None else None
        ni_latest = float(latest["Net Income"])
        ni_prev = float(prev["Net Income"]) if prev is not None else None
        gp_latest = float(latest["Gross Profit"])
        eps_latest = float(latest["Earning Per Share"])
        eps_prev = float(prev["Earning Per Share"]) if prev is not None else None
        ebitda_latest = float(latest["EBITDA"])
        equity_latest = float(latest["Share Holder Equity"])
        mcap_m = float(latest["Market Cap(in B USD)"]) * 1000.0

        rev_growth = _pct_change(rev_latest, rev_prev)
        ni_growth = _pct_change(ni_latest, ni_prev)
        eps_growth = _pct_change(eps_latest, eps_prev)

        years = int(latest["Year"]) - int(first["Year"])
        rev_cagr = (
            round((((rev_latest / float(first["Revenue"])) ** (1 / years)) - 1) * 100.0, 2)
            if years > 0 and float(first["Revenue"]) > 0 and rev_latest > 0
            else None
        )

        gross_margin = round((gp_latest / rev_latest) * 100.0, 2) if rev_latest else None
        net_margin = round(float(latest["Net Profit Margin"]), 2)
        roe = round(float(latest["ROE"]), 2)
        roa = round(float(latest["ROA"]), 2)
        roi = round(float(latest["ROI"]), 2)
        fcf_per_share = round(float(latest["Free Cash Flow per Share"]), 2)

        current_ratio = round(float(latest["Current Ratio"]), 2)
        debt_to_equity = round(float(latest["Debt/Equity Ratio"]), 2)
        if current_ratio >= 1.2 and 0 <= debt_to_equity <= 1.5:
            stability_rating = "Strong"
        elif current_ratio >= 0.9 and 0 <= debt_to_equity <= 2.5:
            stability_rating = "Moderate"
        else:
            stability_rating = "Elevated Leverage"

        pe_ratio = round(mcap_m / ni_latest, 2) if ni_latest > 0 else None
        pb_ratio = round(mcap_m / equity_latest, 2) if equity_latest > 0 else None

        historical_comparison = [
            {
                "period": str(int(r["Year"])),
                "revenue": round(float(r["Revenue"]), 2),
                "net_income": round(float(r["Net Income"]), 2),
                "net_margin_pct": round(float(r["Net Profit Margin"]), 2),
                "roe_pct": round(float(r["ROE"]), 2),
                "debt_to_equity": round(float(r["Debt/Equity Ratio"]), 2),
            }
            for _, r in csv_df.tail(5).iloc[::-1].iterrows()
        ]
        peer_comparison = _build_csv_peers(raw_df, str(latest["Company"]), str(latest["Category"]))

        ai_inference = _predict_with_trained_models(latest.to_dict())
        condition = ai_inference.get("keras_prediction") or ai_inference.get("knn_prediction") or stability_rating

        explanation = (
            f"{latest['Company']} ({latest['Category']}, {int(first['Year'])}-{int(latest['Year'])}) posted "
            f"${rev_latest:,.2f}M in revenue ({rev_growth:+.2f}% YoY, {rev_cagr}% CAGR) and "
            f"${ni_latest:,.2f}M in net income ({ni_growth:+.2f}% YoY). "
            f"Profitability remains {'healthy' if net_margin >= 10 else 'modest'} with a {gross_margin}% gross margin, "
            f"{net_margin}% net margin, and {roe}% ROE. "
            f"Debt/Equity is {debt_to_equity} and Current Ratio is {current_ratio} ({stability_rating}). "
            f"Valuation stands at P/E {pe_ratio if pe_ratio is not None else 'N/A'} and P/B {pb_ratio if pb_ratio is not None else 'N/A'}."
        )

        return {
            "agent": "Fundamental Analysis Agent",
            "ticker": str(latest["Company"]),
            "yf_symbol": str(latest["Company"]),
            "company_name": f"{latest['Company']} ({latest['Category']})",
            "currency": "USD (M)",
            "condition_rating": condition,
            "revenue_and_earnings": {
                "latest_year": int(latest["Year"]),
                "latest_revenue": rev_latest,
                "previous_revenue": rev_prev,
                "revenue_yoy_growth_pct": rev_growth,
                "revenue_cagr_pct": rev_cagr,
                "latest_net_income": ni_latest,
                "previous_net_income": ni_prev,
                "net_income_yoy_growth_pct": ni_growth,
                "ebitda": ebitda_latest,
                "latest_eps": eps_latest,
                "eps_yoy_growth_pct": eps_growth,
            },
            "profitability": {
                "gross_margin_pct": gross_margin,
                "net_profit_margin_pct": net_margin,
                "roe_pct": roe,
                "roa_pct": roa,
                "roi_pct": roi,
                "free_cash_flow_per_share": fcf_per_share,
            },
            "debt_and_stability": {
                "debt_to_equity_ratio": debt_to_equity,
                "current_ratio": current_ratio,
                "stability_rating": stability_rating,
            },
            "valuation_ratios": {
                "pe_ratio": pe_ratio,
                "pb_ratio": pb_ratio,
                "roe_pct": roe,
            },
            "historical_comparison": historical_comparison,
            "peer_comparison": peer_comparison,
            "data_quality_issues": data_issues if data_issues else ["No missing or inconsistent values detected in historical records."],
            "ai_prediction": ai_inference,
            "summary_markdown": explanation,
            "data_source": "Financial Statements.csv",
            "source_url": "local://backend/data/Financial Statements.csv",
            "retrieved_at": str(int(latest["Year"])),
        }

    # Live Yahoo Finance fallback
    try:
        yf_symbol, _, meta = _resolve_symbol_with_fallback(ticker, market, "5d")
        info, stmts = _get_profile_and_financials(yf_symbol)
    except Exception:
        yf_symbol = f"{ticker.strip().upper()}.NS" if market.upper() == "NSE" else f"{ticker.strip().upper()}.BO" if market.upper() == "BSE" else ticker.strip().upper()
        meta, info, stmts = {}, {}, {"income_statement": [], "balance_sheet": [], "cash_flow": []}
    company_name = info.get("longName") or info.get("shortName") or meta.get("longName") or yf_symbol
    currency = info.get("currency") or meta.get("currency") or ("INR" if yf_symbol.endswith((".NS", ".BO")) else "USD")

    income = stmts.get("income_statement") or []
    balance = stmts.get("balance_sheet") or []
    cashflow = stmts.get("cash_flow") or []

    rev_latest, rev_prev, rev_series = _find_metric(income, ["Total Revenue", "TotalRevenue", "Operating Revenue", "Revenue"])
    ni_latest, ni_prev, ni_series = _find_metric(income, ["Net Income", "NetIncome", "Net Income Common Stockholders"])
    gp_latest, _, _ = _find_metric(income, ["Gross Profit", "GrossProfit"])
    ebitda_latest, _, _ = _find_metric(income, ["EBITDA", "Normalized EBITDA", "NormalizedEBITDA"])
    if ebitda_latest is None and info.get("ebitda"):
        ebitda_latest = float(info["ebitda"])
    eps_latest, eps_prev, _ = _find_metric(income, ["Diluted EPS", "DilutedEPS", "Basic EPS", "BasicEPS"])
    if eps_latest is None and info.get("trailingEps"):
        eps_latest = round(float(info["trailingEps"]), 2)
    equity_latest, _, eq_series = _find_metric(balance, ["Stockholders Equity", "StockholdersEquity", "Total Equity Gross Minority Interest", "Total Equity", "Common Stock Equity"])
    assets_latest, _, _ = _find_metric(balance, ["Total Assets", "TotalAssets"])
    debt_latest, _, debt_series = _find_metric(balance, ["Total Debt", "TotalDebt", "Long Term Debt", "LongTermDebt"])
    curr_assets, _, _ = _find_metric(balance, ["Current Assets", "CurrentAssets"])
    curr_liab, _, _ = _find_metric(balance, ["Current Liabilities", "CurrentLiabilities"])
    fcf_latest, _, _ = _find_metric(cashflow, ["Free Cash Flow", "FreeCashFlow"])
    if fcf_latest is None and info.get("freeCashflow"):
        fcf_latest = float(info["freeCashflow"])
    shares_out = info.get("sharesOutstanding")
    fcf_per_share = round(float(fcf_latest) / float(shares_out), 2) if (fcf_latest is not None and shares_out and float(shares_out) > 0) else None

    rev_growth = _pct_change(rev_latest, rev_prev)
    ni_growth = _pct_change(ni_latest, ni_prev)
    eps_growth = _pct_change(eps_latest, eps_prev)

    rev_cagr = None
    if len(rev_series) >= 2 and rev_series[-1][1] and rev_series[-1][1] > 0 and rev_series[0][1] > 0:
        n_years = len(rev_series) - 1
        rev_cagr = round((((rev_series[0][1] / rev_series[-1][1]) ** (1.0 / n_years)) - 1.0) * 100.0, 2)

    if gp_latest is not None and gp_latest != 0 and rev_latest:
        gross_margin = round((gp_latest / rev_latest) * 100.0, 2)
    elif info.get("grossMargins") is not None and float(info["grossMargins"]) > 0:
        gross_margin = round(float(info["grossMargins"]) * 100.0, 2)
    else:
        gross_margin = None

    net_margin = round((ni_latest / rev_latest) * 100.0, 2) if (ni_latest is not None and rev_latest) else None
    roe = round((ni_latest / equity_latest) * 100.0, 2) if (ni_latest is not None and equity_latest and equity_latest > 0) else (
        round(float(info["returnOnEquity"]) * 100.0, 2) if info.get("returnOnEquity") is not None else None
    )
    roa = round((ni_latest / assets_latest) * 100.0, 2) if (ni_latest is not None and assets_latest and assets_latest > 0) else (
        round(float(info["returnOnAssets"]) * 100.0, 2) if info.get("returnOnAssets") is not None else None
    )
    invested_cap = (equity_latest or 0.0) + (debt_latest or 0.0)
    roi = round((ni_latest / invested_cap) * 100.0, 2) if (ni_latest is not None and invested_cap > 0) else roa

    debt_to_equity = (
        round(debt_latest / equity_latest, 2)
        if (debt_latest is not None and equity_latest and equity_latest > 0)
        else (round(float(info["debtToEquity"]) / 100.0, 2) if info.get("debtToEquity") is not None else None)
    )
    current_ratio = (
        round(curr_assets / curr_liab, 2)
        if (curr_assets is not None and curr_liab and curr_liab > 0)
        else (round(float(info["currentRatio"]), 2) if info.get("currentRatio") is not None else None)
    )

    stability_rating = (
        "Strong" if (current_ratio is not None and debt_to_equity is not None and current_ratio >= 1.2 and debt_to_equity <= 1.5)
        else "Moderate" if (current_ratio is not None and debt_to_equity is not None and current_ratio >= 0.9 and debt_to_equity <= 2.5)
        else "Elevated Leverage" if (current_ratio is not None and debt_to_equity is not None)
        else "Moderate"
    )

    mcap = info.get("marketCap")
    try:
        pe_ratio = round(float(info["trailingPE"]), 2) if info.get("trailingPE") else (
            round(float(mcap) / ni_latest, 2) if (mcap and ni_latest and ni_latest > 0) else None
        )
    except Exception:
        pe_ratio = None
    try:
        pb_ratio = round(float(info["priceToBook"]), 2) if info.get("priceToBook") else (
            round(float(mcap) / equity_latest, 2) if (mcap and equity_latest and equity_latest > 0) else None
        )
    except Exception:
        pb_ratio = None

    # Historical comparison from Yahoo Finance income statement & balance sheet periods
    ni_map = {p: v for p, v in ni_series}
    eq_map = {p: v for p, v in eq_series}
    debt_map = {p: v for p, v in debt_series}
    historical_comparison = []
    for p, rv in rev_series[:4]:
        nv = ni_map.get(p)
        ev = eq_map.get(p)
        dv = debt_map.get(p)
        row_roe = round((nv / ev) * 100.0, 2) if (nv is not None and ev and ev > 0) else (roe if p == rev_series[0][0] else None)
        row_de = round(dv / ev, 2) if (dv is not None and ev and ev > 0) else (debt_to_equity if p == rev_series[0][0] else None)
        historical_comparison.append({
            "period": p,
            "revenue": round(rv, 2),
            "net_income": round(nv, 2) if nv is not None else None,
            "net_margin_pct": round((nv / rv) * 100.0, 2) if (nv is not None and rv) else None,
            "roe_pct": row_roe,
            "debt_to_equity": row_de,
        })

    # Identify missing / inconsistent fields from Yahoo Finance
    yf_issues = []
    if gross_margin is None:
        yf_issues.append("Gross Profit / Gross Margin missing from Yahoo Finance statement snapshot.")
    if debt_to_equity is None:
        yf_issues.append("Debt/Equity ratio unavailable from Yahoo Finance balance sheet.")
    if current_ratio is None:
        yf_issues.append("Current Ratio unavailable (Current Assets / Current Liabilities missing).")
    if roe is None:
        yf_issues.append("Return on Equity (ROE) unavailable due to missing Shareholder Equity.")
    if pb_ratio is None:
        yf_issues.append("Price-to-Book (P/B) ratio unavailable.")

    peer_comparison = _build_yf_peers(ticker, market, info.get("sector"), raw_df)

    feature_vec = {
        "Market Cap(in B USD)": (float(mcap) / 1e9) if mcap else 0.0,
        "Revenue": (rev_latest / 1e6) if rev_latest else 0.0,
        "Gross Profit": (gp_latest / 1e6) if gp_latest else 0.0,
        "Net Income": (ni_latest / 1e6) if ni_latest else 0.0,
        "Earning Per Share": eps_latest or 0.0,
        "EBITDA": (ebitda_latest / 1e6) if ebitda_latest else 0.0,
        "Current Ratio": current_ratio or 1.0,
        "Debt/Equity Ratio": debt_to_equity or 0.5,
        "ROE": roe or 0.0,
        "ROA": roa or 0.0,
        "ROI": roe or 0.0,
        "Net Profit Margin": net_margin or 0.0,
        "Free Cash Flow per Share": 0.0,
    }
    ai_inference = _predict_with_trained_models(feature_vec)
    condition = ai_inference.get("keras_prediction") or ai_inference.get("knn_prediction") or stability_rating

    explanation = (
        f"{company_name} ({yf_symbol}) recorded "
        f"{f'{rev_latest:,.0f} {currency}' if rev_latest is not None else 'N/A'} in revenue "
        f"({f'{rev_growth:+.2f}% YoY' if rev_growth is not None else 'YoY N/A'}) and "
        f"{f'{ni_latest:,.0f} {currency}' if ni_latest is not None else 'N/A'} in net income. "
        f"Profitability shows Gross Margin {gross_margin if gross_margin is not None else 'N/A'}%, "
        f"Net Margin {net_margin if net_margin is not None else 'N/A'}%, and ROE {roe if roe is not None else 'N/A'}%. "
        f"Debt/Equity is {debt_to_equity if debt_to_equity is not None else 'N/A'} with Current Ratio {current_ratio if current_ratio is not None else 'N/A'} ({stability_rating}). "
        f"Valuation ratios: P/E {pe_ratio if pe_ratio is not None else 'N/A'}, P/B {pb_ratio if pb_ratio is not None else 'N/A'}."
    )

    out = {
        "agent": "Fundamental Analysis Agent",
        "ticker": ticker.upper(),
        "yf_symbol": yf_symbol,
        "company_name": company_name,
        "currency": currency,
        "condition_rating": condition,
        "revenue_and_earnings": {
            "latest_revenue": rev_latest,
            "previous_revenue": rev_prev,
            "revenue_yoy_growth_pct": rev_growth,
            "revenue_cagr_pct": rev_cagr,
            "latest_net_income": ni_latest,
            "previous_net_income": ni_prev,
            "net_income_yoy_growth_pct": ni_growth,
            "ebitda": ebitda_latest,
            "latest_eps": eps_latest,
            "eps_yoy_growth_pct": eps_growth,
        },
        "profitability": {
            "gross_margin_pct": gross_margin,
            "net_profit_margin_pct": net_margin,
            "roe_pct": roe,
            "roa_pct": roa,
            "roi_pct": roi,
            "free_cash_flow_per_share": fcf_per_share,
        },
        "debt_and_stability": {
            "debt_to_equity_ratio": debt_to_equity,
            "current_ratio": current_ratio,
            "stability_rating": stability_rating,
        },
        "valuation_ratios": {
            "pe_ratio": pe_ratio,
            "pb_ratio": pb_ratio,
            "roe_pct": roe,
        },
        "historical_comparison": historical_comparison,
        "peer_comparison": peer_comparison,
        "data_quality_issues": yf_issues if yf_issues else ["All core Yahoo Finance fundamental fields retrieved cleanly."],
        "ai_prediction": ai_inference,
        "summary_markdown": explanation,
        "data_source": "Yahoo Finance (yfinance)",
        "source_url": f"https://finance.yahoo.com/quote/{yf_symbol}",
        "retrieved_at": "Live",
    }
    _RESULT_CACHE[cache_key] = (time.time(), out)
    return out