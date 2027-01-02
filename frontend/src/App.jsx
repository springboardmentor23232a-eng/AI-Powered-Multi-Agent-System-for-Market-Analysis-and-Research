import { useCallback, useEffect, useState } from 'react'
import Login from './Login.jsx'
import Panel from './Panels.jsx'
import { api, token } from './api.js'

const TABS = ['Report', 'Fundamentals', 'Technical', 'News', 'Risk']
const MARKETS = ['NSE', 'BSE', 'US'], PERIODS = ['6mo', '1y', '2y', '5y']
const POPULAR = { NSE: ['TCS', 'INFY', 'RELIANCE', 'HDFCBANK', 'ITC', 'SBIN'], BSE: ['TCS', 'INFY', 'RELIANCE', 'HDFCBANK', 'ITC', 'SBIN'], US: ['AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'TSLA'] }
const TONE = { completed: 'bg-emerald-500/15 text-emerald-300', partial: 'bg-amber-500/15 text-amber-300', failed: 'bg-rose-500/15 text-rose-300' }
const Badge = ({ status, children }) => <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONE[status] || 'bg-sky-500/15 text-sky-300'}`}>{children || status}</span>

function Stats({ task }) {
  const s = task.agents.technical?.data?.series
  const close = s?.close?.filter((v) => v != null)
  if (!close || close.length < 2) return null
  const money = (v) => (v == null ? 'n/a' : `${task.market === 'US' ? '$' : '₹'}${v.toLocaleString(task.market === 'US' ? 'en-US' : 'en-IN', { maximumFractionDigits: 2 })}`)
  const last = close[close.length - 1], prev = close[close.length - 2]
  const change = (last / prev - 1) * 100, total = (last / close[0] - 1) * 100
  const sign = (v) => `${v >= 0 ? '▲' : '▼'} ${Math.abs(v).toFixed(2)}%`
  const color = (v) => (v >= 0 ? 'text-emerald-400' : 'text-rose-400')
  const high = Math.max(...close), low = Math.min(...close), rsi = s.rsi?.[s.rsi.length - 1]
  const points = close.map((v, i) => `${(i / (close.length - 1)) * 600},${70 - ((v - low) / (high - low || 1)) * 60}`).join(' ')
  const tile = (label, value, cls = 'text-white') => <div className="rounded-lg bg-slate-950/70 p-3"><p className="text-xs text-slate-500">{label}</p><p className={`text-lg font-semibold ${cls}`}>{value}</p></div>
  return (
    <div className="card pop space-y-3">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-3xl font-bold text-white">{money(last)}</span>
        <span className={`font-semibold ${color(change)}`}>{sign(change)}</span>
        <span className="text-xs text-slate-500">last close {s.date[s.date.length - 1]}</span>
      </div>
      <svg viewBox="0 0 600 80" preserveAspectRatio="none" className={`h-24 w-full ${color(total)}`} aria-label={`Closing price over ${task.period || 'the period'}`} role="img">
        <polygon points={`0,80 ${points} 600,80`} fill="currentColor" opacity=".12" />
        <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {tile('Period return', sign(total), color(total))}
        {tile('Highest close', money(high))}
        {tile('Lowest close', money(low))}
        {tile('RSI (14)', rsi == null ? 'n/a' : rsi.toFixed(1))}
      </div>
    </div>
  )
}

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

  const search = (text) => guard(api(`/api/stocks/search?q=${encodeURIComponent(text)}&market=${market}`).then((r) => { setHits(r); if (!r.length) setError('No matching company') }))
  const segment = (label, options, value, onPick) => <div><p className="mb-1 text-xs text-slate-500">{label}</p><div className="seg">{options.map((o) => <button key={o} type="button" aria-pressed={value === o} onClick={() => onPick(o)}>{o}</button>)}</div></div>

  return (
    <div>
      <header className="sticky top-0 z-10 border-b border-slate-800 bg-slate-950/85 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <span className="grid h-9 w-9 place-items-center rounded-lg bg-emerald-500 text-lg font-bold text-emerald-950">↗</span>
            <div><p className="font-semibold text-white">Multi-Agent Stock Research</p><p className="text-xs text-slate-500">Research support only, not investment advice</p></div>
          </div>
          <button className="btn-ghost" onClick={() => { token.set(null); location.reload() }}>Log out</button>
        </div>
      </header>
      <div className="mx-auto grid max-w-7xl gap-4 p-4 md:grid-cols-[260px_1fr]">
        <aside className="order-2 space-y-3 md:order-1">
          <div className="card space-y-3">
            <h2 className="title">Preferences</h2>
            {segment('Market', MARKETS, market, (m) => savePrefs({ preferred_market: m }))}
            {segment('Period', PERIODS, period, (m) => savePrefs({ analysis_period: m }))}
          </div>
          <div className="card"><h2 className="title">★ Watchlist</h2>
            {!watch.length && <p className="text-xs text-slate-500">Search a company and press Save.</p>}
            <div className="flex flex-wrap gap-2">{watch.map((t) => <span key={t} className="btn-ghost"><button onClick={() => start(t)}>{t}</button><button aria-label={`Remove ${t}`} className="text-slate-500 hover:text-rose-400" onClick={() => guard(api(`/api/watchlist/${t}`, { method: 'DELETE' }).then(refresh))}>×</button></span>)}</div>
          </div>
          <div className="card"><h2 className="title">History</h2>
            {!history.length && <p className="text-xs text-slate-500">No research yet.</p>}
            <div className="max-h-80 space-y-1 overflow-y-auto">{history.map((h) => <button key={h.task_id} className={`flex w-full items-center justify-between gap-2 rounded-lg px-2 py-2 text-left text-sm transition hover:bg-slate-800 ${taskId === h.task_id ? 'bg-slate-800' : ''}`} onClick={() => { setTask(null); setTaskId(h.task_id) }}>
              <span><span className="font-semibold text-white">{h.ticker}</span><span className="block text-xs text-slate-500">{h.created_at.slice(0, 10)}</span></span><Badge status={h.status} /></button>)}</div>
          </div>
        </aside>
        <main className="order-1 min-w-0 space-y-3 md:order-2">
          <form className="card flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); search(q) }}>
            <input className="input min-w-0 flex-1 basis-64" aria-label="Company name or ticker" placeholder="🔍 Company name or ticker" value={q} onChange={(e) => setQ(e.target.value)} required />
            <input className="input" aria-label="Peers" placeholder="Peers (comma separated)" value={peers} onChange={(e) => setPeers(e.target.value)} />
            <input className="input w-full" aria-label="Optional request" placeholder="Optional request, e.g. focus on price trend" value={query} onChange={(e) => setQuery(e.target.value)} />
            <button className="btn">Search</button>
            <div className="flex flex-wrap items-center gap-2"><span className="text-xs text-slate-500">Popular:</span>
              {POPULAR[market].map((t) => <button key={t} type="button" className="btn-ghost" onClick={() => { setQ(t); search(t) }}>{t}</button>)}</div>
          </form>
          {hits.length > 0 && <ul className="card pop divide-y divide-slate-800 text-sm">{hits.map((h) => <li key={h.symbol} className="flex flex-wrap items-center justify-between gap-2 py-2"><span><b className="text-white">{h.symbol}</b> <span className="text-slate-400">{h.name}</span></span><span className="flex gap-2">
            <button className="btn-ghost" onClick={() => guard(api('/api/watchlist', { method: 'POST', body: { ticker: h.symbol.replace(/\.(NS|BO)$/, '') } }).then(refresh))}>★ Save</button>
            <button className="btn" disabled={starting} onClick={() => start(h.symbol)}>Research →</button></span></li>)}</ul>}
          {error && <p role="alert" className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-sm text-rose-300">{error}</p>}
          {(starting || (task && busy(task.status)) || (taskId && !task)) && <p className="card flex items-center gap-3"><span className="h-5 w-5 animate-spin rounded-full border-2 border-emerald-400 border-t-transparent" />{starting ? 'Agents are researching… this can take a minute.' : 'Loading…'}</p>}
          {!task && !taskId && !starting && !hits.length && <div className="card pop py-12 text-center">
            <div className="mx-auto mb-4 flex h-20 items-end justify-center gap-2" aria-hidden="true">{[35, 55, 45, 70, 60, 90, 100].map((v, i) => <span key={i} className={`w-3 animate-pulse rounded-sm ${i === 2 || i === 4 ? 'bg-rose-500' : 'bg-emerald-500'}`} style={{ height: `${v}%`, animationDelay: `${i * 150}ms` }} />)}</div>
            <p className="text-lg font-semibold text-white">Pick a company to start</p>
            <p className="text-sm text-slate-400">Search above, or press one of the popular names.</p>
          </div>}
          {task && <>
            <div className="card pop space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="flex items-center gap-2"><b className="text-2xl text-white">{task.ticker}</b><span className="text-sm text-slate-500">{task.market}{task.duration_seconds != null && ` · ${task.duration_seconds}s`}</span><Badge status={task.status} /></p>
                {task.report && <span className="flex gap-2"><button className="btn" onClick={() => download('pdf')}>⬇ PDF</button><button className="btn-ghost" onClick={() => download('md')}>⬇ Markdown</button></span>}
              </div>
              <div className="flex flex-wrap gap-2">{Object.entries(task.agents).map(([k, v]) => <Badge key={k} status={v.status}>{k}: {v.status}</Badge>)}</div>
            </div>
            <Stats task={task} />
            <nav className="seg">{TABS.map((t) => <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>{t}</button>)}</nav>
            <Panel key={task.task_id} tab={tab} task={task} />
          </>}
        </main>
      </div>
    </div>
  )
}

export default function App() {
  const [authed, setAuthed] = useState(!!token.get())
  return authed ? <Dashboard /> : <Login onDone={() => setAuthed(true)} />
}
