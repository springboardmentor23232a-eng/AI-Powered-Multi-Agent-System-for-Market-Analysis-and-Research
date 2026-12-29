from typing import Any, Dict, List, Optional
from app.schemas.agent_outputs import TechnicalAnalysisOutput
from app.schemas.market_data import StockMarketData


class TechnicalAnalysisAgent:
    """
    Specialist Agent responsible for quantitative price action, SMA/EMA moving averages,
    Wilder RSI oscillator momentum, MACD signals, annualized volatility, Golden/Death cross
    and unusual volume detection, support/resistance barriers, and chart dynamics.
    """
    AGENT_NAME = "Technical Analysis Specialist"

    @staticmethod
    def _detect_sma_cross(history: List[Dict[str, Any]]) -> Optional[str]:
        """Detects Golden Cross or Death Cross across recent SMA-50 vs SMA-200 bars."""
        valid = [
            b for b in history[-30:]
            if isinstance(b, dict) and b.get("sma_50") is not None and b.get("sma_200") is not None
        ]
        if len(valid) < 2:
            return None
        for i in range(1, len(valid)):
            prev_diff = valid[i - 1]["sma_50"] - valid[i - 1]["sma_200"]
            curr_diff = valid[i]["sma_50"] - valid[i]["sma_200"]
            if prev_diff <= 0 < curr_diff:
                return f"GOLDEN_CROSS ({valid[i].get('date', 'recent')})"
            if prev_diff >= 0 > curr_diff:
                return f"DEATH_CROSS ({valid[i].get('date', 'recent')})"
        latest = valid[-1]
        return "GOLDEN_ALIGNMENT" if latest["sma_50"] > latest["sma_200"] else "DEATH_ALIGNMENT"

    @staticmethod
    def _detect_macd_crossover(history: List[Dict[str, Any]]) -> Optional[str]:
        """Detects recent bullish or bearish MACD line vs signal line crossover."""
        valid = [
            b for b in history[-15:]
            if isinstance(b, dict) and b.get("macd_line") is not None and b.get("macd_signal") is not None
        ]
        if len(valid) < 2:
            return None
        for i in range(len(valid) - 1, 0, -1):
            prev_diff = valid[i - 1]["macd_line"] - valid[i - 1]["macd_signal"]
            curr_diff = valid[i]["macd_line"] - valid[i]["macd_signal"]
            if prev_diff <= 0 < curr_diff:
                return f"BULLISH_CROSSOVER ({valid[i].get('date', 'recent')})"
            if prev_diff >= 0 > curr_diff:
                return f"BEARISH_CROSSOVER ({valid[i].get('date', 'recent')})"
        latest = valid[-1]
        return "BULLISH_ABOVE_SIGNAL" if latest["macd_line"] >= latest["macd_signal"] else "BEARISH_BELOW_SIGNAL"

    @staticmethod
    def _detect_unusual_volume(history: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Compares latest trading volume against the trailing 20-day average volume."""
        vols = [
            b.get("volume")
            for b in history[-25:]
            if isinstance(b, dict) and isinstance(b.get("volume"), (int, float)) and b.get("volume") > 0
        ]
        if len(vols) < 6:
            return {"status": "INSUFFICIENT_DATA", "volume_ratio": None, "avg_volume_20d": None, "latest_volume": vols[-1] if vols else None}

        latest_vol = vols[-1]
        baseline = vols[:-1][-20:]
        avg_vol = sum(baseline) / len(baseline)
        if avg_vol <= 0:
            return {"status": "INSUFFICIENT_DATA", "volume_ratio": None, "avg_volume_20d": None, "latest_volume": latest_vol}

        ratio = round(latest_vol / avg_vol, 2)
        if ratio >= 1.75:
            status = "UNUSUAL_HIGH_VOLUME"
        elif ratio <= 0.50:
            status = "UNUSUAL_LOW_VOLUME"
        else:
            status = "NORMAL_VOLUME"
        return {
            "status": status,
            "volume_ratio": ratio,
            "avg_volume_20d": round(avg_vol, 0),
            "latest_volume": latest_vol,
        }

    @classmethod
    def analyze(cls, data: StockMarketData) -> TechnicalAnalysisOutput:
        ticker = data.ticker
        tech = data.technicals
        price = data.price
        history = list(getattr(tech, "recent_history", None) or [])

        key_findings: List[str] = []
        warnings: List[str] = []
        detected_conditions: List[str] = []
        confidence = 0.90

        current_price = price.current_price
        sma_50 = tech.sma_50
        sma_200 = tech.sma_200
        ema_12 = getattr(tech, "ema_12", None)
        ema_20 = getattr(tech, "ema_20", None)
        ema_26 = getattr(tech, "ema_26", None)
        ema_50 = getattr(tech, "ema_50", None)
        rsi = tech.rsi_14
        macd_line = getattr(tech, "macd_line", None)
        macd_signal = getattr(tech, "macd_signal", None)
        macd_hist = getattr(tech, "macd_histogram", None)
        ann_vol = getattr(tech, "annualized_volatility_pct", None)
        max_dd = getattr(tech, "max_drawdown_pct", None)
        curr_sym = "₹" if price.currency == "INR" else ("$" if price.currency == "USD" else f"{price.currency} ")

        # 1. Moving Average & Trend Direction (SMA & EMA)
        trend_direction = tech.trend_signal or "NEUTRAL"
        if current_price and sma_50 and sma_200:
            if current_price > sma_50 > sma_200:
                trend_direction = "BULLISH"
                key_findings.append(
                    f"Strong bullish alignment: Price ({curr_sym}{current_price:.2f}) trades above both the 50-day ({curr_sym}{sma_50:.2f}) and 200-day ({curr_sym}{sma_200:.2f}) SMAs."
                )
            elif current_price < sma_50 < sma_200:
                trend_direction = "BEARISH"
                key_findings.append(
                    f"Bearish breakdown: Price ({curr_sym}{current_price:.2f}) trades below both the 50-day ({curr_sym}{sma_50:.2f}) and 200-day ({curr_sym}{sma_200:.2f}) SMAs."
                )
            elif current_price > sma_200:
                trend_direction = "NEUTRAL"
                key_findings.append(
                    f"Mixed trend structure: Price ({curr_sym}{current_price:.2f}) holds above the 200-day SMA ({curr_sym}{sma_200:.2f}) but shows near-term consolidation."
                )
            else:
                trend_direction = "BEARISH"
                key_findings.append(
                    f"Weak trend: Price ({curr_sym}{current_price:.2f}) trades below key 200-day long-term benchmark ({curr_sym}{sma_200:.2f})."
                )
        elif sma_50:
            trend_direction = "BULLISH" if current_price and current_price > sma_50 else "BEARISH"
            warnings.append("200-day moving average is unavailable due to insufficient historical trading days.")
            confidence -= 0.15
        else:
            trend_direction = "NEUTRAL"
            warnings.append("Insufficient moving average data available for trend confirmation.")
            confidence -= 0.30

        if ema_12 is not None and ema_26 is not None and ema_20 is not None:
            ema_50_txt = f", EMA-50 {curr_sym}{ema_50:.2f}" if ema_50 is not None else ""
            key_findings.append(
                f"Exponential moving averages: EMA-12 {curr_sym}{ema_12:.2f}, EMA-20 {curr_sym}{ema_20:.2f}, EMA-26 {curr_sym}{ema_26:.2f}{ema_50_txt}."
            )

        # Golden Cross / Death Cross Detection
        cross_signal = cls._detect_sma_cross(history)
        if cross_signal:
            if cross_signal.startswith("GOLDEN_CROSS"):
                detected_conditions.append(f"Golden Cross detected ({cross_signal})")
                key_findings.append(f"Golden Cross signal: 50-day SMA crossed above 200-day SMA ({cross_signal}).")
            elif cross_signal.startswith("DEATH_CROSS"):
                detected_conditions.append(f"Death Cross detected ({cross_signal})")
                key_findings.append(f"Death Cross signal: 50-day SMA crossed below 200-day SMA ({cross_signal}).")

        # 2. Wilder RSI Momentum Oscillator
        if rsi is not None:
            if rsi >= 70:
                momentum_state = "OVERBOUGHT"
                detected_conditions.append(f"Overbought RSI-14 ({rsi:.1f})")
                key_findings.append(
                    f"14-day Wilder RSI stands at {rsi:.1f}, placing the stock in overbought territory where mean-reversion pullbacks are common."
                )
            elif rsi <= 30:
                momentum_state = "OVERSOLD"
                detected_conditions.append(f"Oversold RSI-14 ({rsi:.1f})")
                key_findings.append(
                    f"14-day Wilder RSI stands at {rsi:.1f}, indicating oversold exhaustion where technical bounces frequently occur."
                )
            else:
                momentum_state = "NEUTRAL"
                key_findings.append(f"14-day Wilder RSI is balanced at {rsi:.1f}, indicating sustainable momentum.")
        else:
            momentum_state = "NEUTRAL"
            warnings.append("14-day RSI could not be calculated due to limited price history.")
            confidence -= 0.15

        # 3. MACD Line, Signal Line, Histogram & Crossover Detection
        macd_crossover = cls._detect_macd_crossover(history)
        if macd_line is not None and macd_signal is not None:
            hist_val = macd_hist if macd_hist is not None else round(macd_line - macd_signal, 4)
            key_findings.append(
                f"MACD (12,26,9): Line {macd_line:+.2f} vs Signal {macd_signal:+.2f} (Histogram: {hist_val:+.2f})."
            )
            if macd_crossover and macd_crossover.startswith("BULLISH_CROSSOVER"):
                detected_conditions.append(f"Bullish MACD crossover ({macd_crossover})")
                key_findings.append(f"Bullish MACD crossover detected: MACD line crossed above signal line ({macd_crossover}).")
            elif macd_crossover and macd_crossover.startswith("BEARISH_CROSSOVER"):
                detected_conditions.append(f"Bearish MACD crossover ({macd_crossover})")
                key_findings.append(f"Bearish MACD crossover detected: MACD line crossed below signal line ({macd_crossover}).")

        # 4. Historical Volatility & Unusual Volume Detection
        if ann_vol is not None:
            key_findings.append(f"Annualized historical price volatility stands at {ann_vol:.1f}%.")
            if ann_vol >= 40.0:
                detected_conditions.append(f"High annualized volatility ({ann_vol:.1f}%)")

        vol_check = cls._detect_unusual_volume(history)
        if vol_check["status"] == "UNUSUAL_HIGH_VOLUME":
            detected_conditions.append(f"Unusual volume spike ({vol_check['volume_ratio']}x 20d avg)")
            key_findings.append(
                f"Unusual trading volume spike detected: Latest volume is {vol_check['volume_ratio']:.2f}x the 20-day average."
            )
        elif vol_check["status"] == "UNUSUAL_LOW_VOLUME":
            detected_conditions.append(f"Below-average volume ({vol_check['volume_ratio']}x 20d avg)")
            key_findings.append(
                f"Light trading participation: Latest volume is {vol_check['volume_ratio']:.2f}x the 20-day average."
            )

        # 5. Support and Resistance Levels
        supp = tech.support_level
        res = tech.resistance_level
        if supp is not None and res is not None:
            key_findings.append(
                f"Established 6-month trading channel: Support at {curr_sym}{supp:.2f} | Resistance at {curr_sym}{res:.2f}."
            )
        else:
            warnings.append("Support and resistance channel boundaries are uncalculated.")

        # 6. Multi-timeframe Returns
        ret_30d = tech.price_change_30d_pct
        ret_90d = tech.price_change_90d_pct
        if ret_30d is not None:
            key_findings.append(f"Trailing 30-day price performance: {ret_30d:+.2f}%.")
        if ret_90d is not None:
            key_findings.append(f"Trailing 90-day price performance: {ret_90d:+.2f}%.")

        # Narrative Synthesis
        supp_str = f"{curr_sym}{supp:.2f}" if supp is not None else "unestablished"
        res_str = f"{curr_sym}{res:.2f}" if res is not None else "unestablished"
        narrative = (
            f"Technical evaluation for {ticker} indicates a {trend_direction.lower()} primary trend "
            f"with a {momentum_state.lower()} Wilder RSI momentum profile. "
            f"Key support rests at {supp_str} and resistance at {res_str}."
        )
        if ann_vol is not None:
            narrative += f" Annualized historical volatility measures {ann_vol:.1f}%."

        supporting_data = {
            "currency": price.currency,
            "current_price": current_price,
            "sma_50": sma_50,
            "sma_200": sma_200,
            "ema_12": ema_12,
            "ema_20": ema_20,
            "ema_26": ema_26,
            "ema_50": ema_50,
            "rsi_14": rsi,
            "macd_line": macd_line,
            "macd_signal": macd_signal,
            "macd_histogram": macd_hist,
            "annualized_volatility_pct": ann_vol,
            "max_drawdown_pct": max_dd,
            "sma_cross_signal": cross_signal,
            "macd_crossover": macd_crossover,
            "unusual_volume": vol_check,
            "detected_conditions": detected_conditions,
            "price_change_30d_pct": ret_30d,
            "price_change_90d_pct": ret_90d,
            "support_level": supp,
            "resistance_level": res,
            "history_bars_analyzed": len(history),
            "ohlcv_history": history,
        }

        return TechnicalAnalysisOutput(
            agent_name=cls.AGENT_NAME,
            trend_direction=trend_direction,
            momentum_state=momentum_state,
            key_support=supp,
            key_resistance=res,
            detected_conditions=detected_conditions,
            analysis=narrative,
            key_findings=key_findings,
            supporting_data=supporting_data,
            warnings_and_limitations=warnings,
            confidence_level=round(max(0.1, min(1.0, confidence)), 2),
        )
