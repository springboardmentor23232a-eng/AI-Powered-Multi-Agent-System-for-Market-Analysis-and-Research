"""Independent reference calculations for the evaluation harness.

Deliberately written with plain Python lists and `math` only (no pandas, numpy or app.tools) so that agreement
with app.tools is evidence of correctness rather than a shared bug. Conventions follow TA-Lib.
"""
import math


def _mean(xs):
    return sum(xs) / len(xs)


def ema_series(values, window):
    """SMA-seeded EMA; entries before index window-1 are None."""
    out = [None] * len(values)
    if len(values) < window:
        return out
    k = 2.0 / (window + 1)
    prev = _mean(values[:window])
    out[window - 1] = prev
    for i in range(window, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def ref_sma(values, window):
    return _mean(values[-window:]) if len(values) >= window else None


def ref_ema(values, window):
    return ema_series(values, window)[-1]


def ref_rsi(values, period=14):
    if len(values) <= period:
        return None
    ch = [values[i] - values[i - 1] for i in range(1, len(values))]
    gain = [max(c, 0.0) for c in ch]
    loss = [max(-c, 0.0) for c in ch]
    ag, al = _mean(gain[:period]), _mean(loss[:period])
    for i in range(period, len(ch)):
        ag = (ag * (period - 1) + gain[i]) / period
        al = (al * (period - 1) + loss[i]) / period
    if al == 0:
        return 100.0 if ag > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + ag / al)


def ref_macd(values, fast=12, slow=26, signal=9):
    if len(values) < slow + signal - 1:
        return {"macd": None, "signal": None, "histogram": None} if len(values) < slow else \
            {"macd": ema_series(values[slow - fast:], fast)[-1] - ema_series(values, slow)[-1],
             "signal": None, "histogram": None}
    slow_e = ema_series(values, slow)
    fast_e = [None] * (slow - fast) + ema_series(values[slow - fast:], fast)  # TA-Lib seeding of the fast EMA
    line = [f - s for f, s in zip(fast_e[slow - 1:], slow_e[slow - 1:])]
    sig = ema_series(line, signal)[-1]
    return {"macd": line[-1], "signal": sig, "histogram": line[-1] - sig}


def ref_volatility(values, trading_days=252):
    if len(values) < 3 or min(values) <= 0:
        return None
    r = [math.log(values[i] / values[i - 1]) for i in range(1, len(values))]
    m = _mean(r)
    var = sum((x - m) ** 2 for x in r) / (len(r) - 1)
    return math.sqrt(var) * math.sqrt(trading_days)


def ref_max_drawdown(values):
    if len(values) < 2 or min(values) <= 0:
        return None
    peak, worst = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1.0)
    return worst


def ref_max_drawdown_detail(values, dates=None):
    if len(values) < 2 or any(v is None or not math.isfinite(v) or v <= 0 for v in values):
        return {
            "max_drawdown": None,
            "peak_date": None,
            "trough_date": None,
            "recovery_status": "insufficient_data",
            "recovery_date": None,
        }
    if dates is not None and len(dates) != len(values):
        raise ValueError("dates length must match values length")
    fmt = lambda d: None if d is None else (d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)[:10])
    d_list = [fmt(d) for d in dates] if dates is not None else [None] * len(values)
    peak_val, peak_idx = values[0], 0
    best_peak_idx, trough_idx, worst = 0, 0, 0.0
    for idx, v in enumerate(values):
        if v > peak_val:
            peak_val, peak_idx = v, idx
        dd = v / peak_val - 1.0
        if dd < worst:
            worst = dd
            best_peak_idx = peak_idx
            trough_idx = idx
    recovery_status, recovery_date = "not_recovered", None
    if worst == 0.0:
        recovery_status = "recovered"
        recovery_date = d_list[trough_idx]
    else:
        target = values[best_peak_idx]
        for idx in range(trough_idx + 1, len(values)):
            if values[idx] >= target:
                recovery_status = "recovered"
                recovery_date = d_list[idx]
                break
    return {
        "max_drawdown": worst,
        "peak_date": d_list[best_peak_idx],
        "trough_date": d_list[trough_idx],
        "recovery_status": recovery_status,
        "recovery_date": recovery_date,
    }


def ref_total_return(values):
    return values[-1] / values[0] - 1.0 if len(values) >= 2 and values[0] > 0 else None


