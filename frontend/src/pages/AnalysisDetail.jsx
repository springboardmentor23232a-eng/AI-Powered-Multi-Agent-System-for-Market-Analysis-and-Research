import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { currencyMoney, fmtDate, fmtDateTime, mult, pct, ratio } from '../format.js'
import Page from '../components/Page.jsx'
import { Check, X } from 'lucide-react'
import YearBars from '../components/YearBars.jsx'

const TABS = ['Summary', 'Financial history', 'Peers', 'AI model', 'Data issues']
const TONE = { positive: 'bg-gain', caution: 'bg-amber', neutral: 'bg-mute' }
const KIND = { missing: 'Missing', inconsistent: 'Inconsistent', note: 'Note' }
const KIND_DOT = { missing: 'bg-amber', inconsistent: 'bg-loss', note: 'bg-mute' }

function Stat({ label, value }) {
  return (
    <div className="border-t border-ink pt-2">
      <p className="text-sm text-mute">{label}</p>
      <p className="num mt-0.5 text-xl font-semibold">{value}</p>
    </div>
  )
}

function Summary({ r }) {
  return (
    <div>
      <ul className="divide-y divide-line border-y border-line">
        {r.signals.map((s) => (
          <li key={s.area} className="grid gap-1 py-3 sm:grid-cols-[190px_1fr] sm:gap-4">
            <span className="flex items-center gap-2.5 font-semibold"><span className={'h-2.5 w-2.5 rounded-full ' + TONE[s.tone]} />{s.area}</span>
            <span>{s.text}</span>
          </li>
        ))}
      </ul>
      <div className="mt-10 space-y-9">
        {Object.entries(r.sections).map(([title, lines]) => (
          <section key={title}>
            <h3 className="mb-2 text-xl font-semibold tracking-tight">{title}</h3>
            <div className="max-w-prose space-y-2 font-serif text-[17px] leading-[1.7]">{lines.map((t, i) => <p key={i}>{t}</p>)}</div>
          </section>
        ))}
      </div>
      <p className="mt-10 max-w-prose border-l-4 border-line pl-4 text-sm text-mute">{r.disclaimer}</p>
    </div>
  )
}

