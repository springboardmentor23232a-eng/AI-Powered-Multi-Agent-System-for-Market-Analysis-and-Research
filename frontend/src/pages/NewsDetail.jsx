import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ExternalLink } from 'lucide-react'
import { api } from '../api.js'
import { fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'
import { Badge, Distribution, EventBars, ScoreBar, Timeline, toneColor } from '../components/NewsCharts.jsx'

const TABS = ['Summary', 'Key events', 'Articles', 'Conflicts and uncertainty', 'Method']
const CERT = { official: ['Official filing', '#2430D6'], confirmed: ['Confirmed', '#2E9E6B'], reported: ['Reported', '#5B6180'], uncertain: ['Unconfirmed', '#E08A00'] }
const sg = (v) => (v >= 0 ? '+' : '') + v.toFixed(2)

function Stat({ label, value }) { return <div className="border-t border-ink pt-2"><p className="text-sm text-mute">{label}</p><p className="num mt-0.5 text-xl font-semibold capitalize">{value}</p></div> }
function Link2({ url, children }) { return url ? <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 underline">{children}<ExternalLink size={13} /></a> : <span>{children}</span> }

function Summary({ r }) {
  return (
    <div>
      <div className="mb-8 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
        <Stat label="Overall sentiment" value={r.overall_label} /><Stat label="Score (−1 to +1)" value={sg(r.overall_score)} /><Stat label="Stories analysed" value={r.articles_used} /><Stat label="Official filings" value={r.official_count} />
      </div>
      <div className="grid gap-10 lg:grid-cols-2">
        <div><h3 className="mb-3 text-lg font-semibold">Overall score</h3><ScoreBar score={r.overall_score} /><h3 className="mb-3 mt-8 text-lg font-semibold">Positive, neutral and negative stories</h3><Distribution counts={r.counts} /></div>
        <div><h3 className="mb-3 text-lg font-semibold">Events in the news</h3><EventBars rows={r.events_summary} /><p className="mt-2 text-xs text-mute">Bar length is the number of stories; colour is the average tone; the number is the average score.</p></div>
      </div>
      <h3 className="mb-2 mt-10 text-lg font-semibold">Sentiment by day</h3>
      <Timeline data={r.timeline} />
      <div className="mt-10 space-y-8">
        {Object.entries(r.sections).map(([t, lines]) => <section key={t}><h3 className="mb-2 text-xl font-semibold tracking-tight">{t}</h3><div className="max-w-prose space-y-2 font-serif text-[17px] leading-[1.7]">{lines.map((x, i) => <p key={i}>{x}</p>)}</div></section>)}
      </div>
      <p className="mt-10 max-w-prose border-l-4 border-line pl-4 text-sm text-mute">{r.disclaimer}</p>
    </div>
  )
}

function KeyEvents({ r }) {
  if (!r.key_events.length) return <p className="text-mute">No clear corporate events were detected in the headlines.</p>
  return (
    <ul className="divide-y divide-line border-y border-line">
      {r.key_events.map((e, i) => (
        <li key={i} className="py-5">
          <div className="flex flex-wrap items-center gap-2"><span className="font-semibold">{e.event}</span>{e.also.map((x) => <span key={x} className="text-sm text-mute">· {x}</span>)}<Badge color={toneColor(e.sentiment)}>{e.sentiment} {sg(e.score)}</Badge><Badge color={CERT[e.certainty][1]}>{CERT[e.certainty][0]}</Badge></div>
          <p className="mt-2 text-lg font-medium leading-snug">{e.title}</p>
          {e.summary && e.summary !== e.title && <p className="mt-1 max-w-prose font-serif">{e.summary}</p>}
          <p className="mt-2 max-w-prose border-l-4 border-cobalt pl-3 text-sm"><b>Why it may matter to investors:</b> {e.why_it_matters}</p>
          <p className="num mt-2 text-sm text-mute">{e.date} · <Link2 url={e.url}>{e.source}</Link2></p>
        </li>))}
    </ul>
  )
}

function Articles({ r }) {
  const [f, setF] = useState({ s: 'all', c: 'all', e: 'all' })
  const events = [...new Set(r.articles.flatMap((a) => a.events))]
  const rows = r.articles.filter((a) => (f.s === 'all' || a.sentiment === f.s) && (f.c === 'all' || a.certainty === f.c) && (f.e === 'all' || a.events.includes(f.e)))
  const sel = (k, opts, label) => <label className="text-sm">{label}<select className="field ml-2 !w-auto !py-1.5" value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })}><option value="all">All</option>{opts.map((o) => <option key={o} value={o}>{o}</option>)}</select></label>
  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-5">{sel('s', ['positive', 'neutral', 'negative'], 'Sentiment')}{sel('c', ['official', 'confirmed', 'reported', 'uncertain'], 'Certainty')}{sel('e', events, 'Event')}<span className="self-center text-sm text-mute">{rows.length} of {r.articles.length} stories</span></div>
      <ul className="divide-y divide-line border-y border-line">
        {rows.map((a, i) => (
          <li key={i} className="py-4">
            <div className="flex flex-wrap items-center gap-2"><Badge color={toneColor(a.sentiment)}>{a.sentiment} {sg(a.score)}</Badge><Badge color={CERT[a.certainty][1]}>{CERT[a.certainty][0]}</Badge>{a.events.map((x) => <span key={x} className="bg-line px-2 py-0.5 text-xs">{x}</span>)}</div>
            <p className="mt-1.5 font-medium leading-snug"><Link2 url={a.url}>{a.title}</Link2></p>
            {a.summary && a.summary !== a.title && <p className="mt-1 max-w-prose text-sm text-mute">{a.summary}</p>}
            <p className="num mt-1 text-sm text-mute">{a.date} · {a.source}{a.also_reported_by.length ? ` · also reported by ${a.also_reported_by.join(', ')}` : ''}{a.drivers.length ? ` · drivers: ${a.drivers.join(', ')}` : ''}</p>
          </li>))}
      </ul>
    </div>
  )
}

