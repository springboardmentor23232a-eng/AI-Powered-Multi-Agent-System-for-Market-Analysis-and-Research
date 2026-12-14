import { useState } from "react";
import {
  ComposedChart,
  LineChart,
  Line,
  Area,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
} from "recharts";

export default function TechnicalCharts({ data }) {
  const [period, setPeriod] = useState(60);

  const history = (data.history || []).slice(-period);
  const forecast = data.forecast;
  console.log("Forecast data:", forecast);
  const available = forecast?.status === "ok";

  const priceData = history.map((row, index) => ({
    ...row,
    actual: row.Close,
    predicted:
      available && index === history.length - 1
        ? row.Close
        : null,
  }));

  if (available) {
    forecast.points.forEach((point) => {
      priceData.push({
        date: point.date,
        actual: null,
        predicted: point.predicted,
        range: [point.lower, point.upper],
      });
    });
  }

  const axisProps = {
    dataKey: "date",
    tick: { fontSize: 11 },
    minTickGap: 35,
  };

  const tooltipFormatter = (value) =>
    Array.isArray(value)
      ? value.map((v) => Number(v).toFixed(2)).join(" – ")
      : Number(value).toFixed(2);

  const panel = "border rounded-xl p-4 space-y-3";

  return (
    <div className="space-y-5">
      <div className="flex gap-2 flex-wrap">
        {[30, 60, 126, 252].map((days) => (
          <button
            key={days}
            onClick={() => setPeriod(days)}
            className={`px-3 py-2 rounded-lg text-sm ${
              period === days
                ? "bg-blue-600 text-white"
                : "border"
            }`}
          >
            {days} Days
          </button>
        ))}
      </div>

      {/* Actual and predicted price */}
      <div className={panel}>
        <h3 className="font-semibold">
          Historical Price & Forecast
        </h3>

        <ResponsiveContainer width="100%" height={350}>
          <ComposedChart data={priceData}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis {...axisProps} />
            <YAxis domain={["auto", "auto"]} />
            <Tooltip formatter={tooltipFormatter} />
            <Legend />

            <Area
              dataKey="range"
              name="Estimated uncertainty"
              fill="#f59e0b"
              stroke="none"
              fillOpacity={0.15}
              connectNulls={false}
            />

            <Line
              dataKey="actual"
              name="Actual price"
              stroke="#2563eb"
              strokeWidth={2}
              dot={false}
            />

            <Line
              type="linear"
              dataKey="predicted"
              name="Predicted price"
              stroke="#EA580C"
              strokeWidth={1.5}
              strokeDasharray="5 3"
              dot={false}
              activeDot={{ r: 5 }}
              connectNulls={false}
            />

            {available && (
              <ReferenceLine
                x={forecast.boundary}
                stroke="#64748b"
                strokeDasharray="5 5"
                label={{
                  value: "Forecast",
                  position: "insideTopLeft",
                  fill: "#64748b",
                  fontSize: 11
                }}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* SMA */}
      <div className={panel}>
        <h3 className="font-semibold">
          Simple Moving Averages (SMA)
        </h3>

        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis {...axisProps} />
            <YAxis domain={["auto", "auto"]} />
            <Tooltip formatter={tooltipFormatter} />
            <Legend />

            <Line dataKey="Close" stroke="#2563eb" dot={false} />
            <Line dataKey="SMA_20" stroke="#16a34a" dot={false} />
            <Line dataKey="SMA_50" stroke="#f59e0b" dot={false} />
            <Line dataKey="SMA_200" stroke="#9333ea" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* EMA */}
      <div className={panel}>
        <h3 className="font-semibold">
          Exponential Moving Averages (EMA)
        </h3>

        <ResponsiveContainer width="100%" height={300}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis {...axisProps} />
            <YAxis domain={["auto", "auto"]} />
            <Tooltip formatter={tooltipFormatter} />
            <Legend />

            <Line dataKey="Close" stroke="#2563eb" dot={false} />
            <Line dataKey="EMA_12" stroke="#16a34a" dot={false} />
            <Line dataKey="EMA_26" stroke="#f59e0b" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* RSI */}
      <div className={panel}>
        <h3 className="font-semibold">
          Relative Strength Index (RSI)
        </h3>

        <ResponsiveContainer width="100%" height={250}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis {...axisProps} />
            <YAxis domain={[0, 100]} />
            <Tooltip formatter={tooltipFormatter} />

            <ReferenceLine
              y={70}
              stroke="#dc2626"
              strokeDasharray="4 4"
              label="Overbought"
            />

            <ReferenceLine
              y={30}
              stroke="#16a34a"
              strokeDasharray="4 4"
              label="Oversold"
            />

            <Line
              dataKey="RSI_14"
              stroke="#9333ea"
              dot={false}
              strokeWidth={2}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* MACD */}
      <div className={panel}>
        <h3 className="font-semibold">
          MACD
        </h3>

        <ResponsiveContainer width="100%" height={300}>
          <ComposedChart data={history}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis {...axisProps} />
            <YAxis />
            <Tooltip formatter={tooltipFormatter} />
            <Legend />
            <ReferenceLine y={0} stroke="#64748b" />

            <Bar
              dataKey="MACD_Histogram"
              fill="#94a3b8"
              name="Histogram"
            />

            <Line
              dataKey="MACD"
              stroke="#2563eb"
              dot={false}
            />

            <Line
              dataKey="MACD_Signal"
              stroke="#f59e0b"
              dot={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Volatility */}
      <div className={panel}>
        <h3 className="font-semibold">
          Annualized Historical Volatility (%)
        </h3>

        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis {...axisProps} />
            <YAxis />
            <Tooltip formatter={tooltipFormatter} />
            <Legend />

            <ReferenceLine
              y={data.volatility?.threshold}
              stroke="#dc2626"
              strokeDasharray="5 5"
              label="Volatility threshold"
            />

            <Line
              dataKey="Volatility_21"
              stroke="#2563eb"
              dot={false}
            />

            <Line
              dataKey="Volatility_63"
              stroke="#9333ea"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}