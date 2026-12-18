import { useEffect, useRef, useState } from 'react'
import { C, axis, baseLayout, loadPlotly, purgeChart } from './plotly'

const OVERLAYS = [
  { key: 'sma_20', label: 'SMA 20', color: C.sma20, dash: 'solid' },
  { key: 'sma_50', label: 'SMA 50', color: C.sma50, dash: 'solid' },
  { key: 'sma_200', label: 'SMA 200', color: C.sma200, dash: 'solid' },
  { key: 'ema_12', label: 'EMA 12', color: C.ema12, dash: 'dot' },
  { key: 'ema_26', label: 'EMA 26', color: C.ema26, dash: 'dot' },
]

// Four stacked panels sharing one date axis: price + moving averages, RSI, MACD, volatility.
export default function TechnicalChart({ series, currency }) {
  const el = useRef(null)
  const [loading, setLoading] = useState(true)
  const [shown, setShown] = useState({ sma_20: false, sma_50: true, sma_200: true, ema_12: false, ema_26: false })

  useEffect(() => {
    if (!el.current || !series?.length) return
    let cancelled = false
    const x = series.map((p) => p.date)
    const col = (k) => series.map((p) => p[k])
    const hasOhlc = series.every((p) => p.open != null && p.high != null && p.low != null)

    const data = [
      hasOhlc
        ? {
            type: 'candlestick', x, open: col('open'), high: col('high'), low: col('low'), close: col('close'),
            name: 'Price', increasing: { line: { color: C.up } }, decreasing: { line: { color: C.down } },
            showlegend: false,
          }
        : { type: 'scatter', mode: 'lines', x, y: col('close'), name: 'Close', line: { color: C.close, width: 1.5 } },
      ...OVERLAYS.filter((o) => shown[o.key]).map((o) => ({
        type: 'scatter', mode: 'lines', x, y: col(o.key), name: o.label,
        line: { color: o.color, width: 1.4, dash: o.dash },
      })),
      { type: 'scatter', mode: 'lines', x, y: col('rsi_14'), name: 'RSI 14', yaxis: 'y2', line: { color: C.rsi, width: 1.3 }, showlegend: false },
      {
        type: 'bar', x, y: col('macd_hist'), name: 'MACD hist', yaxis: 'y3', showlegend: false,
        marker: { color: series.map((p) => ((p.macd_hist ?? 0) >= 0 ? C.histUp : C.histDown)) },
      },
      { type: 'scatter', mode: 'lines', x, y: col('macd'), name: 'MACD', yaxis: 'y3', line: { color: C.macd, width: 1.3 }, showlegend: false },
      { type: 'scatter', mode: 'lines', x, y: col('macd_signal'), name: 'Signal', yaxis: 'y3', line: { color: C.signal, width: 1, dash: 'dot' }, showlegend: false },
      {
        type: 'scatter', mode: 'lines', x, y: series.map((p) => (p.volatility_20d == null ? null : p.volatility_20d * 100)),
        name: 'Volatility 20d', yaxis: 'y4', line: { color: C.vol, width: 1.3 }, fill: 'tozeroy',
        fillcolor: 'rgba(253, 186, 116, 0.08)', showlegend: false,
      },
    ]

    const band = (y0, y1) => ({ type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y2', y0, y1: y0, line: { color: y1, width: 1, dash: 'dash' } })
    const panelLabel = (text, y) => ({
      text, xref: 'paper', yref: 'paper', x: 0, y, xanchor: 'left', yanchor: 'bottom', showarrow: false,
      font: { size: 10, color: C.axis },
    })

    const layout = baseLayout({
      height: 760,
      margin: { l: 56, r: 16, t: 34, b: 32 },
      xaxis: axis({ rangeslider: { visible: false }, type: 'date', anchor: 'y4' }),
      yaxis: axis({ domain: [0.5, 1], title: { text: currency || '', font: { color: C.axis } } }),
      yaxis2: axis({ domain: [0.35, 0.46], range: [0, 100], tickvals: [30, 50, 70] }),
      yaxis3: axis({ domain: [0.18, 0.31] }),
      yaxis4: axis({ domain: [0, 0.14], ticksuffix: '%' }),
      shapes: [band(70, '#f43f5e'), band(30, '#34d399')],
      annotations: [
        panelLabel('RSI (14) · 70 overbought / 30 oversold', 0.46),
        panelLabel('MACD (12, 26, 9) · line, signal, histogram', 0.31),
        panelLabel('Volatility · 20-day, annualised', 0.14),
      ],
    })

    loadPlotly().then((Plotly) => {
      if (cancelled || !el.current) return
      Plotly.react(el.current, data, layout, { responsive: true, displaylogo: false })
      setLoading(false)
    })
    return () => {
      cancelled = true
    }
  }, [series, currency, shown])

  useEffect(() => {
    const node = el.current
    return () => purgeChart(node)
  }, [])

  if (!series?.length) return <p className="py-12 text-center text-sm text-beige-400">No price data</p>
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-1.5">
        {OVERLAYS.map((o) => (
          <button
            key={o.key}
            onClick={() => setShown((s) => ({ ...s, [o.key]: !s[o.key] }))}
            className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition ${
              shown[o.key] ? 'border-orange-500/50 bg-orange-500/10 text-beige-100' : 'border-white/10 text-beige-500 hover:text-beige-300'
            }`}
          >
            <span className="h-0.5 w-3 rounded" style={{ background: o.color }} />
            {o.label}
          </button>
        ))}
      </div>
      <div className="relative min-h-[760px]">
        {loading && <p className="absolute inset-0 grid place-items-center text-sm text-beige-500">Loading chart…</p>}
        <div ref={el} className="w-full" />
      </div>
    </div>
  )
}
