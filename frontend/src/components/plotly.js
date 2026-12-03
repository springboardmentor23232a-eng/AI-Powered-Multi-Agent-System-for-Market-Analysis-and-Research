// Plotly is large (~4.5 MB), so it's loaded only when a chart is first shown.
let plotlyPromise = null
export const loadPlotly = () => (plotlyPromise ??= import('plotly.js-dist-min').then((m) => m.default))
export const purgeChart = (node) => node && plotlyPromise && plotlyPromise.then((P) => P.purge(node))

// Colours shared by all charts (black / orange / beige theme)
export const C = {
  bg: '#131110',
  grid: '#2f2a24',
  axis: '#8c7b60',
  text: '#e6d8bd',
  up: '#34d399',
  down: '#f43f5e',
  volume: '#443c33',
  close: '#f3ead9',
  sma20: '#fdba74',
  sma50: '#f97316',
  sma200: '#c2410c',
  ema12: '#d2bf9c',
  ema26: '#8c7b60',
  rsi: '#fb923c',
  macd: '#f97316',
  signal: '#e6d8bd',
  histUp: 'rgba(52, 211, 153, 0.55)',
  histDown: 'rgba(244, 63, 94, 0.55)',
  vol: '#fdba74',
}

export function baseLayout(extra = {}) {
  return {
    paper_bgcolor: C.bg,
    plot_bgcolor: C.bg,
    font: { family: 'Inter, system-ui, sans-serif', color: C.text, size: 11 },
    margin: { l: 56, r: 16, t: 16, b: 32 },
    hovermode: 'x unified',
    hoverlabel: { bgcolor: '#1a1714', bordercolor: '#443c33', font: { color: C.text } },
    legend: { orientation: 'h', y: 1.04, x: 0, font: { size: 11 } },
    ...extra,
  }
}

export const axis = (extra = {}) => ({
  gridcolor: C.grid,
  zerolinecolor: C.grid,
  linecolor: C.grid,
  tickfont: { color: C.axis },
  ...extra,
})
