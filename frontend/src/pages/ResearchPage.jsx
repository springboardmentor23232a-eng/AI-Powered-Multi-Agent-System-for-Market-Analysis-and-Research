import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Research } from '../api'
import PriceChart from '../components/PriceChart'
import { Alert, Button, Card, Spinner, StatusBadge } from '../components/ui'
import { big, dateTime, label, mult, num, pct } from '../format'

const assessmentStyle = {
  strong: 'bg-emerald-100 text-emerald-800',
  moderate: 'bg-sky-100 text-sky-800',
  mixed: 'bg-amber-100 text-amber-800',
  weak: 'bg-rose-100 text-rose-800',
  insufficient_data: 'bg-slate-100 text-slate-700',
}

const PEER_METRIC_NAMES = {
  pe_ratio: 'P/E',
  pb_ratio: 'P/B',
  roe: 'ROE',
  net_margin: 'Net margin',
  debt_to_equity: 'Debt-to-equity',
  revenue_growth: 'Revenue growth',
}

const METRIC_ROWS = [
  ['Revenue', 'revenue', big],
  ['Net income', 'net_income', big],
  ['Revenue growth', 'revenue_growth', pct],
  ['Net income growth', 'net_income_growth', pct],
  ['Gross margin', 'gross_margin', pct],
  ['Operating margin', 'operating_margin', pct],
  ['Net margin', 'net_margin', pct],
  ['ROE', 'roe', pct],
  ['ROA', 'roa', pct],
  ['Debt-to-equity', 'debt_to_equity', mult],
  ['Current ratio', 'current_ratio', mult],
  ['Interest coverage', 'interest_coverage', mult],
  ['EPS', 'eps', num],
  ['Free cash flow', 'free_cash_flow', big],
]

