import { useEffect, useState } from "react";
import TechnicalCharts from "./TechnicalCharts";
import api, { errorMessage } from "../api";


const format = (value) =>
  value == null || !Number.isFinite(Number(value))
    ? "N/A"
    : Number(value).toFixed(2);

const signalColor = (value) => {
  const signal = String(value).toLowerCase();

  if (signal.includes("upward"))
    return "text-green-600";

  if (signal.includes("downward"))
    return "text-red-600";

  return "text-amber-600";
};

function Metric({ label, value, color = "" }) {
  return (
    <div className="border rounded-xl p-4">
      <p className="text-sm opacity-70">{label}</p>
      <p className={`text-xl font-bold mt-2 ${color}`}>
        {value}
      </p>
    </div>
  );
}

export default function TechnicalAnalysis({ ticker }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
  let cancelled = false;

  setLoading(true);
  setError("");
  setData(null);

  api
    .get(`/stocks/${ticker}/technical-analysis`)
    .then((res) => {
      if (!cancelled) {
        setData(res.data);
      }
    })
    .catch((err) => {
      if (!cancelled) {
        setError(errorMessage(err));
      }
    })
    .finally(() => {
      if (!cancelled) {
        setLoading(false);
      }
    });

  return () => {
    cancelled = true;
  };
}, [ticker]);

  if (loading) {
    return (
      <div className="p-8 text-center">
        Calculating technical indicators and forecasts...
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 border border-red-400 rounded-xl">
        {error}
      </div>
    );
  }

  if (!data) return null;

  const indicators = data.indicators || {};
  const conditions = data.conditions || {};
  const volatility = data.volatility || {};
  const forecast = data.forecast || {};
  const currency = data.currency || "";

  const price = (value) =>
    `${currency} ${format(value)}`;

  return (
    <div className="space-y-6">

      <div>
        <h2 className="text-2xl font-bold">
          Technical Analysis Agent
        </h2>

        <p className="text-sm opacity-70">
          {data.ticker} | {data.source} |
          As of {data.as_of}
        </p>
      </div>

      {/* Summary */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Metric
          label="Last closing price"
          value={price(indicators.Close)}
        />

        <Metric
          label="Overall trend"
          value={conditions.Overall_Trend || "N/A"}
          color={signalColor(conditions.Overall_Trend)}
        />

        <Metric
          label="Annualized volatility"
          value={`${format(
            volatility.annualized_percent
          )}%`}
        />

        <Metric
          label="Volatility classification"
          value={volatility.classification || "N/A"}
          color={
            volatility.classification === "Volatile"
              ? "text-amber-600"
              : "text-green-600"
          }
        />
      </div>

      {/* Forecast summary */}
      <div className="border rounded-xl p-5 space-y-4">
        <h3 className="text-lg font-semibold">
          Experimental ML Forecast
        </h3>

        {forecast.status === "ok" ? (
          <>
            <p className="text-sm opacity-70">
              {forecast.model} | {forecast.horizon} trading
              days | {forecast.classification}
            </p>

            <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
              <Metric
                label="Predicted final price"
                value={price(forecast.final_price)}
              />

              <Metric
                label="Predicted growth"
                value={`${format(forecast.growth_percent)}%`}
                color={
                  forecast.growth_percent >= 0
                    ? "text-green-600"
                    : "text-red-600"
                }
              />

              <Metric
                label="Forecast horizon"
                value={`${forecast.horizon} days`}
              />
            </div>

            <p className="text-sm text-amber-600">
              {forecast.warning}
            </p>
          </>
        ) : (
          <p className="text-amber-600">
            {forecast.message ||
              forecast.warning ||
              "Forecast unavailable for this stock."}
          </p>
        )}
      </div>

      {/* Historical returns */}
      <div className="space-y-3">
        <h3 className="text-lg font-semibold">
          Historical Price Performance
        </h3>

        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
          {Object.entries(
            data.historical_returns || {}
          ).map(([days, value]) => (
            <Metric
              key={days}
              label={`${days} trading days`}
              value={`${format(value)}%`}
              color={
                value == null
                  ? ""
                  : value >= 0
                  ? "text-green-600"
                  : "text-red-600"
              }
            />
          ))}
        </div>
      </div>

      {/* Technical indicators */}
      <div className="border rounded-xl p-5">
        <h3 className="text-lg font-semibold mb-4">
          Technical Indicators
        </h3>

        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b text-left">
                <th className="p-3">Indicator</th>
                <th className="p-3">Value</th>
                <th className="p-3">Signal</th>
              </tr>
            </thead>

            <tbody>
              {[
                ["SMA 20", "SMA_20", "SMA"],
                ["SMA 50", "SMA_50", "SMA"],
                ["SMA 200", "SMA_200", null],
                ["EMA 12", "EMA_12", "EMA"],
                ["EMA 26", "EMA_26", "EMA"],
                ["RSI 14", "RSI_14", "RSI"],
                ["MACD", "MACD", "MACD"],
                ["MACD Signal", "MACD_Signal", null],
                ["MACD Histogram", "MACD_Histogram", null],
                ["21-day Volatility (%)", "Volatility_21", null],
                ["63-day Volatility (%)", "Volatility_63", null],
              ].map(([label, key, signal]) => (
                <tr key={key} className="border-b">
                  <td className="p-3">{label}</td>
                  <td className="p-3">
                    {format(indicators[key])}
                  </td>
                  <td
                    className={`p-3 ${signalColor(
                      conditions[signal]
                    )}`}
                  >
                    {conditions[signal] || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Conditions */}
      <div className="border rounded-xl p-5 space-y-3">
        <h3 className="font-semibold">
          Technical Conditions
        </h3>

        {Object.entries(conditions).map(([key, value]) => (
          <div
            key={key}
            className="flex justify-between border-b py-2"
          >
            <span>{key.replaceAll("_", " ")}</span>

            <span className={signalColor(value)}>
              {value}
            </span>
          </div>
        ))}

        <p className="text-sm opacity-70">
          Volatility threshold:{" "}
          {format(volatility.threshold)}%
        </p>
      </div>

      <TechnicalCharts data={data} />

      <div className="text-xs opacity-70 space-y-2">
        <p>Source: {data.source}</p>
        <p>Retrieved: {data.retrieved_at}</p>
        <p>
          Prices: {data.adjusted_prices ? "Adjusted" : "Unadjusted"}
        </p>
        <p>{data.disclaimer}</p>
      </div>
    </div>
  );
}