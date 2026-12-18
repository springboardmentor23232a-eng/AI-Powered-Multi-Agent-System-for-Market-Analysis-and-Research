import { useMemo, useState } from 'react'
import Plot from './Plot'
import { C, axis, baseLayout } from './plotly'
import { sentimentColor } from './Badge'

// ---------- Candlestick + volume, with SMA / EMA overlays the user can toggle ----------
const OVERLAYS = [
  ['sma_20', 'SMA 20', C.sma20],
  ['sma_50', 'SMA 50', C.sma50],
  ['sma_200', 'SMA 200', C.sma200],
  ['ema_12', 'EMA 12', C.ema12],
  ['ema_26', 'EMA 26', C.ema26],
]

export function CandleChart({ series, currency, height = 440 }) {
  const [on, setOn] = useState({ sma_20: true, sma_50: true })
  const hasOhlc = series.some((p) => p.open != null && p.high != null && p.low != null)
  const { data, layout } = useMemo(() => {
    const x = series.map((p) => p.date)
    const price = hasOhlc
      ? { type: 'candlestick', x, open: series.map((p) => p.open), high: series.map((p) => p.high), low: series.map((p) => p.low), close: series.map((p) => p.close), name: 'Price', increasing: { line: { color: C.up, width: 1 }, fillcolor: C.up }, decreasing: { line: { color: C.down, width: 1 }, fillcolor: C.down } }
      : { type: 'scatter', mode: 'lines', x, y: series.map((p) => p.close), name: 'Close', line: { color: C.close, width: 1.6 } }
    const lines = OVERLAYS.filter(([k]) => on[k]).map(([k, name, color]) => ({ type: 'scatter', mode: 'lines', x, y: series.map((p) => p[k]), name, line: { color, width: 1.3 }, hovertemplate: `${name} %{y:.2f}<extra></extra>` }))
    const up = series.map((p, i) => (i && p.close >= series[i - 1].close ? 'rgba(52,211,153,0.35)' : 'rgba(244,63,94,0.35)'))
    const vol = { type: 'bar', x, y: series.map((p) => p.volume), name: 'Volume', marker: { color: up }, yaxis: 'y2', hovertemplate: 'Vol %{y:,.0f}<extra></extra>' }
    return {
      data: [price, ...lines, vol],
      layout: baseLayout({
        showlegend: false,
        margin: { l: 56, r: 12, t: 8, b: 28 },
        xaxis: axis({ rangeslider: { visible: false }, type: 'date' }),
        yaxis: axis({ domain: [0.26, 1], title: { text: currency || '', font: { color: C.axis } } }),
        yaxis2: axis({ domain: [0, 0.2], showticklabels: false, showgrid: false }),
      }),
    }
  }, [series, currency, on, hasOhlc])
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-1.5" role="group" aria-label="Chart overlays">
        {OVERLAYS.map(([k, name, color]) => (
          <button
            key={k}
            onClick={() => setOn((o) => ({ ...o, [k]: !o[k] }))}
            aria-pressed={!!on[k]}
            className={`tnum flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs ring-1 transition-colors ${on[k] ? 'bg-white/[0.06] text-beige-50 ring-white/15' : 'text-beige-500 ring-white/[0.06] hover:text-beige-200'}`}
          >
            <span className="h-0.5 w-3 rounded" style={{ background: on[k] ? color : '#3d3d3d' }} />
            {name}
          </button>
        ))}
        {!hasOhlc && <span className="text-xs text-beige-500">Open/high/low not in this data, so the close is drawn as a line.</span>}
      </div>
      <Plot data={data} layout={layout} height={height} label="Price chart with volume" />
    </div>
  )
}

