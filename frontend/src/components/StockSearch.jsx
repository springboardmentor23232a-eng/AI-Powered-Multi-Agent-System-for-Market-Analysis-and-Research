import { useEffect, useRef, useState } from 'react'
import { Market } from '../api'

// Debounced company/ticker search, filtered to the selected market.
export default function StockSearch({ market, onSelect, placeholder = 'Search company or ticker…', compact = false }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const box = useRef(null)

  useEffect(() => {
    const q = query.trim()
    if (q.length < 1) {
      setResults([])
      return
    }
    setLoading(true)
    const t = setTimeout(() => {
      Market.search(q, market)
        .then((res) => {
          setResults(res.results)
          setError('')
          setOpen(true)
        })
        .catch((e) => setError(e.message))
        .finally(() => setLoading(false))
    }, 350)
    return () => clearTimeout(t)
  }, [query, market])

  useEffect(() => {
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const choose = (r) => {
    setOpen(false)
    setQuery('')
    onSelect(r)
  }

  return (
    <div ref={box} className="relative">
      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onFocus={() => results.length && setOpen(true)}
        placeholder={placeholder}
        aria-label={placeholder}
        className={`w-full rounded-xl border border-white/10 bg-ink-950/70 px-3 text-beige-50 placeholder:text-beige-500 text-sm outline-none focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20 ${compact ? 'py-1.5' : 'py-2.5'}`}
      />
      {loading && <span className={`absolute right-3 text-xs text-beige-500 ${compact ? 'top-2' : 'top-2.5'}`}>searching…</span>}
      {error && <p className="mt-1 text-xs text-rose-400">{error}</p>}
      {open && (
        <ul className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-xl border border-white/10 bg-ink-900 shadow-2xl shadow-black/60">
          {results.length === 0 && <li className="px-3 py-2 text-sm text-beige-400">No {market ? `${market} ` : ''}stocks found</li>}
          {results.map((r) => (
            <li key={`${r.ticker}-${r.market}`}>
              <button
                onClick={() => choose(r)}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-ink-800"
              >
                <span>
                  <span className="font-semibold">{r.ticker}</span>
                  <span className="ml-2 text-beige-300">{r.name}</span>
                </span>
                <span className="text-xs text-beige-500">{r.exchange || r.market}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
