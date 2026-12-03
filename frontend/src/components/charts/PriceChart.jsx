import { useMemo } from 'react'

import Plot from './Plot'

// Candlestick price chart with volume bars underneath.
// `overlays` are extra line series on the price panel, e.g. moving averages (Module 4).
export default function PriceChart({ bars, overlays = [], currency, height = 420 }) {
  const data = useMemo(() => {
    const dates = bars.map((b) => b.date)
    const rising = bars.map((b) => (b.close >= b.open ? 'rgba(16,185,129,0.45)' : 'rgba(239,68,68,0.45)'))
    return [
      {
        type: 'candlestick',
        name: 'Price',
        x: dates,
        open: bars.map((b) => b.open),
        high: bars.map((b) => b.high),
        low: bars.map((b) => b.low),
        close: bars.map((b) => b.close),
        increasing: { line: { color: '#059669' } },
        decreasing: { line: { color: '#dc2626' } },
        yaxis: 'y',
      },
      ...overlays.map((o) => ({
        type: 'scatter',
        mode: 'lines',
        name: o.name,
        x: o.dates,
        y: o.values,
        line: { width: 1.5, color: o.color },
        yaxis: 'y',
      })),
      { type: 'bar', name: 'Volume', x: dates, y: bars.map((b) => b.volume), marker: { color: rising }, yaxis: 'y2' },
    ]
  }, [bars, overlays])

  const layout = useMemo(
    () => ({
      xaxis: { rangeslider: { visible: false }, type: 'date' },
      yaxis: { domain: [0.25, 1], title: { text: currency } },
      yaxis2: { domain: [0, 0.2], showticklabels: false },
      showlegend: overlays.length > 0,
    }),
    [currency, overlays.length],
  )

  return <Plot data={data} layout={layout} height={height} label="Price chart with volume" />
}
