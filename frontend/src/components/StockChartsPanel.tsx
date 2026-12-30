import React, { useState } from 'react';
import { BarChart3, Table } from 'lucide-react';
import type { StockHistoryResponse } from '../types';
import { PlotlyChart } from './PlotlyChart';

interface StockChartsPanelProps {
  history: StockHistoryResponse;
}

export const StockChartsPanel: React.FC<StockChartsPanelProps> = ({ history }) => {
  const [showEma, setShowEma] = useState(true);
  const [showOhlcvTable, setShowOhlcvTable] = useState(false);

  const dates = history.indicators.map((p) => p.date);
  const closes = history.indicators.map((p) => p.close);
  const sma20 = history.indicators.map((p) => p.sma_20);
  const sma50 = history.indicators.map((p) => p.sma_50);
  const ema12 = history.indicators.map((p) => p.ema_12);
  const ema26 = history.indicators.map((p) => p.ema_26);
  const rsi = history.indicators.map((p) => p.rsi_14);
  const macd = history.indicators.map((p) => p.macd);
  const macdSignal = history.indicators.map((p) => p.macd_signal);
  const macdHist = history.indicators.map((p) => p.macd_histogram);
  const volumes = history.indicators.map((p) => p.volume);

  const priceTraces: Record<string, unknown>[] = [
    {
      x: dates,
      y: closes,
      type: 'scatter',
      mode: 'lines',
      name: 'Close',
      line: { color: '#3b82f6', width: 2.2 },
    },
    {
      x: dates,
      y: sma20,
      type: 'scatter',
      mode: 'lines',
      name: 'SMA 20',
      line: { color: '#f59e0b', width: 1.5 },
    },
    {
      x: dates,
      y: sma50,
      type: 'scatter',
      mode: 'lines',
      name: 'SMA 50',
      line: { color: '#a855f7', width: 1.5 },
    },
  ];

  if (showEma) {
    priceTraces.push(
      {
        x: dates,
        y: ema12,
        type: 'scatter',
        mode: 'lines',
        name: 'EMA 12',
        line: { color: '#10b981', width: 1.2, dash: 'dot' },
      },
      {
        x: dates,
        y: ema26,
        type: 'scatter',
        mode: 'lines',
        name: 'EMA 26',
        line: { color: '#ec4899', width: 1.2, dash: 'dot' },
      }
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <BarChart3 className="w-5 h-5 text-blue-400" />
          <h3 className="text-base font-semibold text-white">
            Interactive Price & Technical Charts ({history.record_count} sessions)
          </h3>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowEma((v) => !v)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
              showEma
                ? 'bg-purple-500/20 text-purple-200 border-purple-500/40'
                : 'bg-slate-800 text-slate-300 border-slate-700'
            }`}
          >
            {showEma ? 'EMA 12/26 On' : 'EMA 12/26 Off'}
          </button>
          <button
            type="button"
            onClick={() => setShowOhlcvTable((v) => !v)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
          >
            <Table className="w-3.5 h-3.5" />
            <span>{showOhlcvTable ? 'Hide OHLCV Table' : 'Show OHLCV Table'}</span>
          </button>
        </div>
      </div>

      {/* History data quality: staleness, missing weekday sessions, validation notes */}
      {(history.validation_notes?.length ||
        history.limitations.length > 0 ||
        history.staleness ||
        history.session_gap_analysis) && (
        <div
          data-testid="history-data-quality"
          className="space-y-1.5 rounded-xl bg-[#0d1322] border border-amber-500/25 p-4"
        >
          <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-300">
            Market Data Validation &amp; Limitations
          </div>
          {history.staleness && history.staleness.status !== 'current' && (
            <div className="text-[11px] text-amber-200">
              Freshness ({history.staleness.status.replace(/_/g, ' ')}
              {history.staleness.lag_market_days != null
                ? `, lag ${history.staleness.lag_market_days} market day(s)`
                : ''}
              ): {history.staleness.note}
            </div>
          )}
          {history.session_gap_analysis &&
            (history.session_gap_analysis.missing_weekday_sessions ?? 0) > 0 && (
              <div className="text-[11px] text-amber-200">
                Missing weekday sessions:{' '}
                {history.session_gap_analysis.missing_weekday_sessions} —{' '}
                {history.session_gap_analysis.note}
              </div>
            )}
          {(history.validation_notes || []).map((note, i) => (
            <div key={`hvn-${i}`} className="text-[11px] text-slate-300">
              • {note}
            </div>
          ))}
          {history.limitations
            .filter((lim) => !(history.validation_notes || []).includes(lim))
            .map((lim, i) => (
              <div key={`hlim-${i}`} className="text-[11px] text-slate-400">
                • {lim}
              </div>
            ))}
        </div>
      )}

      {/* Price + Moving Averages */}
      <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
        <div className="text-xs font-medium text-slate-400 mb-2">
          Historical Price, SMA 20 / SMA 50 & EMA Overlays ({history.currency || 'Currency N/A'})
        </div>
        <PlotlyChart
          className="w-full h-80"
          data={priceTraces}
          layout={{ title: undefined }}
        />
      </div>

      {/* Volume & RSI Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
          <div className="text-xs font-medium text-slate-400 mb-2">Trading Volume</div>
          <PlotlyChart
            className="w-full h-64"
            data={[
              {
                x: dates,
                y: volumes,
                type: 'bar',
                name: 'Volume',
                marker: { color: '#3b82f6', opacity: 0.75 },
              },
            ]}
            layout={{ showlegend: false }}
          />
        </div>

        <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
          <div className="text-xs font-medium text-slate-400 mb-2">
            RSI (14) — Overbought (&gt;=70) / Oversold (&lt;=30)
          </div>
          <PlotlyChart
            className="w-full h-64"
            data={[
              {
                x: dates,
                y: rsi,
                type: 'scatter',
                mode: 'lines',
                name: 'RSI(14)',
                line: { color: '#a855f7', width: 2 },
              },
            ]}
            layout={{
              yaxis: { range: [0, 100], gridcolor: '#1e293b' },
              shapes: [
                {
                  type: 'line',
                  xref: 'paper',
                  x0: 0,
                  x1: 1,
                  y0: 70,
                  y1: 70,
                  line: { color: '#ef4444', width: 1, dash: 'dash' },
                },
                {
                  type: 'line',
                  xref: 'paper',
                  x0: 0,
                  x1: 1,
                  y0: 30,
                  y1: 30,
                  line: { color: '#10b981', width: 1, dash: 'dash' },
                },
              ],
            }}
          />
        </div>
      </div>

      {/* MACD */}
      <div className="bg-[#121a2d] border border-slate-800 rounded-xl p-4">
        <div className="text-xs font-medium text-slate-400 mb-2">
          MACD (12, 26, 9) Line, Signal & Histogram
        </div>
        <PlotlyChart
          className="w-full h-64"
          data={[
            {
              x: dates,
              y: macdHist,
              type: 'bar',
              name: 'Histogram',
              marker: {
                color: macdHist.map((v) => (v !== null && v !== undefined && v >= 0 ? '#10b981' : '#ef4444')),
              },
            },
            {
              x: dates,
              y: macd,
              type: 'scatter',
              mode: 'lines',
              name: 'MACD',
              line: { color: '#3b82f6', width: 1.8 },
            },
            {
              x: dates,
              y: macdSignal,
              type: 'scatter',
              mode: 'lines',
              name: 'Signal',
              line: { color: '#f59e0b', width: 1.5 },
            },
          ]}
          layout={{}}
        />
      </div>

      {/* Recent OHLCV Table */}
      {showOhlcvTable && (
        <div className="bg-[#121a2d] border border-slate-800 rounded-xl overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-800 text-xs font-semibold uppercase tracking-wider text-slate-300">
            Recent OHLCV Records (Latest 20 Sessions)
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#0d1322] text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Date</th>
                  <th className="px-4 py-2.5 text-right">Open</th>
                  <th className="px-4 py-2.5 text-right">High</th>
                  <th className="px-4 py-2.5 text-right">Low</th>
                  <th className="px-4 py-2.5 text-right">Close</th>
                  <th className="px-4 py-2.5 text-right">Volume</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                {history.ohlcv
                  .slice(-20)
                  .reverse()
                  .map((bar) => (
                    <tr key={bar.date} className="hover:bg-slate-800/30">
                      <td className="px-4 py-2 text-slate-300">{bar.date}</td>
                      <td className="px-4 py-2 text-right">{bar.open?.toFixed(2) ?? '—'}</td>
                      <td className="px-4 py-2 text-right">{bar.high?.toFixed(2) ?? '—'}</td>
                      <td className="px-4 py-2 text-right">{bar.low?.toFixed(2) ?? '—'}</td>
                      <td className="px-4 py-2 text-right text-white font-semibold">
                        {bar.close?.toFixed(2) ?? '—'}
                      </td>
                      <td className="px-4 py-2 text-right text-slate-300">
                        {bar.volume !== null && bar.volume !== undefined
                          ? bar.volume.toLocaleString()
                          : '—'}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