function History({ r }) {
  const cur = r.currency, ys = [...r.years].reverse()
  const rows = [
    ['Revenue', 'revenue', (v) => currencyMoney(v, cur)], ['Revenue growth', 'revenue_growth', pct],
    ['Net income', 'net_income', (v) => currencyMoney(v, cur)], ['Net income growth', 'earnings_growth', pct],
    ['Gross margin', 'gross_margin', pct], ['Operating margin', 'operating_margin', pct], ['Net margin', 'net_margin', pct],
    ['Return on equity', 'roe', pct], ['Return on assets', 'roa', pct],
    ['Debt to equity', 'debt_to_equity', ratio], ['Interest cover (times)', 'interest_coverage', (v) => (v == null ? '-' : v.toFixed(1))],
    ['Current ratio', 'current_ratio', ratio], ['Free cash flow', 'free_cash_flow', (v) => currencyMoney(v, cur)],
    ['Earnings per share', 'eps', (v) => (v == null ? '-' : v.toFixed(2))],
  ].filter(([, k]) => r.years.some((y) => r.series[k][y] != null))
  const g = r.growth
  return (
    <div>
      <YearBars years={r.years} revenue={r.series.revenue} income={r.series.net_income} currency={cur} />
      <div className="mt-8 overflow-x-auto">
        <table className="w-full min-w-[560px] text-left">
          <thead className="border-b border-ink text-sm text-mute">
            <tr><th className="py-2.5 pr-4 font-medium">Fiscal year ending</th>{ys.map((y) => <th key={y} className="num py-2.5 pl-4 text-right font-medium">{fmtDate(y)}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-line border-b border-line">
            {rows.map(([label, k, f]) => (
              <tr key={k}><td className="py-3 pr-4">{label}</td>{ys.map((y) => <td key={y} className="num py-3 pl-4 text-right">{f(r.series[k][y])}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      {g.intervals >= 1 && (
        <p className="mt-4 text-sm text-mute">
          Across {r.years.length} fiscal years: revenue compound annual growth {pct(g.revenue_cagr)}, net income compound annual growth {pct(g.net_income_cagr)}.
        </p>
      )}
    </div>
  )
}

function Peers({ r, a }) {
  const p = r.peers
  const cols = [['Revenue growth', 'revenue_growth', pct], ['Net margin', 'net_margin', pct], ['ROE', 'roe', pct], ['Debt to equity', 'debt_to_equity', ratio], ['P/E', 'pe', mult], ['P/B', 'pb', mult]]
  return (
    <div>
      <p className="max-w-prose font-serif text-lg text-mute">{p.message}</p>
      {p.rows.length > 0 && (
        <div className="mt-6 overflow-x-auto">
          <table className="w-full min-w-[620px] text-left">
            <thead className="border-b border-ink text-sm text-mute">
              <tr><th className="py-2.5 pr-4 font-medium">Company</th>{cols.map(([l]) => <th key={l} className="py-2.5 pl-4 text-right font-medium">{l}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-line border-b border-line">
              <tr className="bg-cobalt/5 font-semibold"><td className="py-3 pr-4 pl-2">{a.company_name} <span className="num text-sm font-normal text-mute">{a.ticker}</span></td>{cols.map(([, k, f]) => <td key={k} className="num py-3 pl-4 text-right">{f(r.latest[k])}</td>)}</tr>
              {p.rows.map((x) => (
                <tr key={x.ticker}><td className="py-3 pr-4 pl-2">{x.company} <span className="num text-sm text-mute">{x.ticker}</span></td>{cols.map(([, k, f]) => <td key={k} className="num py-3 pl-4 text-right">{f(x.metrics[k])}</td>)}</tr>
              ))}
              <tr className="text-mute"><td className="py-3 pr-4 pl-2">Peer median</td>{cols.map(([, k, f]) => <td key={k} className="num py-3 pl-4 text-right">{f(p.median[k])}</td>)}</tr>
            </tbody>
          </table>
        </div>
      )}
      {p.comparison.length > 0 && <ul className="mt-6 max-w-prose list-disc space-y-1.5 pl-5 font-serif text-[17px]">{p.comparison.map((c) => <li key={c.metric}>{c.text}</li>)}</ul>}
      {p.suggestions.length > 0 && (
        <div className="mt-8">
          <p className="mb-2 text-sm font-medium">Collect data for these to compare</p>
          <div className="flex flex-wrap gap-2">
            {p.suggestions.map((s) => <Link key={s} to={`/dashboard/market-data?ticker=${s}&market=${a.market}`} className="btn-line btn-sm num">{s}</Link>)}
          </div>
          <p className="mt-2 text-sm text-mute">Peers are companies in the same sector that you have collected data for. Run this analysis again afterwards to include them.</p>
        </div>
      )}
    </div>
  )
}

const STATUS = {
  validated: ['Validated', 'bg-gain'], low_confidence: ['Low confidence', 'bg-amber'], conflict: ['Conflict with the rules', 'bg-loss'],
}

function Bar({ label, p }) {
  return (
    <div className="grid grid-cols-[130px_1fr_48px] items-center gap-3 text-sm">
      <span>{label}</span>
      <div className="relative h-2.5 bg-line"><div className="h-full bg-cobalt" style={{ width: `${p * 100}%` }} /><i className="absolute left-1/2 top-[-3px] h-4 w-px bg-ink" /></div>
      <span className="num text-right font-semibold">{(p * 100).toFixed(0)}%</span>
    </div>
  )
}

function Model({ ml }) {
  if (!ml || !ml.available) return <p className="max-w-prose font-serif text-lg text-mute">{ml?.reason || 'The models were not run for this analysis.'}</p>
  const v = ml.validation, [stLabel, stDot] = STATUS[v.status]
  const synthetic = ml.trained_on.toLowerCase().includes('synthetic')
  return (
    <div className="space-y-10">
      <p className={'max-w-prose border-l-4 px-4 py-3 text-sm ' + (synthetic ? 'border-amber bg-amber/10' : 'border-line bg-white')}>
        <strong>Trained on:</strong> {ml.trained_on}. {synthetic && 'The score shows how the method works. It says nothing reliable about this real company until the models are retrained on real data.'}
        {' '}Held-out accuracy {pct(ml.test_accuracy)} against {pct(ml.baseline_accuracy)} for guessing, AUC {ml.test_auc.toFixed(2)}. {ml.trained_rows.toLocaleString()} rows. {ml.split.charAt(0).toUpperCase() + ml.split.slice(1)}.
      </p>

      <section>
        <div className="flex flex-wrap items-end gap-x-8 gap-y-2">
          <div><p className="text-sm text-mute">Model score</p><p className="num text-5xl font-semibold tracking-tight">{(ml.ensemble * 100).toFixed(0)}%</p></div>
          <p className="pb-1.5 text-lg font-semibold capitalize">{ml.label}</p>
          <p className="flex items-center gap-2 pb-1.5 font-semibold"><span className={'h-2.5 w-2.5 rounded-full ' + stDot} />{stLabel}</p>
        </div>
        <p className="mt-3 max-w-prose font-serif text-[17px] leading-[1.7]">{v.summary}</p>
        <p className="mt-2 max-w-prose text-sm text-mute">The score is the models' estimate of the chance that a company with these figures had above-median profitability (net margin) in the next fiscal year. Above 55% is read as favourable and below 45% as unfavourable.</p>
        <div className="mt-6 max-w-xl space-y-3">
          <Bar label="XGBoost" p={ml.xgboost} /><Bar label="Random forest" p={ml.random_forest} /><Bar label="Average of both" p={ml.ensemble} />
        </div>
      </section>

      <section>
        <h3 className="mb-2 text-xl font-semibold tracking-tight">Rule-based validation</h3>
        <p className="mb-3 text-sm text-mute">Models read as {v.model_verdict}. Rule-based analysis reads as {v.rule_verdict}.</p>
        <ul className="divide-y divide-line border-y border-line">
          {v.checks.map((c) => (
            <li key={c.name} className="grid gap-1 py-3 sm:grid-cols-[28px_300px_1fr] sm:gap-3">
              {c.passed ? <Check size={18} className="text-gain" /> : <X size={18} className="text-loss" />}
              <span className="font-semibold">{c.name}</span><span className="text-mute">{c.detail}</span>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3 className="mb-2 text-xl font-semibold tracking-tight">What moved the XGBoost score</h3>
        <ul className="divide-y divide-line border-y border-line">
          {ml.drivers.map((d) => (
            <li key={d.feature} className="grid grid-cols-[1fr_auto] gap-4 py-2.5">
              <span>{d.label} <span className="num text-mute">{d.value == null ? '' : Math.abs(d.value) >= 100 ? d.value.toFixed(0) : d.value.toFixed(2)}</span></span>
              <span className={'text-sm font-semibold ' + (d.effect > 0 ? 'text-gain' : 'text-loss')}>{d.effect > 0 ? 'Raises' : 'Lowers'} the score</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}

function Issues({ r }) {
  if (r.data_issues.length === 0) return <p className="max-w-prose font-serif text-lg text-mute">No missing or inconsistent figures were found in the financial statements.</p>
  return (
    <div>
      <p className="mb-4 max-w-prose font-serif text-lg text-mute">The agent checks that the statements are complete and that their figures agree with each other. Ratios that depend on a missing figure are left out instead of guessed.</p>
      <ul className="divide-y divide-line border-y border-line">
        {r.data_issues.map((i, n) => (
          <li key={n} className="grid gap-1 py-3 sm:grid-cols-[150px_1fr] sm:gap-4">
            <span className="flex items-center gap-2.5 font-semibold"><span className={'h-2.5 w-2.5 rounded-full ' + KIND_DOT[i.kind]} />{KIND[i.kind]}</span>
            <span>{i.message}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function AnalysisDetail() {
  const { id } = useParams()
  const [a, setA] = useState(null)
  const [error, setError] = useState('')
  const [tab, setTab] = useState('Summary')
  useEffect(() => { api.analysis(id).then(setA).catch((e) => setError(e.message)) }, [id])

  if (error) return <Page><p className="text-loss">{error}</p><Link to="/dashboard/fundamental" className="mt-4 inline-block text-cobalt underline underline-offset-4">Back to analyses</Link></Page>
  if (!a) return <Page><p className="text-mute">Loading…</p></Page>
  const r = a.result, L = r.latest, issues = r.data_issues.filter((i) => i.kind !== 'note').length

  return (
    <Page>
      <Link to="/dashboard/fundamental" className="text-sm font-medium text-cobalt underline underline-offset-4">All analyses</Link>
      <div className="mt-4 flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
        <div>
          <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">{a.company_name}</h1>
          <p className="num mt-2 text-mute">{a.ticker}, {a.market}, latest fiscal year ending {fmtDate(a.fiscal_year)}</p>
        </div>
        <div className="text-sm">
          <p className="font-medium">{a.source}</p>
          <p className="num text-mute">Run {fmtDateTime(a.created_at)}</p>
          <Link to={`/dashboard/market-data/${a.collection_id}`} className="mt-1 inline-block text-cobalt underline underline-offset-4">View the data used</Link>
        </div>
      </div>

      <div className="mt-8 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label="Revenue growth" value={pct(L.revenue_growth)} />
        <Stat label="Net margin" value={pct(L.net_margin)} />
        <Stat label="Return on equity" value={pct(L.roe)} />
        <Stat label="Debt to equity" value={ratio(L.debt_to_equity)} />
        <Stat label="P/E" value={mult(L.pe)} />
        <Stat label="P/B" value={mult(L.pb)} />
      </div>

      <div className="mt-12 flex flex-wrap gap-1 border-b border-line" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={'-mb-px border-b-2 px-4 py-2.5 text-sm font-semibold ' + (tab === t ? 'border-cobalt text-cobalt' : 'border-transparent text-mute hover:text-ink')}>
            {t}{t === 'Data issues' && issues > 0 ? ` (${issues})` : ''}
          </button>
        ))}
      </div>
      <div className="pt-6">
        {tab === 'Summary' && <Summary r={r} />}
        {tab === 'Financial history' && <History r={r} />}
        {tab === 'Peers' && <Peers r={r} a={a} />}
        {tab === 'AI model' && <Model ml={r.ml} />}
        {tab === 'Data issues' && <Issues r={r} />}
      </div>
    </Page>
  )
}
