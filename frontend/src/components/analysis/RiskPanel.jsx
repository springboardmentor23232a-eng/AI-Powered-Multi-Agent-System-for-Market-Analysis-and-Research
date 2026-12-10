import { useMemo } from 'react'

import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApiData } from '../../hooks/useApiData'
import { changeClass, formatNumber, formatPercent, formatPrice } from '../../utils/format'
import Plot from '../charts/Plot'
import { Alert, Card } from '../ui'
import { AboutCard, Badge, FindingsCard, IssuesCard } from './common'
import { SIGNAL_STYLE } from './styles'

const LEVEL = {
  low: { text: 'Low risk', style: SIGNAL_STYLE.positive, bar: '#10b981' },
  moderate: { text: 'Moderate risk', style: 'bg-amber-50 text-amber-800 border-amber-200', bar: '#f59e0b' },
  high: { text: 'High risk', style: SIGNAL_STYLE.negative, bar: '#ef4444' },
  insufficient_data: { text: 'Not enough data', style: SIGNAL_STYLE.neutral, bar: '#94a3b8' },
}

const SEVERITY_BADGE = {
  high: 'bg-red-100 text-red-800',
  medium: 'bg-amber-100 text-amber-800',
  low: 'bg-slate-100 text-slate-600',
}

const STANCE_BADGE = {
  bullish: 'bg-emerald-100 text-emerald-800',
  bearish: 'bg-red-100 text-red-800',
  neutral: 'bg-slate-100 text-slate-600',
  unavailable: 'bg-slate-100 text-slate-400',
}

const AGENT_NAMES = {
  fundamental_analysis: 'Fundamental',
  technical_analysis: 'Technical',
  news_sentiment: 'News',
}

const CATEGORY_TITLES = {
  market: 'Market risk',
  financial: 'Financial risk',
  sector: 'Sector',
  news: 'News',
  data: 'Missing or outdated information',
}

function showMetric(metric) {
  if (metric.value === null) return '—'
  return metric.unit === 'percent' ? formatPercent(metric.value) : formatNumber(metric.value)
}

function DrawdownChart({ chart, currency }) {
  const data = useMemo(() => [
    {
      type: 'scatter', mode: 'lines', name: 'Drawdown', x: chart.dates, y: chart.drawdown.map((v) => v * 100),
      fill: 'tozeroy', line: { color: '#ef4444', width: 1 }, fillcolor: 'rgba(239,68,68,0.2)',
    },
    { type: 'scatter', mode: 'lines', name: 'Price', x: chart.dates, y: chart.close, yaxis: 'y2', line: { color: '#334155', width: 1.5 } },
  ], [chart])
  const layout = useMemo(() => ({
    yaxis: { title: { text: 'below peak, %' }, ticksuffix: '%' },
    yaxis2: { overlaying: 'y', side: 'right', title: { text: currency }, showgrid: false },
  }), [currency])
  return <Plot data={data} layout={layout} height={300} label="Drawdown chart" />
}

function ReturnsHistogram({ returns, varValue }) {
  const data = useMemo(() => [{
    type: 'histogram', name: 'Daily returns', x: returns.map((r) => r * 100), nbinsx: 40,
    marker: { color: 'rgba(99,102,241,0.6)' },
  }], [returns])
  const layout = useMemo(() => ({
    xaxis: { title: { text: 'daily return, %' }, ticksuffix: '%' },
    yaxis: { title: { text: 'days' } },
    showlegend: false,
    shapes: varValue === null ? [] : [{
      type: 'line', x0: -varValue * 100, x1: -varValue * 100, yref: 'paper', y0: 0, y1: 1,
      line: { color: '#dc2626', dash: 'dash', width: 2 },
    }],
    annotations: varValue === null ? [] : [{
      x: -varValue * 100, yref: 'paper', y: 1, text: `VaR 95%: −${formatPercent(varValue)}`,
      showarrow: false, xanchor: 'right', font: { color: '#dc2626', size: 11 },
    }],
  }), [varValue])
  return <Plot data={data} layout={layout} height={300} label="Daily returns histogram" />
}

