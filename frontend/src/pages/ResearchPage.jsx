import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Download } from 'lucide-react'
import { api, periodLabel } from '../api.js'
import { useData } from '../data.jsx'
import { fmtDate } from '../format.js'
import Page from '../components/Page.jsx'
import Status from '../components/Status.jsx'

export default function ResearchPage() {
  const { tasks, notify } = useData()
  const [q, setQ] = useState('')
  const [st, setSt] = useState('all')
  const [gone, setGone] = useState([])
  const rows = tasks.filter((t) => !gone.includes(t.task_id) && (st === 'all' || t.status === st) && (!q.trim() || (t.ticker + ' ' + t.company_name).toLowerCase().includes(q.trim().toLowerCase())))
  async function del(t) {
    if (!window.confirm(`Delete the research on ${t.ticker}? Its report and sources are removed too.`)) return
    try { await api.deleteTask(t.task_id); setGone((g) => [...g, t.task_id]) } catch (e) { notify?.(e.message, 'error') }
  }
  return (
    <Page title="Research history" aside={tasks.length ? `${tasks.length} total` : null}>
      {tasks.length === 0 ? (
        <p className="border-t border-ink py-6 text-mute">You have not run any research yet. Start from the <Link to="/dashboard/research-run" className="text-cobalt underline underline-offset-4">Research assistant</Link> or search a stock on the <Link to="/dashboard" className="text-cobalt underline underline-offset-4">overview</Link>.</p>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-end gap-4">
            <div><label htmlFor="h-q" className="label">Search company or ticker</label><input id="h-q" className="field" value={q} onChange={(e) => setQ(e.target.value)} /></div>
            <div><label htmlFor="h-s" className="label">Status</label><select id="h-s" className="field" value={st} onChange={(e) => setSt(e.target.value)}><option value="all">All</option>{['Completed', 'Partial', 'Failed', 'Processing', 'Pending'].map((s) => <option key={s}>{s}</option>)}</select></div>
            <span className="pb-3 text-sm text-mute">{rows.length} shown. Running tasks refresh by themselves.</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left">
              <thead className="border-b border-ink text-sm text-mute"><tr><th className="py-2.5 pr-4 font-medium">Company</th><th className="py-2.5 pr-4 font-medium">Market</th><th className="py-2.5 pr-4 font-medium">Period</th><th className="py-2.5 pr-4 font-medium">Started</th><th className="py-2.5 pr-4 font-medium">Status</th><th className="py-2.5 text-right font-medium">Actions</th></tr></thead>
              <tbody className="divide-y divide-line border-b border-line">
                {rows.map((t) => (
                  <tr key={t.task_id}>
                    <td className="py-4 pr-4"><p className="font-medium">{t.company_name}</p><p className="num text-sm text-mute">{t.ticker}</p></td>
                    <td className="py-4 pr-4">{t.market}</td><td className="py-4 pr-4">{periodLabel(t.analysis_period)}</td><td className="num py-4 pr-4">{fmtDate(t.created_at)}</td>
                    <td className="py-4 pr-4"><Status value={t.status} /></td>
                    <td className="py-4 text-right"><span className="inline-flex flex-wrap justify-end gap-2">
                      <Link to={`/dashboard/research-run/${t.task_id}`} className="btn-cobalt btn-sm">{t.status === 'Pending' || t.status === 'Processing' ? 'Watch' : 'Open'}</Link>
                      <Link to={`/dashboard/stock/${t.market}/${t.ticker}`} className="btn-line btn-sm">Dashboard</Link>
                      {t.has_report && <><a href={`/api/supervisor/${t.task_id}/report.pdf`} className="btn-line btn-sm inline-flex items-center gap-1"><Download size={13} />PDF</a><a href={`/api/supervisor/${t.task_id}/report.md`} className="btn-line btn-sm inline-flex items-center gap-1"><Download size={13} />MD</a></>}
                      {t.status !== 'Pending' && t.status !== 'Processing' && <button className="btn-line btn-sm" onClick={() => del(t)}>Delete</button>}
                    </span></td>
                  </tr>))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Page>
  )
}
