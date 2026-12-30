import { useCallback, useEffect, useState } from 'react'
import Login from './Login.jsx'
import Panel from './Panels.jsx'
import { api, token } from './api.js'

const TABS = ['Report', 'Fundamentals', 'Technical', 'News', 'Risk']
const MARKETS = ['NSE', 'BSE', 'US'], PERIODS = ['6mo', '1y', '2y', '5y']
const busy = (s) => s === 'queued' || s === 'running'

function Dashboard() {
  const [prefs, setPrefs] = useState({ preferred_market: 'NSE', analysis_period: '2y' })
  const [q, setQ] = useState(''), [peers, setPeers] = useState(''), [query, setQuery] = useState(''), [hits, setHits] = useState([])
  const [watch, setWatch] = useState([]), [history, setHistory] = useState([])
  const [task, setTask] = useState(null), [taskId, setTaskId] = useState(null), [tab, setTab] = useState('Report'), [error, setError] = useState(''), [starting, setStarting] = useState(false)
  const { preferred_market: market, analysis_period: period } = prefs
  const guard = (p) => { setError(''); return p.catch((e) => setError(e.message)) }
  const refresh = useCallback(() => { guard(api('/api/watchlist').then(setWatch)); guard(api('/api/research').then(setHistory)) }, [])
  useEffect(() => { guard(api('/api/auth/me').then(setPrefs)); refresh() }, [refresh])

  // poll the selected task until it finishes
  useEffect(() => {
    if (!taskId) return undefined
    let stop = false, timer
    const poll = () => api(`/api/research/${taskId}`).then((t) => {
      if (stop) return
      setTask(t)
      if (busy(t.status)) timer = setTimeout(poll, 1500); else refresh()
    }).catch((e) => setError(e.message))
    poll()
    return () => { stop = true; clearTimeout(timer) }
  }, [taskId, refresh])

  const savePrefs = (change) => { const p = { ...prefs, ...change }; setPrefs(p); guard(api('/api/auth/preferences', { method: 'PUT', body: { preferred_market: p.preferred_market, analysis_period: p.analysis_period } })) }
  const start = (ticker) => { setStarting(true); return guard(api('/api/research', { method: 'POST', body: { ticker: ticker.replace(/\.(NS|BO)$/, ''), market, period, query, peers: peers.split(',').map((x) => x.trim()).filter(Boolean) } })
    .then((t) => { setHits([]); setTask(null); setTaskId(t.task_id) })).finally(() => setStarting(false)) }
  const download = (format) => guard(api(`/api/export/${task.task_id}?format=${format}`, { blob: true }).then((b) => {
    const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `${task.ticker}_report.${format}`; a.click(); URL.revokeObjectURL(a.href)
  }))

  return (
    <div className="mx-auto grid max-w-7xl gap-4 p-4 md:grid-cols-[240px_1fr]">
      <aside className="space-y-3">
        <div className="card space-y-2 text-sm">
          <h2 className="font-semibold">Preferences</h2>
          <select className="input w-full" value={market} onChange={(e) => savePrefs({ preferred_market: e.target.value })}>{MARKETS.map((m) => <option key={m}>{m}</option>)}</select>
          <select className="input w-full" value={period} onChange={(e) => savePrefs({ analysis_period: e.target.value })}>{PERIODS.map((m) => <option key={m}>{m}</option>)}</select>
          <button className="text-indigo-600" onClick={() => { token.set(null); location.reload() }}>Log out</button>
        </div>
        <div className="card text-sm"><h2 className="font-semibold">Watchlist</h2>
          {watch.map((t) => <div key={t} className="flex justify-between"><button onClick={() => start(t)}>{t}</button><button aria-label={`Remove ${t}`} onClick={() => guard(api(`/api/watchlist/${t}`, { method: 'DELETE' }).then(refresh))}>×</button></div>)}
        </div>
        <div className="card text-sm"><h2 className="font-semibold">History</h2>
          {history.map((h) => <button key={h.task_id} className="block w-full text-left hover:text-indigo-600" onClick={() => { setTask(null); setTaskId(h.task_id) }}>{h.ticker} · {h.status} · {h.created_at.slice(0, 10)}</button>)}
        </div>
      </aside>
      <main className="min-w-0 space-y-3">
        <form className="card flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); guard(api(`/api/stocks/search?q=${encodeURIComponent(q)}&market=${market}`).then((r) => { setHits(r); if (!r.length) setError('No matching company') })) }}>
          <input className="input flex-1" placeholder="Company name or ticker" value={q} onChange={(e) => setQ(e.target.value)} required />
          <input className="input" placeholder="Peers (comma separated)" value={peers} onChange={(e) => setPeers(e.target.value)} />
          <input className="input w-full" placeholder="Optional request, e.g. focus on price trend" value={query} onChange={(e) => setQuery(e.target.value)} />
          <button className="btn">Search</button>
        </form>
        {hits.length > 0 && <ul className="card text-sm">{hits.map((h) => <li key={h.symbol} className="flex justify-between py-1"><span>{h.symbol} — {h.name}</span><span className="space-x-2">
          <button className="text-indigo-600" onClick={() => guard(api('/api/watchlist', { method: 'POST', body: { ticker: h.symbol.replace(/\.(NS|BO)$/, '') } }).then(refresh))}>Save</button>
          <button className="btn" disabled={starting} onClick={() => start(h.symbol)}>Research</button></span></li>)}</ul>}
        {error && <p className="text-red-600">{error}</p>}
        {starting && <p className="card">Researching… this can take a minute.</p>}
        {taskId && !task && <p className="card">Loading…</p>}
        {task && <>
          <div className="card flex flex-wrap items-center justify-between gap-2">
            <p><b>{task.ticker}</b> ({task.market}) · {task.status}{task.duration_seconds != null && ` · ${task.duration_seconds}s`}
              <span className="ml-3 text-xs text-slate-500">{Object.entries(task.agents).map(([k, v]) => `${k}: ${v.status}`).join(' | ')}</span></p>
            {task.report && <span className="space-x-2"><button className="btn" onClick={() => download('pdf')}>PDF</button><button className="btn" onClick={() => download('md')}>Markdown</button></span>}
          </div>
          <nav className="flex gap-1">{TABS.map((t) => <button key={t} className={`rounded px-3 py-1 text-sm ${tab === t ? 'bg-indigo-600 text-white' : 'bg-white'}`} onClick={() => setTab(t)}>{t}</button>)}</nav>
          <Panel key={task.task_id} tab={tab} task={task} />
        </>}
      </main>
    </div>
  )
}

export default function App() {
  const [authed, setAuthed] = useState(!!token.get())
  return authed ? <Dashboard /> : <Login onDone={() => setAuthed(true)} />
}
