import { useEffect, useRef, useState } from 'react'
import { trendColor } from './Badges'
import { C, axis, baseLayout, loadPlotly, purgeChart } from './plotly'

// One line per stock, rebased to 100 at the start of the period, labelled with the trend model's verdict
export const LINE_COLORS = ['#D7F25A', '#FFFFFF', '#8FA63A', '#9a9a95', '#ECFA9E', '#6f6f6b']

export default function CompareChart({ stocks, height = 460 }) {
  const el = useRef(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const ok = (stocks || []).filter((s) => s.status === 'ok')
    if (!el.current || !ok.length) return
    let cancelled = false
    const data = ok.map((s, i) => ({
      type: 'scatter',
      mode: 'lines',
      x: s.series.map((p) => p.date),
      y: s.series.map((p) => p.rebased),
      customdata: s.series.map((p) => p.close),
      name: `${s.ticker} · ${s.ml_trend?.display ?? 'n/a'}`,
      line: { color: LINE_COLORS[i % LINE_COLORS.length], width: 2.2 },
      hovertemplate: `<b>${s.ticker}</b> %{y:.1f} (close %{customdata:,.2f})<extra></extra>`,
    }))
    // Trend tag at the end of each line
    const annotations = ok.map((s, i) => {
      const last = s.series.at(-1)
      const label = s.ml_trend?.label
      return {
        x: last.date, y: last.rebased, xanchor: 'left', yanchor: 'middle', showarrow: false, xshift: 6,
        text: `<b>${s.ticker}</b> ${label === 'rising' ? '▲' : label === 'dropping' ? '▼' : '■'}`,
        font: { size: 11, color: trendColor[label] || LINE_COLORS[i % LINE_COLORS.length] },
      }
    })
    const layout = baseLayout({
      height,
      margin: { l: 50, r: 90, t: 30, b: 36 },
      xaxis: axis({ type: 'date' }),
      yaxis: axis({ title: { text: 'Rebased to 100', font: { color: C.axis } } }),
      shapes: [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 100, y1: 100, line: { color: '#6f6f6b', width: 1, dash: 'dot' } }],
      annotations,
    })
    loadPlotly().then((Plotly) => {
      if (cancelled || !el.current) return
      Plotly.react(el.current, data, layout, { responsive: true, displaylogo: false })
      setLoading(false)
    })
    return () => {
      cancelled = true
    }
  }, [stocks, height])

  useEffect(() => {
    const node = el.current
    return () => purgeChart(node)
  }, [])

  return (
    <div className="relative" style={{ minHeight: height }}>
      {loading && <p className="absolute inset-0 grid place-items-center text-sm text-beige-500">Loading chart…</p>}
      <div ref={el} className="w-full" />
    </div>
  )
}
