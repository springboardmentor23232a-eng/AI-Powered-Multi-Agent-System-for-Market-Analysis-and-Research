import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Grid3x3, Star } from 'lucide-react'
import { History, Preferences, Research, Watchlist } from '../api'
import { SkeletonRows } from '../components/Skeleton'
import WatchlistTable, { WatchlistHeatmap } from '../components/WatchlistTable'
import { Alert, Button, Card } from '../components/ui'
import { useStockRows } from '../hooks/useStockRows'
import { timeAgo } from '../format'

// Empty-state helper: the user's own recently viewed stocks, each with one action button
export function RecentStockList({ recent, actionLabel, onAction, busyKey }) {
  if (recent === null) return <SkeletonRows rows={2} />
  if (recent.length === 0) return <p className="mt-3 text-sm text-beige-400">You haven't viewed any stocks yet. Search for one in the top bar (or press Ctrl+K).</p>
  return (
    <div className="mt-4">
      <p className="text-xs uppercase tracking-wide text-beige-500">Recently viewed</p>
      <ul className="mt-1 divide-y divide-white/[0.05]">
        {recent.map((s) => {
          const key = `${s.ticker}:${s.market}`
          return (
            <li key={s.search_id} className="flex items-center justify-between gap-2 py-2">
              <Link to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`} className="min-w-0">
                <p className="font-semibold text-beige-50">{s.ticker}</p>
                <p className="truncate text-xs text-beige-400">{s.company_name ? `${s.company_name} · ` : ''}{s.market} · {timeAgo(s.last_viewed_at)}</p>
              </Link>
              <Button variant="secondary" className="shrink-0 px-2.5 py-1 text-xs" disabled={busyKey === key} onClick={() => onAction(s)}>{actionLabel}</Button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export function useWatchlistActions() {
  const navigate = useNavigate()
  const [watchlist, setWatchlist] = useState(null)
  const [error, setError] = useState('')
  const reload = useCallback(() => Watchlist.list().then(setWatchlist).catch((e) => { setError(e.message); setWatchlist([]) }), [])
  useEffect(() => { reload() }, [reload])
  const research = async (s) => {
    try {
      const p = await Preferences.get()
      const task = await Research.start({ ticker: s.ticker, market: s.market, period: p.analysis_period })
      navigate(`/research/${task.task_id}`)
    } catch (e) {
      setError(e.message)
    }
  }
  const remove = async (s) => {
    try {
      await Watchlist.remove(s.saved_stock_id)
      reload()
    } catch (e) {
      setError(e.message)
    }
  }
  return { watchlist, reload, research, remove, error, setError }
}

export default function WatchlistPage() {
  const rows = useStockRows()
  const { watchlist, reload, research, remove, error, setError } = useWatchlistActions()
  const [recent, setRecent] = useState(null)
  const [busy, setBusy] = useState('')
  useEffect(() => { History.searches(6).then(setRecent).catch(() => setRecent([])) }, [])

  const add = async (s) => {
    setBusy(`${s.ticker}:${s.market}`)
    try {
      await Watchlist.add({ ticker: s.ticker, market: s.market })
      await reload()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="enter space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-beige-50">Watchlist</h1>
        <p className="mt-1 text-sm text-beige-400">Live price, day change, 1-month line, 20-day trend, risk level and news sentiment for each saved stock. Rows load as you scroll.</p>
      </header>
      <Alert>{error}</Alert>
      <Card title={`Saved stocks${watchlist ? ` (${watchlist.length})` : ''}`} icon={Star}>
        {watchlist === null ? <SkeletonRows rows={4} className="h-[52px]" /> : watchlist.length === 0 ? (
          <div>
            <p className="py-4 text-center text-sm text-beige-300">Add a stock to your watchlist: open any stock and press <span className="text-orange-300">☆ Add to watchlist</span>, or add one you viewed recently.</p>
            <RecentStockList recent={recent} actionLabel="Add to watchlist" onAction={add} busyKey={busy} />
          </div>
        ) : (
          <WatchlistTable items={watchlist} rows={rows} onResearch={research} onRemove={remove} />
        )}
      </Card>
      {watchlist?.length > 0 && (
        <Card title="Heatmap · today's move" icon={Grid3x3}>
          <WatchlistHeatmap items={watchlist} rows={rows} />
          <p className="mt-3 text-xs text-beige-500">Colour shows the last day's % change (green up, red down; full colour at ±3% or more). Grey tiles have no price data.</p>
        </Card>
      )}
    </div>
  )
}