export default function RiskPanel({ market, ticker, period }) {
  const { token } = useAuth()
  const { data: result, error, loading } = useApiData(`risk/${market}/${ticker}/${period}`, () =>
    api.getRiskAnalysis(token, market, ticker, period),
  )

  if (loading) return <p className="text-sm text-slate-500">Running the risk agent (it also runs the fundamental, technical and news agents)…</p>
  if (error) return <Alert>{error}</Alert>
  if (result.status !== 'success') {
    return (
      <div className="space-y-6">
        <Card title="Risk analysis"><Alert>{result.summary}</Alert></Card>
        <IssuesCard issues={result.data_issues} />
      </div>
    )
  }

  const level = LEVEL[result.risk_level]
  const varMetric = result.metrics.find((m) => m.key === 'var_95')
  const grouped = Object.keys(CATEGORY_TITLES)
    .map((key) => [key, result.risk_factors.filter((f) => f.category === key)])
    .filter(([, list]) => list.length > 0)

  return (
    <div className="space-y-6">
      <Card title="Risk analysis" description={`Daily prices over ${result.period}, as of ${result.as_of}.`}>
        <div className="flex flex-wrap items-center gap-6">
          <div className="text-center">
            <p className="text-4xl font-bold tabular-nums" aria-label="Risk score">{result.risk_score}<span className="text-lg text-slate-400">/100</span></p>
            <span className={`mt-1 inline-block rounded-lg border px-3 py-1 text-sm font-semibold ${level.style}`}>{level.text}</span>
          </div>
          <p className="min-w-0 flex-1 text-sm leading-relaxed text-slate-700">{result.summary}</p>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="How the score is built" description="Each part gets 0-100 points by a fixed rule, then the parts are weighted.">
          <ul className="space-y-3" aria-label="Score components">
            {result.components.map((c) => (
              <li key={c.key}>
                <div className="flex items-baseline justify-between text-sm">
                  <span className="font-medium">{c.label} <span className="font-normal text-slate-500">({c.shown_value})</span></span>
                  <span className="tabular-nums text-slate-600">{c.score} pts × {Math.round(c.weight * 100)}%</span>
                </div>
                <div className="mt-1 h-2 rounded-full bg-slate-100">
                  <div className="h-2 rounded-full" style={{ width: `${c.score}%`, background: c.score >= 60 ? '#ef4444' : c.score >= 35 ? '#f59e0b' : '#10b981' }} />
                </div>
                <p className="mt-0.5 text-xs text-slate-500">{c.explanation}</p>
              </li>
            ))}
          </ul>
        </Card>

        <div className="space-y-6">
          <Card title="What the other agents say">
            <ul className="divide-y divide-slate-100 text-sm" aria-label="Agent views">
              {result.agents.map((a) => (
                <li key={a.agent} className="flex items-center justify-between py-2">
                  <span><span className="font-medium">{AGENT_NAMES[a.agent] ?? a.agent}</span> <span className="text-slate-500">· {a.verdict}</span></span>
                  <Badge className={STANCE_BADGE[a.stance]}>{a.stance}</Badge>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Conflicting findings" description="Where the analyses disagree. Disagreement is reported, never hidden.">
            {result.conflicts.length === 0 ? (
              <p className="text-sm text-emerald-700">The agents do not contradict each other.</p>
            ) : (
              <ul className="space-y-3" aria-label="Conflicting findings">
                {result.conflicts.map((c, i) => (
                  <li key={i} className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">
                    <p className="font-medium text-amber-900">{c.description}</p>
                    <ul className="mt-1 list-disc pl-5 text-amber-800">
                      {c.evidence.map((e) => <li key={e}>{e}</li>)}
                    </ul>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      <Card title="Risk measures">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {result.metrics.map((m) => (
            <div key={m.key} className="rounded-lg border border-slate-200 p-3">
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{m.label}</p>
              <p className="mt-1 text-xl font-semibold tabular-nums">{showMetric(m)}</p>
              <p className="mt-1 text-xs text-slate-600">{m.explanation}</p>
              <p className="mt-1 font-mono text-[11px] text-slate-400">{m.formula}</p>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Drawdown" description={result.drawdown.max_drawdown > 0
          ? `Worst fall −${formatPercent(result.drawdown.max_drawdown)} from ${result.drawdown.peak_date} to ${result.drawdown.trough_date}; ${result.drawdown.recovery_date ? `recovered on ${result.drawdown.recovery_date}` : 'not recovered yet'}.`
          : 'No fall from a previous high in this period.'}>
          <DrawdownChart chart={result.chart} currency={result.currency} />
        </Card>
        <Card title="Daily returns" description="How often each size of daily move happened. The dashed line is the 1-in-20 bad day.">
          <ReturnsHistogram returns={result.chart.daily_returns} varValue={varMetric?.value ?? null} />
        </Card>
      </div>

      <Card title="Scenarios" description={`Where the price could be, starting from ${formatPrice(result.price, result.currency)}.`}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label="Scenarios">
            <thead>
              <tr className="border-b border-slate-200 text-left text-slate-500">
                <th className="py-2 pr-3 font-medium">Scenario</th>
                <th className="py-2 pr-3 text-right font-medium">Price</th>
                <th className="py-2 pr-3 text-right font-medium">Change</th>
                <th className="py-2 font-medium">What it means</th>
              </tr>
            </thead>
            <tbody>
              {result.scenarios.map((s) => (
                <tr key={s.name} className="border-b border-slate-100 align-top">
                  <td className="py-2 pr-3 font-medium">{s.label}</td>
                  <td className="py-2 pr-3 text-right tabular-nums">{formatPrice(s.price, result.currency)}</td>
                  <td className={`py-2 pr-3 text-right tabular-nums ${changeClass(s.change)}`}>{s.change > 0 ? '+' : ''}{formatPercent(s.change)}</td>
                  <td className="py-2 text-slate-600">{s.explanation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Risk factors" description="From the price history and from the other agents' findings.">
          {grouped.length === 0 ? (
            <p className="text-sm text-emerald-700">No specific risk factors found.</p>
          ) : (
            <div className="space-y-4" aria-label="Risk factors">
              {grouped.map(([key, list]) => (
                <section key={key}>
                  <h3 className="text-sm font-semibold text-slate-700">{CATEGORY_TITLES[key]}</h3>
                  <ul className="mt-1 space-y-1.5 text-sm">
                    {list.map((f, i) => (
                      <li key={i} className="flex gap-2">
                        <Badge className={`shrink-0 ${SEVERITY_BADGE[f.severity]}`}>{f.severity}</Badge>
                        <span><span className="font-medium">{f.title}:</span> {f.detail}</span>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          )}
        </Card>
        <div className="space-y-6">
          {result.benchmark && (
            <Card title={`Compared with the ${result.benchmark.name}`}>
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div><dt className="text-slate-500">Beta</dt><dd className="font-medium tabular-nums">{formatNumber(result.benchmark.beta)}</dd></div>
                <div><dt className="text-slate-500">Correlation</dt><dd className="font-medium tabular-nums">{formatNumber(result.benchmark.correlation)}</dd></div>
                <div><dt className="text-slate-500">Stock return</dt><dd className={`font-medium tabular-nums ${changeClass(result.benchmark.stock_return)}`}>{formatPercent(result.benchmark.stock_return)}</dd></div>
                <div><dt className="text-slate-500">{result.benchmark.name} return</dt><dd className={`font-medium tabular-nums ${changeClass(result.benchmark.benchmark_return)}`}>{formatPercent(result.benchmark.benchmark_return)}</dd></div>
              </dl>
              <p className="mt-2 text-xs text-slate-500">{result.benchmark.days_compared} trading days compared.</p>
            </Card>
          )}
          <IssuesCard issues={result.data_issues} />
          <AboutCard result={result} />
        </div>
      </div>

      <FindingsCard findings={result.findings} />
    </div>
  )
}
