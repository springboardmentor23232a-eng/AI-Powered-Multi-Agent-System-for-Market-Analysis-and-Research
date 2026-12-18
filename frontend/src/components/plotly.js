// Plotly is large (~4.5 MB), so it's loaded only when a chart is first shown.
let plotlyPromise = null
export const loadPlotly = () => (plotlyPromise ??= import('plotly.js-dist-min').then((m) => m.default))
export const purgeChart = (node) => node && plotlyPromise && plotlyPromise.then((P) => P.purge(node))

// Colours shared by all charts (black / white / lime theme)
export const C = {
  bg: 'rgba(0,0,0,0)', // transparent: charts sit on the glass cards
  grid: '#2a2a2a',
  axis: '#85857f',
  text: '#e0e0dc',
  up: '#34d399',
  down: '#f43f5e',
  volume: '#3d3d3d',
  close: '#f2f2f0',
  sma20: '#ECFA9E',
  sma50: '#D7F25A',
  sma200: '#8FA63A',
  ema12: '#c4c4bf',
  ema26: '#6f6f6b',
  rsi: '#E4F77E',
  macd: '#D7F25A',
  signal: '#e0e0dc',
  histUp: 'rgba(52, 211, 153, 0.55)',
  histDown: 'rgba(244, 63, 94, 0.55)',
  vol: '#ECFA9E',
  stock: '#d7f25a', // "this stock" in the risk charts (the lime accent)
}

export function baseLayout(extra = {}) {
  return {
    paper_bgcolor: C.bg,
    plot_bgcolor: C.bg,
    font: { family: 'Inter, system-ui, sans-serif', color: C.text, size: 11 },
    margin: { l: 56, r: 16, t: 16, b: 32 },
    hovermode: 'x unified',
    hoverlabel: { bgcolor: '#141414', bordercolor: '#3d3d3d', font: { color: C.text } },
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
