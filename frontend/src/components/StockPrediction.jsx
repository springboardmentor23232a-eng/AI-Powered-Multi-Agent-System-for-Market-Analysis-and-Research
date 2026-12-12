import { useState, useEffect, useRef } from "react";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";

import API from "../services/api";
import "./StockPrediction.css";

function StockPrediction() {
  const [ticker, setTicker] = useState("RELIANCE");
  const [market, setMarket] = useState("NSI");
  const [prediction, setPrediction] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // ==========================================
  // PRICE CHART WIDTH MANAGEMENT
  // ==========================================

  const priceChartContainerRef = useRef(null);
  const [priceChartWidth, setPriceChartWidth] = useState(0);

  useEffect(() => {
    const container = priceChartContainerRef.current;

    if (!container) {
      setPriceChartWidth(0);
      return;
    }

    const updateChartWidth = () => {
      const width = Math.floor(container.getBoundingClientRect().width);

      if (width > 0) {
        setPriceChartWidth((previousWidth) =>
          previousWidth === width ? previousWidth : width,
        );
      }
    };

    updateChartWidth();

    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", updateChartWidth);

      return () => {
        window.removeEventListener("resize", updateChartWidth);
      };
    }

    const observer = new ResizeObserver(updateChartWidth);
    observer.observe(container);

    return () => observer.disconnect();
  }, [prediction]);

  // ==========================================
  // VOLATILITY CHART WIDTH MANAGEMENT
  // ==========================================

  const volatilityChartContainerRef = useRef(null);
  const [volatilityChartWidth, setVolatilityChartWidth] = useState(0);

  useEffect(() => {
    const container = volatilityChartContainerRef.current;

    if (!container) {
      setVolatilityChartWidth(0);
      return;
    }

    const updateChartWidth = () => {
      const width = Math.floor(container.getBoundingClientRect().width);

      if (width > 0) {
        setVolatilityChartWidth((previousWidth) =>
          previousWidth === width ? previousWidth : width,
        );
      }
    };

    updateChartWidth();

    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", updateChartWidth);

      return () => {
        window.removeEventListener("resize", updateChartWidth);
      };
    }

    const observer = new ResizeObserver(updateChartWidth);
    observer.observe(container);

    return () => observer.disconnect();
  }, [prediction]);

  // ==========================================
  // SAFE DATA HELPERS
  // ==========================================

  function toFiniteNumber(value) {
    if (
      value === null ||
      value === undefined ||
      value === "" ||
      typeof value === "boolean"
    ) {
      return null;
    }

    const number = Number(value);

    return Number.isFinite(number) ? number : null;
  }

  function getFirstValue(object, keys) {
    for (const key of keys) {
      if (
        object &&
        object[key] !== undefined &&
        object[key] !== null &&
        object[key] !== ""
      ) {
        return object[key];
      }
    }

    return null;
  }

  function normalizeDate(value) {
    if (value === null || value === undefined || value === "") {
      return "";
    }

    if (value instanceof Date) {
      return Number.isNaN(value.getTime())
        ? ""
        : value.toISOString().slice(0, 10);
    }

    if (typeof value === "number" || /^\d{10,13}$/.test(String(value))) {
      const numericValue = Number(value);

      const milliseconds =
        numericValue < 1000000000000 ? numericValue * 1000 : numericValue;

      const date = new Date(milliseconds);

      return Number.isNaN(date.getTime())
        ? ""
        : date.toISOString().slice(0, 10);
    }

    const text = String(value).trim();

    if (/^\d{4}-\d{2}-\d{2}/.test(text)) {
      return text.slice(0, 10);
    }

    const date = new Date(text);

    return Number.isNaN(date.getTime()) ? "" : date.toISOString().slice(0, 10);
  }

  // ==========================================
  // FORMATTERS
  // ==========================================

  function formatPrice(value) {
    const number = toFiniteNumber(value);

    if (number === null) return "N/A";

    const currency =
      prediction?.currency ||
      (["NSI", "NSE", "BSE"].includes(market) ? "INR" : "USD");

    try {
      return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency,
        maximumFractionDigits: 2,
      }).format(number);
    } catch {
      return `${currency} ${number.toLocaleString("en-IN")}`;
    }
  }

  function formatPercentage(value) {
    const number = toFiniteNumber(value);

    if (number === null) return "N/A";

    return `${number.toFixed(2)}%`;
  }

  function formatMetric(value) {
    const number = toFiniteNumber(value);

    if (number === null) return "N/A";

    return `${(number * 100).toFixed(2)}%`;
  }

  function formatChartDate(value) {
    if (!value) return "";

    const date = new Date(`${value}T00:00:00`);

    if (Number.isNaN(date.getTime())) {
      return String(value);
    }

    return date.toLocaleDateString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "2-digit",
    });
  }

  function formatVolatilityDate(value) {
    return formatChartDate(value);
  }

  // ==========================================
  // GENERATE PREDICTION
  // ==========================================

  async function handlePrediction(event) {
    event.preventDefault();

    if (!ticker.trim()) {
      setError("Please enter a stock ticker.");
      return;
    }

    setLoading(true);
    setError("");
    setPrediction(null);
    setPriceChartWidth(0);
    setVolatilityChartWidth(0);

    try {
      const response = await API.get(
        `/prediction/${encodeURIComponent(ticker.trim())}`,
        {
          params: { market },
        },
      );

      console.log("FULL PREDICTION API RESPONSE:", response.data);

      console.log("FORECAST PATH DIAGNOSTICS:", {
        forecast_horizon: response.data?.forecast_horizon_trading_days,

        forecast_path_horizon:
          response.data?.forecast_path_horizon_trading_days,

        predicted_price: response.data?.predicted_price,

        future_prediction_count: response.data?.future_predictions?.length,

        first_future_prediction: response.data?.future_predictions?.[0],
      });

      console.log("RAW VOLATILITY DATA:", {
        historical_volatility_data: response.data?.historical_volatility_data,

        volatility_data: response.data?.volatility_data,

        historical_volatility: response.data?.historical_volatility,
      });

      setPrediction(response.data);
    } catch (err) {
      console.error("Stock prediction failed:", err);
      console.error("PREDICTION ERROR RESPONSE:", err.response?.data);
      console.error("PREDICTION HTTP STATUS:", err.response?.status);

      setError(
        err.response?.data?.detail ||
          "Unable to generate the stock prediction. Please try again.",
      );
    } finally {
      setLoading(false);
    }
  }

  // ==========================================
  // API DATA
  // ==========================================

  const backtesting = prediction?.backtesting;

  const baselineComparison = prediction?.baseline_comparison || {};

  const modelMetrics = prediction?.model_comparison || {};

  const selectedModelMetrics = modelMetrics[prediction?.selected_model] || null;

  // ==========================================
  // FORECAST HORIZONS
  // ==========================================

  const forecastHorizon =
    toFiniteNumber(prediction?.forecast_horizon_trading_days) || 21;

  const futurePredictions = Array.isArray(prediction?.future_predictions)
    ? prediction.future_predictions
    : [];

  const forecastPathHorizon =
    toFiniteNumber(prediction?.forecast_path_horizon_trading_days) ||
    futurePredictions.length;

  // ==========================================
  // HISTORICAL PRICE DATA
  // ==========================================

  const rawHistoricalPrices =
    prediction?.historical_chart_data ?? prediction?.historical_data ?? [];

  const historicalPrices = Array.isArray(rawHistoricalPrices)
    ? rawHistoricalPrices
        .map((item) => {
          const rawDate = getFirstValue(item, [
            "date",
            "Date",
            "datetime",
            "timestamp",
            "time",
          ]);

          const rawPrice = getFirstValue(item, [
            "actual_price",
            "close",
            "Close",
            "price",
            "adj_close",
            "Adj_Close",
            "adjusted_close",
            "Adj Close",
          ]);

          return {
            date: normalizeDate(rawDate),
            actual_price: toFiniteNumber(rawPrice),
          };
        })
        .filter(
          (item) =>
            item.date && item.actual_price !== null && item.actual_price > 0,
        )
        .sort((a, b) => a.date.localeCompare(b.date))
    : [];

  // ==========================================
  // CURRENT AND PREDICTED PRICE
  // ==========================================

  const currentPrice = toFiniteNumber(prediction?.current_price);
  const predictedPrice = toFiniteNumber(prediction?.predicted_price);
  const lowerPrice = toFiniteNumber(prediction?.estimated_lower_price);
  const upperPrice = toFiniteNumber(prediction?.estimated_upper_price);

  const hasCurrentPrice = currentPrice !== null && currentPrice > 0;

  const hasPredictedPrice = predictedPrice !== null && predictedPrice > 0;

  const hasForecastRange =
    lowerPrice !== null &&
    upperPrice !== null &&
    lowerPrice > 0 &&
    upperPrice >= lowerPrice &&
    hasPredictedPrice &&
    lowerPrice <= predictedPrice &&
    upperPrice >= predictedPrice;

  // ==========================================
  // VALIDATE FUTURE FORECAST RECORDS
  // ==========================================

  const validFuturePredictions = futurePredictions
    .map((item) => ({
      session: toFiniteNumber(item?.session),
      date: normalizeDate(item?.date),
      predicted_price: toFiniteNumber(item?.predicted_price),

      predicted_return_percentage: toFiniteNumber(
        item?.predicted_return_percentage,
      ),
    }))
    .filter(
      (item) =>
        item.session !== null &&
        item.date &&
        item.predicted_price !== null &&
        item.predicted_price > 0,
    )
    .sort((a, b) => a.session - b.session);

  const hasFutureForecast = validFuturePredictions.length > 0;

  const firstFutureForecast = validFuturePredictions[0] || null;

  const lastFutureForecast =
    validFuturePredictions[validFuturePredictions.length - 1] || null;

  // ==========================================
  // BUILD PRICE CHART DATA
  // ==========================================

  const priceTrendData = historicalPrices.map((item) => ({
    label: item.date,
    actual_price: item.actual_price,
    present_price: null,
    forecast_price: null,
    forecast_session: null,
    predicted_return_percentage: null,
  }));

  if (hasCurrentPrice) {
    const lastHistoricalRecord = priceTrendData[priceTrendData.length - 1];

    if (lastHistoricalRecord) {
      lastHistoricalRecord.present_price = currentPrice;
      lastHistoricalRecord.forecast_price = currentPrice;
      lastHistoricalRecord.forecast_session = 0;
      lastHistoricalRecord.predicted_return_percentage = 0;
    } else {
      priceTrendData.push({
        label: "Present",
        actual_price: null,
        present_price: currentPrice,
        forecast_price: currentPrice,
        forecast_session: 0,
        predicted_return_percentage: 0,
      });
    }
  }

  validFuturePredictions.forEach((item) => {
    priceTrendData.push({
      label: item.date,
      actual_price: null,
      present_price: null,
      forecast_price: item.predicted_price,
      forecast_session: item.session,
      predicted_return_percentage: item.predicted_return_percentage,
    });
  });

  const hasPriceTrendData = priceTrendData.some(
    (item) =>
      item.actual_price !== null ||
      item.present_price !== null ||
      item.forecast_price !== null,
  );

  // ==========================================
  // PRICE CHART TOOLTIP
  // ==========================================

  function PriceChartTooltip({ active, payload, label }) {
    if (!active || !payload || payload.length === 0) {
      return null;
    }

    const chartPoint = payload.find((item) => item?.payload)?.payload;

    if (!chartPoint) return null;

    const hasHistorical =
      chartPoint.actual_price !== null && chartPoint.actual_price !== undefined;

    const hasPresent =
      chartPoint.present_price !== null &&
      chartPoint.present_price !== undefined;

    const hasForecast =
      chartPoint.forecast_price !== null &&
      chartPoint.forecast_price !== undefined;

    return (
      <div className="prediction-chart-tooltip">
        <strong>{formatChartDate(label)}</strong>

        {hasHistorical && (
          <p className="price-tooltip-history">
            Historical Price: {formatPrice(chartPoint.actual_price)}
          </p>
        )}

        {hasPresent && (
          <p className="price-tooltip-present">
            Present Market Price: {formatPrice(chartPoint.present_price)}
          </p>
        )}

        {hasForecast && chartPoint.forecast_session === 0 && (
          <p className="price-tooltip-present">
            Forecast starting point: {formatPrice(chartPoint.forecast_price)}
          </p>
        )}

        {hasForecast && chartPoint.forecast_session > 0 && (
          <>
            <p className="price-tooltip-forecast">
              Session {chartPoint.forecast_session} Predicted Price:{" "}
              {formatPrice(chartPoint.forecast_price)}
            </p>

            <p>
              Predicted Return:{" "}
              {formatPercentage(chartPoint.predicted_return_percentage)}
            </p>
          </>
        )}
      </div>
    );
  }

  // ==========================================
  // VOLATILITY DATA NORMALIZATION
  // ==========================================

  const rawVolatilityData =
    prediction?.historical_volatility_data ??
    prediction?.volatility_data ??
    prediction?.historical_volatility ??
    [];

  function normalizeVolatilityRecords(rawData) {
    let records = [];

    if (Array.isArray(rawData)) {
      records = rawData;
    } else if (rawData && typeof rawData === "object") {
      if (Array.isArray(rawData.data)) {
        records = rawData.data;
      } else if (Array.isArray(rawData.records)) {
        records = rawData.records;
      } else if (Array.isArray(rawData.values)) {
        records = rawData.values;
      } else {
        const dates =
          rawData.dates || rawData.date || rawData.Date || rawData.timestamps;

        const values20 =
          rawData.volatility_20 ||
          rawData.volatility_20_day ||
          rawData.volatility_20d ||
          rawData.rolling_volatility_20 ||
          rawData.rolling_std_20;

        const values60 =
          rawData.volatility_60 ||
          rawData.volatility_60_day ||
          rawData.volatility_60d ||
          rawData.rolling_volatility_60 ||
          rawData.rolling_std_60;

        if (
          Array.isArray(dates) ||
          Array.isArray(values20) ||
          Array.isArray(values60)
        ) {
          const length = Math.max(
            Array.isArray(dates) ? dates.length : 0,
            Array.isArray(values20) ? values20.length : 0,
            Array.isArray(values60) ? values60.length : 0,
          );

          records = Array.from({ length }, (_, index) => ({
            date: Array.isArray(dates) ? dates[index] : null,

            volatility_20: Array.isArray(values20) ? values20[index] : null,

            volatility_60: Array.isArray(values60) ? values60[index] : null,
          }));
        } else {
          records = [rawData];
        }
      }
    }

    return records
      .map((item) => {
        const rawDate = getFirstValue(item, [
          "date",
          "Date",
          "datetime",
          "timestamp",
          "time",
        ]);

        const raw20 = getFirstValue(item, [
          "volatility_20",
          "volatility_20_day",
          "volatility_20d",
          "rolling_volatility_20",
          "rolling_std_20",
          "volatility_20d_pct",
          "volatility_20_pct",
          "Volatility_20",
        ]);

        const raw60 = getFirstValue(item, [
          "volatility_60",
          "volatility_60_day",
          "volatility_60d",
          "rolling_volatility_60",
          "rolling_std_60",
          "volatility_60d_pct",
          "volatility_60_pct",
          "Volatility_60",
        ]);

        let volatility20 = toFiniteNumber(raw20);
        let volatility60 = toFiniteNumber(raw60);

        if (volatility20 !== null && Math.abs(volatility20) <= 1) {
          volatility20 *= 100;
        }

        if (volatility60 !== null && Math.abs(volatility60) <= 1) {
          volatility60 *= 100;
        }

        return {
          date: normalizeDate(rawDate),
          volatility_20: volatility20,
          volatility_60: volatility60,
        };
      })
      .filter((item) => item.date)
      .sort((a, b) => a.date.localeCompare(b.date));
  }

  const backendVolatilityData = normalizeVolatilityRecords(rawVolatilityData);

  // ==========================================
  // CALCULATE VOLATILITY FROM HISTORICAL PRICES
  // ==========================================

  function calculateRollingVolatility(prices, windowSize) {
    const returns = prices.map((item, index) => {
      if (index === 0) return null;

      const previousPrice = prices[index - 1].actual_price;

      const current = item.actual_price;

      if (
        !Number.isFinite(previousPrice) ||
        !Number.isFinite(current) ||
        previousPrice <= 0
      ) {
        return null;
      }

      return (current / previousPrice - 1) * 100;
    });

    return prices.map((item, index) => {
      const windowReturns = returns
        .slice(Math.max(0, index - windowSize + 1), index + 1)
        .filter((value) => value !== null);

      if (windowReturns.length < windowSize) {
        return null;
      }

      const mean =
        windowReturns.reduce((sum, value) => sum + value, 0) /
        windowReturns.length;

      const variance =
        windowReturns.reduce((sum, value) => sum + (value - mean) ** 2, 0) /
        (windowReturns.length - 1);

      return Math.sqrt(variance);
    });
  }

  const calculatedVolatility20 = calculateRollingVolatility(
    historicalPrices,
    20,
  );

  const calculatedVolatility60 = calculateRollingVolatility(
    historicalPrices,
    60,
  );

  const backendVolatilityByDate = new Map(
    backendVolatilityData.map((item) => [item.date, item]),
  );

  const volatilityData = historicalPrices
    .map((price, index) => {
      const backendRecord = backendVolatilityByDate.get(price.date);

      return {
        date: price.date,

        volatility_20:
          backendRecord?.volatility_20 ?? calculatedVolatility20[index],

        volatility_60:
          backendRecord?.volatility_60 ?? calculatedVolatility60[index],
      };
    })
    .filter(
      (item) => item.volatility_20 !== null || item.volatility_60 !== null,
    );

  const hasVolatilityValues = volatilityData.some(
    (item) =>
      Number.isFinite(item.volatility_20) ||
      Number.isFinite(item.volatility_60),
  );

  // ==========================================
  // CHART DIAGNOSTICS
  // ==========================================

  console.log("========== CHART DEBUG ==========");

  console.log("PRICE CHART:", {
    historicalRecords: historicalPrices.length,
    forecastRecords: validFuturePredictions.length,
    totalChartRecords: priceTrendData.length,
    hasPriceTrendData,
    measuredChartWidth: priceChartWidth,
    firstRecord: priceTrendData[0],
    lastRecord: priceTrendData[priceTrendData.length - 1],
  });

  console.log("VOLATILITY CHART:", {
    rawDataType: typeof rawVolatilityData,
    rawIsArray: Array.isArray(rawVolatilityData),
    backendRecords: backendVolatilityData.length,
    calculatedRecords: volatilityData.length,
    hasVolatilityValues,
    measuredChartWidth: volatilityChartWidth,
    firstRecord: volatilityData[0],
    lastRecord: volatilityData[volatilityData.length - 1],
  });

  // ==========================================
  // MAIN UI
  // ==========================================

  return (
    <div className="prediction-container">
      {/* HEADER */}

      <div className="prediction-header">
        <div>
          <span className="prediction-label">EXPERIMENTAL AI FEATURE</span>

          <h2>Stock Prediction Agent</h2>

          <p>
            Experimental machine-learning analysis with a{" "}
            {forecastPathHorizon || 100}-session forecast path.
          </p>
        </div>

        <span className="prediction-status">Experimental</span>
      </div>

      {/* STOCK SELECTION */}

      <form className="prediction-form" onSubmit={handlePrediction}>
        <div className="prediction-input-group">
          <label htmlFor="prediction-ticker">Stock Ticker</label>

          <input
            id="prediction-ticker"
            type="text"
            value={ticker}
            onChange={(event) => setTicker(event.target.value.toUpperCase())}
            placeholder="Example: RELIANCE"
          />
        </div>

        <div className="prediction-input-group">
          <label htmlFor="prediction-market">Stock Exchange</label>

          <select
            id="prediction-market"
            value={market}
            onChange={(event) => setMarket(event.target.value)}
          >
            <option value="NSI">NSE India</option>
            <option value="BSE">BSE India</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
          </select>
        </div>

        <button type="submit" className="prediction-button" disabled={loading}>
          {loading ? "Analyzing..." : "Generate Prediction"}
        </button>
      </form>

      {/* LOADING */}

      {loading && (
        <div className="prediction-loading">
          <p>Downloading historical data and evaluating prediction models.</p>

          <p>This process may take some time.</p>
        </div>
      )}

      {/* ERROR */}

      {error && <div className="prediction-error">{error}</div>}

      {/* RESULTS */}

      {prediction && (
        <div className="prediction-results">
          {/* COMPANY */}

          <div className="prediction-company">
            <div>
              <h3>{prediction.company_name || prediction.ticker}</h3>

              <p>{prediction.ticker}</p>
            </div>

            <span
              className={`prediction-direction ${
                prediction.forecast_direction?.toLowerCase() || ""
              }`}
            >
              {prediction.forecast_direction || "N/A"}
            </span>
          </div>

          {/* MAIN METRICS */}

          <div className="prediction-metrics-grid">
            <div className="prediction-metric-card">
              <span>Current Price</span>
              <h3>{formatPrice(prediction.current_price)}</h3>
            </div>

            <div className="prediction-metric-card">
              <span>21-Session Predicted Price</span>
              <h3>{formatPrice(prediction.predicted_price)}</h3>
            </div>

            <div className="prediction-metric-card">
              <span>21-Session Predicted Return</span>

              <h3
                className={
                  Number(prediction.predicted_return_percentage) >= 0
                    ? "prediction-positive"
                    : "prediction-negative"
                }
              >
                {Number(prediction.predicted_return_percentage) >= 0 ? "+" : ""}
                {formatPercentage(prediction.predicted_return_percentage)}
              </h3>
            </div>

            <div className="prediction-metric-card">
              <span>Forecast Path</span>
              <h3>{validFuturePredictions.length} Sessions</h3>
            </div>
          </div>

          {/* PRICE CHART */}

          <div className="prediction-chart-section">
            <div className="price-trend-header">
              <div>
                <h3>Historical Price &amp; 100-Session Forecast</h3>

                <p className="prediction-section-description">
                  Actual historical closing prices followed by the present
                  market price and available future forecast points.
                </p>
              </div>

              <span className="price-trend-badge">
                {validFuturePredictions.length} Future Sessions
              </span>
            </div>

            <div
              className="prediction-chart"
              style={{
                display: "block",
                position: "relative",
                width: "100%",
                height: "390px",
                minHeight: "390px",
                minWidth: 0,
              }}
            >
              {hasPriceTrendData ? (
                <div
                  ref={priceChartContainerRef}
                  className="prediction-chart-inner"
                  style={{
                    display: "block",
                    position: "relative",
                    width: "100%",
                    height: "390px",
                    minWidth: 0,
                    overflow: "hidden",
                  }}
                >
                  {priceChartWidth > 0 ? (
                    <LineChart
                      width={priceChartWidth}
                      height={390}
                      data={priceTrendData}
                      margin={{
                        top: 18,
                        right: 24,
                        left: 12,
                        bottom: 12,
                      }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="#34445d"
                        vertical={false}
                      />

                      <XAxis
                        dataKey="label"
                        tickFormatter={formatChartDate}
                        minTickGap={45}
                        tick={{
                          fill: "#91a0b7",
                          fontSize: 11,
                        }}
                        axisLine={{
                          stroke: "#34445d",
                        }}
                        tickLine={false}
                      />

                      <YAxis
                        tickFormatter={(value) =>
                          Number(value).toLocaleString("en-IN")
                        }
                        tick={{
                          fill: "#91a0b7",
                          fontSize: 11,
                        }}
                        axisLine={false}
                        tickLine={false}
                        domain={["auto", "auto"]}
                        width={75}
                      />

                      <Tooltip content={<PriceChartTooltip />} />

                      <Legend verticalAlign="bottom" height={36} />

                      <Line
                        type="monotone"
                        dataKey="actual_price"
                        name="Historical Price"
                        stroke="#38bdf8"
                        strokeWidth={2}
                        dot={false}
                        connectNulls={false}
                        isAnimationActive={false}
                      />

                      <Line
                        type="monotone"
                        dataKey="present_price"
                        name="Present Market Price"
                        stroke="#fbbf24"
                        strokeWidth={0}
                        dot={{
                          r: 6,
                          fill: "#fbbf24",
                          stroke: "#fbbf24",
                        }}
                        activeDot={{ r: 8 }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />

                      <Line
                        type="monotone"
                        dataKey="forecast_price"
                        name="100-Session Forecast"
                        stroke="#a78bfa"
                        strokeWidth={2.5}
                        strokeDasharray="7 5"
                        dot={false}
                        activeDot={{
                          r: 6,
                          fill: "#a78bfa",
                          stroke: "#ffffff",
                          strokeWidth: 1,
                        }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  ) : (
                    <div className="prediction-chart-empty">
                      <p>Preparing price chart...</p>
                    </div>
                  )}
                </div>
              ) : (
                <div className="prediction-chart-empty">
                  <p>Historical and forecast chart data is not available.</p>
                </div>
              )}
            </div>

            {/* PRICE CHART LEGEND */}

            <div className="price-trend-legend">
              <div>
                <span className="price-legend-dot history-dot" />
                <strong>Historical Price</strong>
                <p>Actual historical closing prices.</p>
              </div>

              <div>
                <span className="price-legend-dot present-dot" />
                <strong>Present Price</strong>
                <p>
                  Latest available market price and forecast starting point.
                </p>
              </div>

              <div>
                <span className="price-legend-dot forecast-dot" />
                <strong>100-Session Forecast</strong>
                <p>
                  Individual predicted prices for available future sessions.
                </p>
              </div>
            </div>

            {/* FORECAST SUMMARY */}

            <div className="prediction-range-card">
              <h3>100-Session Forecast Summary</h3>

              {hasFutureForecast ? (
                <div className="prediction-range-grid">
                  <div>
                    <span>First Future Session</span>

                    <h3>{formatPrice(firstFutureForecast.predicted_price)}</h3>

                    <p>{formatChartDate(firstFutureForecast.date)}</p>
                  </div>

                  <div>
                    <span>Final Future Session</span>

                    <h3>{formatPrice(lastFutureForecast.predicted_price)}</h3>

                    <p>{formatChartDate(lastFutureForecast.date)}</p>
                  </div>
                </div>
              ) : (
                <p>No future forecast path is available.</p>
              )}

              <p>
                This forecast path is experimental. It is generated separately
                from the existing 21-session prediction and should not be
                interpreted as a guaranteed daily price trajectory.
              </p>
            </div>

            <p className="prediction-chart-note">
              Important: The forecast line starts at the latest available market
              price and connects individual future forecast estimates. The
              21-session prediction range is not applied to this 100-session
              path.
            </p>
          </div>

          {/* 21-SESSION PRICE RANGE */}

          <div className="prediction-range-card">
            <h3>21-Session Estimated Price Range</h3>

            <div className="prediction-range-grid">
              <div>
                <span>Lower Estimate</span>
                <h3>{formatPrice(prediction.estimated_lower_price)}</h3>
              </div>

              <div>
                <span>Upper Estimate</span>
                <h3>{formatPrice(prediction.estimated_upper_price)}</h3>
              </div>
            </div>

            <p>
              These estimates are based on historical holdout errors. They are
              not calibrated confidence intervals and apply to the existing
              21-session prediction, not the 100-session forecast path.
            </p>
          </div>

          {/* MODEL INFORMATION */}

          <div className="prediction-section">
            <h3>Model Information</h3>

            <div className="prediction-information-grid">
              <div>
                <span>Selected Model</span>
                <strong>{prediction.selected_model || "N/A"}</strong>
              </div>

              <div>
                <span>Historical Data</span>
                <strong>{prediction.analysis_period || "N/A"}</strong>
              </div>

              <div>
                <span>Data Source</span>
                <strong>{prediction.data_source || "N/A"}</strong>
              </div>

              <div>
                <span>Outperformed All Baselines</span>

                <strong
                  className={
                    prediction.model_beats_baseline
                      ? "prediction-positive"
                      : "prediction-negative"
                  }
                >
                  {prediction.model_beats_baseline ? "Yes" : "No"}
                </strong>
              </div>
            </div>
          </div>

          {/* VOLATILITY CHART */}

          <div className="prediction-section volatility-section">
            <div className="volatility-header">
              <div>
                <h3>Historical Stock Volatility</h3>

                <p className="prediction-section-description">
                  Rolling standard deviation of daily stock returns. Compare
                  short-term and longer-term volatility.
                </p>
              </div>

              <span className="volatility-record-count">
                {volatilityData.length} records
              </span>
            </div>

            {hasVolatilityValues ? (
              <>
                <div
                  ref={volatilityChartContainerRef}
                  className="volatility-chart-container"
                  style={{
                    display: "block",
                    position: "relative",
                    width: "100%",
                    height: "270px",
                    minHeight: "270px",
                    minWidth: 0,
                    overflow: "hidden",
                  }}
                >
                  {volatilityChartWidth > 0 ? (
                    <LineChart
                      width={volatilityChartWidth}
                      height={270}
                      data={volatilityData}
                      margin={{
                        top: 15,
                        right: 20,
                        left: 5,
                        bottom: 10,
                      }}
                    >
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="#263449"
                        vertical={false}
                      />

                      <XAxis
                        dataKey="date"
                        tickFormatter={formatVolatilityDate}
                        minTickGap={45}
                        tick={{
                          fill: "#91a0b7",
                          fontSize: 11,
                        }}
                        axisLine={{
                          stroke: "#34445d",
                        }}
                        tickLine={false}
                      />

                      <YAxis
                        tickFormatter={(value) => `${value}%`}
                        tick={{
                          fill: "#91a0b7",
                          fontSize: 11,
                        }}
                        axisLine={false}
                        tickLine={false}
                        width={65}
                        domain={[0, "auto"]}
                      />

                      <Tooltip
                        labelFormatter={formatVolatilityDate}
                        formatter={(value, name) => [
                          value === null || value === undefined
                            ? "N/A"
                            : `${Number(value).toFixed(3)}%`,
                          name,
                        ]}
                        contentStyle={{
                          backgroundColor: "#111c2e",
                          border: "1px solid #34445d",
                          borderRadius: "10px",
                          color: "#ffffff",
                        }}
                        labelStyle={{
                          color: "#dce6f5",
                          marginBottom: "6px",
                        }}
                      />

                      <Legend
                        verticalAlign="bottom"
                        height={38}
                        wrapperStyle={{
                          color: "#cbd5e1",
                          fontSize: "12px",
                        }}
                      />

                      <Line
                        type="monotone"
                        dataKey="volatility_20"
                        name="20-Day Volatility"
                        stroke="#22d3ee"
                        strokeWidth={2}
                        dot={false}
                        activeDot={{
                          r: 5,
                          stroke: "#22d3ee",
                          strokeWidth: 2,
                          fill: "#111c2e",
                        }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />

                      <Line
                        type="monotone"
                        dataKey="volatility_60"
                        name="60-Day Volatility"
                        stroke="#a78bfa"
                        strokeWidth={2}
                        dot={false}
                        activeDot={{
                          r: 5,
                          stroke: "#a78bfa",
                          strokeWidth: 2,
                          fill: "#111c2e",
                        }}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  ) : (
                    <div className="volatility-empty">
                      <p>Preparing volatility chart...</p>
                    </div>
                  )}
                </div>

                <div className="volatility-explanation">
                  <div>
                    <span className="volatility-dot volatility-dot-short" />

                    <strong>20-Day Volatility</strong>

                    <p>
                      Reflects more recent changes in daily price fluctuations.
                    </p>
                  </div>

                  <div>
                    <span className="volatility-dot volatility-dot-long" />

                    <strong>60-Day Volatility</strong>

                    <p>
                      Reflects price fluctuations over a longer historical
                      window.
                    </p>
                  </div>
                </div>

                <p className="volatility-note">
                  Note: Values are rolling standard deviations of daily returns
                  expressed as percentages. They are not annualized volatility
                  estimates.
                </p>
              </>
            ) : (
              <div className="volatility-empty">
                <p>
                  Volatility could not be calculated because sufficient
                  historical price data is not available.
                </p>
              </div>
            )}
          </div>

          {/* RELIABILITY */}

          <div
            className={`prediction-reliability ${
              prediction.model_beats_baseline
                ? "reliability-positive"
                : "reliability-warning"
            }`}
          >
            <h3>
              {prediction.model_beats_baseline
                ? "Model Performance Notice"
                : "Limited Forecast Reliability"}
            </h3>

            <p>
              {prediction.reliability_status ||
                "Reliability information is not available."}
            </p>
          </div>

          {/* BACKTESTING */}

          {backtesting && (
            <div className="prediction-section">
              <h3>Final Holdout Backtesting Results</h3>

              <p className="prediction-section-description">
                Performance on a later chronological test period that was not
                used for model selection.
              </p>

              <div className="prediction-information-grid">
                <div>
                  <span>MAE</span>
                  <strong>{formatMetric(backtesting.mae)}</strong>
                </div>

                <div>
                  <span>RMSE</span>
                  <strong>{formatMetric(backtesting.rmse)}</strong>
                </div>

                <div>
                  <span>Directional Accuracy</span>
                  <strong>
                    {formatPercentage(
                      backtesting.directional_accuracy_percentage,
                    )}
                  </strong>
                </div>

                <div>
                  <span>Test Samples</span>
                  <strong>{backtesting.test_samples ?? "N/A"}</strong>
                </div>

                <div>
                  <span>Training Samples</span>
                  <strong>{backtesting.training_samples ?? "N/A"}</strong>
                </div>

                <div>
                  <span>Validation Folds</span>
                  <strong>{backtesting.validation_folds ?? "N/A"}</strong>
                </div>
              </div>
            </div>
          )}

          {/* BASELINE COMPARISON */}

          <div className="prediction-section">
            <h3>Baseline Model Comparison</h3>

            <p className="prediction-section-description">
              Compare the selected machine-learning model with simple
              forecasting approaches on the final holdout.
            </p>

            <div className="prediction-table-wrapper">
              <table className="prediction-table">
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>MAE</th>
                    <th>RMSE</th>
                    <th>Directional Accuracy</th>
                  </tr>
                </thead>

                <tbody>
                  <tr>
                    <td>
                      <strong>
                        {prediction.selected_model || "Selected Model"}
                      </strong>
                    </td>

                    <td>{formatMetric(selectedModelMetrics?.mae)}</td>

                    <td>{formatMetric(selectedModelMetrics?.rmse)}</td>

                    <td>
                      {formatPercentage(
                        selectedModelMetrics?.directional_accuracy,
                      )}
                    </td>
                  </tr>

                  {Object.entries(baselineComparison).map(([name, metrics]) => (
                    <tr key={name}>
                      <td>{name}</td>
                      <td>{formatMetric(metrics?.mae)}</td>
                      <td>{formatMetric(metrics?.rmse)}</td>
                      <td>{formatPercentage(metrics?.directional_accuracy)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* UNCERTAINTY */}

          {prediction.uncertainty && (
            <div className="prediction-section">
              <h3>Forecast Uncertainty</h3>

              <div className="prediction-information-grid">
                <div>
                  <span>Historical Error Estimate</span>

                  <strong>
                    {formatPercentage(
                      prediction.uncertainty.estimated_return_error_percentage,
                    )}
                  </strong>
                </div>
              </div>

              <p className="prediction-section-description">
                {prediction.uncertainty.interpretation}
              </p>
            </div>
          )}

          {/* DISCLAIMER */}

          <div className="prediction-disclaimer">
            <h3>Important Disclaimer</h3>

            <p>
              {prediction.disclaimer ||
                "Stock predictions are experimental estimates and are not guaranteed."}
            </p>

            <p>
              This feature is experimental. Do not use its output as the sole
              basis for buying or selling stocks.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

export default StockPrediction;
