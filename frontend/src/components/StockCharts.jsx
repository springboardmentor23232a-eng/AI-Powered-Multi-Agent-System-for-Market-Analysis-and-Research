import React, { useState, useMemo } from 'react';
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  BarChart,
  Bar,
  LineChart,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ReferenceArea,
} from 'recharts';
import { BarChart2, TrendingUp, Activity, AlertCircle } from 'lucide-react';
import { getStockCurrency } from '../constants/markets';

function formatShortDate(dateStr) {
  if (!dateStr) return '';
  const parts = dateStr.split('-');
  if (parts.length !== 3) return dateStr;
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const m = parseInt(parts[1], 10) - 1;
  const d = parseInt(parts[2], 10);
  return `${months[m] || parts[1]} ${d}`;
}

function formatVolume(val) {
  if (val === null || val === undefined || isNaN(val)) return '0';
  if (val >= 1e9) return `${(val / 1e9).toFixed(2)}B`;
  if (val >= 1e6) return `${(val / 1e6).toFixed(2)}M`;
  if (val >= 1e3) return `${(val / 1e3).toFixed(1)}K`;
  return String(val);
}

export default function StockCharts({
  ohlcvHistory = [],
  ticker = '',
  currency = null,
  supportLevel = null,
  resistanceLevel = null,
  extraSubChartSlot = null,
}) {
  const [range, setRange] = useState('6M'); // '1M', '3M', '6M', '1Y', '2Y'
  const [priceMode, setPriceMode] = useState('line'); // 'line' | 'ohlc'
  const [showSMA, setShowSMA] = useState(true);
  const [showEMA, setShowEMA] = useState(false);

  const { symbol: currSym, currency: currCode } = getStockCurrency(ticker, currency);

  const validBars = useMemo(() => {
    if (!Array.isArray(ohlcvHistory)) return [];
    return ohlcvHistory
      .filter((bar) => bar && bar.date && bar.close !== null && bar.close !== undefined)
      .map((bar) => ({
        ...bar,
        ohlcRange:
          bar.low != null && bar.high != null ? [Number(bar.low), Number(bar.high)] : null,
      }));
  }, [ohlcvHistory]);

  const rangedBars = useMemo(() => {
    if (validBars.length === 0) return [];
    const countMap = {
      '1M': 22,
      '3M': 65,
      '6M': 130,
      '1Y': 252,
      '2Y': 520,
    };
    const take = countMap[range] || validBars.length;
    return validBars.slice(-take);
  }, [validBars, range]);

  const hasSMA50 = useMemo(() => rangedBars.some((b) => b.sma_50 !== null && b.sma_50 !== undefined), [rangedBars]);
  const hasSMA200 = useMemo(() => rangedBars.some((b) => b.sma_200 !== null && b.sma_200 !== undefined), [rangedBars]);
  const hasEMA12 = useMemo(() => rangedBars.some((b) => b.ema_12 !== null && b.ema_12 !== undefined), [rangedBars]);
  const hasEMA20 = useMemo(() => rangedBars.some((b) => b.ema_20 !== null && b.ema_20 !== undefined), [rangedBars]);
  const hasEMA26 = useMemo(() => rangedBars.some((b) => b.ema_26 !== null && b.ema_26 !== undefined), [rangedBars]);
  const hasEMA50 = useMemo(() => rangedBars.some((b) => b.ema_50 !== null && b.ema_50 !== undefined), [rangedBars]);
  const hasEMA = hasEMA12 || hasEMA20 || hasEMA26 || hasEMA50;
  const hasOHLC = useMemo(() => rangedBars.some((b) => Array.isArray(b.ohlcRange)), [rangedBars]);
  const hasRSI = useMemo(() => rangedBars.some((b) => b.rsi_14 !== null && b.rsi_14 !== undefined), [rangedBars]);
  const hasMACD = useMemo(() => rangedBars.some((b) => b.macd_line !== null && b.macd_line !== undefined), [rangedBars]);
  const hasVolume = useMemo(() => rangedBars.some((b) => b.volume !== null && b.volume > 0), [rangedBars]);

  if (validBars.length === 0) {
    return (
      <div className="p-5 rounded-2xl bg-gray-50/80 border border-gray-200/70 text-xs text-gray-500 flex items-start gap-3">
        <AlertCircle className="w-4 h-4 text-gray-400 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold text-gray-700 block">Historical Price Charts Unavailable</span>
          <span>
            Historical OHLCV bar data is not stored for this session. Run a fresh analysis for{' '}
            <strong className="text-[#111318]">{ticker}</strong> to populate interactive price, SMA, volume, and RSI charts.
          </span>
        </div>
      </div>
    );
  }

  const startDate = rangedBars[0]?.date;
  const endDate = rangedBars[rangedBars.length - 1]?.date;

  const PriceTooltip = ({ active, payload }) => {
    if (!active || !payload || !payload.length) return null;
    const bar = payload[0]?.payload;
    if (!bar) return null;

    return (
      <div className="bg-[#17191F] text-white p-3 rounded-xl shadow-xl border border-white/10 text-xs space-y-1.5 min-w-[180px]">
        <div className="font-black text-[#C5F500] border-b border-white/10 pb-1">
          {bar.date}
        </div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11px]">
          <span className="text-gray-400">Close:</span>
          <span className="font-black text-right">{currSym}{Number(bar.close).toFixed(2)}</span>
          {bar.open != null && (
            <>
              <span className="text-gray-400">Open:</span>
              <span className="font-semibold text-right">{currSym}{Number(bar.open).toFixed(2)}</span>
            </>
          )}
          {bar.high != null && (
            <>
              <span className="text-gray-400">High:</span>
              <span className="font-semibold text-right text-emerald-400">{currSym}{Number(bar.high).toFixed(2)}</span>
            </>
          )}
          {bar.low != null && (
            <>
              <span className="text-gray-400">Low:</span>
              <span className="font-semibold text-right text-rose-400">{currSym}{Number(bar.low).toFixed(2)}</span>
            </>
          )}
          {bar.sma_50 != null && (
            <>
              <span className="text-blue-300">SMA-50:</span>
              <span className="font-bold text-right text-blue-300">{currSym}{Number(bar.sma_50).toFixed(2)}</span>
            </>
          )}
          {bar.sma_200 != null && (
            <>
              <span className="text-amber-300">SMA-200:</span>
              <span className="font-bold text-right text-amber-300">{currSym}{Number(bar.sma_200).toFixed(2)}</span>
            </>
          )}
          {bar.ema_12 != null && (
            <>
              <span className="text-purple-300">EMA-12:</span>
              <span className="font-bold text-right text-purple-300">{currSym}{Number(bar.ema_12).toFixed(2)}</span>
            </>
          )}
          {bar.ema_20 != null && (
            <>
              <span className="text-pink-300">EMA-20:</span>
              <span className="font-bold text-right text-pink-300">{currSym}{Number(bar.ema_20).toFixed(2)}</span>
            </>
          )}
          {bar.ema_26 != null && (
            <>
              <span className="text-teal-300">EMA-26:</span>
              <span className="font-bold text-right text-teal-300">{currSym}{Number(bar.ema_26).toFixed(2)}</span>
            </>
          )}
          {bar.ema_50 != null && (
            <>
              <span className="text-orange-300">EMA-50:</span>
              <span className="font-bold text-right text-orange-300">{currSym}{Number(bar.ema_50).toFixed(2)}</span>
            </>
          )}
          <span className="text-gray-400">Volume:</span>
          <span className="font-semibold text-right">{formatVolume(bar.volume)}</span>
        </div>
      </div>
    );
  };

  const VolumeTooltip = ({ active, payload }) => {
    if (!active || !payload || !payload.length) return null;
    const bar = payload[0]?.payload;
    if (!bar) return null;

    return (
      <div className="bg-[#17191F] text-white px-3 py-2 rounded-xl shadow-lg border border-white/10 text-[11px]">
        <div className="font-black text-[#C5F500]">{bar.date}</div>
        <div className="mt-0.5 font-semibold">Volume: {Number(bar.volume || 0).toLocaleString()}</div>
      </div>
    );
  };

  const RsiTooltip = ({ active, payload }) => {
    if (!active || !payload || !payload.length) return null;
    const bar = payload[0]?.payload;
    if (!bar) return null;
    const rsiVal = bar.rsi_14 != null ? Number(bar.rsi_14) : null;
    const zoneLabel = rsiVal != null ? (rsiVal >= 70 ? 'Overbought' : rsiVal <= 30 ? 'Oversold' : 'Neutral') : '';

    return (
      <div className="bg-[#17191F] text-white px-3 py-2 rounded-xl shadow-lg border border-white/10 text-[11px]">
        <div className="font-black text-[#C5F500]">{bar.date}</div>
        <div className="mt-0.5 font-semibold">
          RSI-14: {rsiVal != null ? `${rsiVal.toFixed(2)} (${zoneLabel})` : 'Unavailable'}
        </div>
      </div>
    );
  };

  const MacdTooltip = ({ active, payload }) => {
    if (!active || !payload || !payload.length) return null;
    const bar = payload[0]?.payload;
    return (
      <div className="bg-[#17191F] text-white px-3 py-2 rounded-xl shadow-lg border border-white/10 text-[11px] space-y-0.5">
        <div className="font-black text-[#C5F500]">{bar.date}</div>
        <div>MACD: {bar.macd_line != null ? Number(bar.macd_line).toFixed(2) : 'N/A'}</div>
        <div>Signal: {bar.macd_signal != null ? Number(bar.macd_signal).toFixed(2) : 'N/A'}</div>
        <div>Hist: {bar.macd_histogram != null ? Number(bar.macd_histogram).toFixed(2) : 'N/A'}</div>
      </div>
    );
  };

  return (
    <div className="space-y-5 pt-2 border-t border-gray-100">
      {/* Header Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h5 className="text-[11px] font-black text-gray-400 uppercase tracking-wider flex items-center gap-1.5">
            <TrendingUp className="w-3.5 h-3.5 text-emerald-600" />
            <span>Interactive Price & Technical Charts ({currCode})</span>
          </h5>
          <p className="text-[11px] text-gray-500 font-medium mt-0.5">
            {startDate} to {endDate} • {rangedBars.length} trading days
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {hasOHLC && (
            <button
              type="button"
              onClick={() => setPriceMode((prev) => (prev === 'line' ? 'ohlc' : 'line'))}
              className={`px-3 py-1 rounded-full text-[11px] font-bold border transition cursor-pointer ${
                priceMode === 'ohlc'
                  ? 'bg-[#17191F] text-[#C5F500] border-[#17191F]'
                  : 'bg-gray-50 text-gray-600 border-gray-200'
              }`}
            >
              {priceMode === 'ohlc' ? 'OHLC Range: On' : 'Line View'}
            </button>
          )}

          {(hasSMA50 || hasSMA200) && (
            <button
              type="button"
              onClick={() => setShowSMA((prev) => !prev)}
              className={`px-3 py-1 rounded-full text-[11px] font-bold border transition cursor-pointer ${
                showSMA
                  ? 'bg-blue-50 text-blue-700 border-blue-200'
                  : 'bg-gray-50 text-gray-500 border-gray-200'
              }`}
            >
              {showSMA ? 'SMA Overlays: On' : 'SMA Overlays: Off'}
            </button>
          )}

          {hasEMA && (
            <button
              type="button"
              onClick={() => setShowEMA((prev) => !prev)}
              className={`px-3 py-1 rounded-full text-[11px] font-bold border transition cursor-pointer ${
                showEMA
                  ? 'bg-purple-50 text-purple-700 border-purple-200'
                  : 'bg-gray-50 text-gray-500 border-gray-200'
              }`}
            >
              {showEMA ? 'EMA (12/20/26/50): On' : 'EMA Overlays: Off'}
            </button>
          )}

          <div className="flex items-center bg-gray-100 p-0.5 rounded-full">
            {['1M', '3M', '6M', '1Y', '2Y'].map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRange(r)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-black transition cursor-pointer ${
                  range === r
                    ? 'bg-[#C5F500] text-[#111318] shadow-2xs'
                    : 'text-gray-500 hover:text-[#111318]'
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* 1. Primary Price + SMA-50/200 + EMA-12/20/26/50 Chart */}
      <div className="p-4 rounded-2xl bg-gray-50/70 border border-gray-100 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-bold text-gray-500">
          <span className="text-[#111318] font-black">Closing Price ({currSym})</span>
          <div className="flex flex-wrap items-center gap-3">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-emerald-600 inline-block" />
              Close
            </span>
            {priceMode === 'ohlc' && hasOHLC && (
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-slate-400 inline-block" />
                High-Low Range
              </span>
            )}
            {showSMA && hasSMA50 && (
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-blue-600 inline-block" />
                SMA-50
              </span>
            )}
            {showSMA && hasSMA200 && (
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-500 inline-block" />
                SMA-200
              </span>
            )}
            {showEMA && hasEMA && (
              <>
                {hasEMA12 && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-purple-600 inline-block" />
                    EMA-12
                  </span>
                )}
                {hasEMA20 && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-pink-600 inline-block" />
                    EMA-20
                  </span>
                )}
                {hasEMA26 && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-teal-600 inline-block" />
                    EMA-26
                  </span>
                )}
                {hasEMA50 && (
                  <span className="flex items-center gap-1.5">
                    <span className="w-2.5 h-2.5 rounded-full bg-orange-600 inline-block" />
                    EMA-50
                  </span>
                )}
              </>
            )}
          </div>
        </div>

        <div className="h-72 sm:h-[340px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={rangedBars} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
              <defs>
                <linearGradient id="fincrewPriceFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#16A34A" stopOpacity={0.22} />
                  <stop offset="95%" stopColor="#16A34A" stopOpacity={0.01} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
              <XAxis
                dataKey="date"
                tickFormatter={formatShortDate}
                tick={{ fontSize: 10, fill: '#64748B' }}
                minTickGap={24}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                domain={['auto', 'auto']}
                tickFormatter={(v) => `${currSym}${Number(v).toFixed(0)}`}
                tick={{ fontSize: 10, fill: '#64748B' }}
                width={58}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip content={<PriceTooltip />} />
              {supportLevel != null && (
                <ReferenceLine y={supportLevel} stroke="#16A34A" strokeDasharray="4 4" strokeOpacity={0.45} />
              )}
              {resistanceLevel != null && (
                <ReferenceLine y={resistanceLevel} stroke="#E11D48" strokeDasharray="4 4" strokeOpacity={0.45} />
              )}
              {priceMode === 'ohlc' && hasOHLC && (
                <Bar dataKey="ohlcRange" fill="#64748B" fillOpacity={0.35} radius={[2, 2, 2, 2]} />
              )}
              <Area
                type="monotone"
                dataKey="close"
                stroke="#16A34A"
                strokeWidth={2.2}
                fill="url(#fincrewPriceFill)"
                dot={false}
                activeDot={{ r: 4 }}
              />
              {showSMA && hasSMA50 && (
                <Line
                  type="monotone"
                  dataKey="sma_50"
                  stroke="#2563EB"
                  strokeWidth={1.6}
                  dot={false}
                  connectNulls={false}
                />
              )}
              {showSMA && hasSMA200 && (
                <Line
                  type="monotone"
                  dataKey="sma_200"
                  stroke="#F59E0B"
                  strokeWidth={1.6}
                  dot={false}
                  connectNulls={false}
                />
              )}
              {showEMA && hasEMA && (
                <>
                  {hasEMA12 && (
                    <Line
                      type="monotone"
                      dataKey="ema_12"
                      stroke="#7C3AED"
                      strokeWidth={1.5}
                      strokeDasharray="3 2"
                      dot={false}
                      connectNulls={false}
                    />
                  )}
                  {hasEMA20 && (
                    <Line
                      type="monotone"
                      dataKey="ema_20"
                      stroke="#DB2777"
                      strokeWidth={1.4}
                      strokeDasharray="3 2"
                      dot={false}
                      connectNulls={false}
                    />
                  )}
                  {hasEMA26 && (
                    <Line
                      type="monotone"
                      dataKey="ema_26"
                      stroke="#0D9488"
                      strokeWidth={1.5}
                      strokeDasharray="3 2"
                      dot={false}
                      connectNulls={false}
                    />
                  )}
                  {hasEMA50 && (
                    <Line
                      type="monotone"
                      dataKey="ema_50"
                      stroke="#EA580C"
                      strokeWidth={1.4}
                      strokeDasharray="4 2"
                      dot={false}
                      connectNulls={false}
                    />
                  )}
                </>
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* 2. Compact Two-Column Sub-Charts: Volume, RSI-14, MACD & Signals Slot */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Volume Chart */}
        <div className="p-4 rounded-2xl bg-gray-50/70 border border-gray-100 space-y-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-black text-[#111318] flex items-center gap-1.5">
              <BarChart2 className="w-3.5 h-3.5 text-slate-600" />
              Trading Volume
            </span>
            <span className="text-gray-400 font-semibold">Daily Shares</span>
          </div>

          {hasVolume ? (
            <div className="h-40 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rangedBars} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={formatShortDate}
                    tick={{ fontSize: 10, fill: '#64748B' }}
                    minTickGap={28}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    tickFormatter={formatVolume}
                    tick={{ fontSize: 10, fill: '#64748B' }}
                    width={46}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip content={<VolumeTooltip />} />
                  <Bar dataKey="volume" fill="#334155" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-40 flex items-center justify-center text-xs text-gray-400 italic">
              Volume history unavailable for this period.
            </div>
          )}
        </div>

        {/* RSI-14 Chart */}
        <div className="p-4 rounded-2xl bg-gray-50/70 border border-gray-100 space-y-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-black text-[#111318] flex items-center gap-1.5">
              <Activity className="w-3.5 h-3.5 text-purple-600" />
              Wilder RSI-14 Momentum
            </span>
            <span className="text-gray-400 font-semibold">70 Overbought / 30 Oversold</span>
          </div>

          {hasRSI ? (
            <div className="h-40 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={rangedBars} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={formatShortDate}
                    tick={{ fontSize: 10, fill: '#64748B' }}
                    minTickGap={28}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    domain={[0, 100]}
                    ticks={[30, 50, 70]}
                    tick={{ fontSize: 10, fill: '#64748B' }}
                    width={32}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip content={<RsiTooltip />} />
                  <ReferenceArea y1={70} y2={100} fill="#FEE2E2" fillOpacity={0.55} />
                  <ReferenceArea y1={0} y2={30} fill="#DCFCE7" fillOpacity={0.55} />
                  <ReferenceLine y={70} stroke="#E11D48" strokeDasharray="3 3" strokeOpacity={0.7} />
                  <ReferenceLine y={30} stroke="#16A34A" strokeDasharray="3 3" strokeOpacity={0.7} />
                  <Line
                    type="monotone"
                    dataKey="rsi_14"
                    stroke="#7C3AED"
                    strokeWidth={1.8}
                    dot={false}
                    connectNulls={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-40 flex items-center justify-center text-xs text-gray-400 italic">
              Insufficient bars to compute 14-day RSI series.
            </div>
          )}
        </div>

        {/* MACD (12, 26, 9) Chart */}
        {hasMACD && (
          <div className="p-4 rounded-2xl bg-gray-50/70 border border-gray-100 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
              <span className="font-black text-[#111318]">MACD (12, 26, 9)</span>
              <div className="flex items-center gap-3 text-gray-500 font-bold">
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-blue-600 inline-block" />
                  MACD
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-500 inline-block" />
                  Signal
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-slate-400 inline-block" />
                  Hist
                </span>
              </div>
            </div>

            <div className="h-40 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={rangedBars} margin={{ top: 4, right: 8, left: 4, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={formatShortDate}
                    tick={{ fontSize: 10, fill: '#64748B' }}
                    minTickGap={28}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    domain={['auto', 'auto']}
                    tick={{ fontSize: 10, fill: '#64748B' }}
                    width={42}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip content={<MacdTooltip />} />
                  <ReferenceLine y={0} stroke="#94A3B8" strokeDasharray="2 2" />
                  <Bar dataKey="macd_histogram" fill="#94A3B8" radius={[2, 2, 0, 0]} />
                  <Line type="monotone" dataKey="macd_line" stroke="#2563EB" strokeWidth={1.7} dot={false} connectNulls={false} />
                  <Line type="monotone" dataKey="macd_signal" stroke="#F59E0B" strokeWidth={1.5} dot={false} connectNulls={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {extraSubChartSlot && (
          <div className={hasMACD ? '' : 'md:col-span-2'}>
            {extraSubChartSlot}
          </div>
        )}
      </div>
    </div>
  );
}
