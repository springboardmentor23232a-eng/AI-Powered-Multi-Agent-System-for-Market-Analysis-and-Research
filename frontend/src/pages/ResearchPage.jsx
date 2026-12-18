import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Research } from '../api'
import PriceChart from '../components/PriceChart'
import TechnicalChart from '../components/TechnicalChart'
import { StabilityBadge, TrendBadge } from '../components/Badges'
import { Glossary, ViewToggle, useDetailed } from '../components/Experience'
import ComparisonPanel from '../components/ComparisonPanel'
import NewsPanel from '../components/NewsPanel'
import RiskPanel from '../components/RiskPanel'
import SupervisorTimeline from '../components/SupervisorTimeline'
import SimilarCompanies from '../components/SimilarCompanies'
import { ConditionsTable, IndicatorTiles, SignalBadge, TrendDetails } from '../components/TechnicalPanels'
import { Alert, Button, Card, Spinner, StatusBadge } from '../components/ui'
import { big, dateTime, label, mult, num, pct } from '../format'

const assessmentStyle = {
  strong: 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30',
  moderate: 'bg-orange-500/15 text-orange-300 ring-1 ring-orange-500/30',
  mixed: 'bg-amber-500/15 text-amber-200 ring-1 ring-amber-500/30',
  weak: 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30',
  insufficient_data: 'bg-ink-800 text-beige-300 ring-1 ring-ink-600',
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
  return <ResearchView id={id} />
}