function Conflicts({ r }) {
  return (
    <div className="space-y-10">
      <section><h3 className="mb-3 text-xl font-semibold tracking-tight">Conflicting reports</h3>
        {r.conflicts.length === 0 ? <p className="text-mute">No conflicting reports were detected.</p> : <ul className="space-y-4">{r.conflicts.map((c, i) => (
          <li key={i} className="border-l-4 border-amber bg-amber/10 px-4 py-3"><p className="text-sm font-semibold">{c.type} · {c.event}</p><p className="mt-1 max-w-prose">{c.explanation}</p>
            {c.links.length > 0 && <p className="mt-2 flex flex-wrap gap-x-4 text-sm">{c.links.map((u, k) => <Link2 key={k} url={u}>Source {k + 1}</Link2>)}</p>}</li>))}</ul>}</section>
      <section><h3 className="mb-3 text-xl font-semibold tracking-tight">Uncertain or unconfirmed information</h3>
        {r.uncertain.length === 0 ? <p className="text-mute">No story relies on hedged wording.</p> : <ul className="divide-y divide-line border-y border-line">{r.uncertain.map((u, i) => (
          <li key={i} className="py-3"><p className="font-medium"><Link2 url={u.url}>{u.title}</Link2></p><p className="num text-sm text-mute">{u.date} · {u.source} · hedged wording: {u.reasons.join(', ')}</p></li>))}</ul>}</section>
    </div>
  )
}

function Method({ r }) {
  const e = r.engine, m = e.metrics?.blend_used_by_agent
  return (
    <div className="max-w-prose space-y-6">
      <section><h3 className="mb-1 text-lg font-semibold">Sentiment engine: {e.engine}</h3><p>{e.trained_on}.{m ? ` Held-out accuracy ${(m.accuracy * 100).toFixed(1)}% (macro F1 ${m.macro_f1}).` : ''}</p></section>
      <section><h3 className="mb-1 text-lg font-semibold">Sources used in this run</h3>
        <ul className="divide-y divide-line border-y border-line">{r.source_status.map((s) => <li key={s.source} className="flex justify-between gap-4 py-2 text-sm"><span>{s.source}</span><span className={s.ok ? '' : 'text-loss'}>{s.ok ? `${s.articles} items` : s.error}</span></li>)}</ul>
        <p className="mt-2 text-sm text-mute">Publishers in the final set: {r.sources.map((s) => `${s.source} (${s.count})`).join(', ')}</p></section>
      <section><h3 className="mb-1 text-lg font-semibold">How it works</h3><ol className="list-decimal space-y-1 pl-5 text-sm"><li>Retrieve recent items, keep the last {r.lookback_days} days, merge duplicate stories.</li><li>Score each story from −1 to +1 and label it positive (above +0.15), negative (below −0.15) or neutral.</li><li>Detect events (earnings, acquisitions, regulatory and more) and explain why each matters.</li><li>Mark certainty: official filing, confirmed, reported, or unconfirmed when hedged words appear.</li><li>Compare stories on the same event to find conflicts, then compute a recency-weighted overall score.</li></ol></section>
      <p className="border-l-4 border-line pl-4 text-sm text-mute">{r.disclaimer}</p>
    </div>
  )
}

export default function NewsDetail() {
  const { id } = useParams()
  const [a, setA] = useState(null)
  const [err, setErr] = useState('')
  const [tab, setTab] = useState(TABS[0])
  useEffect(() => { api.newsItem(id).then(setA).catch((e) => setErr(e.message)) }, [id])
  if (err) return <Page title="News and sentiment"><p className="text-loss">{err}</p><Link to="/dashboard/news" className="btn-line mt-4 inline-block">Back</Link></Page>
  if (!a) return <Page title="News and sentiment"><p className="text-mute">Loading…</p></Page>
  const r = a.result
  const sample = r.source_status.some((s) => s.source === 'Local file')
  return (
    <Page title={`${a.company_name} (${a.ticker})`} aside={`Newest story ${a.as_of}`}>
      <p className="mb-4 text-sm text-mute"><Link to="/dashboard/news" className="underline">All news analyses</Link> · {a.market} · last {r.lookback_days} days · run {fmtDateTime(a.created_at)}</p>
      {sample && <p className="mb-6 border-l-4 border-amber bg-amber/10 px-4 py-3 text-sm font-medium">These stories come from a local file (data/news). The bundled sample is synthetic and only for testing the agent offline.</p>}
      <div role="tablist" className="mb-8 flex flex-wrap gap-1 border-b border-ink">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={'px-4 py-2.5 text-sm font-semibold ' + (tab === t ? 'bg-ink text-white' : 'hover:bg-line')}>{t}</button>)}</div>
      {tab === 'Summary' && <Summary r={r} />}{tab === 'Key events' && <KeyEvents r={r} />}{tab === 'Articles' && <Articles r={r} />}{tab === 'Conflicts and uncertainty' && <Conflicts r={r} />}{tab === 'Method' && <Method r={r} />}
    </Page>
  )
}
