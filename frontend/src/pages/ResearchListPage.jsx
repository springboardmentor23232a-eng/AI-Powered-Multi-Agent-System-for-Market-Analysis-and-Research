import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { FileText, History as HistoryIcon, Search } from 'lucide-react'
import { History, Preferences, Research } from '../api'
import NewResearch from '../components/NewResearch'
import StockSearch from '../components/StockSearch'
import { RecentlyViewed } from '../components/History'
import { SkeletonRows } from '../components/Skeleton'
import { Alert, Card, StatusBadge } from '../components/ui'
import { dateTime } from '../format'
import { RecentStockList } from './WatchlistPage'

export const POPULAR = {
  NSE: ['INFY', 'TCS', 'RELIANCE', 'HDFCBANK', 'ICICIBANK', 'WIPRO', 'ITC', 'SBIN'],
  BSE: ['INFY', 'TCS', 'RELIANCE', 'HDFCBANK', 'ITC'],
  NASDAQ: ['AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META'],
  NYSE: ['JPM', 'WMT', 'KO', 'XOM', 'DIS'],
}
const SECTORS = {
  NSE: [['IT', ['INFY', 'TCS', 'WIPRO', 'HCLTECH', 'TECHM']], ['Banks', ['HDFCBANK', 'ICICIBANK', 'SBIN', 'KOTAKBANK', 'AXISBANK']], ['Energy', ['RELIANCE', 'ONGC', 'BPCL', 'IOC']]],
  BSE: [['IT', ['INFY', 'TCS', 'WIPRO', 'HCLTECH']]],
  NASDAQ: [['Big Tech', ['AAPL', 'MSFT', 'NVDA', 'GOOGL', 'META']]],
  NYSE: [['Banks', ['JPM', 'BAC', 'WFC', 'GS']], ['Energy', ['XOM', 'CVX', 'COP']]],
}

export default function ResearchListPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [prefs, setPrefs] = useState(null)
  const [history, setHistory] = useState(null)
  const [recent, setRecent] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  const loadHistory = useCallback(() => Research.list().then(setHistory).catch((e) => { setError(e.message); setHistory([]) }), [])
  useEffect(() => {
    Preferences.get().then(setPrefs).catch((e) => setError(e.message))
    loadHistory()
    History.searches(6).then(setRecent).catch(() => setRecent([]))
  }, [loadHistory])

  // Refresh while a task is still running
  useEffect(() => {
    if (!history?.some((t) => t.status === 'Pending' || t.status === 'Processing')) return
    const t = setInterval(loadHistory, 3000)
    return () => clearInterval(t)
  }, [history, loadHistory])

  const researchRecent = async (s) => {
    setBusy(`${s.ticker}:${s.market}`)
    try {
      const task = await Research.start({ ticker: s.ticker, market: s.market, period: prefs?.analysis_period || '1Y' })
      navigate(`/research/${task.task_id}`)
    } catch (e) {
      setError(e.message)
      setBusy('')
    }
  }

  const market = prefs?.market
  return (
    <div className="enter space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-beige-50">Research</h1>
        <p className="mt-1 text-sm text-beige-400">Ask in your own words, or pick a stock. Every report you run is listed below.</p>
      </header>
      <Alert>{error}</Alert>
      <NewResearch initialText={params.get('q') || ''} />

      <Card title="Research a stock (advanced)" icon={Search} id="search">
        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <p className="mb-3 text-sm text-beige-400">Search {market || 'your market'} by company name or ticker, then view prices or start a research task.</p>
            {market && <StockSearch market={market} onSelect={(r) => navigate(`/stock/${r.market}/${encodeURIComponent(r.ticker)}`)} />}
            <div className="mt-5"><RecentlyViewed /></div>
          </div>
          <div>
            <p id="popular" className="text-xs uppercase tracking-wide text-beige-500">Popular on {market}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {(POPULAR[market] || []).map((t) => (
                <Link key={t} to={`/stock/${market}/${encodeURIComponent(t)}`} className="glass glass-dark rounded-full px-3 py-1 text-sm">{t}</Link>
              ))}
            </div>
            <p className="mt-5 text-xs uppercase tracking-wide text-beige-500">Compare a sector</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {(SECTORS[market] || []).map(([name, list]) => (
                <Link key={name} to={`/compare?${new URLSearchParams({ tickers: list.join(','), market, period: prefs.analysis_period })}`} className="glass glass-tint rounded-lg px-3 py-1.5 text-sm">{name} →</Link>
              ))}
            </div>
          </div>
        </div>
      </Card>

      <Card title="Research history" icon={HistoryIcon}>
        {history === null ? <SkeletonRows rows={4} /> : history.length === 0 ? (
          <div>
            <p className="py-4 text-center text-sm text-beige-300">No research yet. Type a request above, or start one on a stock you viewed:</p>
            <RecentStockList recent={recent} actionLabel="Research →" onAction={researchRecent} busyKey={busy} />
          </div>
        ) : (
          <div className="-mx-5 -mb-5 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-[11px] uppercase tracking-[0.1em] text-beige-500">
                <tr>
                  <th className="px-5 py-2 font-medium">Company</th>
                  <th className="px-2 py-2 font-medium">Market</th>
                  <th className="px-2 py-2 font-medium">Period</th>
                  <th className="px-2 py-2 font-medium">Date</th>
                  <th className="px-2 py-2 font-medium">Status</th>
                  <th className="px-5 py-2" />
                </tr>
              </thead>
              <tbody>
                {history.map((t) => (
                  <tr key={t.task_id} className="border-t border-white/[0.05] hover:bg-white/[0.03]">
                    <td className="px-5 py-2.5"><span className="font-semibold">{t.ticker}</span>{t.company_name && <span className="ml-2 text-beige-400">{t.company_name}</span>}</td>
                    <td className="px-2">{t.market}</td>
                    <td className="px-2">{t.requested_period}</td>
                    <td className="tnum whitespace-nowrap px-2 text-beige-400">{dateTime(t.created_at)}</td>
                    <td className="px-2"><StatusBadge status={t.status} /></td>
                    <td className="px-5 text-right">
                      <Link to={`/research/${t.task_id}`} className="inline-flex items-center gap-1 font-medium text-orange-400 hover:underline"><FileText size={13} />{t.has_report ? 'Open report' : 'Details'}</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
