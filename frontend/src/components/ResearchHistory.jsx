import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FileCode2, FileDown, FileText, RotateCcw, Search, Sheet, Trash2 } from 'lucide-react'
import { Research } from '../api'
import { RiskBadge, RouteChip } from './Badge'
import { SkeletonRows } from './Skeleton'
import { Alert, StatusBadge } from './ui'
import { dateTime } from '../format'

const PAGE = 20
const STATUSES = ['Completed', 'Partial', 'Processing', 'Pending', 'Failed']
const ROUTES = [['full', 'Full analysis'], ['focus', 'Focus'], ['comparison', 'Comparison']]
const RUNNING = ['Pending', 'Processing']
const field = 'rounded-lg border border-white/10 bg-ink-900/70 px-3 py-2 text-sm text-beige-100 outline-none focus:border-orange-400/60'

// Previous research reports: search, filters, sort, 20 at a time, and per-row open / re-run / downloads / delete.
export default function ResearchHistory({ empty }) {
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [route, setRoute] = useState('')
  const [sort, setSort] = useState('newest')
  const [data, setData] = useState(null)
  const [more, setMore] = useState(false)
  const [error, setError] = useState('')
  const [confirm, setConfirm] = useState(null)
  const [busy, setBusy] = useState('')
  const count = useRef(PAGE)

  useEffect(() => {
    const t = setTimeout(() => setQuery(q.trim()), 300)
    return () => clearTimeout(t)
  }, [q])

  const load = useCallback((limit = PAGE) => Research.history({ q: query, status, route, sort, offset: 0, limit })
    .then((d) => { count.current = Math.max(PAGE, d.items.length); setData(d) })
    .catch((e) => { setError(e.message); setData({ items: [], total: 0, all_total: 0, has_more: false }) }), [query, status, route, sort])
  useEffect(() => { load(PAGE) }, [load])

  // While a task is still running, refresh what is on screen
  useEffect(() => {
    if (!data?.items.some((t) => RUNNING.includes(t.status))) return
    const t = setInterval(() => load(count.current), 3000)
    return () => clearInterval(t)
  }, [data, load])

  const loadMore = async () => {
    setMore(true)
    try {
      const d = await Research.history({ q: query, status, route, sort, offset: data.items.length, limit: PAGE })
      setData((prev) => ({ ...d, items: [...prev.items, ...d.items] }))
      count.current = data.items.length + d.items.length
    } catch (e) {
      setError(e.message)
    } finally {
      setMore(false)
    }
  }

  const act = async (key, fn) => {
    setBusy(key)
    setError('')
    try { await fn() } catch (e) { setError(e.message) } finally { setBusy('') }
  }
  const rerun = (t) => act(`rerun:${t.task_id}`, async () => {
    const task = await Research.rerun(t.task_id)
    navigate(`/research/${task.task_id}`)
  })
  const remove = (t) => act(`del:${t.task_id}`, async () => {
    await Research.remove(t.task_id)
    setConfirm(null)
    await load(count.current)
  })
  const download = (t, ext) => act(`${ext}:${t.task_id}`, () => Research.download(t.task_id, ext))

  const filtered = query || status || route
  const clear = () => { setQ(''); setQuery(''); setStatus(''); setRoute('') }

  if (data && data.all_total === 0 && !filtered) return empty

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <label className="relative min-w-[200px] flex-1">
          <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-beige-500" aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search ticker, company or request" aria-label="Search research history"
            className={`${field} w-full pl-8`} />
        </label>
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status" className={field}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s}{data?.status_counts?.[s] ? ` (${data.status_counts[s]})` : ''}</option>)}
        </select>
        <select value={route} onChange={(e) => setRoute(e.target.value)} aria-label="Filter by routing" className={field}>
          <option value="">All routing</option>
          {ROUTES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort by date" className={field}>
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
        </select>
      </div>
      <Alert>{error}</Alert>
      {data === null ? <SkeletonRows rows={4} /> : data.items.length === 0 ? (
        <p className="py-6 text-center text-sm text-beige-400">
          No research matches these filters. <button type="button" onClick={clear} className="font-medium text-orange-400 hover:underline">Clear filters</button>
        </p>
      ) : (
        <>
          <p className="mb-2 text-xs text-beige-500">{data.total} of {data.all_total} report{data.all_total === 1 ? '' : 's'}{filtered ? ' match' : ''}</p>
          <div className="-mx-5 overflow-x-auto">
            <table className="w-full min-w-[860px] text-sm">
              <thead className="text-left text-[11px] uppercase tracking-[0.1em] text-beige-500">
                <tr>
                  <th className="px-5 py-2 font-medium">Company</th>
                  <th className="px-2 py-2 font-medium">Request</th>
                  <th className="px-2 py-2 font-medium">Routing</th>
                  <th className="px-2 py-2 font-medium">Date</th>
                  <th className="px-2 py-2 font-medium">Status</th>
                  <th className="px-2 py-2 font-medium">Risk</th>
                  <th className="px-5 py-2 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((t) => {
                  const running = RUNNING.includes(t.status)
                  return (
                    <tr key={t.task_id} className="border-t border-white/[0.05] align-top hover:bg-white/[0.03]">
                      <td className="px-5 py-3">
                        <Link to={`/research/${t.task_id}`} className="font-semibold text-beige-50 hover:text-orange-300">
                          {t.mode === 'comparison' && t.companies.length ? t.companies.join(' vs ') : t.ticker}
                        </Link>
                        <div className="text-xs text-beige-400">{t.company_name && t.mode !== 'comparison' ? `${t.company_name} · ` : ''}{t.market} · {t.period}</div>
                      </td>
                      <td className="max-w-[240px] px-2 py-3 text-beige-300">
                        <span className="line-clamp-2" title={t.request_text || 'Structured form'}>{t.request_text ? `“${t.request_text}”` : <span className="text-beige-500">Structured form</span>}</span>
                      </td>
                      <td className="px-2 py-3"><RouteChip mode={t.mode} scope={t.scope} size="xs" /></td>
                      <td className="tnum whitespace-nowrap px-2 py-3 text-beige-400">{dateTime(t.created_at)}</td>
                      <td className="px-2 py-3">
                        <StatusBadge status={t.status} />
                        {t.status === 'Failed' && t.error_message && <p className="mt-1 max-w-[200px] text-xs text-rose-300/90" title={t.error_message}>{t.error_message.slice(0, 90)}{t.error_message.length > 90 ? '…' : ''}</p>}
                        {t.status === 'Partial' && t.report_note && <p className="mt-1 max-w-[200px] text-xs text-amber-200/80">{t.report_note}</p>}
                      </td>
                      <td className="px-2 py-3">{t.risk_level ? <RiskBadge level={t.risk_level} size="xs" prefix="" /> : <span className="text-xs text-beige-500">{t.mode === 'full' || t.scope?.includes('risk') ? 'n/a' : 'not requested'}</span>}</td>
                      <td className="px-5 py-3">
                        {confirm === t.task_id ? (
                          <div className="flex items-center justify-end gap-2 text-xs">
                            <span className="text-beige-300">Delete this report?</span>
                            <button type="button" onClick={() => remove(t)} disabled={busy === `del:${t.task_id}`} className="glass glass-danger rounded-md px-2 py-1 font-medium">Delete</button>
                            <button type="button" onClick={() => setConfirm(null)} className="glass glass-ghost rounded-md px-2 py-1">Cancel</button>
                          </div>
                        ) : (
                          <div className="flex items-center justify-end gap-1">
                            <Link to={`/research/${t.task_id}`} className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-orange-400 hover:bg-white/[0.05]"><FileText size={13} />Open</Link>
                            {t.has_report && <>
                              <IconBtn label="Download PDF" onClick={() => download(t, 'pdf')} busy={busy === `pdf:${t.task_id}`}><FileDown size={14} /></IconBtn>
                              <IconBtn label="Download Markdown (.md)" onClick={() => download(t, 'md')} busy={busy === `md:${t.task_id}`}><FileCode2 size={14} /></IconBtn>
                              <IconBtn label="Download Excel" onClick={() => download(t, 'xlsx')} busy={busy === `xlsx:${t.task_id}`}><Sheet size={14} /></IconBtn>
                            </>}
                            <IconBtn label="Re-run the same request" onClick={() => rerun(t)} busy={busy === `rerun:${t.task_id}`}><RotateCcw size={14} /></IconBtn>
                            <IconBtn label={running ? 'Still running: cannot delete yet' : 'Delete'} onClick={() => setConfirm(t.task_id)} disabled={running} danger><Trash2 size={14} /></IconBtn>
                          </div>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          {data.has_more && (
            <div className="mt-4 text-center">
              <button type="button" onClick={loadMore} disabled={more} className="glass glass-dark rounded-lg px-4 py-2 text-sm font-medium">
                {more ? 'Loading…' : `Load more (${data.total - data.items.length} left)`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function IconBtn({ label, onClick, busy, disabled, danger, children }) {
  return (
    <button type="button" title={label} aria-label={label} onClick={onClick} disabled={busy || disabled}
      className={`inline-flex h-7 w-7 items-center justify-center rounded-md text-beige-300 transition hover:bg-white/[0.06] disabled:cursor-not-allowed disabled:opacity-40 ${danger ? 'hover:text-rose-300' : 'hover:text-orange-300'} ${busy ? 'animate-pulse' : ''}`}>
      {children}
    </button>
  )
}
