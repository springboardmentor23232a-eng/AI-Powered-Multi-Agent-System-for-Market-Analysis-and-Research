import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, BarChart3, Clock, CornerDownLeft, GitCompare, History as HistoryIcon, LayoutDashboard, Search, Sparkles, Star } from 'lucide-react'
import { History, Market } from '../api'

const PAGES = [
  { label: 'Dashboard', to: '/', icon: LayoutDashboard },
  { label: 'Research', to: '/research', icon: Sparkles },
  { label: 'Compare stocks', to: '/compare', icon: GitCompare },
  { label: 'Watchlist', to: '/watchlist', icon: Star },
  { label: 'Previous research reports', to: '/research#history', icon: HistoryIcon },
]

// Ctrl/Cmd+K: search a stock, jump to a page, or send a request ("TCS vs INFY risk") to the Supervisor's Understand step
export default function CommandPalette({ open, onClose }) {
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const [active, setActive] = useState(0)
  const [recent, setRecent] = useState([])
  const input = useRef(null)

  useEffect(() => {
    if (open) {
      setQ('')
      setResults([])
      setActive(0)
      History.searches(5).then(setRecent).catch(() => setRecent([]))
      setTimeout(() => input.current?.focus(), 0)
    }
  }, [open])

  useEffect(() => {
    const term = q.trim()
    if (!open || term.length < 1) {
      setResults([])
      return
    }
    setLoading(true)
    const t = setTimeout(() => {
      Market.search(term)
        .then((r) => setResults(r.results.slice(0, 6)))
        .catch(() => setResults([]))
        .finally(() => setLoading(false))
    }, 300)
    return () => clearTimeout(t)
  }, [q, open])

  if (!open) return null
  const term = q.trim()
  const items = [
    ...(term ? [{ kind: 'ask', label: `Ask the Supervisor: “${term}”`, icon: Sparkles, run: () => navigate(`/research?q=${encodeURIComponent(term)}`) }] : []),
    ...(term ? [] : recent.map((r) => ({ kind: 'recent', label: r.company_name || r.ticker, sub: `${r.ticker} · ${r.market} · recent`, icon: Clock, run: () => navigate(`/stock/${r.market}/${encodeURIComponent(r.ticker)}`) }))),
    ...results.map((r) => ({ kind: 'stock', label: r.name, sub: `${r.ticker} · ${r.exchange || r.market}`, icon: BarChart3, run: () => navigate(`/stock/${r.market}/${encodeURIComponent(r.ticker)}`) })),
    ...PAGES.filter((p) => !term || p.label.toLowerCase().includes(term.toLowerCase())).map((p) => ({ kind: 'page', label: p.label, icon: p.icon, run: () => navigate(p.to) })),
  ]
  const go = (it) => {
    onClose()
    it.run()
  }
  const onKey = (e) => {
    if (e.key === 'Escape') onClose()
    else if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(items.length - 1, a + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(0, a - 1)) }
    else if (e.key === 'Enter' && items[active]) go(items[active])
  }

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 px-4 pt-[12vh] backdrop-blur-sm" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Command palette" className="panel w-full max-w-xl overflow-hidden" onMouseDown={(e) => e.stopPropagation()} onKeyDown={onKey}>
        <div className="flex items-center gap-3 border-b border-white/[0.06] px-4">
          <Search size={16} className="text-beige-400" aria-hidden />
          <input
            ref={input}
            autoFocus
            value={q}
            onChange={(e) => { setQ(e.target.value); setActive(0) }}
            placeholder="Search a stock, or type a request like “TCS vs INFY risk”"
            className="h-12 w-full bg-transparent text-sm text-beige-50 placeholder:text-beige-500 focus:outline-none focus-visible:!outline-none"
            aria-label="Search or request"
          />
          {loading && <span className="text-xs text-beige-500">searching…</span>}
          <kbd className="rounded border border-white/10 px-1.5 py-0.5 text-[10px] text-beige-400">Esc</kbd>
        </div>
        <ul className="max-h-80 overflow-auto p-2" role="listbox">
          {items.map((it, i) => {
            const Icon = it.icon
            return (
              <li key={`${it.kind}-${it.label}-${i}`} role="option" aria-selected={i === active}>
                <button
                  onMouseEnter={() => setActive(i)}
                  onClick={() => go(it)}
                  className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm ${i === active ? 'bg-orange-500/12 text-beige-50' : 'text-beige-200'}`}
                >
                  <Icon size={15} className={it.kind === 'ask' ? 'text-orange-400' : 'text-beige-400'} aria-hidden />
                  <span className="min-w-0 flex-1 truncate">{it.label}</span>
                  {it.sub && <span className="shrink-0 text-xs text-beige-500">{it.sub}</span>}
                  {i === active && (it.kind === 'ask' ? <CornerDownLeft size={13} className="text-beige-400" /> : <ArrowRight size={13} className="text-beige-400" />)}
                </button>
              </li>
            )
          })}
          {term && !loading && results.length === 0 && <li className="px-3 py-2 text-xs text-beige-500">No stocks match “{term}”. Press Enter to send it to the Supervisor as a request.</li>}
        </ul>
        <p className="border-t border-white/[0.06] px-4 py-2 text-[11px] text-beige-500">↑↓ to move · Enter to open · a request opens New research and runs “Understand request” (nothing starts until you press Start)</p>
      </div>
    </div>
  )
}
