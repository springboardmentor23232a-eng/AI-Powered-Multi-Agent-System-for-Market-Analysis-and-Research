import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useApiErrorHandler } from '../auth/useApiErrorHandler'
import { MARKETS } from '../constants'
import { fieldBaseClass } from './ui'

const DEBOUNCE_MS = 350

// Search box with a results dropdown. Picking a result opens that stock's page.
export default function StockSearch({ autoFocus = false }) {
  const { token } = useAuth()
  const handleError = useApiErrorHandler()
  const navigate = useNavigate()

  const [query, setQuery] = useState('')
  const [market, setMarket] = useState('')
  const [results, setResults] = useState([])
  const [status, setStatus] = useState('idle') // idle | loading | done | error
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const boxRef = useRef(null)

  const text = query.trim()
  const searching = text.length >= 2

  // Wait until the user stops typing before calling the API.
  useEffect(() => {
    if (!searching) return
    let cancelled = false
    const timer = setTimeout(() => {
      setStatus('loading')
      api
        .searchStocks(token, text, market || undefined)
        .then((found) => {
          if (cancelled) return
          setResults(found)
          setStatus('done')
          setOpen(true)
        })
        .catch((err) => {
          if (cancelled) return
          setError(handleError(err))
          setStatus('error')
          setOpen(true)
        })
    }, DEBOUNCE_MS)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [text, searching, market, token, handleError])

  // Close the dropdown when clicking elsewhere.
  useEffect(() => {
    function onClick(event) {
      if (boxRef.current && !boxRef.current.contains(event.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  function openStock(result) {
    setOpen(false)
    setQuery('')
    navigate(`/stocks/${result.market}/${encodeURIComponent(result.ticker)}`)
  }

  return (
    <div ref={boxRef} className="relative w-full">
      <div className="flex gap-2">
        <input
          type="search"
          aria-label="Search stocks"
          placeholder="Search a company or ticker, e.g. Infosys or AAPL"
          className={`${fieldBaseClass} min-w-0 flex-1`}
          value={query}
          autoFocus={autoFocus}
          onChange={(e) => setQuery(e.target.value)}
          onFocus={() => results.length > 0 && setOpen(true)}
        />
        <select aria-label="Search market" className={fieldBaseClass} value={market} onChange={(e) => setMarket(e.target.value)}>
          <option value="">All markets</option>
          {MARKETS.map((m) => <option key={m.value} value={m.value}>{m.value}</option>)}
        </select>
      </div>

      {open && searching && status !== 'idle' && (
        <div className="absolute z-20 mt-1 w-full overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg">
          {status === 'loading' && <p className="px-3 py-2 text-sm text-slate-500">Searching…</p>}
          {status === 'error' && <p role="alert" className="px-3 py-2 text-sm text-red-600">{error}</p>}
          {status === 'done' && results.length === 0 && (
            <p className="px-3 py-2 text-sm text-slate-500">No listed company matches “{query.trim()}”.</p>
          )}
          {status === 'done' && results.length > 0 && (
            <ul aria-label="Search results" className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
              {results.map((r) => (
                <li key={`${r.market}:${r.ticker}`}>
                  <button type="button" onClick={() => openStock(r)}
                    className="flex w-full items-center justify-between px-3 py-2 text-left hover:bg-indigo-50">
                    <span>
                      <span className="font-medium">{r.ticker}</span>
                      <span className="ml-2 text-sm text-slate-600">{r.name}</span>
                    </span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{r.market}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}
