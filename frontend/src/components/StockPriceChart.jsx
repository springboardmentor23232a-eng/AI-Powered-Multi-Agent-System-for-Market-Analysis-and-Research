import React, { useState, useMemo } from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js-dist-min';
import { BarChart2, Activity, CandlestickChart, TrendingUp } from 'lucide-react';

const Plot = createPlotlyComponent(Plotly);

const StockPriceChart = ({ candles = [], ticker, currency = 'INR', isDark = true, period = '1 Year' }) => {
  const [chartType, setChartType] = useState('candlestick'); // 'candlestick' | 'line'

  const chartData = useMemo(() => {
    if (!candles || candles.length < 2) return null;

    const dates = candles.map((c) => c.date);
    const opens = candles.map((c) => c.open);
    const highs = candles.map((c) => c.high);
    const lows = candles.map((c) => c.low);
    const closes = candles.map((c) => c.close);
    const volumes = candles.map((c) => c.volume || 0);
    const volumeColors = candles.map((c) =>
      c.close >= c.open ? 'rgba(16, 185, 129, 0.65)' : 'rgba(244, 63, 94, 0.65)'
    );

    const minPrice = Math.min(...lows);
    const maxPrice = Math.max(...highs);
    const pad = (maxPrice - minPrice) * 0.06 || maxPrice * 0.02 || 1;
    const isUp = closes[closes.length - 1] >= closes[0];
    const lineColor = isUp ? '#10b981' : '#f43f5e';
    const currSym = currency === 'USD' ? '$' : '₹';

    const priceTrace =
      chartType === 'candlestick'
        ? {
            type: 'candlestick',
            x: dates,
            open: opens,
            high: highs,
            low: lows,
            close: closes,
            name: ticker,
            increasing: { line: { color: '#10b981', width: 1.3 }, fillcolor: '#10b981' },
            decreasing: { line: { color: '#f43f5e', width: 1.3 }, fillcolor: '#f43f5e' },
            yaxis: 'y2',
          }
        : {
            type: 'scatter',
            mode: 'lines',
            x: dates,
            y: closes,
            name: `${ticker} Close`,
            line: { color: lineColor, width: 2.4 },
            hovertemplate: `<b>${ticker}</b>: ${currSym}%{y:,.2f}<extra></extra>`,
            yaxis: 'y2',
          };

    const volumeTrace = {
      type: 'bar',
      x: dates,
      y: volumes,
      name: 'Volume',
      marker: { color: volumeColors },
      hovertemplate: '<b>Volume</b>: %{y:,.0f}<extra></extra>',
      yaxis: 'y',
    };

    return {
      traces: [priceTrace, volumeTrace],
      minPrice,
      maxPrice,
      yRange: [Math.max(0, minPrice - pad), maxPrice + pad],
    };
  }, [candles, ticker, chartType, currency]);

  if (!chartData) {
    return (
      <div className={`p-8 rounded-2xl border text-center font-mono text-xs ${
        isDark ? 'bg-slate-900 border-slate-800 text-slate-500' : 'bg-white border-slate-200 text-slate-400'
      }`}>
        <Activity className="h-6 w-6 animate-spin mx-auto mb-2 text-sky-500" />
        <span>Loading live Plotly OHLCV chart & volume histogram for {ticker}...</span>
      </div>
    );
  }

  const symbol = currency === 'USD' ? '$' : '₹';
  const gridColor = isDark ? '#1e293b' : '#e2e8f0';
  const textColor = isDark ? '#94a3b8' : '#475569';

  return (
    <div className={`p-4 sm:p-5 rounded-2xl border shadow-sm transition-colors ${
      isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'
    }`}>
      {/* Chart Header & Mode Switch */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex items-center space-x-2">
          <BarChart2 className="h-4 w-4 text-sky-500" />
          <h3 className={`text-xs font-mono font-bold uppercase tracking-wider ${isDark ? 'text-white' : 'text-slate-900'}`}>
            INTERACTIVE PLOTLY OHLCV & VOLUME HISTOGRAM // {ticker}
          </h3>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-sky-500/10 text-sky-400 border border-sky-500/20">
            {period}
          </span>
        </div>

        <div className="flex items-center space-x-3">
          <div className="flex items-center space-x-3 text-xs font-mono mr-2">
            <span className="text-emerald-500">High: {symbol}{chartData.maxPrice.toFixed(2)}</span>
            <span className="text-rose-500">Low: {symbol}{chartData.minPrice.toFixed(2)}</span>
          </div>

          <div className={`inline-flex rounded-lg p-0.5 border ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-100 border-slate-200'}`}>
            <button
              type="button"
              onClick={() => setChartType('candlestick')}
              className={`px-2.5 py-1 rounded-md text-[11px] font-mono font-semibold flex items-center space-x-1 cursor-pointer transition ${
                chartType === 'candlestick'
                  ? 'bg-sky-600 text-white'
                  : isDark
                  ? 'text-slate-400 hover:text-white'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <CandlestickChart className="h-3 w-3" />
              <span>Candlestick</span>
            </button>
            <button
              type="button"
              onClick={() => setChartType('line')}
              className={`px-2.5 py-1 rounded-md text-[11px] font-mono font-semibold flex items-center space-x-1 cursor-pointer transition ${
                chartType === 'line'
                  ? 'bg-sky-600 text-white'
                  : isDark
                  ? 'text-slate-400 hover:text-white'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <TrendingUp className="h-3 w-3" />
              <span>Line</span>
            </button>
          </div>
        </div>
      </div>

      {/* Plotly Interactive Canvas */}
      <div className="w-full">
        <Plot
          data={chartData.traces}
          layout={{
            autosize: true,
            height: 430,
            margin: { l: 62, r: 22, t: 14, b: 36 },
            paper_bgcolor: 'rgba(0,0,0,0)',
            plot_bgcolor: 'rgba(0,0,0,0)',
            font: { color: textColor, family: 'ui-monospace, SFMono-Regular, Menlo, monospace', size: 11 },
            showlegend: false,
            bargap: 0.25,
            hovermode: 'x unified',
            hoverlabel: {
              bgcolor: isDark ? '#0f172a' : '#ffffff',
              bordercolor: isDark ? '#38bdf8' : '#0284c7',
              font: {
                color: isDark ? '#f8fafc' : '#0f172a',
                family: 'ui-monospace, SFMono-Regular, Menlo, monospace',
                size: 12,
              },
            },
            xaxis: {
              type: 'date',
              rangeslider: { visible: false },
              rangebreaks: [{ bounds: ['sat', 'mon'] }],
              gridcolor: gridColor,
              zeroline: false,
              tickfont: { color: textColor, size: 10 },
            },
            yaxis: {
              domain: [0, 0.22],
              title: { text: 'Vol', font: { size: 10, color: textColor } },
              tickformat: '.2s',
              gridcolor: gridColor,
              zeroline: false,
              tickfont: { color: textColor, size: 10 },
            },
            yaxis2: {
              domain: [0.28, 1],
              title: { text: `Price (${symbol})`, font: { size: 10, color: textColor } },
              range: chartData.yRange,
              gridcolor: gridColor,
              zeroline: false,
              tickfont: { color: textColor, size: 10 },
            },
          }}
          config={{
            responsive: true,
            displaylogo: false,
            modeBarButtonsToRemove: ['lasso2d', 'select2d'],
          }}
          style={{ width: '100%', height: '430px' }}
          useResizeHandler={true}
        />
      </div>
    </div>
  );
};

export default StockPriceChart;
