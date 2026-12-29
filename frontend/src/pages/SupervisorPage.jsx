import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { MARKETS, api } from '../api.js'
import { useData } from '../data.jsx'
import { fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'

const EXAMPLES = ['Full research report on AAPL', 'Technical analysis of MSFT over the last 6 months', 'RELIANCE news and risk', 'Is TSLA risky? Compare fundamentals with the price trend']
export const STATUS = { Completed: ['Completed', '#2E9E6B'], Partial: ['Partial', '#E08A00'], Failed: ['Failed', '#C0392B'], Processing: ['Running', '#2430D6'], Pending: ['Starting', '#5B6180'] }

export default function SupervisorPage() {
  const { prefs } = useData()
  const navigate = useNavigate()
  const [list, setList] = useState(null)
  const [request, setRequest] = useState('')
  const [ticker, setTicker] = useState('')
  const [market, setMarket] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { api.supervisorList().then(setList).catch((e) => setError(e.message)) }, [])

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (request.trim().length < 2) return setError('Describe what you want researched.')
    setBusy(true)
    try { const r = await api.runSupervisor({ request: request.trim(), ticker: ticker.trim() || null, market: market || null }); navigate(`/dashboard/research-run/${r.task_id}`) }
    catch (err) { setError(err.message); setBusy(false) }
  }

  return (
    <Page title="Research assistant" aside={list?.length ? `${list.length} ${list.length === 1 ? 'run' : 'runs'}` : null}>
      <p className="max-w-prose font-serif text-lg leading-relaxed text-mute">
        Describe what you want to know. The Supervisor Agent understands the request, plans the steps, assigns them to the Fundamental, Technical, News and Risk agents, checks every result, retries failed steps, flags conflicting findings, and writes one report. If an agent cannot get its data, that analysis is marked unavailable and nothing is invented to fill the gap.
      </p>
      <section className="mt-10">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">New research request</h2>
        <form onSubmit={submit} className="space-y-4">
          <div><label htmlFor="s-req" className="label">Your request</label><textarea id="s-req" rows={3} className="field" value={request} onChange={(e) => setRequest(e.target.value)} placeholder="For example: Full research report on AAPL" maxLength={1000} /></div>
          <div className="grid gap-4 sm:grid-cols-[1fr_180px_auto] sm:items-end">
            <div><label htmlFor="s-t" className="label">Ticker (optional, if not in the request)</label><input id="s-t" className="field" value={ticker} onChange={(e) => setTicker(e.target.value)} autoComplete="off" /></div>
            <div><label htmlFor="s-m" className="label">Market (optional)</label><select id="s-m" className="field" value={market} onChange={(e) => setMarket(e.target.value)}><option value="">Detect ({prefs.market})</option>{MARKETS.map((m) => <option key={m.id} value={m.id}>{m.id}</option>)}</select></div>
            <button className="btn-cobalt !py-3" disabled={busy}>{busy ? 'Agents working…' : 'Start research'}</button>
          </div>
        </form>
        <div className="mt-4 flex flex-wrap gap-2">{EXAMPLES.map((x) => <button key={x} type="button" onClick={() => setRequest(x)} className="btn-line btn-sm">{x}</button>)}</div>
        <p className="mt-3 text-sm text-mute">A full report runs four agents and can take 30 to 90 seconds with live data, longer if a step has to be retried.</p>
        {error && <p role="alert" className="mt-4 flex items-start gap-2.5 border-l-4 border-loss bg-loss/10 px-4 py-3 text-sm font-medium text-loss"><AlertCircle size={18} className="mt-px shrink-0" /> {error}</p>}
      </section>
      <section className="mt-14">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">Previous runs</h2>
        {list === null ? <p className="py-4 text-mute">Loading…</p> : list.length === 0 ? <p className="py-4 text-mute">No runs yet.</p> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left"><thead className="text-sm text-mute"><tr><th className="py-2.5 pr-4 font-medium">Company</th><th className="py-2.5 pr-4 font-medium">Request</th><th className="py-2.5 pr-4 font-medium">Run</th><th className="py-2.5 pr-4 font-medium">Result</th><th /></tr></thead>
            <tbody className="divide-y divide-line border-y border-line">{list.map((a) => (
              <tr key={a.task_id}><td className="py-4 pr-4"><p className="font-medium">{a.company_name}</p><p className="num text-sm text-mute">{a.ticker}, {a.market}</p></td>
                <td className="max-w-xs py-4 pr-4 text-sm">{a.request}</td><td className="num whitespace-nowrap py-4 pr-4 text-sm">{fmtDateTime(a.created_at)}</td>
                <td className="py-4 pr-4"><span className="inline-flex items-center gap-2 text-sm font-medium"><span className="h-2 w-2 rounded-full" style={{ background: STATUS[a.status][1] }} />{STATUS[a.status][0]} <span className="num text-mute">{a.completed_tasks}/{a.total_tasks}</span></span></td>
                <td className="py-4 text-right"><Link to={`/dashboard/research-run/${a.task_id}`} className="btn-cobalt btn-sm">Open</Link></td></tr>))}</tbody></table></div>)}
      </section>
    </Page>
  )
}
