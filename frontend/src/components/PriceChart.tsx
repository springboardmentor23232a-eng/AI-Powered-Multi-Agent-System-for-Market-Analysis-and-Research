import { useId, useMemo, useRef, useState } from "react";
import { currency, shortDate } from "../lib/format";
import { useTheme } from "../theme/ThemeContext";

export type ChartRange = "1W" | "1M" | "3M" | "6M" | "1Y" | "5Y";

export interface PriceRow {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

interface PriceChartProps {
  rows: PriceRow[];
  range: ChartRange;
  onRangeChange: (r: ChartRange) => void;
  loading?: boolean;
  ticker?: string;
  market?: string;
  className?: string;
}

export default function PriceChart({
  rows,
  range,
  onRangeChange,
  loading = false,
  ticker,
  market,
  className = "",
}: PriceChartProps) {
  const gradientId = useId();
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  // Filter rows based on selected range
  const visibleRows = useMemo(() => {
    if (!rows || rows.length === 0) return [];
    const countMap: Record<ChartRange, number> = {
      "1W": 5,
      "1M": 21,
      "3M": 63,
      "6M": 126,
      "1Y": 252,
      "5Y": 1260,
    };
    const count = countMap[range] || 252;
    return rows.slice(-count);
  }, [rows, range]);

  // Price calculations
  const { minPrice, priceRange, netChange, netChangePct } = useMemo(() => {
    if (visibleRows.length === 0) {
      return { minPrice: 0, priceRange: 1, isUp: true, netChange: 0, netChangePct: 0 };
    }
    const closes = visibleRows.map((r) => r.close);
    const min = Math.min(...closes);
    const max = Math.max(...closes);
    const firstClose = visibleRows[0].close;
    const lastClose = visibleRows[visibleRows.length - 1].close;
    const diff = lastClose - firstClose;
    const diffPct = firstClose !== 0 ? (diff / firstClose) * 100 : 0;
    return {
      minPrice: min,
      maxPrice: max,
      priceRange: max - min || 1,
      isUp: diff >= 0,
      netChange: diff,
      netChangePct: diffPct,
    };
  }, [visibleRows]);

  // SVG dimensions & coordinate mapping
  const width = 1000;
  const height = 300;
  const padding = { top: 20, right: 80, bottom: 35, left: 20 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;

  const pointsData = useMemo(() => {
    if (visibleRows.length === 0) return [];
    const n = visibleRows.length;
    return visibleRows.map((r, i) => {
      const x = padding.left + (i / Math.max(n - 1, 1)) * chartWidth;
      const y = padding.top + chartHeight - ((r.close - minPrice) / priceRange) * chartHeight;
      return { x: Number(x.toFixed(2)), y: Number(y.toFixed(2)), row: r };
    });
  }, [visibleRows, minPrice, priceRange, chartWidth, chartHeight, padding.left, padding.top]);

  const polylinePoints = useMemo(() => {
    return pointsData.map((p) => `${p.x},${p.y}`).join(" ");
  }, [pointsData]);

  const areaPoints = useMemo(() => {
    if (pointsData.length === 0) return "";
    const firstX = pointsData[0].x;
    const lastX = pointsData[pointsData.length - 1].x;
    const baseY = padding.top + chartHeight;
    return `${polylinePoints} ${lastX},${baseY} ${firstX},${baseY}`;
  }, [pointsData, polylinePoints, padding.top, chartHeight]);

  // Interactive mouse move
  function handleMouseMove(e: React.MouseEvent<SVGSVGElement>) {
    if (!svgRef.current || pointsData.length === 0) return;
    const rect = svgRef.current.getBoundingClientRect();
    const mouseX = e.clientX - rect.left;
    const scaleX = width / rect.width;
    const svgMouseX = mouseX * scaleX;

    const clampedX = Math.max(padding.left, Math.min(width - padding.right, svgMouseX));
    const ratio = (clampedX - padding.left) / chartWidth;
    const index = Math.round(ratio * (pointsData.length - 1));
    setHoverIndex(Math.max(0, Math.min(pointsData.length - 1, index)));
  }

  function handleMouseLeave() {
    setHoverIndex(null);
  }

  // Active display point (hovered or last available)
  const activePoint = hoverIndex !== null && pointsData[hoverIndex]
    ? pointsData[hoverIndex]
    : pointsData[pointsData.length - 1];

  const firstClose = visibleRows[0]?.close ?? 0;
  const activeChange = activePoint ? activePoint.row.close - firstClose : netChange;
  const activeChangePct = firstClose !== 0 ? (activeChange / firstClose) * 100 : netChangePct;
  const activeIsUp = activeChange >= 0;

  // Green exclusively for positive movement, red for negative movement
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const strokeColor = activeIsUp ? (isDark ? "#10B981" : "#059669") : (isDark ? "#EF4444" : "#dc2626");
  const gridStroke = isDark ? "#1f232b" : "#e2e8f0";
  const axisFill = isDark ? "#71717a" : "#64748b";
  const dotRing = isDark ? "#ffffff" : "#0f172a";

  return (
    <div
      className={`rounded-2xl border border-[#282D36] bg-[#111318] p-6 text-white shadow-xl ${className}`}
      data-testid="price-chart-container"
    >
      {/* Chart Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-[#282D36] pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold uppercase tracking-wider text-zinc-400">
              {ticker ? `${ticker} · Historical OHLCV` : "Historical OHLCV"}
            </span>
            <span className="rounded bg-[#171A20] px-2 py-0.5 text-[10px] font-bold text-zinc-300 border border-[#282D36]">
              {`${market || "NSE"} Daily Close`}
            </span>
          </div>

          <div className="mt-1 flex flex-wrap items-baseline gap-3">
            <span className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white font-mono" data-testid="chart-active-price">
              {activePoint ? currency(activePoint.row.close, market) : "—"}
            </span>
            {activePoint && (
              <span
                className={`inline-flex items-center gap-1 text-xs font-bold ${
                  activeIsUp ? "text-emerald-400" : "text-rose-400"
                }`}
              >
                <span>{`${activeIsUp ? "▲ +" : "▼ -"}${currency(Math.abs(activeChange), market)}`}</span>
                <span>({activeIsUp ? "+" : ""}{activeChangePct.toFixed(2)}% {hoverIndex !== null ? `to ${shortDate(activePoint.row.date)}` : `in ${range}`})</span>
              </span>
            )}
            <span className="text-xs text-zinc-400">
              {activePoint ? shortDate(activePoint.row.date) : ""}
            </span>
          </div>
        </div>

        {/* Timeframe Range Selector */}
        <div className="flex items-center gap-1 rounded-xl bg-[#171A20] p-1 border border-[#282D36]">
          {(["1W", "1M", "3M", "6M", "1Y", "5Y"] as ChartRange[]).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => onRangeChange(r)}
              className={`rounded-lg px-2.5 py-1 text-xs font-bold transition ${
                range === r
                  ? "bg-[#E50914] text-white shadow-md font-bold"
                  : "text-zinc-400 hover:text-white hover:bg-[#1C2028]"
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      </div>

      {/* SVG Canvas Area */}
      <div className="relative mt-4">
        {loading ? (
          <div className="h-64 sm:h-72 flex items-center justify-center text-sm text-zinc-400 animate-pulse">
            {`Loading price series for ${ticker || "symbol"}...`}
          </div>
        ) : visibleRows.length === 0 ? (
          <div className="h-64 sm:h-72 flex items-center justify-center text-sm text-zinc-400">
            No historical price bars available for this timeframe.
          </div>
        ) : (
          <svg
            ref={svgRef}
            viewBox={`0 0 ${width} ${height}`}
            className="w-full h-64 sm:h-72 cursor-crosshair select-none"
            onMouseMove={handleMouseMove}
            onMouseLeave={handleMouseLeave}
            data-testid="price-chart-svg"
          >
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={strokeColor} stopOpacity="0.25" />
                <stop offset="85%" stopColor={strokeColor} stopOpacity="0.02" />
                <stop offset="100%" stopColor={strokeColor} stopOpacity="0.0" />
              </linearGradient>
            </defs>

            {/* Horizontal Grid lines & Price Labels */}
            {[0, 0.25, 0.5, 0.75, 1].map((pct, idx) => {
              const yVal = padding.top + chartHeight * (1 - pct);
              const priceVal = minPrice + priceRange * pct;
              return (
                <g key={idx}>
                  <line
                    x1={padding.left}
                    y1={yVal}
                    x2={width - padding.right}
                    y2={yVal}
                    stroke={gridStroke}
                    strokeWidth="1"
                    strokeDasharray="3 3"
                  />
                  <text
                    x={width - padding.right + 8}
                    y={yVal + 3}
                    fill={axisFill}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                  >
                    {priceVal.toLocaleString("en-IN", { maximumFractionDigits: 0 })}
                  </text>
                </g>
              );
            })}

            {/* Area Fill */}
            {areaPoints && (
              <polygon
                points={areaPoints}
                fill={`url(#${gradientId})`}
              />
            )}

            {/* Trend Polyline */}
            {polylinePoints && (
              <polyline
                points={polylinePoints}
                fill="none"
                stroke={strokeColor}
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            )}

            {/* Hover Crosshair & Indicator Point */}
            {hoverIndex !== null && activePoint && (
              <g>
                <line
                  x1={activePoint.x}
                  y1={padding.top}
                  x2={activePoint.x}
                  y2={padding.top + chartHeight}
                  stroke={axisFill}
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />
                <circle
                  cx={activePoint.x}
                  cy={activePoint.y}
                  r="5"
                  fill={strokeColor}
                  stroke={dotRing}
                  strokeWidth="2"
                />
              </g>
            )}

            {/* Date markers on X axis */}
            <text
              x={padding.left}
              y={height - 10}
              fill={axisFill}
              fontSize="10"
            >
              {visibleRows[0]?.date}
            </text>
            <text
              x={padding.left + chartWidth / 2}
              y={height - 10}
              textAnchor="middle"
              fill={axisFill}
              fontSize="10"
            >
              {visibleRows[Math.floor(visibleRows.length / 2)]?.date}
            </text>
            <text
              x={width - padding.right}
              y={height - 10}
              textAnchor="end"
              fill={axisFill}
              fontSize="10"
            >
              {visibleRows[visibleRows.length - 1]?.date}
            </text>
          </svg>
        )}
      </div>

      {/* Footer Info */}
      <div className="mt-3 flex flex-wrap items-center justify-between border-t border-[#282D36] pt-3 text-xs text-zinc-400">
        <div className="flex items-center gap-4">
          <span>Range Bars: <strong className="text-zinc-200">{visibleRows.length}</strong></span>
          {activePoint && (
            <span>Volume: <strong className="text-zinc-200">{activePoint.row.volume ? activePoint.row.volume.toLocaleString("en-IN") : "—"}</strong></span>
          )}
        </div>
        <div className="text-[11px] text-zinc-500">
          Hover over chart to inspect daily closing prices · Unofficial Yahoo Finance
        </div>
      </div>
    </div>
  );
}