function ResearchView({ id }) {
  const navigate = useNavigate()
  const [task, setTask] = useState(null)
  const [error, setError] = useState('')
  const [detailed, setDetailed] = useDetailed()

  const load = useCallback(() => Research.get(id).then(setTask).catch((e) => setError(e.message)), [id])
  const [plan, setPlan] = useState(null) // the routing: scope, and each step's role (requested | supporting | not_needed | always)

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    if (!task || !['Pending', 'Processing'].includes(task.status)) return
    const t = setInterval(load, 2500)
    return () => clearInterval(t)
  }, [task, load])

  useEffect(() => {
    Research.steps(id).then(setPlan).catch(() => {})
  }, [id, task?.status])

  // links with a #section anchor open a section of the report (#risk-drawdown, #supervisor-timeline, ...)
  useEffect(() => {
    if (!task || !window.location.hash) return
    const el = document.getElementById(window.location.hash.slice(1))
    if (el) setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 150)
  }, [task?.task_id, task?.status])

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
  const technicalResult = results.technical_analysis
  const t = technicalResult?.output_json
  const newsResult = results.news_analysis
  const news = newsResult?.output_json
  const riskResult = results.risk_analysis
  const risk = riskResult?.output_json
  const running = ['Pending', 'Processing'].includes(task.status)
  const comparisonResult = results.comparison_agent
  const cmp = comparisonResult?.output_json
  const comparing = plan?.mode === 'comparison' || !!cmp
  const roleOf = Object.fromEntries((plan?.steps || []).map((s) => [s.step, s.role]))
  const supporting = (step) => roleOf[step] === 'supporting'
  const notRequested = comparing ? [] : ['technical', 'fundamental', 'news', 'risk'].filter((k) => roleOf[k] === 'not_needed')
  const title = comparing && plan?.companies?.length > 1 ? plan.companies.map((c) => c.ticker).join(' vs ') : task.ticker

  const technicalBlock = (
    <>
      <div id="technical" className="scroll-mt-20">{t && <TechnicalSection t={t} detailed={detailed} />}</div>
      {technicalResult?.status === 'failed' && <Alert>Technical analysis failed: {technicalResult.error_message}</Alert>}
    </>
  )
  const fundamentalBlock = (
    <>
      <div id="fundamental" className="scroll-mt-20">{f && <FundamentalSummary f={f} />}</div>
      {f && detailed && <FundamentalDetails f={f} />}
      {f && !detailed && <FundamentalSimple f={f} />}
      {fundamentalResult?.status === 'failed' && <Alert>Fundamental analysis failed: {fundamentalResult.error_message}</Alert>}
    </>
  )
  const newsBlock = (
    <>
      {news && <NewsPanel news={news} detailed={detailed} limit={detailed ? null : 5} />}
      {newsResult?.status === 'failed' && (
        <Card title="News & sentiment">
          <p className="text-sm text-beige-300">News analysis unavailable: {newsResult.error_message}. No news was used in this report.</p>
        </Card>
      )}
    </>
  )
  const riskBlock = (
    <>
      {risk && <RiskPanel risk={risk} detailed={detailed} />}
      {riskResult?.status === 'failed' && (
        <Card title="Risk analysis">
          <p className="text-sm text-beige-300">Risk analysis unavailable: {riskResult.error_message}. The disagreement check between agents was not run for this report.</p>
        </Card>
      )}
    </>
  )
  const supportingShown = [['technical', technicalResult], ['fundamental', fundamentalResult], ['news', newsResult]].some(([k, r]) => supporting(k) && r)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to="/" className="text-sm text-orange-400 hover:underline">
            ← Dashboard
          </Link>
          <h1 className="mt-1 text-2xl font-semibold text-beige-50">
            {title} {!comparing && task.company_name && <span className="font-normal text-beige-400">· {task.company_name}</span>}
          </h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-beige-400">
            <StatusBadge status={task.status} /> {task.market} · {task.requested_period} · started {dateTime(task.created_at)}
            {plan?.scope && <span className="rounded-full border border-orange-500/60 px-2.5 py-0.5 text-xs font-semibold text-orange-400">{plan.scope}</span>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ViewToggle detailed={detailed} onChange={setDetailed} />
          {task.report && (
            <>
              <Button variant="secondary" onClick={() => Research.downloadReport(task.task_id).catch((e) => setError(e.message))}>
                Download PDF
              </Button>
              <Button variant="secondary" onClick={() => Research.downloadExcel(task.task_id).catch((e) => setError(e.message))}>
                Download Excel
              </Button>
            </>
          )}
          {!running && (
            <Button variant="danger" onClick={remove}>
              Delete
            </Button>
          )}
        </div>
      </div>

      <Alert>{error}</Alert>
      <div id="supervisor-timeline"><SupervisorTimeline taskId={task.task_id} running={running} detailed={detailed} onChange={load} /></div>
      {task.error_message && <Alert kind={task.status === 'Failed' ? 'error' : 'warning'}>{task.error_message}</Alert>}

      {cmp && (
        <div id="comparison" className="scroll-mt-20">
          <ComparisonPanel cmp={cmp} detailed={detailed} />
        </div>
      )}
      {comparisonResult?.status === 'failed' && <Alert>Comparison unavailable: {comparisonResult.error_message}</Alert>}
      {notRequested.length > 0 && <p className="text-xs text-beige-500">Not requested: {notRequested.join(', ')}.</p>}

      {!comparing && !supporting('technical') && technicalBlock}
      {!comparing && !(t && !supporting('technical')) && marketData && (
        <Card title="Price history (validated)">
          <PriceChart bars={marketData.bars} currency={marketData.currency} />
        </Card>
      )}
      {!comparing && !supporting('fundamental') && fundamentalBlock}
      {!comparing && !supporting('news') && newsBlock}
      {!comparing && riskBlock}
      {supportingShown && (
        <details id="supporting" className="group rounded-xl border border-ink-700 bg-ink-900/90 shadow-lg shadow-black/40">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-5 py-3 text-xs font-semibold uppercase tracking-[0.14em] text-beige-400">
            <span className="h-3 w-1 rounded-full bg-orange-500" />
            Supporting analyses (used by risk)
            <span className="ml-auto text-[11px] font-normal normal-case tracking-normal text-beige-500 group-open:hidden">click to open</span>
          </summary>
          <div className="space-y-6 border-t border-ink-800 p-5">
            <p className="text-sm text-beige-400">
              These ran because the risk analysis evaluates the combined findings of the other agents. You did not ask for them, so they are collapsed.
            </p>
            {supporting('technical') && technicalBlock}
            {supporting('fundamental') && fundamentalBlock}
            {supporting('news') && newsBlock}
          </div>
        </details>
      )}
      {!detailed && (t || f) && (
        <Card title="New to these terms?">
          <Glossary keys={['trend', 'rsi', 'macd', 'pe', 'roe', 'debt', 'stability', 'volatility', 'drawdown', 'var', 'beta']} />
        </Card>
      )}

      {marketData && !comparing && (
        <Card title="Price data quality">
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-beige-300">
            <span>
              Last close: <b className="text-beige-50">{num(marketData.summary.last_close)} {marketData.currency}</b>
            </span>
            <span>
              Range: {marketData.summary.first_date} to {marketData.summary.last_date}
            </span>
            <span>
              Rows kept: {marketData.validation.output_rows}/{marketData.validation.input_rows}
            </span>
            <span>Issues found: {marketData.validation.issues.length}</span>
            <span>Coverage of requested period: {pct(marketData.validation.coverage_ratio, 0)}</span>
          </div>
        </Card>
      )}

      {task.report && (
        <Card title="Data limitations and uncertainty">
          <ul className="list-disc space-y-1 pl-5 text-sm text-beige-300">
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
            {task.source_documents.filter((s) => !['news', 'press_release'].includes(s.source_type)).map((s) => (
              <li key={s.source_id} className="flex flex-wrap justify-between gap-2">
                <span>
                  <span className="mr-2 rounded bg-ink-800 px-1.5 py-0.5 text-xs text-beige-300">{label(s.source_type)}</span>
                  {s.source_url ? (
                    <a href={s.source_url} target="_blank" rel="noreferrer" className="text-orange-400 hover:underline">
                      {s.title}
                    </a>
                  ) : (
                    s.title
                  )}
                </span>
                <span className="text-xs text-beige-500">retrieved {dateTime(s.retrieved_at)}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {task.status === 'Completed' && !comparing && (
        <SimilarCompanies ticker={task.ticker} market={task.market} period={task.requested_period} />
      )}
    </div>
  )
}

const STEPS = [
  ['market_data', 'Market data', 'Fetching and validating prices'],
  ['technical_analysis', 'Technical analysis', 'Indicators and trend model'],
  ['fundamental_analysis', 'Fundamental analysis', 'Financial statements, peers and stability model (the slowest step)'],
  ['news_analysis', 'News & sentiment', 'Yahoo Finance headlines and press releases'],
  ['risk_analysis', 'Risk analysis', 'Volatility, drawdown, conflicts between agents and scenarios'],
]

// Shown while the agents run, so the page is never just blank
function Progress({ results }) {
  const firstPending = STEPS.findIndex(([key]) => !results[key])
  return (
    <Card title="Research in progress">
      <p className="mb-4 text-sm text-beige-300">This usually takes around a minute. Results appear here as each agent finishes.</p>
      <ol className="space-y-3">
        {STEPS.map(([key, name, text], idx) => {
          const status = results[key]?.status
          const state = status === 'completed' ? 'done' : status === 'failed' ? 'failed' : idx === firstPending ? 'running' : 'waiting'
          return (
            <li key={key} className="flex items-center gap-3">
              <span className="grid h-6 w-6 shrink-0 place-items-center">
                {state === 'running' ? (
                  <span className="h-5 w-5 animate-spin rounded-full border-2 border-ink-600 border-t-orange-500" />
                ) : (
                  <span className={`grid h-5 w-5 place-items-center rounded-full text-[11px] font-bold ${state === 'done' ? 'bg-orange-500 text-ink-950' : state === 'failed' ? 'bg-rose-500/80 text-white' : 'border border-ink-600 text-beige-500'}`}>
                    {state === 'done' ? '✓' : state === 'failed' ? '!' : ''}
                  </span>
                )}
              </span>
              <span>
                <span className={`block text-sm font-medium ${state === 'waiting' ? 'text-beige-500' : 'text-beige-50'}`}>{name}</span>
                <span className="block text-xs text-beige-400">{text}</span>
              </span>
            </li>
          )
        })}
      </ol>
    </Card>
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
        <div className="flex flex-wrap items-center gap-2">
          <StabilityBadge stability={f.metrics.stability_model} />
          <span className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${assessmentStyle[i.overall_assessment]}`}>
            {label(i.overall_assessment)} · {i.confidence} confidence
          </span>
        </div>
      }
    >
      <p className="text-beige-200">{i.summary}</p>
      <StabilityNote s={f.metrics.stability_model} />
      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-6">
        <Tile label="P/E" value={mult(v.pe_ratio)} />
        <Tile label="P/B" value={mult(v.pb_ratio)} />
        <Tile label="ROE" value={pct(latest.roe)} />
        <Tile label="Net margin" value={pct(latest.net_margin)} />
        <Tile label="Debt/Equity" value={mult(latest.debt_to_equity)} />
        <Tile label="Revenue growth" value={pct(latest.revenue_growth)} />
      </div>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <ListBlock title="Strengths" items={i.strengths} tone="text-emerald-400" />
        <ListBlock title="Concerns" items={i.concerns} tone="text-rose-400" />
      </div>
      <p className="mt-4 text-xs text-beige-500">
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
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <Card title={`Financial metrics (${f.metrics.currency || ''})`} className="lg:col-span-2">
        {years.length === 0 ? (
          <p className="text-sm text-beige-400">No annual statements available.</p>
        ) : (
          <div className="-mx-5 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-beige-400">
                  <th className="px-5 py-2">Metric</th>
                  {years.map((y) => (
                    <th key={y.period_end} className="px-3 py-2 text-right">
                      FY {y.period_end}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-800">
                {METRIC_ROWS.map(([name, key, fmt]) => (
                  <tr key={key}>
                    <td className="px-5 py-1.5 text-beige-300">{name}</td>
                    {years.map((y) => (
                      <td key={y.period_end} className="px-3 py-1.5 text-right font-mono text-beige-50">
                        {fmt(y[key])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-xs text-beige-500">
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
              <dt className="font-semibold text-beige-100">{t}</dt>
              <dd className="text-beige-300">{text}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card title="Peer comparison">
        <p className="mb-3 text-sm text-beige-300">{i.peer_comparison}</p>
        {pc?.peers?.length > 0 && (
          <>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs uppercase tracking-wide text-beige-400">
                  <th className="py-1">Metric</th>
                  <th className="py-1 text-right">Company</th>
                  <th className="py-1 text-right">Peer median</th>
                  <th className="py-1 text-right">Position</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-800">
                {pc.comparisons.map((c) => {
                  const fmt = ['pe_ratio', 'pb_ratio', 'debt_to_equity'].includes(c.metric) ? mult : pct
                  return (
                    <tr key={c.metric}>
                      <td className="py-1.5 text-beige-300">{PEER_METRIC_NAMES[c.metric] || label(c.metric)}</td>
                      <td className="py-1.5 text-right font-mono">{fmt(c.company_value)}</td>
                      <td className="py-1.5 text-right font-mono">{fmt(c.peer_median)}</td>
                      <td className="py-1.5 text-right text-xs">{label(c.position)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-beige-500">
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
    <div className="rounded-lg bg-ink-850 px-3 py-2">
      <p className="text-xs text-beige-400">{l}</p>
      <p className="font-semibold text-beige-50">{value}</p>
    </div>
  )
}

function ListBlock({ title, items, tone }) {
  return (
    <div>
      <p className={`mb-1 text-sm font-semibold ${tone}`}>{title}</p>
      {items?.length ? (
        <ul className="list-disc space-y-0.5 pl-5 text-sm text-beige-300">
          {items.map((s, k) => (
            <li key={k}>{s}</li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-beige-500">None identified</p>
      )}
    </div>
  )
}

function TechnicalSection({ t, detailed }) {
  const a = t.analysis
  const i = t.interpretation
  return (
    <>
      <Card
        title="Technical analysis"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <TrendBadge trend={a.ml_trend} prefix="Last 20 days" />
            <SignalBadge signal={i.overall_signal} confidence={i.confidence} prefix={`Indicators (${a.period})`} />
          </div>
        }
      >
        <p className="text-beige-100">{i.summary}</p>
        <div className="mt-4">
          <IndicatorTiles analysis={a} />
        </div>
        <div className="mt-5">
          {detailed ? (
            <TechnicalChart series={a.series} currency={a.currency} />
          ) : (
            <PriceChart bars={a.series} currency={a.currency} />
          )}
        </div>
        <p className="mt-2 text-xs text-beige-500">
          Window {a.analysis_start} to {a.analysis_end} ({a.bars_in_window} trading days); indicators warmed up on{' '}
          {a.bars_total} days of history. Interpretation written by{' '}
          {t.generated_by === 'rule-based' ? 'rule-based fallback' : t.generated_by}. {t.disclaimer}
        </p>
        {t.ungrounded_numbers?.length > 0 && (
          <div className="mt-2">
            <Alert kind="warning">
              The explanation mentions numbers that don't match any calculated value ({t.ungrounded_numbers.join(', ')}).
              Rely on the tiles and chart.
            </Alert>
          </div>
        )}
      </Card>
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card title="What the indicators show">
          <dl className="space-y-3 text-sm">
            {[
              ['Trend', i.trend],
              ['Moving averages', i.moving_averages],
              ['Momentum', i.momentum],
              ['Volatility', i.volatility],
            ].map(([k, v]) => (
              <div key={k}>
                <dt className="font-semibold text-beige-100">{k}</dt>
                <dd className="text-beige-300">{v}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-4">
            <TrendDetails trend={a.trend} />
          </div>
        </Card>
        <Card title={detailed ? 'Predefined technical conditions' : 'Signals present now'}>
          <ConditionsTable conditions={detailed ? a.conditions : a.conditions.filter((c) => c.status === 'met')} />
        </Card>
      </div>
    </>
  )
}

function StabilityNote({ s }) {
  if (!s) return null
  if (!s.available)
    return <p className="mt-2 text-xs text-beige-500">Financial stability model not applied: {s.reason}.</p>
  return (
    <p className="mt-2 text-sm text-beige-300">
      <b className="text-beige-100">Financial stability model:</b> {s.display.toLowerCase()} - distress-risk score{' '}
      {Math.round(s.risk_probability * 100)}% (flagged at {Math.round(s.threshold * 100)}%), from debt, cash and liquidity
      ratios. {s.model.algorithm}, {(s.model.test_accuracy * 100).toFixed(1)}% test accuracy; trained on Taiwanese companies
      (1999-2009), so treat it as a warning light, not a rating.
      {s.imputed?.length > 0 && <span className="text-beige-500"> Missing inputs filled with typical values: {s.imputed.join(', ')}.</span>}
    </p>
  )
}

function FundamentalSimple({ f }) {
  const i = f.interpretation
  return (
    <Card title="In plain words">
      <dl className="grid gap-4 text-sm sm:grid-cols-2">
        {[
          ['Sales and profit', i.revenue_and_earnings],
          ['How profitable', i.profitability],
          ['Debt and stability', i.financial_stability],
          ['Compared with similar companies', i.peer_comparison],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="font-semibold text-beige-100">{k}</dt>
            <dd className="text-beige-300">{v}</dd>
          </div>
        ))}
      </dl>
    </Card>
  )
}
