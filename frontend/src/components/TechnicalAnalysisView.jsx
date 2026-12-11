import React, { useState, useMemo } from 'react';
import createPlotlyComponent from 'react-plotly.js/factory';
import Plotly from 'plotly.js-dist-min';
import {
  TrendingUp,
  TrendingDown,
  Activity,
  Gauge,
  Zap,
  ShieldAlert,
  CheckCircle2,
  AlertTriangle,
  Sliders,
  BarChart2,
  Database,
  Clock,
} from 'lucide-react';

const Plot = createPlotlyComponent(Plotly);

const TechnicalAnalysisView = ({ report, currency = 'INR', isDark = true }) => {
  const [overlays, setOverlays] = useState({
    sma_20: true,
    sma_50: true,
    sma_200: true,
    ema_12: false,
    ema_26: false,
    bollinger: true,
  });

  const toggleOverlay = (key) => {
    setOverlays((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const symbol = currency === 'USD' ? '$' : '₹';
  const gridColor = isDark ? '#1e293b' : '#e2e8f0';
  const textColor = isDark ? '#94a3b8' : '#475569';

  const series = report?.chart_series || {};
  const dates = series.dates || [];

  const overlayTraces = useMemo(() => {
    if (!dates.length) return [];
    const traces = [
      {
        type: 'candlestick',
        x: dates,
        open: series.open,
        high: series.high,
        low: series.low,
        close: series.close,
        name: report.ticker,
        increasing: { line: { color: '#10b981' }, fillcolor: '#10b981' },
        decreasing: { line: { color: '#f43f5e' }, fillcolor: '#f43f5e' },
      },
    ];

    if (overlays.sma_20 && series.sma_20) {
      traces.push({ type: 'scatter', mode: 'lines', x: dates, y: series.sma_20, name: 'SMA 20', line: { color: '#38bdf8', width: 1.5 } });
    }
    if (overlays.sma_50 && series.sma_50) {
      traces.push({ type: 'scatter', mode: 'lines', x: dates, y: series.sma_50, name: 'SMA 50', line: { color: '#f59e0b', width: 1.8 } });
    }
    if (overlays.sma_200 && series.sma_200) {
      traces.push({ type: 'scatter', mode: 'lines', x: dates, y: series.sma_200, name: 'SMA 200', line: { color: '#a855f7', width: 2.0 } });
    }
    if (overlays.ema_12 && series.ema_12) {
      traces.push({ type: 'scatter', mode: 'lines', x: dates, y: series.ema_12, name: 'EMA 12', line: { color: '#22d3ee', width: 1.3, dash: 'dot' } });
    }
    if (overlays.ema_26 && series.ema_26) {
      traces.push({ type: 'scatter', mode: 'lines', x: dates, y: series.ema_26, name: 'EMA 26', line: { color: '#fb7185', width: 1.3, dash: 'dot' } });
    }
    if (overlays.bollinger && series.bb_upper && series.bb_lower) {
      traces.push({
        type: 'scatter',
        mode: 'lines',
        x: dates,
        y: series.bb_upper,
        name: 'BB Upper',
        line: { color: 'rgba(148, 163, 184, 0.5)', width: 1, dash: 'dash' },
      });
      traces.push({
        type: 'scatter',
        mode: 'lines',
        x: dates,
        y: series.bb_lower,
        name: 'BB Lower',
        fill: 'tonexty',
        fillcolor: 'rgba(56, 189, 248, 0.06)',
        line: { color: 'rgba(148, 163, 184, 0.5)', width: 1, dash: 'dash' },
      });
    }
    return traces;
  }, [dates, series, overlays, report?.ticker]);

  if (!report) return null;

  const ma = report.moving_averages || {};
  const mom = report.momentum || {};
  const vol = report.volatility || {};
  const bullPts = ma.bull_points ?? 0;
  const bearPts = ma.bear_points ?? 0;
  const totalPts = bullPts + bearPts || 1;
  const bullPct = Math.round((bullPts / totalPts) * 100);
  const rsiVal = mom.rsi_14 ?? 50;

  const isBullish = report.trend_summary?.toLowerCase().includes('bullish');
  const isBearish = report.trend_summary?.toLowerCase().includes('bearish');

  const histBins = series.return_histogram || [];

  return (
    <div className="space-y-6">
      {/* 1. TECHNICAL TERMINAL HEADER & SIGNAL SPECTRUM */}
      <div className={`border rounded-2xl p-6 shadow-sm space-y-4 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
        <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-5">
          <div>
            <div className="flex flex-wrap items-center gap-2.5 mb-1.5">
              <span className="text-xs font-mono font-bold uppercase tracking-wider text-sky-500 flex items-center space-x-1.5">
                <Activity className="h-4 w-4" />
                <span>Technical Analysis Desk // {report.ticker} ({report.period})</span>
              </span>
              <span className={`px-3 py-0.5 rounded-full text-xs font-mono font-bold border flex items-center space-x-1 ${
                isBullish
                  ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                  : isBearish
                  ? 'bg-rose-500/15 text-rose-400 border-rose-500/30'
                  : 'bg-amber-500/15 text-amber-400 border-amber-500/30'
              }`}>
                {isBullish ? <TrendingUp className="h-3.5 w-3.5" /> : isBearish ? <TrendingDown className="h-3.5 w-3.5" /> : <Activity className="h-3.5 w-3.5" />}
                <span>{report.trend_summary}</span>
              </span>
              {ma.crossover_status && (
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-mono font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/20 flex items-center space-x-1">
                  <Zap className="h-3 w-3" />
                  <span>{ma.crossover_status}</span>
                </span>
              )}
            </div>
            <p className={`text-xs leading-relaxed max-w-2xl ${isDark ? 'text-slate-300' : 'text-slate-600'}`}>
              {report.verdict}
            </p>
            <div className="flex flex-wrap items-center gap-3 mt-2 text-[10px] font-mono text-slate-400">
              <span className="flex items-center space-x-1 text-emerald-400">
                <Database className="h-3 w-3" />
                <span>{report.data_source}</span>
              </span>
              <span>•</span>
              <span className="flex items-center space-x-1">
                <Clock className="h-3 w-3" />
                <span>{new Date(report.timestamp).toLocaleString()}</span>
              </span>
            </div>
          </div>

          {/* Bearish <-> Bullish Signal Spectrum Meter */}
          <div className={`w-full lg:w-80 p-4 rounded-2xl border space-y-2 ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
            <div className="flex justify-between text-[11px] font-mono font-bold">
              <span className="text-rose-400">Bearish ({bearPts})</span>
              <span className="text-slate-400 uppercase">Signal Spectrum</span>
              <span className="text-emerald-400">Bullish ({bullPts})</span>
            </div>
            <div className="w-full h-3 rounded-full overflow-hidden flex bg-rose-500/40">
              <div
                className="h-full bg-gradient-to-r from-emerald-500 to-sky-500 transition-all duration-500"
                style={{ width: `${bullPct}%` }}
              />
            </div>
            <div className="text-[10px] font-mono text-slate-400 text-center">
              {bullPct}% Bullish Indicator Alignment
            </div>
          </div>
        </div>

        {/* Mandatory PDF Historical Disclaimer */}
        <div className={`px-3.5 py-2 rounded-xl border text-[11px] font-mono flex items-center space-x-2 ${
          isDark ? 'bg-slate-950/70 border-slate-800 text-slate-400' : 'bg-slate-50 border-slate-200 text-slate-500'
        }`}>
          <ShieldAlert className="h-3.5 w-3.5 text-amber-400 shrink-0" />
          <span>{report.disclaimer}</span>
        </div>
      </div>

      {/* 2. KEY TECHNICAL INDICATORS STRIP */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: 'SMA 20', val: ma.sma_20 != null ? `${symbol}${ma.sma_20}` : 'N/A', sub: 'Short-term mean', color: 'text-sky-400' },
          { label: 'SMA 50', val: ma.sma_50 != null ? `${symbol}${ma.sma_50}` : 'N/A', sub: 'Medium-term trend', color: 'text-amber-400' },
          { label: 'SMA 200', val: ma.sma_200 != null ? `${symbol}${ma.sma_200}` : 'N/A (<200d)', sub: 'Long-term baseline', color: 'text-purple-400' },
          { label: 'EMA 12 / 26', val: `${ma.ema_12 ?? '--'} / ${ma.ema_26 ?? '--'}`, sub: `EMA 50: ${ma.ema_50 ?? '--'}`, color: 'text-cyan-400' },
          { label: 'RSI (14)', val: mom.rsi_14 ?? 'N/A', sub: mom.rsi_condition || '', color: rsiVal >= 70 ? 'text-rose-400' : rsiVal <= 30 ? 'text-emerald-400' : 'text-sky-400' },
          { label: 'ANN. VOLATILITY', val: vol.historical_volatility_annualized ?? 'N/A', sub: `Daily: ${vol.daily_volatility_percent ?? 'N/A'}`, color: 'text-indigo-400' },
        ].map((card, i) => (
          <div key={i} className={`border rounded-2xl p-3.5 shadow-2xs ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
            <span className="text-[10px] font-mono uppercase text-slate-400 block">{card.label}</span>
            <span className={`text-base font-black font-mono mt-1 block truncate ${card.color}`}>{card.val}</span>
            <span className="text-[10px] font-mono text-slate-400 mt-0.5 block truncate">{card.sub}</span>
          </div>
        ))}
      </div>

      {/* 3. INTERACTIVE PLOTLY PRICE + MOVING AVERAGES + BOLLINGER BANDS CHART */}
      <div className={`border rounded-2xl p-5 shadow-sm space-y-3 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-2">
            <Sliders className="h-4 w-4 text-sky-500" />
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider">
              Interactive Price &amp; Indicator Overlay Chart ({report.ticker})
            </h3>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {[
              { key: 'sma_20', label: 'SMA 20', activeCls: 'bg-sky-500/20 text-sky-400 border-sky-500/40' },
              { key: 'sma_50', label: 'SMA 50', activeCls: 'bg-amber-500/20 text-amber-400 border-amber-500/40' },
              { key: 'sma_200', label: 'SMA 200', activeCls: 'bg-purple-500/20 text-purple-400 border-purple-500/40' },
              { key: 'ema_12', label: 'EMA 12', activeCls: 'bg-cyan-500/20 text-cyan-400 border-cyan-500/40' },
              { key: 'ema_26', label: 'EMA 26', activeCls: 'bg-rose-500/20 text-rose-400 border-rose-500/40' },
              { key: 'bollinger', label: 'Bollinger (20,2σ)', activeCls: 'bg-slate-500/20 text-slate-200 border-slate-400/40' },
            ].map((chip) => (
              <button
                key={chip.key}
                type="button"
                onClick={() => toggleOverlay(chip.key)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-mono font-bold border cursor-pointer transition ${
                  overlays[chip.key]
                    ? chip.activeCls
                    : isDark
                    ? 'bg-slate-950 text-slate-500 border-slate-800'
                    : 'bg-slate-100 text-slate-400 border-slate-200'
                }`}
              >
                {chip.label}
              </button>
            ))}
          </div>
        </div>

        {dates.length > 1 ? (
          <Plot
            data={overlayTraces}
            layout={{
              autosize: true,
              height: 360,
              margin: { l: 55, r: 20, t: 10, b: 35 },
              paper_bgcolor: 'rgba(0,0,0,0)',
              plot_bgcolor: 'rgba(0,0,0,0)',
              font: { color: textColor, family: 'monospace', size: 11 },
              legend: { orientation: 'h', y: 1.1, x: 0 },
              hovermode: 'x unified',
              xaxis: { rangeslider: { visible: false }, gridcolor: gridColor },
              yaxis: { gridcolor: gridColor, title: { text: `Price (${symbol})`, font: { size: 10 } } },
            }}
            config={{ responsive: true, displaylogo: false }}
            style={{ width: '100%', height: '360px' }}
            useResizeHandler={true}
          />
        ) : (
          <div className="p-8 text-center text-xs font-mono text-slate-400">Insufficient price series for chart overlay.</div>
        )}
      </div>

      {/* 4. MOMENTUM OSCILLATORS: RSI (14) & MACD (12, 26, 9) */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* RSI 14 Chart */}
        <div className={`border rounded-2xl p-5 shadow-sm space-y-3 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider flex items-center space-x-2">
              <Gauge className="h-4 w-4 text-sky-400" />
              <span>RSI (14) Momentum Oscillator</span>
            </h3>
            <span className="text-xs font-mono font-bold text-sky-400">{rsiVal} — {mom.rsi_condition}</span>
          </div>

          {dates.length > 1 && series.rsi_14 && (
            <Plot
              data={[
                { type: 'scatter', mode: 'lines', x: dates, y: series.rsi_14, name: 'RSI 14', line: { color: '#38bdf8', width: 2 } },
                { type: 'scatter', mode: 'lines', x: [dates[0], dates[dates.length - 1]], y: [70, 70], name: 'Overbought (70)', line: { color: '#f43f5e', width: 1.2, dash: 'dash' } },
                { type: 'scatter', mode: 'lines', x: [dates[0], dates[dates.length - 1]], y: [30, 30], name: 'Oversold (30)', line: { color: '#10b981', width: 1.2, dash: 'dash' } },
              ]}
              layout={{
                autosize: true,
                height: 230,
                margin: { l: 40, r: 15, t: 10, b: 30 },
                paper_bgcolor: 'rgba(0,0,0,0)',
                plot_bgcolor: 'rgba(0,0,0,0)',
                font: { color: textColor, family: 'monospace', size: 10 },
                showlegend: false,
                xaxis: { gridcolor: gridColor },
                yaxis: { range: [0, 100], gridcolor: gridColor },
              }}
              config={{ responsive: true, displaylogo: false }}
              style={{ width: '100%', height: '230px' }}
              useResizeHandler={true}
            />
          )}
        </div>

        {/* MACD Chart */}
        <div className={`border rounded-2xl p-5 shadow-sm space-y-3 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider flex items-center space-x-2">
              <BarChart2 className="h-4 w-4 text-emerald-400" />
              <span>MACD (12, 26, 9) Trend Convergence</span>
            </h3>
            <span className={`text-xs font-mono font-bold ${mom.macd_trend?.includes('Bullish') ? 'text-emerald-400' : 'text-rose-400'}`}>
              {mom.macd_trend} ({mom.macd_line})
            </span>
          </div>

          {dates.length > 1 && series.macd_line && (
            <Plot
              data={[
                {
                  type: 'bar',
                  x: dates,
                  y: series.macd_histogram,
                  name: 'Histogram',
                  marker: { color: (series.macd_histogram || []).map((v) => ((v ?? 0) >= 0 ? 'rgba(16,185,129,0.6)' : 'rgba(244,63,94,0.6)')) },
                },
                { type: 'scatter', mode: 'lines', x: dates, y: series.macd_line, name: 'MACD', line: { color: '#38bdf8', width: 1.8 } },
                { type: 'scatter', mode: 'lines', x: dates, y: series.macd_signal, name: 'Signal', line: { color: '#f59e0b', width: 1.5 } },
              ]}
              layout={{
                autosize: true,
                height: 230,
                margin: { l: 40, r: 15, t: 10, b: 30 },
                paper_bgcolor: 'rgba(0,0,0,0)',
                plot_bgcolor: 'rgba(0,0,0,0)',
                font: { color: textColor, family: 'monospace', size: 10 },
                legend: { orientation: 'h', y: 1.15, x: 0 },
                xaxis: { gridcolor: gridColor },
                yaxis: { gridcolor: gridColor },
              }}
              config={{ responsive: true, displaylogo: false }}
              style={{ width: '100%', height: '230px' }}
              useResizeHandler={true}
            />
          )}
        </div>
      </div>

      {/* 5. RETURN VOLATILITY HISTOGRAM + PREDEFINED TECHNICAL CONDITIONS MATRIX */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Return Distribution Histogram */}
        <div className={`border rounded-2xl p-5 shadow-sm space-y-3 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-mono font-bold uppercase tracking-wider">Daily Return Distribution &amp; Volatility</h3>
            <span className="text-[11px] font-mono text-indigo-400">
              BB Width: {vol.bollinger_bandwidth_percent != null ? `${vol.bollinger_bandwidth_percent}%` : 'N/A'}
            </span>
          </div>
          {histBins.length > 0 ? (
            <Plot
              data={[
                {
                  type: 'bar',
                  x: histBins.map((b) => b.range),
                  y: histBins.map((b) => b.count),
                  marker: { color: histBins.map((b) => (b.mid >= 0 ? '#10b981' : '#f43f5e')) },
                },
              ]}
              layout={{
                autosize: true,
                height: 230,
                margin: { l: 40, r: 15, t: 10, b: 60 },
                paper_bgcolor: 'rgba(0,0,0,0)',
                plot_bgcolor: 'rgba(0,0,0,0)',
                font: { color: textColor, family: 'monospace', size: 9 },
                xaxis: { gridcolor: gridColor, tickangle: -25 },
                yaxis: { gridcolor: gridColor, title: { text: 'Days', font: { size: 10 } } },
              }}
              config={{ responsive: true, displaylogo: false }}
              style={{ width: '100%', height: '230px' }}
              useResizeHandler={true}
            />
          ) : (
            <div className="p-6 text-center text-xs font-mono text-slate-400">Insufficient returns for distribution histogram.</div>
          )}
        </div>

        {/* Predefined Technical Conditions Matrix */}
        <div className={`border rounded-2xl p-5 shadow-sm space-y-3 ${isDark ? 'bg-slate-900 border-slate-800' : 'bg-white border-slate-200'}`}>
          <h3 className="text-xs font-mono font-bold uppercase tracking-wider">Predefined Technical Conditions Matrix</h3>
          <div className="space-y-2.5">
            {(report.condition_checks || []).map((cond, idx) => {
              const badgeCls =
                cond.status === 'BULLISH'
                  ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                  : cond.status === 'BEARISH'
                  ? 'bg-rose-500/15 text-rose-400 border-rose-500/30'
                  : 'bg-amber-500/15 text-amber-400 border-amber-500/30';
              return (
                <div key={idx} className={`p-3 rounded-xl border space-y-1 ${isDark ? 'bg-slate-950 border-slate-800' : 'bg-slate-50 border-slate-200'}`}>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono font-bold flex items-center space-x-1.5">
                      {cond.status === 'BULLISH' ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                      ) : (
                        <AlertTriangle className={`h-3.5 w-3.5 ${cond.status === 'BEARISH' ? 'text-rose-500' : 'text-amber-400'}`} />
                      )}
                      <span>{cond.rule}</span>
                    </span>
                    <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded border ${badgeCls}`}>
                      {cond.status}
                    </span>
                  </div>
                  <p className={`text-[11px] font-mono ${isDark ? 'text-slate-400' : 'text-slate-600'}`}>{cond.detail}</p>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};

export default TechnicalAnalysisView;

