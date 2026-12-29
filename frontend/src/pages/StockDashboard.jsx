import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { useData } from '../data.jsx'
import { fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'
import StockSearch from '../components/StockSearch.jsx'
import { PriceChart, RsiChart, MacdChart, VolumeChart } from '../components/TechCharts.jsx'
import { CategoryBars, Gauge, lvlColor } from '../components/RiskCharts.jsx'
import { Distribution } from '../components/NewsCharts.jsx'

const pc = (v, d = 1) => (v == null ? 'n/a' : (v * 100).toFixed(d) + '%')
const n2 = (v) => (v == null ? 'n/a' : Number(v).toFixed(2))
const Stat = ({ label, value }) => <div className="border-t border-ink pt-2"><p className="text-sm text-mute">{label}</p><p className="num mt-0.5 text-lg font-semibold">{value}</p></div>
const Sec = ({ title, to, link, children }) => <section className="mt-12"><div className="mb-3 flex items-baseline justify-between border-b border-ink pb-2"><h2 className="text-xl font-semibold tracking-tight">{title}</h2>{to && <Link to={to} className="text-sm text-cobalt underline underline-offset-4">{link}</Link>}</div>{children}</section>
const Missing = ({ to, what }) => <p className="py-3 text-mute">Not analysed yet. <Link to={to} className="text-cobalt underline underline-offset-4">Run the {what} analysis</Link>, or start a full research run above.</p>

export default function StockDashboard() {
  const { market, ticker } = useParams()
  const { saved, notify } = useData()
  const navigate = useNavigate()
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (ticker) { setD(null); setErr(''); api.stockDashboard(market, ticker).then(setD).catch((e) => setErr(e.message)) } }, [market, ticker])

  if (!ticker) return (
    <Page title="Stock dashboard">
      <p className="mb-6 max-w-prose font-serif text-lg text-mute">Pick a stock to see its price and indicator charts, fundamentals, news, risk and latest report in one place.</p>
      <StockSearch />
      {saved.length > 0 && <div className="mt-8"><p className="mb-2 text-sm font-medium">From your watchlist</p><div className="flex flex-wrap gap-2">{saved.map((s) => <Link key={s.saved_stock_id} to={`/dashboard/stock/${s.market}/${s.ticker}`} className="btn-line btn-sm num">{s.ticker}</Link>)}</div></div>}
    </Page>
  )
  if (err) return <Page title="Stock dashboard"><p className="text-loss">{err}</p></Page>
  if (!d) return <Page title="Stock dashboard"><p className="text-mute">Loading live data…</p></Page>

  async function research() {
    setBusy(true)
    try { const t = await api.runSupervisor({ request: `Full research report on ${d.ticker}`, ticker: d.ticker, market: d.market }); navigate(`/dashboard/research-run/${t.task_id}`) } catch (e) { notify?.(e.message, 'error'); setBusy(false) }
  }
  const T = d.technical?.result, F = d.fundamental?.result, N = d.news?.result, R = d.risk?.result, q = d.quote
  const name = T?.company || N?.company || R?.company || d.ticker
  return (
    <Page title={`${name} (${d.ticker})`} aside={d.market}>
      <div className="flex flex-wrap items-center gap-4">
        {q ? <p className="num text-3xl font-semibold">{q.price.toFixed(2)} <span className="text-base text-mute">{q.currency}</span>{q.previous_close ? <span className={'ml-3 text-lg ' + (q.price >= q.previous_close ? 'text-gain' : 'text-loss')}>{((q.price / q.previous_close - 1) * 100).toFixed(2)}%</span> : null}</p> : <p className="text-mute">Live quote unavailable right now.</p>}
        <button onClick={research} disabled={busy} className="btn-cobalt">{busy ? 'Starting…' : 'Run full research'}</button>
        {d.task && <Link to={`/dashboard/research-run/${d.task.task_id}`} className="btn-line">Latest research: {d.task.status}</Link>}
        {d.task?.has_report && <><a className="btn-line" href={`/api/supervisor/${d.task.task_id}/report.pdf`}>Report PDF</a><a className="btn-line" href={`/api/supervisor/${d.task.task_id}/report.md`}>Markdown</a></>}
      </div>
      {q && <p className="mt-1 text-sm text-mute">{q.source}, fetched {fmtDateTime(q.fetched_at)}</p>}

      <Sec title="Price and indicators" to="/dashboard/technical" link="Technical analysis">
        {!T ? <Missing to={`/dashboard/technical?ticker=${d.ticker}&market=${d.market}`} what="technical" /> : <>
          <p className="mb-3"><b>{T.verdict}</b> · RSI {T.latest.rsi14} · volatility {pc(T.latest.vol_ann20, 0)} · prices up to {T.as_of} · analysed {fmtDateTime(d.technical.created_at)}</p>
          <PriceChart c={T.chart} show={{ sma20: true, sma50: true, sma200: true }} /><RsiChart c={T.chart} /><MacdChart c={T.chart} /><VolumeChart c={T.chart} /></>}
      </Sec>
      <Sec title="Fundamentals" to="/dashboard/fundamental" link="Fundamental analysis">
        {!F ? <Missing to={`/dashboard/fundamental?ticker=${d.ticker}&market=${d.market}`} what="fundamental" /> : <>
          <div className="mb-4 grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-5"><Stat label="Net margin" value={pc(F.latest?.net_margin)} /><Stat label="Return on equity" value={pc(F.latest?.roe)} /><Stat label="Debt to equity" value={n2(F.latest?.debt_to_equity)} /><Stat label="P/E" value={n2(F.valuation?.pe)} /><Stat label="P/B" value={n2(F.valuation?.pb)} /></div>
          <ul className="divide-y divide-line border-y border-line">{F.signals.slice(0, 6).map((s, i) => <li key={i} className="py-2 text-sm"><b>{s.area}</b> ({s.tone}): {s.text}</li>)}</ul></>}
      </Sec>
      <Sec title="News and sentiment" to="/dashboard/news" link="News analysis">
        {!N ? <Missing to={`/dashboard/news?ticker=${d.ticker}&market=${d.market}`} what="news" /> : <>
          <p className="mb-3"><b className="capitalize">{N.overall_label}</b> sentiment ({N.overall_score >= 0 ? '+' : ''}{N.overall_score.toFixed(2)}) from {N.articles_used} stories in the last {N.lookback_days} days</p><Distribution counts={N.counts} />
          <ul className="mt-4 divide-y divide-line border-y border-line">{N.articles.slice(0, 6).map((a, i) => <li key={i} className="py-2 text-sm">{a.url ? <a href={a.url} target="_blank" rel="noopener noreferrer" className="font-medium underline">{a.title}</a> : <b>{a.title}</b>}<span className="num ml-2 text-mute">{a.date} · {a.source} · {a.sentiment}</span></li>)}</ul></>}
      </Sec>
      <Sec title="Risk" to="/dashboard/risk" link="Risk analysis">
        {!R ? <Missing to="/dashboard/risk" what="risk" /> : <div className="grid items-center gap-8 sm:grid-cols-[250px_1fr]"><div><Gauge score={R.risk.score} label="Risk score" /><p className="text-lg font-semibold" style={{ color: lvlColor(R.risk.level) }}>{R.risk.verdict}</p><p className="text-sm text-mute">Reliability {R.reliability.level.toLowerCase()} ({R.reliability.score}/100) · {R.conflicts.length} conflicting finding(s)</p></div><CategoryBars cats={R.risk.categories} /></div>}
      </Sec>
    </Page>
  )
}
