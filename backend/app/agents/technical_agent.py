import datetime
import logging
from typing import Dict, Any, List
import yfinance as yf
import pandas as pd
import numpy as np
from app.agents.base_agent import BaseAgent
from app.services.market_data import resolve_symbol, validate_and_clean_ohlcv

logger = logging.getLogger(__name__)


class TechnicalAnalysisAgent(BaseAgent):
    """
    Module 4: Technical Analysis Agent
    - Historical price trend analysis
    - Simple Moving Average (SMA 20, SMA 50, SMA 200) computed on sufficient lookback history
    - Exponential Moving Average (EMA 12, EMA 26, EMA 50)
    - Relative Strength Index (RSI 14)
    - Moving Average Convergence Divergence (MACD 12, 26, 9)
    - Historical volatility & Bollinger Bands (20, 2 std) + Return Distribution Histogram
    - Time-series arrays for interactive Plotly Price & Indicator Charts
    - Identification of predefined technical conditions + non-prediction disclaimer
    """

    def __init__(self):
        super().__init__(name="Technical Analysis Agent")

    def analyze(self, ticker: str, market: str = "NSE", period: str = "1y", **kwargs) -> Dict[str, Any]:
        resolved = resolve_symbol(ticker, market)
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()
        disclaimer = "Technical indicators describe historical market conditions and should not be treated as guaranteed predictions."

        period_map = {
            "1 month": "1mo", "1m": "1mo", "1mo": "1mo",
            "3 months": "3mo", "3m": "3mo", "3mo": "3mo",
            "6 months": "6mo", "6m": "6mo", "6mo": "6mo",
            "1 year": "1y", "1y": "1y",
            "5 years": "5y", "5y": "5y",
        }
        display_days_map = {
            "1mo": 22,
            "3mo": 65,
            "6mo": 130,
            "1y": 252,
            "5y": 1260,
        }
        yf_period = period_map.get(str(period).lower().strip(), "1y")
        fetch_period = "5y" if yf_period == "5y" else "2y"

        try:
            yf_ticker = yf.Ticker(resolved)
            hist_raw = yf_ticker.history(period=fetch_period)
            hist, _ = validate_and_clean_ohlcv(hist_raw)

            if hist.empty or len(hist) < 15:
                raise ValueError("Insufficient validated candle history available for technical indicator analysis")

            close = hist["Close"].astype(float)
            n = len(close)
            current_price = round(float(close.iloc[-1]), 2)

            # 1. Moving Averages (computed on full lookback so SMA 50/200 are genuinely accurate)
            sma_20_s = close.rolling(window=20).mean()
            sma_50_s = close.rolling(window=50).mean()
            sma_200_s = close.rolling(window=200).mean() if n >= 200 else pd.Series([np.nan] * n, index=close.index)

            ema_12_s = close.ewm(span=12, adjust=False).mean()
            ema_26_s = close.ewm(span=26, adjust=False).mean()
            ema_50_s = close.ewm(span=50, adjust=False).mean()

            sma_20 = round(float(sma_20_s.iloc[-1]), 2) if not np.isnan(sma_20_s.iloc[-1]) else None
            sma_50 = round(float(sma_50_s.iloc[-1]), 2) if not np.isnan(sma_50_s.iloc[-1]) else None
            sma_200 = round(float(sma_200_s.iloc[-1]), 2) if not np.isnan(sma_200_s.iloc[-1]) else None
            ema_12 = round(float(ema_12_s.iloc[-1]), 2)
            ema_26 = round(float(ema_26_s.iloc[-1]), 2)
            ema_50 = round(float(ema_50_s.iloc[-1]), 2)

            if sma_50 is not None and sma_200 is not None:
                if sma_50 >= sma_200:
                    crossover = "Golden Cross (50 SMA >= 200 SMA)"
                else:
                    crossover = "Death Cross (50 SMA < 200 SMA)"
            else:
                crossover = "Insufficient history for 200-Day Crossover"

            # 2. RSI 14 (Wilder's EMA smoothing)
            delta = close.diff()
            gain = delta.where(delta > 0, 0.0).ewm(alpha=1 / 14, adjust=False).mean()
            loss = (-delta.where(delta < 0, 0.0)).ewm(alpha=1 / 14, adjust=False).mean()
            rs = gain / loss.replace(0, np.nan)
            rsi_series = 100.0 - (100.0 / (1.0 + rs))
            rsi_series = rsi_series.fillna(50.0)
            rsi_val = round(float(rsi_series.iloc[-1]), 2)

            if rsi_val >= 70:
                rsi_condition = "Overbought (>=70)"
            elif rsi_val <= 30:
                rsi_condition = "Oversold (<=30)"
            elif rsi_val >= 50:
                rsi_condition = "Bullish Momentum Zone (50-70)"
            else:
                rsi_condition = "Bearish Momentum Zone (30-50)"

            # 3. MACD (12, 26, 9)
            macd_series = ema_12_s - ema_26_s
            signal_series = macd_series.ewm(span=9, adjust=False).mean()
            hist_series = macd_series - signal_series

            macd_val = round(float(macd_series.iloc[-1]), 2)
            signal_val = round(float(signal_series.iloc[-1]), 2)
            hist_val = round(float(hist_series.iloc[-1]), 2)
            macd_trend = "Bullish Crossover" if macd_val > signal_val else "Bearish Crossover"

            # 4. Volatility & Bollinger Bands (20 period, 2 std) on requested period window
            display_bars = display_days_map.get(yf_period, 252)
            window_df = hist.tail(min(display_bars, n))
            window_close = window_df["Close"].astype(float)
            daily_returns_pct = window_close.pct_change().dropna() * 100.0
            daily_vol = round(float(daily_returns_pct.std()), 2) if len(daily_returns_pct) > 1 else 0.0
            ann_vol = round(float(daily_vol * np.sqrt(252)), 2)

            bb_mid_s = sma_20_s
            bb_std_s = close.rolling(window=20).std()
            bb_upper_s = bb_mid_s + (2.0 * bb_std_s)
            bb_lower_s = (bb_mid_s - (2.0 * bb_std_s)).clip(lower=0.0)

            bollinger_upper = round(float(bb_upper_s.iloc[-1]), 2) if not np.isnan(bb_upper_s.iloc[-1]) else None
            bollinger_middle = sma_20
            bollinger_lower = round(float(bb_lower_s.iloc[-1]), 2) if not np.isnan(bb_lower_s.iloc[-1]) else None
            bb_bandwidth = (
                round(((bollinger_upper - bollinger_lower) / bollinger_middle) * 100, 2)
                if (bollinger_upper and bollinger_lower and bollinger_middle)
                else None
            )

            # Return Distribution Histogram (10 bins)
            histogram_bins = []
            if len(daily_returns_pct) >= 5:
                counts, edges = np.histogram(daily_returns_pct.values, bins=10)
                for i in range(len(counts)):
                    histogram_bins.append({
                        "range": f"{edges[i]:.1f}% to {edges[i+1]:.1f}%",
                        "count": int(counts[i]),
                        "mid": round(float((edges[i] + edges[i + 1]) / 2), 2),
                    })

            # 5. Predefined Technical Conditions & Multi-Factor Scoring
            signals: List[str] = []
            condition_checks: List[Dict[str, str]] = []
            bull_points = 0.0
            bear_points = 0.0

            if sma_50 is not None:
                if current_price > sma_50:
                    msg = f"Price ({current_price}) is trading above 50-Day SMA ({sma_50})."
                    signals.append(msg)
                    condition_checks.append({"rule": "Price vs 50-Day SMA", "status": "BULLISH", "detail": msg})
                    bull_points += 1
                else:
                    msg = f"Price ({current_price}) is trading below 50-Day SMA ({sma_50})."
                    signals.append(msg)
                    condition_checks.append({"rule": "Price vs 50-Day SMA", "status": "BEARISH", "detail": msg})
                    bear_points += 1

            if sma_200 is not None:
                if current_price > sma_200:
                    msg = f"Long-term trend is positive above 200-Day SMA ({sma_200})."
                    signals.append(msg)
                    condition_checks.append({"rule": "Price vs 200-Day SMA", "status": "BULLISH", "detail": msg})
                    bull_points += 1
                else:
                    msg = f"Long-term trend is below 200-Day SMA ({sma_200})."
                    signals.append(msg)
                    condition_checks.append({"rule": "Price vs 200-Day SMA", "status": "BEARISH", "detail": msg})
                    bear_points += 1

            if sma_50 is not None and sma_200 is not None:
                if sma_50 >= sma_200:
                    condition_checks.append({"rule": "SMA 50 / 200 Crossover", "status": "BULLISH", "detail": f"Golden Cross active ({sma_50} >= {sma_200})."})
                    bull_points += 0.5
                else:
                    condition_checks.append({"rule": "SMA 50 / 200 Crossover", "status": "BEARISH", "detail": f"Death Cross active ({sma_50} < {sma_200})."})
                    bear_points += 0.5

            if 50 <= rsi_val < 70:
                msg = f"RSI 14 ({rsi_val}) exhibits healthy buyer momentum without overextension."
                signals.append(msg)
                condition_checks.append({"rule": "RSI (14) Momentum", "status": "BULLISH", "detail": msg})
                bull_points += 1
            elif rsi_val >= 70:
                msg = f"RSI 14 ({rsi_val}) is overbought (>=70); watch for pullback."
                signals.append(msg)
                condition_checks.append({"rule": "RSI (14) Momentum", "status": "CAUTION", "detail": msg})
                bear_points += 1
            elif rsi_val <= 30:
                msg = f"RSI 14 ({rsi_val}) is oversold (<=30); potential mean-reversion zone."
                signals.append(msg)
                condition_checks.append({"rule": "RSI (14) Momentum", "status": "WATCH", "detail": msg})
                bull_points += 0.5
            else:
                msg = f"RSI 14 ({rsi_val}) is below 50, reflecting prevailing selling pressure."
                signals.append(msg)
                condition_checks.append({"rule": "RSI (14) Momentum", "status": "BEARISH", "detail": msg})
                bear_points += 1

            if macd_val > signal_val:
                msg = f"MACD ({macd_val}) is above Signal ({signal_val}) [Histogram: +{hist_val}]."
                signals.append(msg)
                condition_checks.append({"rule": "MACD Signal Cross", "status": "BULLISH", "detail": msg})
                bull_points += 1
            else:
                msg = f"MACD ({macd_val}) is below Signal ({signal_val}) [Histogram: {hist_val}]."
                signals.append(msg)
                condition_checks.append({"rule": "MACD Signal Cross", "status": "BEARISH", "detail": msg})
                bear_points += 1

            if bull_points >= 3.5:
                trend_summary = "Strong Bullish"
                verdict = "Upward trend confirmed across moving averages and momentum oscillators."
            elif bull_points >= 2.2:
                trend_summary = "Bullish / Mildly Positive"
                verdict = "Positive upward bias, though selective indicators show consolidation."
            elif bear_points >= 3.5:
                trend_summary = "Strong Bearish"
                verdict = "Downward price action confirmed below major moving averages."
            elif bear_points >= 2.2:
                trend_summary = "Bearish / Caution"
                verdict = "Weak technical structure with selling pressure under key averages."
            else:
                trend_summary = "Mixed / Sideways Consolidation"
                verdict = "Mixed signals across trend and momentum indicators; awaiting breakout."

            # 6. Build Time-Series Arrays for Plotly Charts (sliced to requested display period)
            disp_idx = window_df.index
            def _slice_series(s):
                aligned = s.reindex(disp_idx)
                return [round(float(v), 2) if not np.isnan(v) else None for v in aligned.values]

            chart_series = {
                "dates": [d.strftime("%Y-%m-%d") for d in disp_idx],
                "open": [round(float(v), 2) for v in window_df["Open"].values],
                "high": [round(float(v), 2) for v in window_df["High"].values],
                "low": [round(float(v), 2) for v in window_df["Low"].values],
                "close": [round(float(v), 2) for v in window_df["Close"].values],
                "volume": [int(v) for v in window_df["Volume"].values],
                "sma_20": _slice_series(sma_20_s),
                "sma_50": _slice_series(sma_50_s),
                "sma_200": _slice_series(sma_200_s),
                "ema_12": _slice_series(ema_12_s),
                "ema_26": _slice_series(ema_26_s),
                "bb_upper": _slice_series(bb_upper_s),
                "bb_lower": _slice_series(bb_lower_s),
                "rsi_14": _slice_series(rsi_series),
                "macd_line": _slice_series(macd_series),
                "macd_signal": _slice_series(signal_series),
                "macd_histogram": _slice_series(hist_series),
                "return_histogram": histogram_bins,
            }

            return {
                "ticker": ticker.upper(),
                "period": period,
                "current_price": current_price,
                "trend_summary": trend_summary,
                "moving_averages": {
                    "sma_20": sma_20,
                    "sma_50": sma_50,
                    "sma_200": sma_200,
                    "ema_12": ema_12,
                    "ema_26": ema_26,
                    "ema_50": ema_50,
                    "crossover_status": crossover,
                    "bull_points": bull_points,
                    "bear_points": bear_points,
                },
                "momentum": {
                    "rsi_14": rsi_val,
                    "rsi_condition": rsi_condition,
                    "macd_line": macd_val,
                    "macd_signal": signal_val,
                    "macd_histogram": hist_val,
                    "macd_trend": macd_trend,
                },
                "volatility": {
                    "daily_volatility_percent": f"{daily_vol}%",
                    "historical_volatility_annualized": f"{ann_vol}%",
                    "bollinger_upper": bollinger_upper,
                    "bollinger_middle": bollinger_middle,
                    "bollinger_lower": bollinger_lower,
                    "bollinger_bandwidth_percent": bb_bandwidth,
                },
                "technical_signals": signals,
                "condition_checks": condition_checks,
                "chart_series": chart_series,
                "verdict": verdict,
                "disclaimer": disclaimer,
                "data_source": "Yahoo Finance (yfinance)",
                "timestamp": now_str,
            }

        except Exception as e:
            logger.error(f"TechnicalAgent analysis failed for {ticker}: {e}")
            return {
                "ticker": ticker.upper(),
                "period": period,
                "current_price": 0.0,
                "trend_summary": "Neutral",
                "moving_averages": {},
                "momentum": {},
                "volatility": {},
                "technical_signals": [f"Technical analysis unavailable: {str(e)}"],
                "condition_checks": [],
                "chart_series": {},
                "verdict": "Calculation Incomplete",
                "disclaimer": disclaimer,
                "data_source": "Yahoo Finance (yfinance)",
                "timestamp": now_str,
            }
