import { useEffect, useRef, useState } from 'react'
import { Clock, Star } from 'lucide-react'
import { History, Market, Watchlist } from '../api'

const MARKETS = ['NSE', 'BSE', 'NASDAQ', 'NYSE']

// Debounced company / ticker search. Arrow keys + Enter pick a result, Esc closes; with an empty box it lists recent searches.
// marketSelect shows a market picker (All / NSE / BSE / NASDAQ / NYSE); watch adds a star to add or remove a result from the watchlist.
export default function StockSearch({ market, onSelect, placeholder = 'Search company or ticker…', compact = false, marketSelect = false, watch = false }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [recent, setRecent] = useState(null)
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [active, setActive] = useState(0)
  const [pick, setPick] = useState(market || '')
  const [saved, setSaved] = useState(null)
  const box = useRef(null)
  const scope = marketSelect ? pick : market
  const term = query.trim()

  useEffect(() => { setPick(market || '') }, [market])

  useEffect(() => {
    if (term.length < 1) {
      setResults([])
      setLoading(false)
      return
    }
    setLoading(true)
    const t = setTimeout(() => {
      Market.search(term, scope || undefined)
        .then((res) => {
          setResults(res.results)
          setError('')
          setOpen(true)
          setActive(0)
        })
        .catch((e) => setError(e.message))
        .finally(() => setLoading(false))
    }, 350)
    return () => clearTimeout(t)
  }, [term, scope])

  useEffect(() => {
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const onFocus = () => {
    setOpen(true)
    if (recent === null) History.searches(5).then(setRecent).catch(() => setRecent([]))
    if (watch && saved === null) Watchlist.list().then(setSaved).catch(() => setSaved([]))
  }

  const showRecent = !term && recent?.length > 0
  const list = term ? results : showRecent ? recent.filter((r) => !scope || r.market === scope).map((r) => ({ ticker: r.ticker, market: r.market, name: r.company_name || r.ticker, recent: true })) : []

  const choose = (r) => {
    setOpen(false)
    setQuery('')
    onSelect(r)
  }
  const onKey = (e) => {
    if (e.key === 'Escape') { setOpen(false); return }
    if (!list.length) return
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setActive((a) => Math.min(list.length - 1, a + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(0, a - 1)) }
    else if (e.key === 'Enter' && open && list[active]) { e.preventDefault(); choose(list[active]) }
  }
  const entry = (r) => saved?.find((s) => s.ticker === r.ticker && s.market === r.market)
  const toggle = async (r) => {
    try {
      const s = entry(r)
      if (s) {
        await Watchlist.remove(s.saved_stock_id)
        setSaved((l) => l.filter((x) => x !== s))
      } else {
        const added = await Watchlist.add({ ticker: r.ticker, market: r.market, company_name: r.name })
        setSaved((l) => [...(l || []), added])
      }
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div ref={box} className="relative">
      <div className="flex gap-2">
        {marketSelect && (
          <select value={pick} onChange={(e) => setPick(e.target.value)} aria-label="Market"
            className={`rounded-xl border border-white/10 bg-ink-950/70 px-2 text-sm text-beige-100 outline-none focus:border-orange-500 ${compact ? 'py-1.5' : 'py-2.5'}`}>
            <option value="">All markets</option>
            {MARKETS.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        )}
        <input
          value={query}
          onChange={(e) => { setQuery(e.target.value); setOpen(true) }}
          onFocus={onFocus}
          onKeyDown={onKey}
          placeholder={placeholder}
          aria-label={placeholder}
          role="combobox"
          aria-expanded={open && list.length > 0}
          aria-autocomplete="list"
          className={`w-full rounded-xl border border-white/10 bg-ink-950/70 px-3 text-beige-50 placeholder:text-beige-500 text-sm outline-none focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20 ${compact ? 'py-1.5' : 'py-2.5'}`}
        />
      </div>
      {loading && <span className={`absolute right-3 text-xs text-beige-500 ${compact ? 'top-2' : 'top-2.5'}`}>searching…</span>}
      {error && <p className="mt-1 text-xs text-rose-400">{error}</p>}
      {open && (term || showRecent) && !loading && (
        <ul role="listbox" className="absolute z-30 mt-1 max-h-80 w-full min-w-[280px] overflow-auto rounded-xl border border-white/10 bg-ink-900 shadow-2xl shadow-black/60">
          {showRecent && <li className="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-beige-500">Recent searches</li>}
          {term && results.length === 0 && (
            <li className="px-3 py-2.5 text-sm text-beige-300">
              No {scope ? `${scope} ` : ''}stock found for “{term}”.
              <span className="mt-0.5 block text-xs text-beige-500">Check the spelling, try the ticker (for example INFY or AAPL){scope ? ', or choose another market' : ''}.</span>
            </li>
          )}
          {list.map((r, i) => {
            const s = watch && entry(r)
            return (
              <li key={`${r.ticker}-${r.market}`} role="option" aria-selected={i === active} className={`flex items-center ${i === active ? 'bg-ink-800' : ''}`} onMouseEnter={() => setActive(i)}>
                <button type="button" onClick={() => choose(r)} className="flex min-w-0 flex-1 items-center justify-between gap-3 px-3 py-2 text-left text-sm">
                  <span className="min-w-0 truncate">
                    {r.recent && <Clock size={12} className="mr-1.5 inline text-beige-500" aria-hidden />}
                    <span className="font-semibold">{r.ticker}</span>
                    <span className="ml-2 text-beige-300">{r.name}</span>
                  </span>
                  <span className="shrink-0 text-xs text-beige-500">{r.exchange || r.market}</span>
                </button>
                {watch && saved && (
                  <button type="button" onClick={() => toggle(r)} title={s ? 'Remove from watchlist' : 'Add to watchlist'} aria-label={s ? `Remove ${r.ticker} from watchlist` : `Add ${r.ticker} to watchlist`}
                    className={`mr-2 grid h-7 w-7 shrink-0 place-items-center rounded-md hover:bg-white/[0.06] ${s ? 'text-orange-400' : 'text-beige-500 hover:text-orange-300'}`}>
                    <Star size={14} fill={s ? 'currentColor' : 'none'} />
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
