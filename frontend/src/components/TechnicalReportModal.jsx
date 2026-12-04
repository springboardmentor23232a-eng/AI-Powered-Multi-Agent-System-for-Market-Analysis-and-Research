import { useMemo, useState } from 'react';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Info,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
  X,
} from 'lucide-react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const MANDATORY_DISCLAIMER =
  'Predicted values are machine-learning estimates based on historical data and are not guaranteed future stock prices. Actual market prices may differ significantly. Technical indicators describe historical market conditions and should not be treated as guaranteed predictions or financial advice.';

const formatPrice = (val, currency = '') => {
  if (val == null || isNaN(val)) return '—';
  return `${currency ? `${currency} ` : ''}${Number(val).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
};

function PriceForecastTooltip({ active, payload, currency, forecastPoints }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  const isForecast = row.segment === 'Predicted';
  const matchForecast = forecastPoints?.find((f) => f.date === row.date);

  return (
    <div className="ta-tooltip">
      <div className="ta-tooltip-header">
        <strong>{row.formatted_date || row.date}</strong>
        <span className={`ta-seg-badge ${isForecast ? 'pred' : 'act'}`}>
          {isForecast ? 'Predicted Estimate' : 'Actual Observation'}
        </span>
      </div>
      {row.actual_price != null && (
        <div className="ta-tooltip-row">
          <span>Actual Adj. Close:</span>
          <strong>{formatPrice(row.actual_price, currency)}</strong>
        </div>
      )}
      {row.forecast_price != null && (isForecast || matchForecast) && (
        <div className="ta-tooltip-row">
          <span>Predicted Price:</span>
          <strong style={{ color: '#e879f9' }}>{formatPrice(row.forecast_price, currency)}</strong>
        </div>
      )}
      {matchForecast && (
        <>
          <div className="ta-tooltip-row">
            <span>Daily Change:</span>
            <span className={matchForecast.predicted_daily_change_percent >= 0 ? 'text-green' : 'text-red'}>
              {matchForecast.predicted_daily_change_percent >= 0 ? '+' : ''}
              {Number(matchForecast.predicted_daily_change_percent).toFixed(2)}%
            </span>
          </div>
          <div className="ta-tooltip-row">
            <span>Cumulative Change:</span>
            <span className={matchForecast.cumulative_change_percent >= 0 ? 'text-green' : 'text-red'}>
              {matchForecast.cumulative_change_percent >= 0 ? '+' : ''}
              {Number(matchForecast.cumulative_change_percent).toFixed(2)}%
            </span>
          </div>
        </>
      )}
    </div>
  );
}

function IndicatorTooltip({ active, payload, valueSuffix = '', currency = '' }) {
  if (!active || !payload || !payload.length) return null;
  const row = payload[0].payload;
  const isEst = row.segment === 'Predicted';
  return (
    <div className="ta-tooltip">
      <div className="ta-tooltip-header">
        <strong>{row.formatted_date || row.date}</strong>
        <span className={`ta-seg-badge ${isEst ? 'pred' : 'act'}`}>
          {isEst ? 'Estimated Future Indicator' : 'Historical Observation'}
        </span>
      </div>
      {payload
        .filter((p) => p.value != null && !isNaN(p.value))
        .map((entry) => (
          <div className="ta-tooltip-row" key={entry.dataKey}>
            <span style={{ color: entry.color }}>{entry.name}:</span>
            <strong>
              {currency ? `${currency} ` : ''}
              {Number(entry.value).toFixed(2)}
              {valueSuffix}
            </strong>
          </div>
        ))}
    </div>
  );
}

export function TechnicalReportContent({ report }) {
  const [priceWindowMode, setPriceWindowMode] = useState('period'); // 'period' | '6m' | '3m' | '1m'
  const [showDailyForecast, setShowDailyForecast] = useState(false);
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false);
  const [maVisible, setMaVisible] = useState({
    sma20: true,
    sma50: true,
    sma200: true,
    ema12: false,
    ema26: false,
  });

  const meta = report?.meta || {};
  const forecast = report?.forecast || {};
  const vol = report?.volatility || {};
  const signals = report?.technical_signals || {};
  const plain = signals?.plain_language || {};
  const detected = signals?.detected_conditions || [];
  const latestInd = report?.latest_indicators || {};
  const rawCombined = report?.combined_chart || [];
  const currency = meta.currency || '';

  const hasForecast = forecast?.status === 'ready' && (forecast?.points?.length || 0) > 0;
  const horizonDays = forecast?.points?.length || 0;

  // Balanced Left 50% Historical / Right 50% Future layout using real un-stretched observations & predictions
  const { priceChartData, formatPriceTick, priceTicks } = useMemo(() => {
    const actualPts = rawCombined.filter((pt) => pt.segment === 'Actual');
    const predPts = rawCombined.filter((pt) => pt.segment === 'Predicted');

    let barsToShow = actualPts.length;
    if (priceWindowMode === '1m') {
      barsToShow = 22;
    } else if (priceWindowMode === '3m') {
      barsToShow = 65;
    } else if (priceWindowMode === '6m') {
      barsToShow = 130;
    }

    const slicedActual = actualPts.slice(-barsToShow);
    const hasPred = hasForecast && predPts.length > 0 && slicedActual.length > 0;
    const actSpanMax = hasPred ? 50 : 100;

    const actMapped = slicedActual.map((pt, idx) => ({
      ...pt,
      xPos: slicedActual.length === 1 ? actSpanMax : (idx / (slicedActual.length - 1)) * actSpanMax,
      // Anchor dashed forecast cleanly at the Today separator point without altering actual values
      forecast_price: hasPred && idx === slicedActual.length - 1 ? pt.actual_price : null,
    }));

    const predMapped = hasPred
      ? predPts.map((pt, idx) => ({
          ...pt,
          actual_price: null,
          xPos: 50 + ((idx + 1) / predPts.length) * 50,
        }))
      : [];

    const combined = [...actMapped, ...predMapped];

    const formatter = (val) => {
      if (!combined.length) return '';
      let closest = combined[0];
      let minDist = Math.abs(combined[0].xPos - val);
      for (let i = 1; i < combined.length; i += 1) {
        const d = Math.abs(combined[i].xPos - val);
        if (d < minDist) {
          minDist = d;
          closest = combined[i];
        }
      }
      return closest?.formatted_date || closest?.date || '';
    };

    const tickPositions = hasPred
      ? [0, 16.5, 33.5, 50, 66.5, 83.5, 100]
      : [0, 25, 50, 75, 100];

    return { priceChartData: combined, formatPriceTick: formatter, priceTicks: tickPositions };
  }, [rawCombined, priceWindowMode, horizonDays, hasForecast]);

  const indicatorChartData = useMemo(() => {
    const actualPts = rawCombined.filter((pt) => pt.segment === 'Actual').slice(-130);
    const predPts = rawCombined.filter((pt) => pt.segment === 'Predicted');
    return [...actualPts, ...predPts];
  }, [rawCombined]);

  const lastActualFormatted = meta.latest_trading_date_formatted;
  const finalForecastFormatted =
    hasForecast && forecast?.points?.length
      ? forecast.points[forecast.points.length - 1].formatted_date
      : null;

  const overallTrend = signals.overall_trend || 'Mixed Signals';
  const trendDirection =
    signals.trend_direction ||
    (overallTrend === 'Upward Trend'
      ? 'Upward trend'
      : overallTrend === 'Downward Trend'
      ? 'Downward trend'
      : 'Sideways trend');

  const trendSlug =
    trendDirection === 'Upward trend'
      ? 'upward-trend'
      : trendDirection === 'Downward trend'
      ? 'downward-trend'
      : 'mixed-signals';

  const shortOutlookExplanation =
    signals.trend_explanation ||
    plain.summary ||
    (trendDirection === 'Upward trend'
      ? 'Recent price movement and indicators generally suggest positive momentum.'
      : trendDirection === 'Downward trend'
      ? 'Recent price movement and indicators generally suggest negative momentum.'
      : 'Indicators disagree or do not show a clear directional trend.');

  // Dynamic per-graph explanations (server computed or client computed fallback for previously saved reports)
  const graphExplanations = useMemo(() => {
    if (report?.graph_explanations) return report.graph_explanations;

    const actualPts = rawCombined.filter((p) => p.segment === 'Actual' && p.actual_price != null);
    const startP = actualPts[0]?.actual_price;
    const endP = actualPts[actualPts.length - 1]?.actual_price;
    const pct = startP && endP ? (((endP - startP) / startP) * 100).toFixed(2) : null;

    const rsiVal = latestInd?.rsi_14;
    const rsiInsight =
      rsiVal == null
        ? 'RSI (14) requires at least 15 trading sessions.'
        : rsiVal > 70
        ? `Current RSI is ${Number(rsiVal).toFixed(2)} (Overbought zone > 70), indicating stretched buying pressure.`
        : rsiVal < 30
        ? `Current RSI is ${Number(rsiVal).toFixed(2)} (Oversold zone < 30), indicating heavy selling pressure.`
        : `Current RSI is ${Number(rsiVal).toFixed(2)} (Neutral 30–70 zone), reflecting balanced momentum.`;

    const macdRel =
      latestInd?.macd_line != null && latestInd?.macd_signal != null
        ? latestInd.macd_line > latestInd.macd_signal
          ? `MACD (${Number(latestInd.macd_line).toFixed(3)}) is above Signal (${Number(latestInd.macd_signal).toFixed(3)}), indicating bullish momentum.`
          : `MACD (${Number(latestInd.macd_line).toFixed(3)}) is below Signal (${Number(latestInd.macd_signal).toFixed(3)}), indicating softening momentum.`
        : 'MACD requires more historical bars.';

    const maRel =
      latestInd?.sma_20 != null && latestInd?.sma_50 != null
        ? `SMA 20 (${Number(latestInd.sma_20).toFixed(2)}) is ${latestInd.sma_20 > latestInd.sma_50 ? 'above' : 'below'} SMA 50 (${Number(latestInd.sma_50).toFixed(2)}).`
        : 'Moving-average alignment updates as longer windows fill.';

    return {
      price_trend: {
        represents: 'Compares actual historical closing prices (solid) with the model short-term trajectory (dashed).',
        current_insight:
          pct != null
            ? `Price moved ${Number(pct) >= 0 ? '+' : ''}${pct}% over the tracked historical range (${trendDirection}).`
            : `Current price behavior aligns with a ${trendDirection}.`,
      },
      moving_average: {
        represents: 'Shows short, medium, and long-term moving averages (SMA/EMA) to reveal smoothed price direction.',
        current_insight: maRel,
      },
      rsi: {
        represents: 'Measures momentum speed from 0 to 100 to spot overbought (>70) or oversold (<30) stretches.',
        current_insight: rsiInsight,
      },
      macd: {
        represents: 'Tracks convergence/divergence of exponential averages via MACD Line, Signal Line, and Histogram.',
        current_insight: macdRel,
      },
      volatility: {
        represents: 'Tracks 20-trading-day annualized return variability to highlight calm vs volatile trading phases.',
        current_insight: (() => {
          const annV = vol?.latest_annualized_volatility ?? vol?.latest_volatility_20_annualized;
          const reg = vol?.classification || vol?.regime || 'Moderate';
          return annV != null
            ? `Latest annualized volatility is ${Number(annV).toFixed(2)}% (${reg} regime).`
            : 'Rolling volatility requires additional sessions.';
        })(),
      },
    };
  }, [report?.graph_explanations, rawCombined, latestInd, vol, trendDirection]);

  return (
    <div className="ta-report-body">
      {/* ===================================================================
          TOP SUMMARY HEADER (Requirement 5 + Part B 3-way Trend)
         =================================================================== */}
      <section className="report-section-block ta-banner-block">
        <div className="ta-company-banner" style={{ padding: 0 }}>
          <div className="ta-banner-left">
            <div className="ticker-avatar large">{(meta.ticker || 'ST').slice(0, 2)}</div>
            <div>
              <div className="hero-meta-row">
                <span className="market-tag">{meta.market}</span>
                {currency && <span className="currency-pill">{currency}</span>}
              </div>
              <h2>{meta.company_name || meta.ticker} ({meta.ticker})</h2>
              <p className="muted-caption">
                Latest Available Trading Date: <strong>{meta.latest_trading_date_formatted}</strong> ({meta.latest_trading_date})
              </p>
            </div>
          </div>

          <div className="ta-banner-right">
            <div className="ta-price-block">
              <span className="muted-caption">Latest Actual Price</span>
              <strong>{formatPrice(meta.latest_actual_price, currency)}</strong>
            </div>
            <div className={`ta-trend-badge ${trendSlug}`}>
              {trendSlug === 'upward-trend' && <TrendingUp size={16} />}
              {trendSlug === 'downward-trend' && <TrendingDown size={16} />}
              {trendSlug === 'mixed-signals' && <Activity size={16} />}
              <span>{trendDirection}</span>
            </div>
          </div>
        </div>
        <div className="ta-signal-explanation" style={{ marginTop: 14, marginBottom: 0 }}>
          <p><strong>Trend Classification ({trendDirection}):</strong> {shortOutlookExplanation}</p>
          {signals.supporting_indicators?.length > 0 && (
            <ul className="trend-support-list">
              {signals.supporting_indicators.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {meta.provider_note && (
        <div className="alert info">
          <Info size={15} /> {meta.provider_note}
        </div>
      )}

      {/* ===================================================================
          MAIN PRICE & FORECAST CHART (Requirement 7)
         =================================================================== */}
      <section className="report-section-block">
        <div className="ta-section-head">
          <div>
            <div className="eyebrow">PRICE HISTORY & MODEL ESTIMATE</div>
            <h3>Actual Stock Price vs. Future Forecast</h3>
            <p>
              Actual historical prices are shown as a solid blue line up to <strong>{lastActualFormatted}</strong>.
              Estimated future prices appear as a dashed magenta line inside the shaded forecast zone.
            </p>
          </div>
          <div className="ta-window-controls">
            <button
              type="button"
              className={`ta-mini-pill ${priceWindowMode === 'period' ? 'on' : ''}`}
              onClick={() => setPriceWindowMode('period')}
            >
              Selected Period
            </button>
            <button
              type="button"
              className={`ta-mini-pill ${priceWindowMode === '6m' ? 'on' : ''}`}
              onClick={() => setPriceWindowMode('6m')}
            >
              6 Months
            </button>
            <button
              type="button"
              className={`ta-mini-pill ${priceWindowMode === '3m' ? 'on' : ''}`}
              onClick={() => setPriceWindowMode('3m')}
            >
              3 Months
            </button>
            <button
              type="button"
              className={`ta-mini-pill ${priceWindowMode === '1m' ? 'on' : ''}`}
              onClick={() => setPriceWindowMode('1m')}
            >
              1 Month
            </button>
          </div>
        </div>

        {forecast?.status !== 'ready' && (
          <div className="alert info">
            <AlertTriangle size={15} />{' '}
            <strong>Forecast Notice:</strong> {forecast?.message || 'Insufficient historical trading days to generate a forecast.'}
          </div>
        )}

        <div className="ta-chart-box" style={{ height: 360 }}>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={priceChartData} margin={{ top: 28, right: 24, left: 12, bottom: 18 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
              <XAxis
                dataKey="xPos"
                type="number"
                domain={[0, 100]}
                ticks={priceTicks}
                tickFormatter={formatPriceTick}
                stroke="#7588a3"
                fontSize={11}
                tickLine={false}
                label={{ value: 'Left 50%: Historical Actuals · Right 50%: Future Model Estimates', position: 'insideBottom', offset: -10, fill: '#7e91ab', fontSize: 11 }}
              />
              <YAxis
                stroke="#7588a3"
                fontSize={11}
                tickLine={false}
                domain={['auto', 'auto']}
                width={70}
                tickFormatter={(v) => `${Number(v).toLocaleString(undefined, { maximumFractionDigits: 1 })}`}
                label={{
                  value: currency ? `Price (${currency})` : 'Price',
                  angle: -90,
                  position: 'insideLeft',
                  fill: '#7e91ab',
                  fontSize: 11,
                }}
              />
              <Tooltip
                content={
                  <PriceForecastTooltip
                    currency={currency}
                    forecastPoints={forecast?.points}
                  />
                }
              />
              <Legend verticalAlign="top" height={34} wrapperStyle={{ fontSize: 12 }} />
              {hasForecast && (
                <ReferenceArea x1={50} x2={100} fill="#e879f9" fillOpacity={0.09} />
              )}
              {hasForecast && (
                <ReferenceLine
                  x={50}
                  stroke="#fbbf24"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                  label={{
                    value: 'TODAY / PREDICTION STARTS',
                    position: 'top',
                    fill: '#fbbf24',
                    fontSize: 11,
                    fontWeight: 700,
                  }}
                />
              )}
              <Line
                type="monotone"
                dataKey="actual_price"
                name={`Actual Historical Price (${currency || meta.market})`}
                stroke="#38bdf8"
                strokeWidth={2.5}
                dot={priceChartData.length <= 16 ? { r: 3, fill: '#38bdf8' } : false}
                connectNulls={false}
              />
              {hasForecast && (
                <Line
                  type="monotone"
                  dataKey="forecast_price"
                  name={`Predicted Future Price (${horizonDays}d Estimate)`}
                  stroke="#e879f9"
                  strokeWidth={2.5}
                  strokeDasharray="6 4"
                  dot={(props) => {
                    const { cx, cy, payload } = props;
                    if (!payload || payload.segment !== 'Predicted') return null;
                    return <circle key={payload.date} cx={cx} cy={cy} r={2.8} fill="#e879f9" />;
                  }}
                  connectNulls={false}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        {graphExplanations?.price_trend && (
          <div className="ta-graph-explain-box">
            <strong>Price Trend Insight:</strong>{' '}
            <span>{graphExplanations.price_trend.represents} </span>
            <span className="explain-highlight">{graphExplanations.price_trend.current_insight}</span>
          </div>
        )}

        <div className="ta-disclaimer-box" role="note">
          <ShieldAlert size={16} />
          <span>{MANDATORY_DISCLAIMER}</span>
        </div>
      </section>

      {/* ===================================================================
          CONCISE FORECAST SUMMARY (Requirement 6)
         =================================================================== */}
      <section className="report-section-block">
        <div className="ta-section-head">
          <div>
            <div className="eyebrow">FORECAST SUMMARY</div>
            <h3>Short-Term Price Outlook</h3>
          </div>
          {hasForecast && (
            <button
              type="button"
              className="subtle-btn compact"
              onClick={() => setShowDailyForecast((v) => !v)}
            >
              {showDailyForecast ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
              View Daily Forecast
            </button>
          )}
        </div>

        <div className="ta-summary-grid" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
          <div className="ta-summary-cell">
            <span className="cell-label">Forecast Horizon</span>
            <strong>{forecast?.horizon ? `${forecast.horizon} trading days` : 'Unavailable'}</strong>
            <small>{forecast?.horizon_label || (horizonDays === 21 ? 'Approximately 1 trading month' : horizonDays === 5 ? 'Approximately 1 trading week' : '')}</small>
          </div>
          <div className="ta-summary-cell">
            <span className="cell-label">Forecast Outlook</span>
            <strong style={{ color: '#e879f9' }}>
              {forecast?.forecast_outlook || 'Unavailable'}
            </strong>
            <small>Model directional estimate</small>
          </div>
          <div className="ta-summary-cell">
            <span className="cell-label">Estimated End-of-Period Price</span>
            <strong style={{ color: '#e879f9' }}>
              {hasForecast ? formatPrice(forecast.final_predicted_price, currency) : 'Unavailable'}
            </strong>
            <small>{forecast?.final_predicted_date ? `Est. for ${forecast.final_predicted_date} (Not guaranteed)` : 'Model estimate'}</small>
          </div>
        </div>

        <div className="ta-horizon-reason">
          <Info size={15} />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <p style={{ margin: 0 }}>
              {forecast?.plain_summary ||
                'Forecasts are machine-learning estimates based on historical price behavior and are not guaranteed future prices.'}
            </p>
            {forecast?.limitations_note && (
              <small className="muted-caption">{forecast.limitations_note}</small>
            )}
            {forecast?.model_evaluation?.summary && (
              <div className="ta-eval-metrics-row">
                {['horizon_1d', 'horizon_5d', 'horizon_21d']
                  .filter((k) => forecast.model_evaluation.summary[k])
                  .map((k) => {
                    const m = forecast.model_evaluation.summary[k];
                    const lbl = k.replace('horizon_', '').toUpperCase();
                    return (
                      <span key={k} className="eval-metric-chip">
                        Out-of-Sample {lbl}: MAPE {Number(m.mape_percent).toFixed(2)}% · Dir. Acc {Number(m.directional_accuracy_percent).toFixed(1)}%
                      </span>
                    );
                  })}
              </div>
            )}
          </div>
        </div>

        {showDailyForecast && hasForecast && forecast?.points?.length > 0 && (
          <div className="ta-expand-panel">
            <div className="table-scroll">
              <table className="ohlcv-table">
                <thead>
                  <tr>
                    <th>FUTURE TRADING DATE</th>
                    <th className="num-col">ESTIMATED ADJ. CLOSE ({currency || 'PRICE'})</th>
                    <th className="num-col">DAILY % CHANGE</th>
                    <th className="num-col">CUMULATIVE % CHANGE</th>
                  </tr>
                </thead>
                <tbody>
                  {forecast.points.map((pt) => (
                    <tr key={pt.date}>
                      <td><strong>{pt.formatted_date}</strong></td>
                      <td className="num-col font-bold" style={{ color: '#e879f9' }}>{formatPrice(pt.predicted_price, currency)}</td>
                      <td className={`num-col ${pt.predicted_daily_change_percent >= 0 ? 'text-green' : 'text-red'}`}>
                        {pt.predicted_daily_change_percent >= 0 ? '+' : ''}
                        {Number(pt.predicted_daily_change_percent).toFixed(2)}%
                      </td>
                      <td className={`num-col ${pt.cumulative_change_percent >= 0 ? 'text-green' : 'text-red'}`}>
                        {pt.cumulative_change_percent >= 0 ? '+' : ''}
                        {Number(pt.cumulative_change_percent).toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {/* ===================================================================
          PLAIN-LANGUAGE INDICATORS & DETECTED CONDITIONS (Requirements 5 & 8)
         =================================================================== */}
      <section className="report-section-block">
        <div className="ta-section-head">
          <div>
            <div className="eyebrow">PLAIN-LANGUAGE MARKET INTERPRETATION</div>
            <h3>What the Indicators Mean</h3>
          </div>
          <button
            type="button"
            className="subtle-btn compact"
            onClick={() => setShowTechnicalDetails((v) => !v)}
          >
            {showTechnicalDetails ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
            Technical Details
          </button>
        </div>

        <div className="ta-plain-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))' }}>
          <div className="ta-plain-item">
            <span className="cell-label">Price Trend (SMA)</span>
            <p>{plain.sma || plain.moving_average_trend}</p>
          </div>
          <div className="ta-plain-item">
            <span className="cell-label">Short-Term Momentum (EMA)</span>
            <p>{plain.ema || plain.momentum}</p>
          </div>
          <div className="ta-plain-item">
            <span className="cell-label">Buying / Selling Pressure (RSI)</span>
            <p>{plain.rsi || plain.overbought_oversold}</p>
          </div>
          <div className="ta-plain-item">
            <span className="cell-label">Momentum Shift (MACD)</span>
            <p>{plain.macd_signal}</p>
          </div>
          <div className="ta-plain-item">
            <span className="cell-label">Price Stability (Volatility)</span>
            <p>{plain.volatility}</p>
          </div>
        </div>

        {detected.length > 0 && (
          <div style={{ marginTop: 14 }}>
            <h4 style={{ fontSize: 13, margin: '0 0 10px', color: '#cbd5e7' }}>Predefined Technical Conditions Detected</h4>
            <div className="ta-signals-grid">
              {detected.map((cond, idx) => (
                <div
                  key={`${cond.code}-${idx}`}
                  className={`ta-signal-col ${
                    cond.category === 'Bullish' ? 'bullish' : cond.category === 'Bearish' ? 'bearish' : 'warnings'
                  }`}
                >
                  <h4>
                    {cond.category === 'Bullish' ? (
                      <CheckCircle2 size={14} />
                    ) : cond.category === 'Bearish' ? (
                      <AlertCircle size={14} />
                    ) : (
                      <AlertTriangle size={14} />
                    )}
                    {cond.title}
                  </h4>
                  <p style={{ margin: 0, fontSize: 12, color: '#b7c5da', lineHeight: 1.45 }}>{cond.meaning}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {showTechnicalDetails && (
          <div className="ta-expand-panel">
            <div className="ta-tech-details-grid">
              <div><span>SMA 20</span><strong>{formatPrice(latestInd.sma_20, currency)}</strong></div>
              <div><span>SMA 50</span><strong>{formatPrice(latestInd.sma_50, currency)}</strong></div>
              <div><span>SMA 200</span><strong>{formatPrice(latestInd.sma_200, currency)}</strong></div>
              <div><span>EMA 12</span><strong>{formatPrice(latestInd.ema_12, currency)}</strong></div>
              <div><span>EMA 26</span><strong>{formatPrice(latestInd.ema_26, currency)}</strong></div>
              <div><span>RSI (14)</span><strong>{latestInd.rsi_14 ?? 'N/A'} ({latestInd.rsi_condition})</strong></div>
              <div><span>MACD Line</span><strong>{latestInd.macd_line ?? 'N/A'}</strong></div>
              <div><span>MACD Signal</span><strong>{latestInd.macd_signal ?? 'N/A'}</strong></div>
              <div><span>20D Ann. Volatility</span><strong>{vol.latest_annualized_volatility != null ? `${vol.latest_annualized_volatility}%` : 'N/A'}</strong></div>
            </div>
            {signals.explanation && (
              <p className="muted-caption" style={{ marginTop: 10, marginBottom: 0 }}>
                <strong>Detailed Rule Summary:</strong> {signals.explanation}
              </p>
            )}
          </div>
        )}
      </section>

      {/* ===================================================================
          REQUIRED INDICATOR CHARTS (Requirement 7)
         =================================================================== */}
      <section className="report-section-block">
        <div className="ta-section-head">
          <div>
            <div className="eyebrow">TECHNICAL INDICATOR CHARTS</div>
            <h3>Historical Indicators & Estimated Future Outlook</h3>
            <p>
              Solid lines show actual historical indicator values. Dashed lines after the vertical separator reflect future indicator estimates computed along the predicted price path (not actual observations).
            </p>
          </div>
        </div>

        {/* 1. Historical Adjusted Close with SMA and EMA */}
        <div className="ta-indicator-block">
          <div className="ta-ind-head">
            <h4>1. Adjusted Close Price with SMA & EMA</h4>
            <div className="ta-ma-toggles">
              {[
                { k: 'sma20', label: 'SMA 20' },
                { k: 'sma50', label: 'SMA 50' },
                { k: 'sma200', label: 'SMA 200' },
                { k: 'ema12', label: 'EMA 12' },
                { k: 'ema26', label: 'EMA 26' },
              ].map((m) => (
                <button
                  key={m.k}
                  type="button"
                  className={`ta-mini-pill ${maVisible[m.k] ? 'on' : ''}`}
                  onClick={() => setMaVisible((prev) => ({ ...prev, [m.k]: !prev[m.k] }))}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>
          <div className="ta-chart-box" style={{ height: 270 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={indicatorChartData} margin={{ top: 14, right: 20, left: 10, bottom: 14 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                <XAxis dataKey="formatted_date" stroke="#7588a3" fontSize={11} minTickGap={42} tickLine={false} />
                <YAxis
                  stroke="#7588a3"
                  fontSize={11}
                  domain={['auto', 'auto']}
                  width={68}
                  tickLine={false}
                  label={{ value: currency ? `Price (${currency})` : 'Price', angle: -90, position: 'insideLeft', fill: '#7e91ab', fontSize: 10 }}
                />
                <Tooltip content={<IndicatorTooltip currency={currency} />} />
                <Legend verticalAlign="top" height={34} wrapperStyle={{ fontSize: 11 }} />
                {lastActualFormatted && finalForecastFormatted && (
                  <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#e879f9" fillOpacity={0.07} />
                )}
                {lastActualFormatted && (
                  <ReferenceLine x={lastActualFormatted} stroke="#fbbf24" strokeDasharray="4 4" />
                )}
                <Line type="monotone" dataKey="actual_price" name="Actual Price" stroke="#94a3b8" strokeWidth={1.6} dot={false} connectNulls={false} />
                {maVisible.sma20 && <Line type="monotone" dataKey="sma_20" name="SMA 20" stroke="#38bdf8" strokeWidth={1.9} dot={false} connectNulls={false} />}
                {maVisible.sma20 && hasForecast && <Line type="monotone" dataKey="est_sma_20" name="Est. SMA 20" stroke="#38bdf8" strokeDasharray="5 4" strokeWidth={1.9} dot={false} connectNulls={false} />}
                {maVisible.sma50 && <Line type="monotone" dataKey="sma_50" name="SMA 50" stroke="#42d6a0" strokeWidth={1.9} dot={false} connectNulls={false} />}
                {maVisible.sma50 && hasForecast && <Line type="monotone" dataKey="est_sma_50" name="Est. SMA 50" stroke="#42d6a0" strokeDasharray="5 4" strokeWidth={1.9} dot={false} connectNulls={false} />}
                {maVisible.sma200 && <Line type="monotone" dataKey="sma_200" name="SMA 200" stroke="#f59e0b" strokeWidth={1.9} dot={false} connectNulls={false} />}
                {maVisible.sma200 && hasForecast && <Line type="monotone" dataKey="est_sma_200" name="Est. SMA 200" stroke="#f59e0b" strokeDasharray="5 4" strokeWidth={1.9} dot={false} connectNulls={false} />}
                {maVisible.ema12 && <Line type="monotone" dataKey="ema_12" name="EMA 12" stroke="#f472b6" strokeWidth={1.7} dot={false} connectNulls={false} />}
                {maVisible.ema12 && hasForecast && <Line type="monotone" dataKey="est_ema_12" name="Est. EMA 12" stroke="#f472b6" strokeDasharray="5 4" strokeWidth={1.7} dot={false} connectNulls={false} />}
                {maVisible.ema26 && <Line type="monotone" dataKey="ema_26" name="EMA 26" stroke="#c084fc" strokeWidth={1.7} dot={false} connectNulls={false} />}
                {maVisible.ema26 && hasForecast && <Line type="monotone" dataKey="est_ema_26" name="Est. EMA 26" stroke="#c084fc" strokeDasharray="5 4" strokeWidth={1.7} dot={false} connectNulls={false} />}
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          {graphExplanations?.moving_average && (
            <div className="ta-graph-explain-box">
              <strong>Moving Averages Insight:</strong>{' '}
              <span>{graphExplanations.moving_average.represents} </span>
              <span className="explain-highlight">{graphExplanations.moving_average.current_insight}</span>
            </div>
          )}
        </div>

        {/* 2. RSI */}
        <div className="ta-indicator-block">
          <div className="ta-ind-head">
            <h4>2. Relative Strength Index (RSI 14)</h4>
            <span className="est-outlook-tag">Solid: Historical · Dashed: Estimated Future</span>
          </div>
          <div className="ta-chart-box" style={{ height: 235 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={indicatorChartData} margin={{ top: 14, right: 20, left: 10, bottom: 14 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                <XAxis dataKey="formatted_date" stroke="#7588a3" fontSize={11} minTickGap={42} tickLine={false} />
                <YAxis
                  stroke="#7588a3"
                  fontSize={11}
                  domain={[0, 100]}
                  width={56}
                  tickLine={false}
                  label={{ value: 'RSI (0–100)', angle: -90, position: 'insideLeft', fill: '#7e91ab', fontSize: 10 }}
                />
                <Tooltip content={<IndicatorTooltip />} />
                <Legend verticalAlign="top" height={34} wrapperStyle={{ fontSize: 11 }} />
                <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="3 3" label={{ value: 'Overbought (70)', fill: '#f87171', fontSize: 10 }} />
                <ReferenceLine y={30} stroke="#10b981" strokeDasharray="3 3" label={{ value: 'Oversold (30)', fill: '#34d399', fontSize: 10 }} />
                {lastActualFormatted && finalForecastFormatted && (
                  <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#e879f9" fillOpacity={0.07} />
                )}
                {lastActualFormatted && (
                  <ReferenceLine x={lastActualFormatted} stroke="#fbbf24" strokeDasharray="4 4" />
                )}
                <Line type="monotone" dataKey="rsi_14" name="Historical RSI 14" stroke="#38bdf8" strokeWidth={2} dot={false} connectNulls={false} />
                {hasForecast && (
                  <Line type="monotone" dataKey="est_rsi_14" name="Estimated Future RSI" stroke="#e879f9" strokeDasharray="5 4" strokeWidth={2} dot={false} connectNulls={false} />
                )}
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          {graphExplanations?.rsi && (
            <div className="ta-graph-explain-box">
              <strong>RSI (14) Insight:</strong>{' '}
              <span>{graphExplanations.rsi.represents} </span>
              <span className="explain-highlight">{graphExplanations.rsi.current_insight}</span>
            </div>
          )}
        </div>

        {/* 3. MACD */}
        <div className="ta-indicator-block">
          <div className="ta-ind-head">
            <h4>3. MACD (Moving Average Convergence Divergence)</h4>
            <span className="est-outlook-tag">Solid: Historical · Dashed: Estimated Future</span>
          </div>
          <div className="ta-chart-box" style={{ height: 245 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={indicatorChartData} margin={{ top: 14, right: 20, left: 10, bottom: 14 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                <XAxis dataKey="formatted_date" stroke="#7588a3" fontSize={11} minTickGap={42} tickLine={false} />
                <YAxis
                  stroke="#7588a3"
                  fontSize={11}
                  domain={['auto', 'auto']}
                  width={56}
                  tickLine={false}
                  label={{ value: 'MACD', angle: -90, position: 'insideLeft', fill: '#7e91ab', fontSize: 10 }}
                />
                <Tooltip content={<IndicatorTooltip />} />
                <Legend verticalAlign="top" height={34} wrapperStyle={{ fontSize: 11 }} />
                <ReferenceLine y={0} stroke="#475569" />
                {lastActualFormatted && finalForecastFormatted && (
                  <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#e879f9" fillOpacity={0.07} />
                )}
                {lastActualFormatted && (
                  <ReferenceLine x={lastActualFormatted} stroke="#fbbf24" strokeDasharray="4 4" />
                )}
                <Bar dataKey="macd_histogram" name="Historical Histogram" fill="#42d6a0" opacity={0.45} />
                {hasForecast && (
                  <Bar dataKey="est_macd_histogram" name="Est. Future Histogram" fill="#e879f9" opacity={0.4} />
                )}
                <Line type="monotone" dataKey="macd_line" name="MACD Line" stroke="#38bdf8" strokeWidth={2} dot={false} connectNulls={false} />
                <Line type="monotone" dataKey="macd_signal" name="Signal Line" stroke="#f59e0b" strokeWidth={1.8} dot={false} connectNulls={false} />
                {hasForecast && (
                  <>
                    <Line type="monotone" dataKey="est_macd_line" name="Est. MACD Line" stroke="#38bdf8" strokeDasharray="5 4" strokeWidth={2} dot={false} connectNulls={false} />
                    <Line type="monotone" dataKey="est_macd_signal" name="Est. Signal Line" stroke="#f59e0b" strokeDasharray="5 4" strokeWidth={1.8} dot={false} connectNulls={false} />
                  </>
                )}
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          {graphExplanations?.macd && (
            <div className="ta-graph-explain-box">
              <strong>MACD Insight:</strong>{' '}
              <span>{graphExplanations.macd.represents} </span>
              <span className="explain-highlight">{graphExplanations.macd.current_insight}</span>
            </div>
          )}
        </div>

        {/* 4. Historical Volatility */}
        <div className="ta-indicator-block">
          <div className="ta-ind-head">
            <h4>4. Historical Volatility (20-Trading-Day Annualized %)</h4>
            <span className="est-outlook-tag">Solid: Historical · Dashed: Estimated Future</span>
          </div>
          <div className="ta-chart-box" style={{ height: 235 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={indicatorChartData} margin={{ top: 14, right: 20, left: 10, bottom: 14 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1c2b40" />
                <XAxis dataKey="formatted_date" stroke="#7588a3" fontSize={11} minTickGap={42} tickLine={false} />
                <YAxis
                  stroke="#7588a3"
                  fontSize={11}
                  domain={[0, 'auto']}
                  width={60}
                  tickLine={false}
                  tickFormatter={(v) => `${v}%`}
                  label={{ value: 'Volatility (%)', angle: -90, position: 'insideLeft', fill: '#7e91ab', fontSize: 10 }}
                />
                <Tooltip content={<IndicatorTooltip valueSuffix="%" />} />
                <Legend verticalAlign="top" height={34} wrapperStyle={{ fontSize: 11 }} />
                {lastActualFormatted && finalForecastFormatted && (
                  <ReferenceArea x1={lastActualFormatted} x2={finalForecastFormatted} fill="#e879f9" fillOpacity={0.07} />
                )}
                {lastActualFormatted && (
                  <ReferenceLine x={lastActualFormatted} stroke="#fbbf24" strokeDasharray="4 4" />
                )}
                <Line type="monotone" dataKey="volatility_20_annualized" name="Historical Volatility %" stroke="#f59e0b" strokeWidth={2} dot={false} connectNulls={false} />
                {hasForecast && (
                  <Line type="monotone" dataKey="est_volatility_20_annualized" name="Estimated Future Volatility %" stroke="#e879f9" strokeDasharray="5 4" strokeWidth={2} dot={false} connectNulls={false} />
                )}
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          {graphExplanations?.volatility && (
            <div className="ta-graph-explain-box">
              <strong>Volatility Insight:</strong>{' '}
              <span>{graphExplanations.volatility.represents} </span>
              <span className="explain-highlight">{graphExplanations.volatility.current_insight}</span>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

export default function TechnicalReportModal({ report, onClose }) {
  if (!report) return null;
  const meta = report.meta || {};

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="report-modal technical-report-modal" onClick={(e) => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose} title="Close Report" aria-label="Close">
          <X size={22} />
        </button>

        <div className="report-modal-header">
          <div className="report-title-block">
            <div>
              <div className="eyebrow">TECHNICAL ANALYSIS AGENT REPORT</div>
              <h2>{meta.company_name || meta.ticker} ({meta.ticker}) — Technical & Forecast Report</h2>
            </div>
            <span className="market-tag">{meta.market}</span>
          </div>
        </div>

        <TechnicalReportContent report={report} />

        <div className="modal-footer-actions">
          <button className="primary-btn compact" onClick={onClose}>Close Technical Report</button>
        </div>
      </div>
    </div>
  );
}
