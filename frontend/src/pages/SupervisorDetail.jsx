import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Download } from 'lucide-react'
import { api } from '../api.js'
import { fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'
import ReportView from '../components/ReportView.jsx'
import WorkflowGraph from '../components/WorkflowGraph.jsx'
import { STATUS } from './SupervisorPage.jsx'

const TABS = ['Report', 'Workflow graph', 'Plan and progress', 'Agent trace', 'Conflicts', 'How it works']
const TS = { done: ['Done', '#2E9E6B'], done_with_warnings: ['Done, incomplete parts', '#E08A00'], unavailable: ['Unavailable', '#C0392B'], skipped: ['Skipped', '#5B6180'], pending: ['Pending', '#5B6180'], running: ['Running', '#2430D6'], retrying: ['Retrying', '#E08A00'] }
const SEV = { high: '#C0392B', moderate: '#E08A00', low: '#5B6180' }
const LVL = { info: '#5B6180', warning: '#E08A00', error: '#C0392B' }
const PATH = { Fundamental: 'fundamental', Technical: 'technical', News: 'news', Risk: 'risk' }
const Tag = ({ c, children }) => <span className="mr-2 inline-block border px-2 py-0.5 text-xs font-semibold" style={{ color: c, borderColor: c }}>{children}</span>

function Report({ r, d }) {
  const rep = r.report
  if (!rep && d.status !== 'Failed') return <div className="border-l-4 border-cobalt bg-cobalt/10 px-4 py-3">The research is still running. The report appears here when every step has finished. Watch the steps on the Plan and progress and Agent trace tabs.</div>
  if (!rep) return <div className="border-l-4 border-loss bg-loss/10 px-4 py-3">No analysis could be completed, so no report was written. See the Plan and progress and Agent trace tabs for the reasons.</div>
  function download() {
    const url = URL.createObjectURL(new Blob([rep.markdown], { type: 'text/markdown' }))
    const a = document.createElement('a'); a.href = url; a.download = `${d.ticker}-research-report.md`; a.click(); URL.revokeObjectURL(url)
  }
  if (rep.version === 2) return <ReportView rep={rep} runId={d.task_id} />
  return (
    <div>
      <div className="mb-6 flex flex-wrap items-center gap-4"><button onClick={download} className="btn-line btn-sm inline-flex items-center gap-2"><Download size={15} /> Download report (Markdown)</button>
        <span className="flex flex-wrap gap-3 text-sm">{Object.entries(r.links).map(([k, id]) => <Link key={k} to={`/dashboard/${PATH[k]}/${id}`} className="underline">Open {k.toLowerCase()} analysis</Link>)}</span></div>
      <div className="space-y-9">{rep.sections.map((s) => (
        <section key={s.title}><h3 className="mb-2 text-xl font-semibold tracking-tight">{s.title}</h3>
          <ul className="max-w-prose list-disc space-y-2 pl-5 font-serif text-[17px] leading-[1.65]">{s.paragraphs.map((p, i) => <li key={i}>{p}</li>)}</ul></section>))}</div>
    </div>
  )
}

function Plan({ r }) {
  return (
    <div className="overflow-x-auto"><table className="w-full min-w-[820px] text-left text-sm"><thead className="text-mute"><tr><th className="py-2 pr-3 font-medium">#</th><th className="py-2 pr-3 font-medium">Step</th><th className="py-2 pr-3 font-medium">Status</th><th className="py-2 pr-3 font-medium">Attempts</th><th className="py-2 pr-3 font-medium">Time</th><th className="py-2 font-medium">Issues</th></tr></thead>
      <tbody className="divide-y divide-line border-y border-line">{r.plan.map((p) => {
        const t = r.tasks[p.name]
        return (
          <tr key={p.name} className="align-top"><td className="num py-3 pr-3">{p.step}</td>
            <td className="py-3 pr-3"><p className="font-semibold">{p.name}</p><p className="max-w-xs text-mute">{p.purpose}</p><p className="max-w-xs text-xs text-mute">Why: {p.reason}{p.depends_on.length ? `; needs ${p.depends_on.join(', ')}` : ''}</p></td>
            <td className="py-3 pr-3">{t ? <Tag c={TS[t.status][1]}>{TS[t.status][0]}</Tag> : <Tag c="#2E9E6B">{r.report ? 'Done' : 'Not run'}</Tag>}</td>
            <td className="num py-3 pr-3">{t ? `${t.attempts} of ${t.max_attempts}` : ''}</td><td className="num py-3 pr-3">{t ? `${t.seconds}s` : ''}</td>
            <td className="max-w-xs py-3">{t && [...(t.status === 'unavailable' || t.status === 'skipped' ? t.errors : []), ...t.warnings].map((x, i) => <p key={i} className={t.status === 'unavailable' ? 'text-loss' : 'text-mute'}>{x}</p>)}{t?.analysis_id && p.name !== 'Market data' && <Link className="underline" to={`/dashboard/${PATH[p.name]}/${t.analysis_id}`}>Open analysis</Link>}</td></tr>)})}</tbody></table></div>
  )
}

function Trace({ r }) {
  return <ol className="space-y-1.5 border-l-2 border-line pl-4">{r.log.map((e, i) => <li key={i} className="text-sm"><span className="num text-mute">{e.t.slice(11, 19)}</span> <Tag c={LVL[e.level]}>{e.node.replace('_', ' ')}</Tag><span style={{ color: e.level === 'info' ? undefined : LVL[e.level] }}>{e.message}</span></li>)}</ol>
}

function Conflicts({ r }) {
  const c = r.conflicts
  if (!c) return <p className="text-mute">The conflict check did not run.</p>
  if (!c.items.length) return <p className="border-l-4 border-gain bg-gain/10 px-4 py-3">{c.note || `No contradictions were found between the ${c.checked.join(', ')} analyses. They share the same price history, so agreement is weaker evidence than it looks.`}</p>
  return <ul className="space-y-4">{c.items.map((x, i) => <li key={i} className="border-l-4 px-4 py-3" style={{ borderColor: SEV[x.severity], background: SEV[x.severity] + '14' }}><p><Tag c={SEV[x.severity]}>{x.severity}</Tag><b>{x.title}</b></p><p className="mt-1 text-sm text-mute">Between: {x.agents.join(' and ')}</p><p className="mt-2 max-w-prose">{x.text}</p><p className="mt-2 max-w-prose text-sm"><b>What to check:</b> {x.check}</p></li>)}</ul>
}

function How({ r }) {
  const steps = [['Understand the request', 'Finds the ticker, market, time period and which analyses are wanted.'], ['Plan the steps', 'Orders the tasks and adds dependencies (the Risk agent needs the other three).'], ['Select and assign a task', 'Hands the next pending task to its specialist agent.'], ['Run the agent', 'The specialist produces a structured result.'],
    ['Validate the output', 'Checks required fields, lengths and ranges. Incomplete output counts as a failure.'], ['Retry or give up', `Transient failures are retried up to ${r.max_retries} times with growing waits. Wrong symbols and too little data are not retried. A step that still fails is marked unavailable.`], ['Check conflicts', 'Compares the findings of the agents and lists disagreements.'], ['Write the report', 'Runs once every planned task is finished or marked unavailable, using only validated results.']]
  return <div className="max-w-prose"><p className="mb-4">The graph is drawn on the Workflow graph tab. Workflow engine: <b>{r.engine}</b>. The supervisor is a LangGraph state graph with a loop between running, validating and retrying each task.</p><ol className="list-decimal space-y-2 pl-5">{steps.map(([a, b]) => <li key={a}><b>{a}.</b> {b}</li>)}</ol>
    <p className="mt-4 border-l-4 border-line pl-4 text-sm text-mute">The supervisor never writes news, figures or findings itself. Everything in the report comes from an agent output that passed validation.</p></div>
}

export default function SupervisorDetail() {
  const { id } = useParams()
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const [tab, setTab] = useState(TABS[0])
  useEffect(() => {
    let stop = false, timer
    const load = () => api.supervisorItem(id).then((x) => { if (stop) return; setD(x); if (x.status === 'Pending' || x.status === 'Processing') timer = setTimeout(load, 2000) }).catch((e) => !stop && setErr(e.message))
    load()
    return () => { stop = true; clearTimeout(timer) }
  }, [id])
  if (err) return <Page title="Research assistant"><p className="text-loss">{err}</p><Link to="/dashboard/research-run" className="btn-line mt-4 inline-block">Back</Link></Page>
  if (!d) return <Page title="Research assistant"><p className="text-mute">Loading…</p></Page>
  const r = { links: {}, errors: {}, plan: [], tasks: {}, log: [], conflicts: null, report: null, engine: 'starting', max_retries: 2, understanding: {}, ...d.result }
  const running = d.status === 'Pending' || d.status === 'Processing'
  const [label, color] = STATUS[d.status] || [d.status, '#5B6180']
  const Body = { Report, 'Workflow graph': ({ r }) => <WorkflowGraph r={r} />, 'Plan and progress': Plan, 'Agent trace': Trace, Conflicts, 'How it works': How }[tab]
  return (
    <Page title={`${d.company_name} (${d.ticker})`} aside={`${d.completed_tasks} of ${d.total_tasks} steps done`}>
      <p className="mb-3 text-sm text-mute"><Link to="/dashboard/research-run" className="underline">All research runs</Link> · <Link to={`/dashboard/stock/${d.market}/${d.ticker}`} className="underline">Stock dashboard</Link> · {d.market} · run {fmtDateTime(d.created_at)} · engine: {r.engine}</p>
      <p className="mb-2 max-w-prose font-serif text-lg">“{d.request}”</p>
      <p className="mb-6 border-l-4 px-4 py-3 text-sm" style={{ borderColor: color, background: color + '14' }}><b>{label}.</b> {running ? ` Running: ${d.completed_tasks} of ${d.total_tasks || '…'} steps done. ` : ''}{r.understanding.interpretation}{d.status === 'Partial' && ' Some analyses are unavailable and are listed in the report; nothing was estimated in their place.'}{d.status === 'Failed' && ' No analysis could be completed.'}</p>
      <div role="tablist" className="mb-8 flex flex-wrap gap-1 border-b border-ink">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={'px-4 py-2.5 text-sm font-semibold ' + (tab === t ? 'bg-ink text-white' : 'hover:bg-line')}>{t}{t === 'Conflicts' && r.conflicts?.items?.length ? ` (${r.conflicts.items.length})` : ''}</button>)}</div>
      <Body r={r} d={d} />
    </Page>
  )
}
