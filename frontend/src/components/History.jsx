import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { History } from '../api'
import { pct, timeAgo } from '../format'
import { trendColor } from './Badges'
import { Card, Empty, Spinner } from './ui'

const PERIOD_LABEL = { '1M': '1 month', '3M': '3 months', '6M': '6 months', '1Y': '1 year', '5Y': '5 years' }

export const compareUrl = (c) =>
  `/compare?${new URLSearchParams({ tickers: c.tickers.join(','), market: c.market, period: c.period })}`

// Previous comparisons, each with a "Compare again" arrow button
export function RecentComparisons({ limit = 6, refreshKey = 0, title = 'Previous comparisons', emptyText }) {
  const [items, setItems] = useState(null)

  const load = useCallback(() => History.comparisons(limit).then(setItems).catch(() => setItems([])), [limit])
  useEffect(() => {
    load()
  }, [load, refreshKey])

  const remove = async (id) => {
    await History.deleteComparison(id).catch(() => {})
    load()
  }

  return (
    <Card title={title}>
      {items === null ? (
        <Spinner />
      ) : items.length === 0 ? (
        <Empty>{emptyText || 'Comparisons you run will appear here.'}</Empty>
      ) : (
        <ul className="divide-y divide-ink-800">
          {items.map((c) => {
            const byTicker = Object.fromEntries((c.results || []).map((r) => [r.ticker, r]))
            return (
              <li key={c.comparison_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap gap-1.5">
                    {c.tickers.map((t) => {
                      const r = byTicker[t]
                      return (
                        <span
                          key={t}
                          className="inline-flex items-center gap-1.5 rounded-full border border-ink-600 bg-ink-850 px-2.5 py-0.5 text-xs text-beige-100"
                          title={r?.label ? `${r.label}${r.period_return != null ? `, ${pct(r.period_return)}` : ''} when compared` : ''}
                        >
                          <span className="h-1.5 w-1.5 rounded-full" style={{ background: trendColor[r?.label] || '#8c7b60' }} />
                          {t}
                        </span>
                      )
                    })}
                  </div>
                  <p className="mt-1 text-xs text-beige-500">
                    {c.market} · {PERIOD_LABEL[c.period] || c.period} · {timeAgo(c.last_viewed_at)}
                    {c.view_count > 1 && ` · viewed ${c.view_count}×`}
                  </p>
                </div>
                <div className="flex items-center gap-1">
                  <Link
                    to={compareUrl(c)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-orange-500 px-3 py-1.5 text-xs font-semibold text-ink-950 hover:bg-orange-400"
                  >
                    Compare again <span aria-hidden>→</span>
                  </Link>
                  <button
                    onClick={() => remove(c.comparison_id)}
                    className="grid h-7 w-7 place-items-center rounded-md text-beige-500 hover:bg-ink-800 hover:text-rose-300"
                    aria-label="Remove from history"
                    title="Remove from history"
                  >
                    ×
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}

// Recently opened stocks as arrow chips
export function RecentlyViewed({ limit = 8 }) {
  const [items, setItems] = useState([])
  useEffect(() => {
    History.searches(limit).then(setItems).catch(() => {})
  }, [limit])

  const clear = async () => {
    await History.clearSearches().catch(() => {})
    setItems([])
  }

  if (items.length === 0) return null
  return (
    <div>
      <div className="flex items-center justify-between">
        <p className="text-xs uppercase tracking-wide text-beige-500">Recently viewed</p>
        <button onClick={clear} className="text-xs text-beige-500 hover:text-beige-200">
          Clear
        </button>
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        {items.map((s) => (
          <Link
            key={s.search_id}
            to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`}
            title={`${s.company_name || s.ticker} · ${timeAgo(s.last_viewed_at)}`}
            className="group inline-flex items-center gap-1.5 rounded-full border border-orange-500/30 bg-ink-850 px-3 py-1 text-sm text-beige-100 hover:border-orange-500/70"
          >
            {s.ticker}
            <span className="text-xs text-beige-500">{s.market}</span>
            <span className="text-orange-400 transition group-hover:translate-x-0.5" aria-hidden>
              →
            </span>
          </Link>
        ))}
      </div>
    </div>
  )
}
