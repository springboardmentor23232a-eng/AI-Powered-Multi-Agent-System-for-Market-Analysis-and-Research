import { useEffect, useRef, useState } from 'react'

// Thin React wrapper around Plotly. The Plotly bundle is large, so it is loaded
// only when the first chart is shown (Vite puts it in its own file).
let plotlyPromise
function loadPlotly() {
  plotlyPromise ??= import('plotly.js-finance-dist-min').then((module) => module.default ?? module)
  return plotlyPromise
}

const BASE_LAYOUT = {
  margin: { l: 50, r: 20, t: 10, b: 30 },
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: 'rgba(0,0,0,0)',
  font: { family: 'Inter, system-ui, sans-serif', size: 12, color: '#334155' },
  legend: { orientation: 'h', y: 1.08, x: 0 },
  hovermode: 'x unified',
}

const CONFIG = { responsive: true, displaylogo: false, modeBarButtonsToRemove: ['lasso2d', 'select2d'] }

export default function Plot({ data, layout, height = 380, label }) {
  const containerRef = useRef(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    const element = containerRef.current
    loadPlotly()
      .then((Plotly) => {
        if (cancelled || !element) return
        return Plotly.react(element, data, { ...BASE_LAYOUT, height, ...layout }, CONFIG)
      })
      .catch(() => !cancelled && setFailed(true))
    return () => {
      cancelled = true
    }
  }, [data, layout, height])

  // Free Plotly's resources when the chart leaves the page.
  useEffect(() => {
    const element = containerRef.current
    return () => {
      if (plotlyPromise && element) plotlyPromise.then((Plotly) => Plotly.purge(element)).catch(() => {})
    }
  }, [])

  if (failed) return <p className="text-sm text-red-600">The chart could not be loaded.</p>
  return <div ref={containerRef} role="img" aria-label={label} style={{ minHeight: height }} />
}
