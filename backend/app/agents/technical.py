import math

import pandas as pd

from app.agents.base import AgentContext, ClaimBuilder, num, pct
from app.schemas.agents import AgentResult, AgentStatus, Signal, TechnicalOutput
from app.services import market_data as md
from app.services.llm import safe_llm_summarize
from app.tools import ema, macd, rsi, sma
from app.tools.conditions import CONDITIONS_CATALOG
from app.tools.risk import historical_volatility

FLAT_BAND = 1e-4  # |MACD histogram| below this fraction of price counts as flat
HISTORY = 260  # trading sessions used for indicators (covers the 200-day SMA with warm-up)


def _clean(series) -> list:
    return [None if (v is None or (isinstance(v, float) and math.isnan(v))) else round(float(v), 4) for v in series]


class TechnicalAgent:
    name = "technical"

    def run(self, ctx: AgentContext) -> AgentResult:
        prices = md.get_prices(ctx.db, ctx.market, ctx.ticker, ctx.market_code, ctx.period, ctx.as_of,
                               task_id=ctx.task_id, now=ctx.now)
        limitations = [i.message for i in prices.validation.issues]
        if not prices.validation.is_usable:
            return AgentResult(agent=self.name, status=AgentStatus.unavailable, limitations=limitations)
        rows = prices.rows[-HISTORY:]
        closes = [float(r["close"]) for r in rows]
        last = rows[-1]
        b, ind = ClaimBuilder(self.name), {}

        b.fact(f"Latest close was {last['close']:,.2f} on {last['date']}", prices.source.content_hash,
               md.last_close_line(last["date"], last["close"]), url=prices.url, key="price_fact",
               source_document_id=prices.source.source_document_id)
        v = {"values": closes}
        dates = [r["date"] for r in rows]
        ind["sma20"] = b.calc("20-day simple moving average", "sma", {**v, "window": 20}, "sma20")
        ind["ema20"] = b.calc("20-day exponential moving average", "ema", {**v, "window": 20}, "ema20")
        ind["sma50"] = b.calc("50-day simple moving average", "sma", {**v, "window": 50}, "sma50")
        ind["ema50"] = b.calc("50-day exponential moving average", "ema", {**v, "window": 50}, "ema50")
        ind["sma200"] = b.calc("200-day simple moving average", "sma", {**v, "window": 200}, "sma200")
        ind["rsi14"] = b.calc("14-day RSI", "rsi", {**v, "period": 14}, "rsi14")
        mac = b.calc("MACD (12, 26, 9)", "macd", {**v, "fast": 12, "slow": 26, "signal": 9}, "macd")
        ind["macd"], ind["macd_signal"], ind["macd_histogram"] = (
            (mac["macd"], mac["signal"], mac["histogram"]) if mac else (None, None, None))
        ind["volatility"] = b.calc("Annualised historical volatility", "historical_volatility", v, "volatility")
        if len(closes) < 252:
            limitations.append(f"Historical volatility computed over {len(closes)} available sessions (< 252)")
        ind["dist_52w_high"] = b.calc("Distance from 52-week high", "distance_from_extreme", {**v, "mode": "high", "lookback": 252}, "dist_52w_high")
        ind["dist_52w_low"] = b.calc("Distance from 52-week low", "distance_from_extreme", {**v, "mode": "low", "lookback": 252}, "dist_52w_low")

        for sessions, key, label in [
            (21, "return_1m", "1-month total return"),
            (63, "return_3m", "3-month total return"),
            (126, "return_6m", "6-month total return"),
            (252, "return_1y", "1-year total return"),
        ]:
            observations = sessions + 1
            if len(closes) >= observations:
                ind[key] = b.calc(label, "total_return", {"values": closes[-observations:]}, key)
            else:
                ind[key] = None
                limitations.append(f"{label} not computed: unavailable: insufficient history")

        close, e20, s50, s200, hist = closes[-1], ind["ema20"], ind["sma50"], ind["sma200"], ind["macd_histogram"]
        conditions, score = [], 0
        if e20 is not None:
            conditions.append(f"Close is {'above' if close > e20 else 'below'} the 20-day EMA")
        if s50 is not None:
            conditions.append(f"Close is {'above' if close > s50 else 'below'} the 50-day SMA")
            score += 1 if close > s50 else -1
        if s50 is not None and s200 is not None:
            conditions.append(f"50-day SMA is {'above' if s50 > s200 else 'below'} the 200-day SMA")
            score += 1 if s50 > s200 else -1
        if hist is not None:
            if abs(hist) < FLAT_BAND * close:  # dead band: ignore numerical noise around zero
                conditions.append("MACD histogram is flat")
            else:
                conditions.append(f"MACD histogram is {'positive' if hist > 0 else 'negative'}")
                score += 1 if hist > 0 else -1
        r = ind["rsi14"]
        if r is not None:
            conditions.append("RSI above 70 (overbought)" if r > 70 else "RSI below 30 (oversold)" if r < 30
                              else "RSI between 30 and 70 (no extreme)")
        for name, label in (("sma20", "20-day SMA"), ("ema20", "20-day EMA"), ("sma50", "50-day SMA"),
                            ("ema50", "50-day EMA"), ("sma200", "200-day SMA"), ("rsi14", "RSI"), ("macd", "MACD")):
            if ind.get(name) is None and not (name == "macd" and mac):
                limitations.append(f"{label} not computed: unavailable: insufficient history")
        disclaimer = "Technical indicators describe historical market conditions and are not predictions."
        limitations.append(disclaimer)

        signal = Signal.bullish if score >= 2 else Signal.bearish if score <= -2 else Signal.neutral
        trend_label = "Upward" if signal == Signal.bullish else "Downward" if signal == Signal.bearish else "Mixed"

        # M4-6: 12 deterministic conditions as CALCULATED claims
        condition_results = []
        for cid, clabel, _min_w, direction in CONDITIONS_CATALOG:
            res = b.calc(clabel, "condition_check", {"condition_id": cid, "values": closes, "dates": dates}, f"cond_{cid}")
            status = res.get("status", "unavailable") if isinstance(res, dict) else "unavailable"
            condition_results.append({
                "id": cid,
                "label": clabel,
                "status": status,
                "direction": direction,
                "crossover_date": res.get("crossover_date") if isinstance(res, dict) else None,
            })

        applicable_conds = [c for c in condition_results if c["status"] != "unavailable"]
        upward_conds = [c for c in applicable_conds if c["direction"] == "upward" and c["status"] == "true"]

        facts = {
            "RSI": num(r),
            "20-day EMA": num(e20),
            "50-day SMA": num(s50),
            "200-day SMA": num(s200),
            "MACD histogram": num(hist, 3),
            "volatility": pct(ind["volatility"]),
            "1M return": pct(ind.get("return_1m")),
            "1Y return": pct(ind.get("return_1y")),
        }
        facts = {k: v for k, v in facts.items() if v != "n/a"}
        llm_summary, has_llm_summary = safe_llm_summarize(ctx.llm, self.name, facts, limitations)
        summary = f"{trend_label} trend. " + llm_summary
        if conditions:
            summary += " " + "; ".join(conditions) + "."
        if has_llm_summary:
            b.interpret(summary, key="summary")

        # M4-7: four-part labelled INTERPRETATION claims
        sections_summary = {
            "Trend": f"Trend ({trend_label}): 1M return {pct(ind.get('return_1m')) if ind.get('return_1m') is not None else 'N/A'}, 1Y return {pct(ind.get('return_1y')) if ind.get('return_1y') is not None else 'N/A'}.",
            "Momentum": f"Momentum: RSI(14) {num(r) if r is not None else 'N/A'}, MACD histogram {num(hist, 3) if hist is not None else 'N/A'}.",
            "Volatility": f"Volatility: annualised historical volatility {pct(ind['volatility']) if ind.get('volatility') is not None else 'N/A'}.",
            "Conditions": f"Conditions: {len(upward_conds)} of {len(applicable_conds)} evaluated conditions point upward.",
        }
        b.interpret(sections_summary["Trend"], key="summary_trend", supports=[b.index[k] for k in ("return_1m", "return_1y", "sma50", "sma200") if k in b.index])
        b.interpret(sections_summary["Momentum"], key="summary_momentum", supports=[b.index[k] for k in ("rsi14", "macd") if k in b.index])
        b.interpret(sections_summary["Volatility"], key="summary_volatility", supports=[b.index[k] for k in ("volatility",) if k in b.index])
        b.interpret(sections_summary["Conditions"], key="summary_conditions", supports=[b.index[f"cond_{cid}"] for cid, _, _, _ in CONDITIONS_CATALOG if f"cond_{cid}" in b.index])

        ser = pd.Series(closes)
        mac_df = macd(ser)
        rolling_vol = [
            None if idx < 19 else (lambda v: round(float(v), 4) if v is not None else None)(historical_volatility(closes[idx - 19 : idx + 1]))
            for idx in range(len(closes))
        ]
        chart = {
            "dates": dates,
            "open": [float(row["open"]) for row in rows],
            "high": [float(row["high"]) for row in rows],
            "low": [float(row["low"]) for row in rows],
            "close": closes,
            "volume": [float(row["volume"]) for row in rows],
            "sma20": _clean(sma(ser, 20)),
            "ema20": _clean(ema(ser, 20)),
            "sma50": _clean(sma(ser, 50)),
            "ema50": _clean(ema(ser, 50)),
            "sma200": _clean(sma(ser, 200)),
            "rsi14": _clean(rsi(ser, 14)),
            "macd": _clean(mac_df["macd"]),
            "macd_signal": _clean(mac_df["signal"]),
            "macd_histogram": _clean(mac_df["histogram"]),
            "rolling_vol20": rolling_vol,
        }
        volumes = [float(r.get("volume") or 0.0) for r in rows]
        vol_regime = b.calc(
            "Trailing 20-session volatility regime",
            "volatility_regime",
            {**v, "window": 20},
            "volatility_regime",
            methodology="20-session annualised log-return std vs full-window baseline",
            reporting_period=f"{len(closes)}d",
        )
        vp_div = b.calc(
            "20-session volume-price behaviour",
            "volume_price_divergence",
            {"closes": closes, "volumes": volumes, "lookback": 20},
            "volume_price_divergence",
            methodology="20-session price return vs 5d/15d average volume ratio",
            reporting_period="20d",
        )
        sr_levels = b.calc(
            "90-session historical support and resistance",
            "support_resistance_levels",
            {**v, "lookback": 90},
            "support_resistance",
            methodology="trailing min/max close over up to 90 sessions",
            reporting_period=f"{min(len(closes), 90)}d",
        )
        unusual_moves = []
        if len(closes) >= 21:
            rets = [(closes[idx] / closes[idx - 1]) - 1.0 for idx in range(1, len(closes)) if closes[idx - 1] > 0]
            if len(rets) >= 20:
                mean_r = sum(rets) / len(rets)
                std_r = (sum((x - mean_r) ** 2 for x in rets) / (len(rets) - 1)) ** 0.5
                if std_r > 0:
                    for idx in range(1, len(closes)):
                        r_day = (closes[idx] / closes[idx - 1]) - 1.0 if closes[idx - 1] > 0 else 0.0
                        if abs(r_day - mean_r) >= 3.0 * std_r:
                            unusual_moves.append({"date": dates[idx], "return": round(r_day, 4)})
        market_behaviour = {
            "volatility_regime": vol_regime,
            "volume_price_divergence": vp_div,
            "support_resistance": sr_levels,
            "unusual_moves": unusual_moves[-5:],
            "observation_sessions": len(closes),
        }

        from app.algorithms.live_ml import technical_ml_insights

        tech_ml = technical_ml_insights(closes, volumes)

        out = TechnicalOutput(
            indicators=ind, conditions=conditions, signal=signal, summary=summary, chart=chart,
            trend_label=trend_label, sections_summary=sections_summary,
            condition_results=condition_results, disclaimer=disclaimer,
            market_behaviour=market_behaviour,
            model_insights=tech_ml,
        )
        return AgentResult(agent=self.name, status=AgentStatus.success,
                           data={**out.model_dump(mode="json"), "claim_ids": b.index}, claims=b.claims,
                           limitations=limitations)
