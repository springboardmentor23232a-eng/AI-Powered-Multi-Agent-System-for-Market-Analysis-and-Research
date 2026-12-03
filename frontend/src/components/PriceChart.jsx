import { useEffect, useRef, useState } from 'react'
import { C, axis, baseLayout, loadPlotly, purgeChart } from './plotly'

// Candlestick + volume chart from validated OHLCV bars.
export default function PriceChart({ bars, currency, height = 420 }) {
  const el = useRef(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!el.current || !bars?.length) return
    let cancelled = false
    const x = bars.map((b) => b.date)
    const data = [
      {
        type: 'candlestick',
        x,
        open: bars.map((b) => b.open),
        high: bars.map((b) => b.high),
        low: bars.map((b) => b.low),
        close: bars.map((b) => b.close),
        name: 'Price',
        increasing: { line: { color: C.up } },
        decreasing: { line: { color: C.down } },
      },
      { type: 'bar', x, y: bars.map((b) => b.volume), name: 'Volume', marker: { color: C.volume }, yaxis: 'y2' },
    ]
    const layout = baseLayout({
      height,
      showlegend: false,
      xaxis: axis({ rangeslider: { visible: false }, type: 'date' }),
      yaxis: axis({ domain: [0.28, 1], title: { text: currency || '', font: { color: C.axis } } }),
      yaxis2: axis({ domain: [0, 0.2], showticklabels: false }),
    })
    loadPlotly().then((Plotly) => {
      if (cancelled || !el.current) return
      Plotly.react(el.current, data, layout, { responsive: true, displaylogo: false })
      setLoading(false)
    })
    return () => {
      cancelled = true
    }
  }, [bars, currency, height])

  useEffect(() => {
    const node = el.current
    return () => purgeChart(node)
  }, [])

  if (!bars?.length) return <p className="py-12 text-center text-sm text-beige-400">No price data</p>
  return (
    <div className="relative" style={{ minHeight: height }}>
      {loading && <p className="absolute inset-0 grid place-items-center text-sm text-beige-500">Loading chart…</p>}
      <div ref={el} className="w-full" />
    </div>
  )
}
