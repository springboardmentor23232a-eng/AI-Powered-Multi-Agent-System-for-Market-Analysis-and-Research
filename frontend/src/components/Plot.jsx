import { useEffect, useRef, useState } from 'react'
import { loadPlotly, purgeChart } from './plotly'
import { Skeleton } from './Skeleton'

// A Plotly chart with a fixed height (no layout shift) that loads Plotly on first use
export default function Plot({ data, layout, height = 320, label }) {
  const el = useRef(null)
  const [ready, setReady] = useState(false)
  useEffect(() => {
    let cancelled = false
    loadPlotly().then((Plotly) => {
      if (cancelled || !el.current) return
      Plotly.react(el.current, data, { ...layout, height, autosize: true }, { responsive: true, displaylogo: false, displayModeBar: false })
      setReady(true)
    })
    return () => {
      cancelled = true
    }
  }, [data, layout, height])
  useEffect(() => {
    const node = el.current
    return () => purgeChart(node)
  }, [])
  return (
    <div className="relative" style={{ height }} role="img" aria-label={label}>
      {!ready && <Skeleton className="absolute inset-0 h-full w-full rounded-xl" />}
      <div ref={el} className="w-full" />
    </div>
  )
}
