import React, { useMemo } from 'react';
import {
  ShieldAlert,
  TrendingUp,
  TrendingDown,
  Minus,
  Activity,
  Layers,
  Sparkles,
  BarChart3,
  CheckCircle2,
} from 'lucide-react';

export default function IndicatorAgreementPanel({
  trendData,
  smaData,
  emaData,
  rsiData,
  macdData,
  volatilityData,
}) {
  // Analyze agreement among indicators
  const analysis = useMemo(() => {
    let bullishCount = 0;
    let bearishCount = 0;
    let neutralCount = 0;
    let totalEvaluated = 0;

    const indicators = [];

    // 1. Trend
    const trendClass = trendData?.trend_classification;
    if (trendClass) {
      totalEvaluated += 1;
      const isUp = trendClass.toLowerCase().includes('upward');
      const isDown = trendClass.toLowerCase().includes('downward');
      if (isUp) {
        bullishCount += 1;
        indicators.push({
          name: 'OLS Price Trend',
          status: 'Bullish Bias',
          color: 'emerald',
          detail: `Upward trend (${trendData.price_change_pct >= 0 ? '+' : ''}${trendData.price_change_pct}%, slope: ${trendData.regression_slope})`,
          icon: TrendingUp,
        });
      } else if (isDown) {
        bearishCount += 1;
        indicators.push({
          name: 'OLS Price Trend',
          status: 'Bearish Bias',
          color: 'rose',
          detail: `Downward trend (${trendData.price_change_pct}%, slope: ${trendData.regression_slope})`,
          icon: TrendingDown,
        });
      } else {
        neutralCount += 1;
        indicators.push({
          name: 'OLS Price Trend',
          status: 'Neutral / Consolidating',
          color: 'sky',
          detail: 'Sideways price consolidation without directional slope persistence',
          icon: Minus,
        });
      }
    }

    // 2. Moving Averages (Price vs SMA & EMA)
    const latestClose = smaData?.latest_close;
    const latestSma = smaData?.latest_sma;
    const latestEma = emaData?.latest_ema;

    if (latestClose !== null && latestClose !== undefined && (latestSma || latestEma)) {
      totalEvaluated += 1;
      const aboveSma = latestSma && latestClose > latestSma;
      const aboveEma = latestEma && latestClose > latestEma;
      const belowSma = latestSma && latestClose < latestSma;
      const belowEma = latestEma && latestClose < latestEma;

      if (aboveSma && aboveEma) {
        bullishCount += 1;
        indicators.push({
          name: 'Moving Average Alignment',
          status: 'Bullish Bias',
          color: 'emerald',
          detail: `Price is trading above both SMA(${smaData?.window}) and EMA(${emaData?.window})`,
          icon: Activity,
        });
      } else if (belowSma && belowEma) {
        bearishCount += 1;
        indicators.push({
          name: 'Moving Average Alignment',
          status: 'Bearish Bias',
          color: 'rose',
          detail: `Price is trading below both SMA(${smaData?.window}) and EMA(${emaData?.window})`,
          icon: Activity,
        });
      } else {
        neutralCount += 1;
        indicators.push({
          name: 'Moving Average Alignment',
          status: 'Mixed / Divergent',
          color: 'amber',
          detail: 'Price is sandwiched between SMA and EMA thresholds',
          icon: Activity,
        });
      }
    }

    // 3. RSI Momentum
    const latestRsi = rsiData?.latest_rsi;
    if (latestRsi !== null && latestRsi !== undefined) {
      totalEvaluated += 1;
      if (latestRsi >= 70) {
        // Overbought: high momentum but stretched
        indicators.push({
          name: 'RSI Oscillator (14)',
          status: 'Overbought (Stretched)',
          color: 'rose',
          detail: `RSI is elevated at ${latestRsi.toFixed(1)} (>= 70.0), historically indicating stretched upside momentum`,
          icon: BarChart3,
        });
        bearishCount += 0.5;
        neutralCount += 0.5;
      } else if (latestRsi <= 30) {
        // Oversold: deep contraction
        indicators.push({
          name: 'RSI Oscillator (14)',
          status: 'Oversold (Depressed)',
          color: 'emerald',
          detail: `RSI is depressed at ${latestRsi.toFixed(1)} (<= 30.0), historically indicating exhausted downward momentum`,
          icon: BarChart3,
        });
        bullishCount += 0.5;
        neutralCount += 0.5;
      } else {
        neutralCount += 1;
        indicators.push({
          name: 'RSI Oscillator (14)',
          status: 'Neutral Momentum',
          color: 'sky',
          detail: `RSI is balanced in the neutral corridor at ${latestRsi.toFixed(1)} (30.0 to 70.0)`,
          icon: BarChart3,
        });
      }
    }

    // 4. MACD Momentum Divergence
    const latestHist = macdData?.latest_histogram;
    if (latestHist !== null && latestHist !== undefined) {
      totalEvaluated += 1;
      if (latestHist > 0) {
        bullishCount += 1;
        indicators.push({
          name: 'MACD Histogram',
          status: 'Bullish Momentum',
          color: 'emerald',
          detail: `Positive divergence histogram (+${latestHist.toFixed(2)} > 0), MACD Line is above Signal Line`,
          icon: Layers,
        });
      } else if (latestHist < 0) {
        bearishCount += 1;
        indicators.push({
          name: 'MACD Histogram',
          status: 'Bearish Momentum',
          color: 'rose',
          detail: `Negative divergence histogram (${latestHist.toFixed(2)} < 0), MACD Line is below Signal Line`,
          icon: Layers,
        });
      } else {
        neutralCount += 1;
        indicators.push({
          name: 'MACD Histogram',
          status: 'Parity / Neutral',
          color: 'sky',
          detail: 'MACD Line and Signal Line are convergent at baseline (0.00)',
          icon: Layers,
        });
      }
    }

    // 5. Volatility Regime
    const latestVol = volatilityData?.latest_rolling_volatility ?? volatilityData?.annualized_volatility;
    if (latestVol !== null && latestVol !== undefined) {
      totalEvaluated += 1;
      let volDesc = 'Moderate volatility';
      let volColor = 'sky';
      if (latestVol < 15) {
        volDesc = 'Low historical volatility (calm price behavior)';
        volColor = 'emerald';
      } else if (latestVol > 35) {
        volDesc = 'Elevated historical volatility (wide price fluctuation and high dispersion)';
        volColor = 'amber';
      }
      indicators.push({
        name: 'Historical Volatility Regime',
        status: `${latestVol.toFixed(1)}% Annualized`,
        color: volColor,
        detail: volDesc,
        icon: Sparkles,
      });
      neutralCount += 1;
    }

    // Overall Consensus Classification
    let consensusTitle = 'Mixed / Neutral Agreement';
    let consensusColor = 'sky';
    let consensusDesc = 'Technical indicators exhibit balanced or diverging historical signals across trend, moving averages, and momentum.';

    if (bullishCount >= 2.5 && bullishCount > bearishCount) {
      consensusTitle = 'Predominantly Bullish Agreement';
      consensusColor = 'emerald';
      consensusDesc = 'Multiple indicators (price trend, moving average positioning, and momentum) concurrently align in upward territory.';
    } else if (bearishCount >= 2.5 && bearishCount > bullishCount) {
      consensusTitle = 'Predominantly Bearish Agreement';
      consensusColor = 'rose';
      consensusDesc = 'Multiple indicators (price trend, moving average positioning, and momentum) concurrently align in downward territory.';
    }

    return {
      indicators,
      totalEvaluated,
      bullishCount: Math.round(bullishCount),
      bearishCount: Math.round(bearishCount),
      neutralCount: Math.round(neutralCount),
      consensusTitle,
      consensusColor,
      consensusDesc,
    };
  }, [trendData, smaData, emaData, rsiData, macdData, volatilityData]);

  return (
    <div className="glass-card p-5 border border-white/[0.08] bg-[#0d0d13]/90 rounded-2xl flex flex-col gap-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-white/[0.06] pb-3.5">
        <div>
          <div className="flex items-center gap-2">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              <CheckCircle2 className="h-4 w-4" />
            </div>
            <h3 className="text-sm font-bold text-white tracking-tight">
              Indicator Agreement Matrix
            </h3>
            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-white/[0.05] text-zinc-300 border border-white/[0.08]">
              {analysis.totalEvaluated} Domains Analyzed
            </span>
          </div>
          <p className="text-[11px] text-zinc-400 font-mono mt-1">
            Evaluates mathematical convergence across Price Trend, Moving Averages, RSI, MACD, and Volatility.
          </p>
        </div>

        {/* Consensus Badge */}
        <div
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-mono font-bold self-start sm:self-auto ${
            analysis.consensusColor === 'emerald'
              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/25'
              : analysis.consensusColor === 'rose'
              ? 'bg-rose-500/10 text-rose-400 border-rose-500/25'
              : 'bg-sky-500/10 text-sky-400 border-sky-500/25'
          }`}
        >
          <span>{analysis.consensusTitle}</span>
        </div>
      </div>

      {/* Consensus Summary Banner */}
      <div className="p-3.5 rounded-xl bg-white/[0.02] border border-white/[0.06] flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs font-mono">
        <p className="text-zinc-300 text-[11px] leading-relaxed max-w-2xl">
          {analysis.consensusDesc}
        </p>
        <div className="flex items-center gap-3 shrink-0">
          <div className="flex items-center gap-1 text-[11px]">
            <span className="w-2 h-2 rounded-full bg-emerald-400" />
            <span className="text-zinc-400">Bullish: {analysis.bullishCount}</span>
          </div>
          <div className="flex items-center gap-1 text-[11px]">
            <span className="w-2 h-2 rounded-full bg-rose-400" />
            <span className="text-zinc-400">Bearish: {analysis.bearishCount}</span>
          </div>
          <div className="flex items-center gap-1 text-[11px]">
            <span className="w-2 h-2 rounded-full bg-sky-400" />
            <span className="text-zinc-400">Neutral: {analysis.neutralCount}</span>
          </div>
        </div>
      </div>

      {/* Indicator Breakdown Table / Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {analysis.indicators.map((ind, i) => {
          const Icon = ind.icon;
          const badgeClass =
            ind.color === 'emerald'
              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
              : ind.color === 'rose'
              ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
              : ind.color === 'amber'
              ? 'bg-amber-500/10 text-amber-400 border-amber-500/20'
              : 'bg-sky-500/10 text-sky-400 border-sky-500/20';

          return (
            <div
              key={`ind-agree-${i}`}
              className="p-3.5 rounded-xl bg-black/40 border border-white/[0.06] flex flex-col justify-between gap-2"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Icon className="h-4 w-4 text-zinc-400" />
                  <span className="text-xs font-bold font-mono text-white">{ind.name}</span>
                </div>
                <span className={`px-2 py-0.5 rounded text-[10px] font-mono font-semibold border ${badgeClass}`}>
                  {ind.status}
                </span>
              </div>
              <p className="text-[11px] font-mono text-zinc-400 leading-relaxed mt-1">
                {ind.detail}
              </p>
            </div>
          );
        })}
      </div>

      {/* Non-Predictive Disclaimer */}
      <div className="p-3 rounded-xl bg-amber-500/[0.03] border border-amber-500/20 text-[10px] font-mono text-amber-200/80 leading-relaxed flex items-start gap-2">
        <ShieldAlert className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-semibold text-amber-300">Non-Predictive Disclaimer: </span>
          Indicator agreement reflects historical mathematical alignment among separate indicator methodologies. It does not predict future prices, generate buy/sell recommendations, or constitute financial advice.
        </div>
      </div>
    </div>
  );
}
