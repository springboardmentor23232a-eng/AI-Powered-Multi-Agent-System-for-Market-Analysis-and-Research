import React, { useMemo, useState } from "react";
import "./DrawdownProfitLossChart.css";

function DrawdownProfitLossChart({ data = [] }) {
  const [hoveredIndex, setHoveredIndex] = useState(null);

  const chartData = useMemo(() => {
    if (!Array.isArray(data)) return [];

    return data
      .filter(
        (item) =>
          Number.isFinite(Number(item.cumulative_profit_percent)) &&
          Number.isFinite(Number(item.drawdown_percent)),
      )
      .map((item) => ({
        ...item,
        cumulative_profit_percent: Number(item.cumulative_profit_percent),
        drawdown_percent: Number(item.drawdown_percent),
      }));
  }, [data]);

  const width = 900;
  const height = 360;
  const padding = { top: 25, right: 25, bottom: 45, left: 65 };

  const values = chartData.flatMap((item) => [
    item.cumulative_profit_percent,
    item.drawdown_percent,
  ]);

  const rawMin = values.length ? Math.min(...values) : -10;
  const rawMax = values.length ? Math.max(...values) : 10;
  const range = Math.max(rawMax - rawMin, 1);
  const minY = rawMin - range * 0.1;
  const maxY = rawMax + range * 0.1;

  const x = (index) =>
    padding.left +
    (index / Math.max(chartData.length - 1, 1)) *
      (width - padding.left - padding.right);

  const y = (value) =>
    padding.top +
    ((maxY - value) / (maxY - minY)) * (height - padding.top - padding.bottom);

  const profitPoints = chartData
    .map((item, index) => `${x(index)},${y(item.cumulative_profit_percent)}`)
    .join(" ");

  const drawdownPoints = chartData
    .map((item, index) => `${x(index)},${y(item.drawdown_percent)}`)
    .join(" ");

  const hovered = hoveredIndex !== null ? chartData[hoveredIndex] : null;

  if (!chartData.length) {
    return (
      <div className="dd-chart-empty">
        Drawdown chart data is not available.
      </div>
    );
  }

  return (
    <div className="dd-chart-container">
      <div className="dd-chart-legend">
        <span className="dd-legend-profit">
          <i /> Cumulative Profit
        </span>
        <span className="dd-legend-drawdown">
          <i /> Maximum Drawdown
        </span>
      </div>

      <div className="dd-chart-scroll">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="dd-chart-svg"
          role="img"
          aria-label="One-year cumulative profit and drawdown chart"
          onMouseLeave={() => setHoveredIndex(null)}
        >
          {[0, 1, 2, 3, 4].map((step) => {
            const value = maxY - (step / 4) * (maxY - minY);
            const position = y(value);

            return (
              <g key={step}>
                <line
                  x1={padding.left}
                  y1={position}
                  x2={width - padding.right}
                  y2={position}
                  className="dd-grid-line"
                />
                <text
                  x={padding.left - 10}
                  y={position + 4}
                  textAnchor="end"
                  className="dd-axis-label"
                >
                  {value.toFixed(1)}%
                </text>
              </g>
            );
          })}

          <polyline points={profitPoints} className="dd-profit-line" />

          <polyline points={drawdownPoints} className="dd-drawdown-line" />

          {chartData.map((item, index) => (
            <circle
              key={index}
              cx={x(index)}
              cy={y(item.cumulative_profit_percent)}
              r={hoveredIndex === index ? 5 : 0}
              className="dd-profit-point"
            />
          ))}

          {chartData.map((item, index) => (
            <circle
              key={`drawdown-${index}`}
              cx={x(index)}
              cy={y(item.drawdown_percent)}
              r={hoveredIndex === index ? 5 : 0}
              className="dd-drawdown-point"
            />
          ))}

          {hoveredIndex !== null && chartData[hoveredIndex] && (
            <line
              x1={x(hoveredIndex)}
              y1={padding.top}
              x2={x(hoveredIndex)}
              y2={height - padding.bottom}
              className="dd-crosshair"
            />
          )}

          {chartData.map((item, index) => (
            <rect
              key={`hit-${index}`}
              x={x(index) - 3}
              y={padding.top}
              width={6}
              height={height - padding.top - padding.bottom}
              fill="transparent"
              onMouseEnter={() => setHoveredIndex(index)}
            />
          ))}

          <text x={padding.left} y={height - 12} className="dd-axis-label">
            {chartData[0]?.date}
          </text>

          <text
            x={width - padding.right}
            y={height - 12}
            textAnchor="end"
            className="dd-axis-label"
          >
            {chartData[chartData.length - 1]?.date}
          </text>
        </svg>
      </div>

      {hovered && (
        <div className="dd-chart-tooltip">
          <strong>{hovered.date}</strong>
          <div className="dd-tooltip-profit">
            Cumulative Profit: {hovered.cumulative_profit_percent.toFixed(2)}%
          </div>
          <div className="dd-tooltip-drawdown">
            Drawdown: {hovered.drawdown_percent.toFixed(2)}%
          </div>
          <div>Closing Price: ₹{Number(hovered.closing_price).toFixed(2)}</div>
        </div>
      )}

      <div className="dd-chart-footer">
        {chartData.length} trading observations
      </div>
    </div>
  );
}

export default DrawdownProfitLossChart;
