import { useMemo, useState } from 'react'

import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApiData } from '../../hooks/useApiData'
import { changeClass, formatNumber, formatPercent, formatPrice } from '../../utils/format'
import Plot from '../charts/Plot'
import { Alert, Card } from '../ui'
import { AboutCard, Badge, FindingsCard, IssuesCard } from './common'
import { SIGNAL_STYLE } from './styles'

const VERDICT = {
  upward: { text: 'Upward trend', style: SIGNAL_STYLE.positive },
  downward: { text: 'Downward trend', style: SIGNAL_STYLE.negative },
  mixed: { text: 'Mixed signals', style: 'bg-amber-50 text-amber-800 border-amber-200' },
  insufficient_data: { text: 'Not enough data', style: SIGNAL_STYLE.neutral },
}

const OVERLAYS = [
  { key: 'sma20', label: 'SMA 20', color: '#0ea5e9' },
  { key: 'sma50', label: 'SMA 50', color: '#f59e0b' },
  { key: 'sma200', label: 'SMA 200', color: '#8b5cf6' },
  { key: 'ema20', label: 'EMA 20', color: '#14b8a6' },
  { key: 'ema50', label: 'EMA 50', color: '#ec4899' },
]

const SIGNAL_BADGE = {
  bullish: 'bg-emerald-100 text-emerald-800',
  bearish: 'bg-red-100 text-red-800',
  neutral: 'bg-slate-100 text-slate-600',
}

function PriceWithAverages({ chart, shown, currency }) {
  const data = useMemo(() => [
    { type: 'scatter', mode: 'lines', name: 'Close', x: chart.dates, y: chart.close, line: { color: '#334155', width: 2 } },
    ...OVERLAYS.filter((o) => shown.includes(o.key)).map((o) => ({
      type: 'scatter', mode: 'lines', name: o.label, x: chart.dates, y: chart[o.key], line: { color: o.color, width: 1.5 },
    })),
  ], [chart, shown])
  const layout = useMemo(() => ({ yaxis: { title: { text: currency } } }), [currency])
  return <Plot data={data} layout={layout} height={360} label="Price with moving averages" />
}

function RsiChart({ chart }) {
  const data = useMemo(() => [
    { type: 'scatter', mode: 'lines', name: 'RSI 14', x: chart.dates, y: chart.rsi14, line: { color: '#6366f1' } },
  ], [chart])
  const layout = useMemo(() => ({
    yaxis: { range: [0, 100], tickvals: [0, 30, 50, 70, 100] },
    showlegend: false,
    shapes: [70, 30].map((y) => ({
      type: 'line', xref: 'paper', x0: 0, x1: 1, y0: y, y1: y, line: { dash: 'dot', color: y === 70 ? '#dc2626' : '#059669' },
    })),
  }), [])
  return <Plot data={data} layout={layout} height={200} label="RSI chart" />
}

function MacdChart({ chart }) {
  const data = useMemo(() => [
    {
      type: 'bar', name: 'Histogram', x: chart.dates, y: chart.macd_histogram,
      marker: { color: chart.macd_histogram.map((v) => (v >= 0 ? 'rgba(16,185,129,0.5)' : 'rgba(239,68,68,0.5)')) },
    },
    { type: 'scatter', mode: 'lines', name: 'MACD', x: chart.dates, y: chart.macd, line: { color: '#2563eb' } },
    { type: 'scatter', mode: 'lines', name: 'Signal', x: chart.dates, y: chart.macd_signal, line: { color: '#f97316' } },
  ], [chart])
  return <Plot data={data} layout={{}} height={220} label="MACD chart" />
}