// ---------- RSI gauge with the 30 / 70 bands ----------
export function RsiGauge({ value, height = 200 }) {
  const { data, layout } = useMemo(() => ({
    data: [{
      type: 'indicator', mode: 'gauge+number', value: value ?? 0,
      number: { font: { size: 30, color: C.text }, valueformat: '.1f' },
      gauge: {
        axis: { range: [0, 100], tickvals: [0, 30, 50, 70, 100], tickcolor: C.axis, tickfont: { color: C.axis, size: 10 } },
        bar: { color: C.rsi, thickness: 0.28 },
        bgcolor: 'rgba(255,255,255,0.03)', borderwidth: 0,
        steps: [
          { range: [0, 30], color: 'rgba(52,211,153,0.18)' },
          { range: [30, 70], color: 'rgba(255,255,255,0.04)' },
          { range: [70, 100], color: 'rgba(244,63,94,0.18)' },
        ],
      },
    }],
    layout: baseLayout({ margin: { l: 24, r: 24, t: 16, b: 4 } }),
  }), [value])
  if (value == null) return <p className="grid place-items-center text-sm text-beige-500" style={{ height }}>RSI not available (needs 14+ trading days)</p>
  return (
    <div>
      <Plot data={data} layout={layout} height={height} label={`RSI 14 is ${value.toFixed(1)}`} />
      <p className="text-center text-xs text-beige-400">
        {value < 30 ? 'Below 30: oversold zone' : value > 70 ? 'Above 70: overbought zone' : 'Between 30 and 70: neutral zone'}
      </p>
    </div>
  )
}

