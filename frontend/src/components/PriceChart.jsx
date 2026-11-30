import { useEffect, useRef, useState } from 'react'

// Plotly is large (~4.5 MB), so it's loaded only when a chart is first shown.
let plotlyPromise = null
const loadPlotly = () => (plotlyPromise ??= import('plotly.js-dist-min').then((m) => m.default))

// Candlestick + volume chart from validated OHLCV bars.
export default function PriceChart({ bars, title, currency }) {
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
        increasing: { line: { color: '#059669' } },
        decreasing: { line: { color: '#e11d48' } },
        yaxis: 'y',
      },
      {
        type: 'bar',
        x,
        y: bars.map((b) => b.volume),
        name: 'Volume',
        marker: { color: '#cbd5e1' },
        yaxis: 'y2',
      },
    ]
    const layout = {
      title: title ? { text: title, font: { size: 14 } } : undefined,
      height: 420,
      margin: { l: 50, r: 20, t: title ? 40 : 10, b: 30 },
      showlegend: false,
      xaxis: { rangeslider: { visible: false }, type: 'date' },
      yaxis: { domain: [0.28, 1], title: { text: currency || '' }, gridcolor: '#f1f5f9' },
      yaxis2: { domain: [0, 0.2], showticklabels: false, gridcolor: '#f1f5f9' },
      paper_bgcolor: 'white',
      plot_bgcolor: 'white',
      font: { family: 'Inter, system-ui, sans-serif', color: '#334155' },
    }
    loadPlotly().then((Plotly) => {
      if (cancelled || !el.current) return
      Plotly.react(el.current, data, layout, { responsive: true, displaylogo: false })
      setLoading(false)
    })
    return () => {
      cancelled = true
    }
  }, [bars, title, currency])

  useEffect(() => {
    const node = el.current
    return () => {
      if (node && plotlyPromise) plotlyPromise.then((Plotly) => Plotly.purge(node))
    }
  }, [])

  if (!bars?.length) return <p className="py-12 text-center text-sm text-slate-500">No price data</p>
  return (
    <div className="relative min-h-[420px]">
      {loading && <p className="absolute inset-0 grid place-items-center text-sm text-slate-400">Loading chart…</p>}
      <div ref={el} className="w-full" />
    </div>
  )
}
