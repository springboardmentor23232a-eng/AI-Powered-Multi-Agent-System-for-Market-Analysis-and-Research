import { useMemo } from 'react'

import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApiData } from '../../hooks/useApiData'
import { formatLarge, formatNumber, formatPercent } from '../../utils/format'
import Plot from '../charts/Plot'
import { Alert, Card } from '../ui'
import { AboutCard, Badge, FindingsCard, IssuesCard } from './common'
import { SIGNAL_STYLE } from './styles'

const CATEGORIES = [
  { key: 'growth', title: 'Growth' },
  { key: 'profitability', title: 'Profitability' },
  { key: 'financial_health', title: 'Financial health' },
  { key: 'valuation', title: 'Valuation' },
]

const OVERALL = {
  strong: { text: 'Strong fundamentals', style: SIGNAL_STYLE.positive },
  mixed: { text: 'Mixed fundamentals', style: 'bg-amber-50 text-amber-800 border-amber-200' },
  weak: { text: 'Weak fundamentals', style: SIGNAL_STYLE.negative },
  insufficient_data: { text: 'Not enough data', style: SIGNAL_STYLE.neutral },
}

function showValue(value, unit) {
  if (value === null || value === undefined) return '—'
  return unit === 'percent' ? formatPercent(value) : `${formatNumber(value)}x`
}

function MetricCard({ metric }) {
  return (
    <div className={`rounded-lg border p-3 ${SIGNAL_STYLE[metric.signal]}`}>
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-medium uppercase tracking-wide opacity-80">{metric.label}</p>
        {metric.assessment && <Badge className="bg-white/70">{metric.assessment}</Badge>}
      </div>
      <p className="mt-1 text-xl font-semibold tabular-nums">{showValue(metric.value, metric.unit)}</p>
      {metric.provider_value !== null && metric.provider_value !== undefined && (
        <p className="text-xs opacity-80">Provider: {showValue(metric.provider_value, metric.unit)}</p>
      )}
      <details className="mt-1 text-xs opacity-90">
        <summary className="cursor-pointer select-none">How it is calculated</summary>
        <p className="mt-1 font-mono">{metric.formula}</p>
        <ul className="mt-1">
          {Object.entries(metric.inputs).map(([name, v]) => (
            <li key={name}>{name.replaceAll('_', ' ')}: {v === null ? '—' : formatLarge(v)}</li>
          ))}
        </ul>
        {metric.note && <p className="mt-1 italic">{metric.note}</p>}
      </details>
    </div>
  )
}

function HistoryChart({ history, currency }) {
  const data = useMemo(() => {
    const rows = [...history].reverse() // oldest first for the chart
    const years = rows.map((r) => `FY${r.fiscal_year}`)
    return [
      { type: 'bar', name: 'Revenue', x: years, y: rows.map((r) => r.revenue), marker: { color: '#6366f1' } },
      { type: 'bar', name: 'Net income', x: years, y: rows.map((r) => r.net_income), marker: { color: '#10b981' } },
      {
        type: 'scatter', mode: 'lines+markers', name: 'Net margin', x: years,
        y: rows.map((r) => (r.net_margin === null ? null : r.net_margin * 100)), yaxis: 'y2', line: { color: '#f59e0b' },
      },
    ]
  }, [history])
  const layout = useMemo(() => ({
    barmode: 'group',
    yaxis: { title: { text: currency } },
    yaxis2: { overlaying: 'y', side: 'right', title: { text: 'Net margin %' }, showgrid: false },
    hovermode: 'x',
  }), [currency])
  return <Plot data={data} layout={layout} height={300} label="Revenue and net income by year" />
}