export default function ResearchPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [task, setTask] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(() => Research.get(id).then(setTask).catch((e) => setError(e.message)), [id])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!task || !['Pending', 'Processing'].includes(task.status)) return
    const t = setInterval(load, 2500)
    return () => clearInterval(t)
  }, [task, load])

  const remove = async () => {
    if (!window.confirm('Delete this research task and its report?')) return
    try {
      await Research.remove(id)
      navigate('/')
    } catch (e) {
      setError(e.message)
    }
  }

  if (error && !task) return <Alert>{error}</Alert>
  if (!task) return <Spinner className="mt-16" />

  const results = Object.fromEntries(task.agent_results.map((a) => [a.agent_name, a]))
  const marketData = results.market_data?.output_json
  const fundamentalResult = results.fundamental_analysis
  const f = fundamentalResult?.output_json
  const running = ['Pending', 'Processing'].includes(task.status)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to="/" className="text-sm text-indigo-600 hover:underline">
            ← Dashboard
          </Link>
          <h1 className="mt-1 text-2xl font-semibold text-slate-900">
            {task.ticker} {task.company_name && <span className="font-normal text-slate-500">· {task.company_name}</span>}
          </h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-500">
            <StatusBadge status={task.status} /> {task.market} · {task.requested_period} · started {dateTime(task.created_at)}
          </p>
        </div>
        <div className="flex gap-2">
          {task.report && (
            <Button variant="secondary" onClick={() => Research.downloadMarkdown(task.task_id).catch((e) => setError(e.message))}>
              Download Markdown
            </Button>
          )}
          {!running && (
            <Button variant="danger" onClick={remove}>
              Delete
            </Button>
          )}
        </div>
      </div>

      <Alert>{error}</Alert>
      {running && <Alert kind="info">Research is running: collecting market data and running the Fundamental Analysis Agent…</Alert>}
      {task.error_message && <Alert kind={task.status === 'Failed' ? 'error' : 'warning'}>{task.error_message}</Alert>}

      {f && <FundamentalSummary f={f} />}

      {marketData && (
        <Card title="Price history (validated)">
          <PriceChart bars={marketData.bars} currency={marketData.currency} />
          <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-sm text-slate-600">
            <span>Last close: <b>{num(marketData.summary.last_close)} {marketData.currency}</b></span>
            <span>Period return: <b>{pct(marketData.summary.period_return)}</b></span>
            <span>
              Rows kept: {marketData.validation.output_rows}/{marketData.validation.input_rows}
            </span>
            <span>Data issues: {marketData.validation.issues.length}</span>
          </div>
        </Card>
      )}

      {f && <FundamentalDetails f={f} />}
      {fundamentalResult?.status === 'failed' && <Alert>Fundamental analysis failed: {fundamentalResult.error_message}</Alert>}

      {task.report && (
        <Card title="Data limitations and uncertainty">
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
            {task.report.limitations
              .split('\n')
              .filter(Boolean)
              .map((l, i) => (
                <li key={i}>{l.replace(/^- /, '')}</li>
              ))}
          </ul>
        </Card>
      )}

      {task.source_documents.length > 0 && (
        <Card title="Sources">
          <ul className="space-y-1.5 text-sm">
            {task.source_documents.map((s) => (
              <li key={s.source_id} className="flex flex-wrap justify-between gap-2">
                <span>
                  <span className="mr-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{label(s.source_type)}</span>
                  {s.source_url ? (
                    <a href={s.source_url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline">
                      {s.title}
                    </a>
                  ) : (
                    s.title
                  )}
                </span>
                <span className="text-xs text-slate-400">retrieved {dateTime(s.retrieved_at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}

function FundamentalSummary({ f }) {
  const i = f.interpretation
  const v = f.metrics.valuation
  const latest = f.metrics.years.at(-1) || {}
  return (
    <Card
      title="Fundamental analysis"
      actions={
        <span className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${assessmentStyle[i.overall_assessment]}`}>
          {label(i.overall_assessment)} · {i.confidence} confidence
        </span>
      }
    >
      <p className="text-slate-700">{i.summary}</p>
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
        <Tile label="P/E" value={mult(v.pe_ratio)} />
        <Tile label="P/B" value={mult(v.pb_ratio)} />
        <Tile label="ROE" value={pct(latest.roe)} />
        <Tile label="Net margin" value={pct(latest.net_margin)} />
        <Tile label="Debt/Equity" value={mult(latest.debt_to_equity)} />
        <Tile label="Revenue growth" value={pct(latest.revenue_growth)} />
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <ListBlock title="Strengths" items={i.strengths} tone="text-emerald-700" />
        <ListBlock title="Concerns" items={i.concerns} tone="text-rose-700" />
      </div>
      <p className="mt-4 text-xs text-slate-400">
        Interpretation written by: {f.generated_by === 'rule-based' ? 'rule-based fallback (no Gemini key or Gemini failed)' : f.generated_by}. Numbers are calculated from provider data, not by the model. {f.disclaimer}
      </p>
      {f.ungrounded_numbers?.length > 0 && (
        <div className="mt-2">
          <Alert kind="warning">
            The generated text mentions numbers that don't match any calculated metric ({f.ungrounded_numbers.join(', ')}). Rely on
            the tables.
          </Alert>
        </div>
      )}
    </Card>
  )
}

function FundamentalDetails({ f }) {
  const i = f.interpretation
  const years = f.metrics.years.slice(-5)
  const pc = f.peer_comparison
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title={`Financial metrics (${f.metrics.currency || ''})`} className="lg:col-span-2">
        {years.length === 0 ? (
          <p className="text-sm text-slate-500">No annual statements available.</p>
        ) : (
          <div className="-mx-5 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="px-5 py-2">Metric</th>
                  {years.map((y) => (
                    <th key={y.period_end} className="px-3 py-2 text-right">
                      FY {y.period_end}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {METRIC_ROWS.map(([name, key, fmt]) => (
                  <tr key={key}>
                    <td className="px-5 py-1.5 text-slate-600">{name}</td>
                    {years.map((y) => (
                      <td key={y.period_end} className="px-3 py-1.5 text-right font-mono text-slate-900">
                        {fmt(y[key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-xs text-slate-400">
          Valuation uses price {num(f.metrics.valuation.price)} {f.metrics.valuation.price_currency} and{' '}
          {f.metrics.valuation.eps_basis || 'no EPS'}.
        </p>
      </Card>

      <Card title="Analysis">
        <dl className="space-y-3 text-sm">
          {[
            ['Revenue and earnings', i.revenue_and_earnings],
            ['Profitability', i.profitability],
            ['Financial stability', i.financial_stability],
            ['Valuation', i.valuation],
            ['Historical performance', i.historical_performance],
          ].map(([t, text]) => (
            <div key={t}>
              <dt className="font-semibold text-slate-800">{t}</dt>
              <dd className="text-slate-600">{text}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card title="Peer comparison">
        <p className="mb-3 text-sm text-slate-600">{i.peer_comparison}</p>
        {pc?.peers?.length > 0 && (
          <>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="py-1">Metric</th>
                  <th className="py-1 text-right">Company</th>
                  <th className="py-1 text-right">Peer median</th>
                  <th className="py-1 text-right">Position</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {pc.comparisons.map((c) => {
                  const fmt = ['pe_ratio', 'pb_ratio', 'debt_to_equity'].includes(c.metric) ? mult : pct
                  return (
                    <tr key={c.metric}>
                      <td className="py-1.5 text-slate-600">{PEER_METRIC_NAMES[c.metric] || label(c.metric)}</td>
                      <td className="py-1.5 text-right font-mono">{fmt(c.company_value)}</td>
                      <td className="py-1.5 text-right font-mono">{fmt(c.peer_median)}</td>
                      <td className="py-1.5 text-right text-xs">{label(c.position)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-slate-400">
              Peers: {pc.peers.map((p) => p.ticker).join(', ')}. {pc.note}
            </p>
          </>
        )}
      </Card>
    </div>
  )
}

function Tile({ label: l, value }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2">
      <p className="text-xs text-slate-500">{l}</p>
      <p className="font-semibold text-slate-900">{value}</p>
    </div>
  )
}

function ListBlock({ title, items, tone }) {
  return (
    <div>
      <p className={`mb-1 text-sm font-semibold ${tone}`}>{title}</p>
      {items?.length ? (
        <ul className="list-disc space-y-0.5 pl-5 text-sm text-slate-600">
          {items.map((s, k) => (
            <li key={k}>{s}</li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-400">None identified</p>
      )}
    </div>
  )
}