def ref_volatility_regime(values, window=20, trading_days=252):
    if len(values) < max(window + 1, 21) or any(v is None or not math.isfinite(v) or v <= 0 for v in values):
        return None
    rets = [math.log(values[i] / values[i - 1]) for i in range(1, len(values))]
    def _ann_std(xs):
        m = _mean(xs)
        return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) * math.sqrt(trading_days)
    recent = _ann_std(rets[-window:])
    base = _ann_std(rets)
    ratio = recent / base if base > 0 else 1.0
    if recent >= 0.40 or ratio >= 1.5:
        regime = "high"
    elif recent >= 0.25 or ratio >= 1.2:
        regime = "elevated"
    elif recent >= 0.12:
        regime = "normal"
    else:
        regime = "low"
    return {"regime": regime, "recent_volatility": recent, "baseline_volatility": base, "ratio": ratio}


def ref_volume_price_divergence(closes, volumes, lookback=20):
    if lookback <= 5 or len(closes) != len(volumes) or len(closes) < lookback + 1:
        return None
    if any(c is None or not math.isfinite(c) or c <= 0 for c in closes) or any(v is None or not math.isfinite(v) or v < 0 for v in volumes):
        return None
    pc = (closes[-1] / closes[-(lookback + 1)]) - 1.0
    rv = _mean(volumes[-5:])
    pv = _mean(volumes[-lookback:-5])
    if pv <= 0:
        return None
    vr = rv / pv
    if pc >= 0.03 and vr <= 0.80:
        st = "bearish_volume_divergence"
    elif pc >= 0.03 and vr >= 1.20:
        st = "bullish_accumulation"
    elif pc <= -0.03 and vr >= 1.20:
        st = "distribution"
    else:
        st = "aligned"
    return {"status": st, "price_change": pc, "volume_ratio": vr}


def ref_support_resistance_levels(values, lookback=90):
    if len(values) < 2 or any(v is None or not math.isfinite(v) or v <= 0 for v in values):
        return None
    w = values[-lookback:]
    sup, res = min(w), max(w)
    span = res - sup
    pos = (values[-1] - sup) / span if span > 0 else 0.5
    return {"support": sup, "resistance": res, "position_in_range": pos}


def _ok(*xs):
    return all(x is not None and math.isfinite(x) for x in xs)