export default function TechnicalPanel({ market, ticker, period }) {
  const { token } = useAuth()
  const [shown, setShown] = useState(['sma50', 'sma200'])
  const { data: result, error, loading } = useApiData(`technical/${market}/${ticker}/${period}`, () =>
    api.getTechnicalAnalysis(token, market, ticker, period),
  )

  if (loading) return <p className="text-sm text-slate-500">Running the technical analysis agent…</p>
  if (error) return <Alert>{error}</Alert>
  if (result.status !== 'success') return <Card title="Technical analysis"><Alert>{result.summary}</Alert></Card>

  const verdict = VERDICT[result.verdict]
  const rsi = result.indicators.find((i) => i.key === 'rsi14')?.value
  const stats = [
    ['Return', formatPercent(result.period_return, 2), changeClass(result.period_return)],
    ['Trend line', result.trend_slope === null ? '—' : `${formatPercent(result.trend_slope)} / yr`, changeClass(result.trend_slope)],
    ['Fit (R²)', result.trend_r2 === null ? '—' : formatNumber(result.trend_r2), ''],
    ['Volatility', formatPercent(result.volatility), ''],
    ['RSI 14', rsi === null || rsi === undefined ? '—' : formatNumber(rsi, 1), ''],
    ['Period range', `${formatPrice(result.period_low, result.currency)} – ${formatPrice(result.period_high, result.currency)}`, ''],
  ]
  const toggle = (key) => setShown((list) => (list.includes(key) ? list.filter((k) => k !== key) : [...list, key]))

  return (
    <div className="space-y-6">
      <Card title="Technical analysis" description={`Daily prices over ${result.period}, as of ${result.as_of}.`}>
        <span className={`inline-block rounded-lg border px-3 py-1 text-sm font-semibold ${verdict.style}`}>{verdict.text}</span>
        <p className="mt-3 text-sm leading-relaxed text-slate-700">{result.summary}</p>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3 lg:grid-cols-6">
          {stats.map(([label, value, style]) => (
            <div key={label}>
              <dt className="text-slate-500">{label}</dt>
              <dd className={`font-medium tabular-nums ${style}`}>{value}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card title="Price and moving averages">
        <div className="mb-2 flex flex-wrap gap-3 text-sm" aria-label="Moving averages">
          {OVERLAYS.map((o) => (
            <label key={o.key} className="flex items-center gap-1.5">
              <input type="checkbox" checked={shown.includes(o.key)} onChange={() => toggle(o.key)} />
              <span style={{ color: o.color }}>{o.label}</span>
            </label>
          ))}
        </div>
        <PriceWithAverages chart={result.chart} shown={shown} currency={result.currency} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="RSI (14)" description="Above 70 = overbought, below 30 = oversold.">
          <RsiChart chart={result.chart} />
        </Card>
        <Card title="MACD (12, 26, 9)" description="MACD above the signal line = rising momentum.">
          <MacdChart chart={result.chart} />
        </Card>
      </div>

      <Card title="Technical conditions" description="Each rule is checked on the latest values. Only triggered rules count towards the verdict.">
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label="Technical conditions">
            <thead>
              <tr className="border-b border-slate-200 text-left text-slate-500">
                <th className="py-2 pr-3 font-medium">Condition</th>
                <th className="py-2 pr-3 font-medium">Rule</th>
                <th className="py-2 pr-3 font-medium">Values</th>
                <th className="py-2 font-medium">Signal</th>
              </tr>
            </thead>
            <tbody>
              {result.conditions.map((c) => (
                <tr key={c.key} className={`border-b border-slate-100 align-top ${c.triggered ? '' : 'text-slate-500'}`}>
                  <td className="py-2 pr-3 font-medium">{c.triggered ? '●' : '○'} {c.name}</td>
                  <td className="py-2 pr-3 font-mono text-xs">{c.rule}</td>
                  <td className="py-2 pr-3">{c.detail}</td>
                  <td className="py-2"><Badge className={SIGNAL_BADGE[c.signal]}>{c.signal}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Latest indicator values">
          <dl className="divide-y divide-slate-100 text-sm">
            {result.indicators.map((i) => (
              <div key={i.key} className="flex items-start justify-between gap-4 py-1.5">
                <dt>
                  <span className="font-medium">{i.label}</span>
                  <span className="block text-xs text-slate-500">{i.description}</span>
                </dt>
                <dd className="tabular-nums">
                  {i.value === null ? '—' : i.key === 'volatility20' ? formatPercent(i.value) : formatNumber(i.value)}
                </dd>
              </div>
            ))}
          </dl>
        </Card>
        <div className="space-y-6">
          <IssuesCard issues={result.data_issues} />
          <AboutCard result={result} />
        </div>
      </div>

      <FindingsCard findings={result.findings} />
    </div>
  )
}