// ---------- Fundamentals radar: five scores, 0-100, each from one real ratio ----------
const clamp = (v) => Math.max(0, Math.min(100, v))
const scale = (v, lo, hi) => (v == null ? null : clamp(((v - lo) / (hi - lo)) * 100))
const avg = (xs) => { const v = xs.filter((x) => x != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null }
const p = (v) => (v == null ? 'n/a' : `${(v * 100).toFixed(1)}%`)

export function radarScores(m) {
  const y = m?.years?.at(-1) || {}
  const g = m?.growth || {}
  const growthRatio = g.revenue_cagr ?? g.revenue_growth_latest
  const stab = m?.stability_model
  return [
    { axis: 'Growth', score: scale(growthRatio, -0.1, 0.2), raw: `revenue ${g.revenue_cagr != null ? 'CAGR' : 'growth'} ${p(growthRatio)}`, rule: '-10% a year = 0, +20% a year = 100' },
    { axis: 'Profitability', score: avg([scale(y.net_margin, 0, 0.25), scale(y.roe, 0, 0.3)]), raw: `net margin ${p(y.net_margin)}, ROE ${p(y.roe)}`, rule: 'average of net margin (0-25%) and ROE (0-30%)' },
    { axis: 'Leverage', score: y.debt_to_equity == null ? null : clamp(100 - (y.debt_to_equity / 2) * 100), raw: `debt/equity ${y.debt_to_equity == null ? 'n/a' : y.debt_to_equity.toFixed(2)}`, rule: 'debt/equity 0 = 100, 2.0 or more = 0 (higher score = less debt)' },
    { axis: 'Liquidity', score: scale(y.current_ratio, 0.5, 2.5), raw: `current ratio ${y.current_ratio == null ? 'n/a' : y.current_ratio.toFixed(2)}`, rule: 'current ratio 0.5 = 0, 2.5 = 100' },
    { axis: 'Stability', score: stab?.available && stab.risk_probability != null ? clamp((1 - stab.risk_probability) * 100) : null, raw: stab?.available ? `distress risk ${Math.round(stab.risk_probability * 100)}%` : 'stability model n/a', rule: '100 minus the stability model’s distress-risk %' },
  ]
}

export function FundamentalsRadar({ metrics, height = 300 }) {
  const rows = useMemo(() => radarScores(metrics), [metrics])
  const { data, layout } = useMemo(() => {
    const theta = [...rows.map((r) => r.axis), rows[0].axis]
    const r = [...rows.map((x) => x.score), rows[0].score]
    return {
      data: [{
        type: 'scatterpolar', r, theta, fill: 'toself', connectgaps: false, name: metrics?.ticker,
        fillcolor: 'rgba(215,242,90,0.14)', line: { color: C.sma50, width: 1.8 }, marker: { size: 5, color: C.sma50 },
        hovertemplate: '%{theta}: %{r:.0f}/100<extra></extra>',
      }],
      layout: baseLayout({
        margin: { l: 44, r: 44, t: 20, b: 20 }, showlegend: false, hovermode: 'closest',
        polar: {
          bgcolor: 'rgba(0,0,0,0)',
          radialaxis: { range: [0, 100], tickvals: [25, 50, 75, 100], showticklabels: false, gridcolor: C.grid, linecolor: C.grid },
          angularaxis: { gridcolor: C.grid, linecolor: C.grid, tickfont: { color: C.text, size: 11 } },
        },
      }),
    }
  }, [rows, metrics])
  const known = rows.filter((r) => r.score != null).length
  return (
    <div>
      {known >= 3 ? <Plot data={data} layout={layout} height={height} label="Fundamentals radar" /> : (
        <p className="grid place-items-center text-center text-sm text-beige-500" style={{ height }}>Only {known} of 5 scores have data, too few for a radar chart. The values are listed below.</p>
      )}
      <ul className="mt-2 grid gap-1.5 text-xs sm:grid-cols-2">
        {rows.map((r) => (
          <li key={r.axis} className="flex items-baseline justify-between gap-2 rounded-lg bg-white/[0.02] px-2.5 py-1.5" title={`How the score is made: ${r.rule}. Clamped to 0-100.`}>
            <span className="text-beige-300">{r.axis} <span className="text-beige-500">· {r.raw}</span></span>
            <span className="tnum font-semibold text-beige-50">{r.score == null ? 'n/a' : Math.round(r.score)}</span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-[11px] text-beige-500">Scores are a simple 0-100 rescaling of the latest reported ratios (hover a row for its rule). They are a visual aid, not a rating; n/a means the ratio is missing and is not drawn as zero.</p>
    </div>
  )
}

// ---------- News sentiment donut ----------
export function SentimentDonut({ overall, height = 220 }) {
  const { data, layout } = useMemo(() => ({
    data: [{
      type: 'pie', hole: 0.68, sort: false, direction: 'clockwise', textinfo: 'none',
      labels: ['Positive', 'Neutral', 'Negative'], values: [overall.positive, overall.neutral, overall.negative],
      marker: { colors: [sentimentColor.positive, '#6f6f6b', sentimentColor.negative], line: { color: '#0a0a0a', width: 2 } },
      hovertemplate: '%{label}: %{value} headline(s)<extra></extra>',
    }],
    layout: baseLayout({
      margin: { l: 8, r: 8, t: 8, b: 8 }, showlegend: false, hovermode: 'closest',
      annotations: [{ text: `<b>${overall.total}</b><br><span style="font-size:10px;color:#9a9a95">headlines</span>`, showarrow: false, font: { size: 20, color: C.text } }],
    }),
  }), [overall])
  if (!overall?.total) return <p className="grid place-items-center text-sm text-beige-500" style={{ height }}>No relevant headlines to count</p>
  return (
    <div>
      <Plot data={data} layout={layout} height={height} label={`${overall.positive} positive, ${overall.neutral} neutral, ${overall.negative} negative headlines`} />
      <div className="tnum mt-1 flex justify-center gap-4 text-xs text-beige-300">
        <span><span className="mr-1 inline-block h-2 w-2 rounded-full" style={{ background: sentimentColor.positive }} />{overall.positive} positive</span>
        <span><span className="mr-1 inline-block h-2 w-2 rounded-full bg-beige-500" />{overall.neutral} neutral</span>
        <span><span className="mr-1 inline-block h-2 w-2 rounded-full" style={{ background: sentimentColor.negative }} />{overall.negative} negative</span>
      </div>
    </div>
  )
}

// ---------- Risk meter: the Risk agent's points on its own level bands ----------
export function RiskMeter({ assessment, height = 210 }) {
  const { data, layout } = useMemo(() => {
    const max = assessment.max_points
    const bands = [[0, 3, 'rgba(52,211,153,0.22)'], [3, 6, 'rgba(252,211,77,0.16)'], [6, 9, 'rgba(252,211,77,0.28)'], [9, max, 'rgba(244,63,94,0.24)']].filter(([a]) => a < max)
    return {
      data: [{
        type: 'indicator', mode: 'gauge+number', value: assessment.total_points,
        number: { suffix: ` / ${max}`, font: { size: 26, color: C.text } },
        gauge: {
          axis: { range: [0, max], tickcolor: C.axis, tickfont: { color: C.axis, size: 10 } },
          bar: { color: '#f2f2f0', thickness: 0.22 }, bgcolor: 'rgba(255,255,255,0.03)', borderwidth: 0,
          steps: bands.map(([a, b, color]) => ({ range: [a, Math.min(b, max)], color })),
        },
      }],
      layout: baseLayout({ margin: { l: 24, r: 24, t: 16, b: 4 } }),
    }
  }, [assessment])
  return (
    <div>
      <Plot data={data} layout={layout} height={height} label={`Risk points ${assessment.total_points} of ${assessment.max_points}: ${assessment.level}`} />
      <p className="text-center text-xs text-beige-400">{assessment.level_table.join(' · ')}</p>
    </div>
  )
}

// ---------- Scenario fan: recent closes, then the bear / base / bull range from the risk agent ----------
function addTradingDays(iso, n) {
  const d = new Date(`${iso}T00:00:00Z`)
  let left = n
  while (left > 0) {
    d.setUTCDate(d.getUTCDate() + 1)
    const w = d.getUTCDay()
    if (w !== 0 && w !== 6) left--
  }
  return d.toISOString().slice(0, 10)
}

export function ScenarioFan({ scenarios, series, height = 320 }) {
  const { data, layout } = useMemo(() => {
    const hist = (series || []).slice(-90)
    const bands = [...scenarios.bands].sort((a, b) => a.trading_days - b.trading_days)
    const start = scenarios.last_date
    const x0 = [start, ...bands.map((b) => addTradingDays(start, b.trading_days))]
    const s0 = scenarios.last_close
    const bull = [s0, ...bands.map((b) => b.bull_price)]
    const bear = [s0, ...bands.map((b) => b.bear_price)]
    const base = [s0, ...bands.map((b) => b.base_price)]
    return {
      data: [
        { type: 'scatter', mode: 'lines', x: hist.map((p) => p.date), y: hist.map((p) => p.close), name: 'Close', line: { color: C.close, width: 1.5 } },
        { type: 'scatter', mode: 'lines', x: x0, y: bull, name: 'Bull (90th pct)', line: { color: C.up, width: 1, dash: 'dot' } },
        { type: 'scatter', mode: 'lines', x: x0, y: bear, name: 'Bear (10th pct)', line: { color: C.down, width: 1, dash: 'dot' }, fill: 'tonexty', fillcolor: 'rgba(215,242,90,0.08)' },
        { type: 'scatter', mode: 'lines+markers', x: x0, y: base, name: 'Base (median)', line: { color: C.sma50, width: 1.8 }, marker: { size: 5 } },
      ],
      layout: baseLayout({ margin: { l: 56, r: 12, t: 28, b: 28 }, xaxis: axis({ type: 'date' }), yaxis: axis({ title: { text: scenarios.currency || '', font: { color: C.axis } } }) }),
    }
  }, [scenarios, series])
  if (!scenarios?.available || !scenarios.bands?.length) return <p className="grid place-items-center text-sm text-beige-500" style={{ height }}>Scenarios not available{scenarios?.unavailable_reason ? `: ${scenarios.unavailable_reason}` : ''}</p>
  return (
    <div>
      <Plot data={data} layout={layout} height={height} label="Scenario range" />
      <p className="mt-1 text-[11px] text-beige-500">Ranges come from this stock's own past returns over the same horizon ({scenarios.bands.map((b) => `${b.horizon}: ${b.samples} samples, ${b.sample_period}`).join('; ')}). Future dates count weekdays only and ignore holidays. A range of past outcomes, not a forecast.</p>
    </div>
  )
}