def reference_value(function: str, inputs: dict):
    """Recompute a CALCULATED claim from its stored inputs. Raises KeyError for unknown functions."""
    i = inputs
    if function == "sma":
        return ref_sma(i["values"], i["window"])
    if function == "ema":
        return ref_ema(i["values"], i["window"])
    if function == "rsi":
        return ref_rsi(i["values"], i.get("period", 14))
    if function == "macd":
        return ref_macd(i["values"], i.get("fast", 12), i.get("slow", 26), i.get("signal", 9))
    if function == "historical_volatility":
        return ref_volatility(i["values"])
    if function == "max_drawdown":
        return ref_max_drawdown(i["values"])
    if function == "max_drawdown_detail":
        return ref_max_drawdown_detail(i["values"], i.get("dates"))
    if function == "total_return":
        return ref_total_return(i["values"])
    if function == "volatility_regime":
        return ref_volatility_regime(i["values"], i.get("window", 20), i.get("trading_days", 252))
    if function == "volume_price_divergence":
        return ref_volume_price_divergence(i["closes"], i["volumes"], i.get("lookback", 20))
    if function == "support_resistance_levels":
        return ref_support_resistance_levels(i["values"], i.get("lookback", 90))
    if function == "distance_from_extreme":
        vals = i["values"]
        if len(vals) < 2:
            return None
        w = vals[-i.get("lookback", 252):]
        ext = max(w) if i.get("mode", "high") == "high" else min(w)
        return (vals[-1] - ext) / ext if ext > 0 else None
    if function == "condition_check":
        from app.tools.conditions import condition_check
        return condition_check(i["condition_id"], i["values"], i.get("dates"))
    if function == "growth_rate":
        c, p = i["current"], i["previous"]
        return (c - p) / p if _ok(c, p) and p > 0 else None
    if function == "cagr":
        b, e, y = i["begin"], i["end"], i["years"]
        return (e / b) ** (1 / y) - 1 if _ok(b, e, y) and b > 0 and e > 0 and y > 0 else None
    if function == "margin":
        n, r = i["numerator"], i["revenue"]
        return n / r if _ok(n, r) and r > 0 else None
    if function == "debt_to_equity":
        d, e = i["total_debt"], i["total_equity"]
        return d / e if _ok(d, e) and e > 0 else None
    if function == "roe":
        n, e, b = i["net_income"], i["equity_end"], i.get("equity_begin")
        if b is not None:
            return n / ((e + b) / 2) if _ok(n, e, b) and (e + b) > 0 else None
        return n / e if _ok(n, e) and e > 0 else None
    if function == "eps":
        n, s = i["net_income"], i["shares"]
        return n / s if _ok(n, s) and s > 0 else None
    if function == "book_value_per_share":
        e, s = i["total_equity"], i["shares"]
        return e / s if _ok(e, s) and s > 0 else None
    if function == "pe_ratio":
        p, e = i["price"], i["earnings_per_share"]
        return p / e if _ok(p, e) and e > 0 else None
    if function == "pb_ratio":
        p, b = i["price"], i["book_value_ps"]
        return p / b if _ok(p, b) and b > 0 else None
    if function == "ps_ratio":
        p, r, s = i["price"], i["revenue"], i["shares"]
        return p / (r / s) if _ok(p, r, s) and p >= 0 and r > 0 and s > 0 else None
    if function == "roa":
        n, a, b = i["net_income"], i["assets_end"], i.get("assets_begin")
        if b is not None:
            return n / ((a + b) / 2) if _ok(n, a, b) and (a + b) > 0 else None
        return n / a if _ok(n, a) and a > 0 else None
    if function == "net_debt":
        d, c = i["total_debt"], i["cash"]
        return d - c if _ok(d, c) else None
    if function == "debt_to_assets":
        d, a = i["total_debt"], i["total_assets"]
        return d / a if _ok(d, a) and a > 0 else None
    if function == "interest_coverage":
        ebit, ie = i["ebit"], i["interest_expense"]
        return ebit / abs(ie) if _ok(ebit, ie) and abs(ie) > 0 else None
    if function == "current_ratio":
        ca, cl = i["current_assets"], i["current_liabilities"]
        return ca / cl if _ok(ca, cl) and cl > 0 else None
    if function == "cash_conversion":
        ocf, ni = i["operating_cash_flow"], i["net_income"]
        return ocf / ni if _ok(ocf, ni) and ni > 0 else None
    if function in ("peer_median", "peer_rank"):
        metric, peers, fiscal_year = i["metric"], i["peers"], i["fiscal_year"]
        values = []
        for peer in peers:
            if peer.get("fiscal_year") != fiscal_year:
                raise ValueError("Peer inputs must match the comparison fiscal year")
            if metric == "net_margin":
                n, r = peer.get("net_income"), peer.get("revenue")
                value = n / r if _ok(n, r) and r > 0 else None
            elif metric == "gross_margin":
                g, r = peer.get("gross_profit"), peer.get("revenue")
                value = g / r if _ok(g, r) and r > 0 else None
            elif metric == "operating_margin":
                o, r = peer.get("operating_income"), peer.get("revenue")
                value = o / r if _ok(o, r) and r > 0 else None
            elif metric == "roe":
                n, e, b = peer.get("net_income"), peer.get("total_equity"), peer.get("equity_begin")
                basis = peer.get("roe_basis")
                if basis == "average_equity":
                    if peer.get("equity_begin_fiscal_year") != fiscal_year - 1:
                        raise ValueError("Average-equity ROE requires preceding fiscal-year equity")
                    base = (e + b) / 2 if _ok(e, b) else None
                    value = n / base if _ok(n, base) and base > 0 else None
                elif basis == "closing_equity_fallback":
                    if b is not None or peer.get("equity_begin_fiscal_year") is not None:
                        raise ValueError("Closing-equity ROE fallback must not include preceding-year equity")
                    value = n / e if _ok(n, e) and e > 0 else None
                else:
                    raise ValueError(f"Unsupported ROE basis: {basis}")
            elif metric == "roa":
                n, a, b = peer.get("net_income"), peer.get("total_assets"), peer.get("assets_begin")
                if b is not None:
                    base = (a + b) / 2 if _ok(a, b) else None
                    value = n / base if _ok(n, base) and base > 0 else None
                else:
                    value = n / a if _ok(n, a) and a > 0 else None
            elif metric == "debt_to_equity":
                d, e = peer.get("total_debt"), peer.get("total_equity")
                value = d / e if _ok(d, e) and e > 0 else None
            elif metric == "debt_to_assets":
                d, a = peer.get("total_debt"), peer.get("total_assets")
                value = d / a if _ok(d, a) and a > 0 else None
            else:
                raise ValueError(f"Unsupported peer metric: {metric}")
            if value is not None:
                values.append(value)
        if len(values) < 2:
            return None
        if function == "peer_rank":
            tv = i.get("target_value")
            if not _ok(tv):
                return None
            all_v = values + [float(tv)]
            ordered = sorted(all_v, reverse=(metric not in ("debt_to_equity", "debt_to_assets")))
            return {"rank": ordered.index(float(tv)) + 1, "total": len(all_v)}
        values.sort()
        middle = len(values) // 2
        return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
    raise KeyError(function)