function PeerTable({ peers }) {
  if (!peers.rows.length) return <p className="text-sm text-slate-500">{peers.note}</p>
  const cols = [
    ['pe', 'P/E', 'x'], ['pb', 'P/B', 'x'], ['roe', 'ROE', '%'],
    ['net_margin', 'Net margin', '%'], ['debt_to_equity', 'Debt/Eq', 'x'], ['revenue_growth', 'Rev. growth', '%'],
  ]
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label="Peer comparison">
          <thead>
            <tr className="border-b border-slate-200 text-left text-slate-500">
              <th className="py-2 pr-3 font-medium">Company</th>
              {cols.map(([key, label]) => <th key={key} className="py-2 pl-3 text-right font-medium">{label}</th>)}
            </tr>
          </thead>
          <tbody>
            {peers.rows.map((row) => (
              <tr key={row.ticker} className={`border-b border-slate-100 ${row.is_target ? 'bg-indigo-50 font-medium' : ''}`}>
                <td className="py-1.5 pr-3">{row.ticker} <span className="text-xs font-normal text-slate-500">{row.name}</span></td>
                {cols.map(([key, , unit]) => (
                  <td key={key} className="py-1.5 pl-3 text-right tabular-nums">
                    {row[key] === null ? '—' : unit === '%' ? formatPercent(row[key]) : formatNumber(row[key])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {Object.keys(peers.ranks).length > 0 && (
        <p className="mt-2 text-sm text-slate-700">
          Rank in group:{' '}
          {Object.entries(peers.ranks).map(([k, v]) => `${k.replaceAll('_', ' ')} ${v}`).join(' · ')}
        </p>
      )}
      <p className="mt-1 text-xs text-slate-500">{peers.note}</p>
    </>
  )
}

export default function FundamentalPanel({ market, ticker }) {
  const { token } = useAuth()
  const { data: result, error, loading } = useApiData(`fundamental/${market}/${ticker}`, () =>
    api.getFundamentalAnalysis(token, market, ticker),
  )

  if (loading) return <p className="text-sm text-slate-500">Running the fundamental analysis agent…</p>
  if (error) return <Alert>{error}</Alert>
  if (result.status !== 'success') {
    return <Card title="Fundamental analysis"><Alert>{result.summary}</Alert></Card>
  }

  const overall = OVERALL[result.overall]
  return (
    <div className="space-y-6">
      <Card title="Fundamental analysis" description={`Based on annual statements in ${result.currency}. Latest fiscal year: FY${result.history[0]?.fiscal_year ?? '—'}.`}>
        <span className={`inline-block rounded-lg border px-3 py-1 text-sm font-semibold ${overall.style}`}>{overall.text}</span>
        <p className="mt-3 text-sm leading-relaxed text-slate-700">{result.summary}</p>
        <p className="mt-1 text-xs text-slate-500">Summary written by fixed rules from the numbers below (interpretation, not advice).</p>
      </Card>

      {CATEGORIES.map(({ key, title }) => {
        const metrics = result.metrics.filter((m) => m.category === key)
        if (!metrics.length) return null
        return (
          <Card key={key} title={title}>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {metrics.map((m) => <MetricCard key={m.key} metric={m} />)}
            </div>
          </Card>
        )
      })}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Revenue and profit by year">
          <HistoryChart history={result.history} currency={result.currency} />
        </Card>
        <Card title="Year by year">
          <div className="overflow-x-auto">
            <table className="w-full text-sm" aria-label="Yearly figures">
              <thead>
                <tr className="border-b border-slate-200 text-left text-slate-500">
                  <th className="py-2 pr-3 font-medium">Year</th>
                  <th className="py-2 pl-3 text-right font-medium">Revenue</th>
                  <th className="py-2 pl-3 text-right font-medium">Growth</th>
                  <th className="py-2 pl-3 text-right font-medium">Net margin</th>
                  <th className="py-2 pl-3 text-right font-medium">ROE</th>
                  <th className="py-2 pl-3 text-right font-medium">Debt/Eq</th>
                </tr>
              </thead>
              <tbody>
                {result.history.map((r) => (
                  <tr key={r.fiscal_year} className="border-b border-slate-100 tabular-nums">
                    <td className="py-1.5 pr-3">FY{r.fiscal_year}</td>
                    <td className="py-1.5 pl-3 text-right">{formatLarge(r.revenue)}</td>
                    <td className="py-1.5 pl-3 text-right">{formatPercent(r.revenue_growth)}</td>
                    <td className="py-1.5 pl-3 text-right">{formatPercent(r.net_margin)}</td>
                    <td className="py-1.5 pl-3 text-right">{formatPercent(r.return_on_equity)}</td>
                    <td className="py-1.5 pl-3 text-right">{r.debt_to_equity === null ? '—' : formatNumber(r.debt_to_equity)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <Card title={`Peer comparison${result.peers.group ? `: ${result.peers.group}` : ''}`}>
        <PeerTable peers={result.peers} />
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <FindingsCard findings={result.findings} />
        <div className="space-y-6">
          <IssuesCard issues={result.data_issues} />
          <AboutCard result={result} />
        </div>
      </div>
    </div>
  )
}
