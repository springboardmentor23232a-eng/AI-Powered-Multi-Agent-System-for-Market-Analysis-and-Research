import Plotly from 'plotly.js-finance-dist-min'
import factory from 'react-plotly.js/factory'

const Plot = (factory.default || factory)(Plotly)

export default function Charts({ s }) {
  const line = (key, name, yaxis = 'y') => ({ x: s.date, y: s[key], name, type: 'scatter', mode: 'lines', yaxis, line: { width: 1.3 } })
  const show = (data, height, title) => (
    <Plot data={data} useResizeHandler style={{ width: '100%', height }} config={{ displayModeBar: false }}
      layout={{ paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: { color: '#94a3b8' }, title: { text: title, font: { size: 13 } }, margin: { l: 50, r: 10, t: 30, b: 30 }, legend: { orientation: 'h' }, xaxis: { rangeslider: { visible: false }, gridcolor: '#1e293b' }, yaxis: { gridcolor: '#1e293b' } }} />
  )
  return (
    <div className="card space-y-3">
      {show([{ x: s.date, open: s.open, high: s.high, low: s.low, close: s.close, type: 'candlestick', name: 'OHLC', increasing: { line: { color: '#10b981' } }, decreasing: { line: { color: '#f43f5e' } } },
        line('sma20', 'SMA20'), line('sma50', 'SMA50'), line('sma200', 'SMA200'), line('ema20', 'EMA20')], 420, 'Price and moving averages')}
      {show([line('rsi', 'RSI(14)')], 200, 'RSI')}
      {show([{ x: s.date, y: s.macd_hist, type: 'bar', name: 'Histogram' }, line('macd', 'MACD'), line('macd_signal', 'Signal')], 240, 'MACD')}
    </div>
  )
}
