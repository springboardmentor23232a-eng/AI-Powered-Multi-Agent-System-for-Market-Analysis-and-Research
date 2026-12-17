import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { History, Preferences, Research, Watchlist } from '../api'
import { useAuth } from '../auth'
import NewResearch from '../components/NewResearch'
import StockSearch from '../components/StockSearch'
import { RecentComparisons, RecentlyViewed } from '../components/History'
import { Alert, Button, Card, Empty, Select, Spinner, StatusBadge } from '../components/ui'
import { dateTime, timeAgo } from '../format'

const AGENTS = [
  { module: 1, name: 'Workspace', text: 'Account, history, watchlist', live: true },
  { module: 2, name: 'Market Data', text: 'Prices, profiles, data checks', live: true },
  { module: 3, name: 'Fundamental', text: 'Financials + stability model', live: true },
  { module: 4, name: 'Technical', text: 'Indicators + trend model', live: true },
  { module: 5, name: 'News & Sentiment', text: 'Headlines + sentiment', live: true },
  { module: 6, name: 'Risk', text: 'Volatility, drawdown, conflicts', live: true },
  { module: 7, name: 'Supervisor', text: 'Plans, assigns, validates, retries', live: true },
]

const POPULAR = {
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

// Empty-state helper: the user's own recently viewed stocks, each with one action button.
function RecentStockList({ recent, actionLabel, onAction, busyKey }) {
  if (recent === null) return <Spinner />
  if (recent.length === 0) {
    return (
      <p className="mt-3 text-sm text-beige-400">
        You haven't viewed any stocks yet. Pick one of the <a href="#popular" className="text-orange-400 hover:underline">Popular</a> chips above to get started.
      </p>
    )
  }
  return (
    <div className="mt-4">
      <p className="text-xs uppercase tracking-wide text-beige-500">Recently viewed</p>
      <ul className="mt-1 divide-y divide-ink-800">
        {recent.map((s) => {
          const key = `${s.ticker}:${s.market}`
          return (
            <li key={s.search_id} className="flex items-center justify-between gap-2 py-2">
              <Link to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`} className="min-w-0">
                <p className="font-semibold text-beige-50">{s.ticker}</p>
                <p className="truncate text-xs text-beige-400">
                  {s.company_name ? `${s.company_name} · ` : ''}
                  {s.market} · {timeAgo(s.last_viewed_at)}
                </p>
              </Link>
              <Button variant="secondary" className="shrink-0 px-2.5 py-1 text-xs" disabled={busyKey === key} onClick={() => onAction(s)}>
                {actionLabel}
              </Button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [options, setOptions] = useState(null)
  const [prefs, setPrefs] = useState(null)
  const [draft, setDraft] = useState(null)
  const [prefMsg, setPrefMsg] = useState(null)
  const [watchlist, setWatchlist] = useState([])
  const [history, setHistory] = useState(null)
  const [recent, setRecent] = useState(null)
  const [busyKey, setBusyKey] = useState('')
  const [error, setError] = useState('')

  const loadHistory = useCallback(() => Research.list().then(setHistory).catch((e) => setError(e.message)), [])
  const loadWatchlist = useCallback(() => Watchlist.list().then(setWatchlist).catch((e) => setError(e.message)), [])

  useEffect(() => {
    Promise.all([Preferences.options(), Preferences.get()])
      .then(([o, p]) => {
        setOptions(o)
        setPrefs(p)
        setDraft({ market: p.market, analysis_period: p.analysis_period, experience_level: p.experience_level })
      })
      .catch((e) => setError(e.message))
    loadWatchlist()
    loadHistory()
    History.searches(6)
      .then(setRecent)
      .catch(() => setRecent([]))
  }, [loadHistory, loadWatchlist])

  // Refresh history while any task is still running
  useEffect(() => {
    if (!history?.some((t) => t.status === 'Pending' || t.status === 'Processing')) return
    const t = setInterval(loadHistory, 3000)
    return () => clearInterval(t)
  }, [history, loadHistory])

  const savePrefs = async () => {
    try {
      const p = await Preferences.update(draft)
      setPrefs(p)
      setPrefMsg({ kind: 'success', text: 'Preferences saved' })
    } catch (e) {
      setPrefMsg({ kind: 'error', text: e.message })
    }
    setTimeout(() => setPrefMsg(null), 2500)
  }

  const startResearch = async (ticker, market) => {
    try {
      const task = await Research.start({ ticker, market, period: prefs.analysis_period })
      navigate(`/research/${task.task_id}`)
    } catch (e) {
      setError(e.message)
    }
  }

  const addToWatchlist = async (s) => {
    setBusyKey(`${s.ticker}:${s.market}`)
    setError('')
    try {
      await Watchlist.add({ ticker: s.ticker, market: s.market })
      await loadWatchlist()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusyKey('')
    }
  }

  const researchRecent = async (s) => {
    setBusyKey(`${s.ticker}:${s.market}`)
    await startResearch(s.ticker, s.market)
    setBusyKey('')
  }

  const removeSaved = async (id) => {
    try {
      await Watchlist.remove(id)
      loadWatchlist()
    } catch (e) {
      setError(e.message)
    }
  }

  if (!options || !prefs) return error ? <Alert>{error}</Alert> : <Spinner className="mt-16" />
  const dirty =
    draft.market !== prefs.market ||
    draft.analysis_period !== prefs.analysis_period ||
    draft.experience_level !== prefs.experience_level

  return (
    <div className="space-y-6">
      <section className="relative overflow-hidden rounded-2xl border border-ink-700 bg-gradient-to-br from-ink-900 via-ink-900 to-orange-950/40 px-6 py-7 shadow-lg shadow-black/40">
        <div className="pointer-events-none absolute -right-16 -top-20 h-64 w-64 rounded-full bg-orange-500/10 blur-3xl" />
        <p className="text-xs font-semibold uppercase tracking-[0.25em] text-orange-400">Hi {user.full_name.split(' ')[0]}</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-beige-50 sm:text-4xl">
          Welcome to <span className="text-orange-400">StockIT</span>
        </h1>
        <p className="mt-1 text-lg font-medium text-beige-200">Multi-Agent Stock Research Analyst</p>
        <p className="mt-2 max-w-2xl text-beige-300">
          Stock research by a team of AI agents: market data, financial analysis, technical trends, news sentiment and risk
          analysis. Researching {prefs.market} stocks over{' '}
          {options.periods.find((p) => p.value === prefs.analysis_period)?.label.toLowerCase()} by default.
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Link to="/compare" className="glass glass-orange rounded-lg px-4 py-2 text-sm">
            Compare stocks
          </Link>
          <a href="#search" className="glass glass-dark rounded-lg px-4 py-2 text-sm font-medium">
            Research a stock
          </a>
        </div>
        <div className="mt-6 grid gap-2 sm:grid-cols-3 lg:grid-cols-7">
          {AGENTS.map((a) => (
            <div
              key={a.name}
              className={`rounded-xl border px-3 py-2.5 ${a.live ? 'border-orange-500/30 bg-ink-850' : 'border-ink-700 bg-ink-900/60 opacity-60'}`}
            >
              <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-wide text-beige-500">
                <span className={`h-1.5 w-1.5 rounded-full ${a.live ? 'bg-emerald-400' : 'bg-beige-500'}`} />
                {a.live ? 'Active' : 'Coming soon'} · M{a.module}
              </p>
              <p className="mt-1 text-sm font-semibold text-beige-50">{a.name}</p>
              <p className="text-xs text-beige-400">{a.text}</p>
            </div>
          ))}
        </div>
      </section>
      <Alert>{error}</Alert>

      <NewResearch />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Research a stock (advanced)" className="lg:col-span-2" id="search">
          <p className="mb-3 text-sm text-beige-400">
            Search {prefs.market} by company name or ticker, then view prices or start a research task.
          </p>
          <StockSearch market={prefs.market} onSelect={(r) => navigate(`/stock/${r.market}/${encodeURIComponent(r.ticker)}`)} />
          <div className="mt-5">
            <RecentlyViewed />
          </div>
          <p id="popular" className="mt-5 text-xs uppercase tracking-wide text-beige-500">Popular on {prefs.market}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {(POPULAR[prefs.market] || []).map((t) => (
              <Link
                key={t}
                to={`/stock/${prefs.market}/${encodeURIComponent(t)}`}
                className="glass glass-dark rounded-full px-3 py-1 text-sm"
              >
                {t}
              </Link>
            ))}
          </div>
          <p className="mt-5 text-xs uppercase tracking-wide text-beige-500">Compare a sector</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {(SECTORS[prefs.market] || []).map(([name, list]) => (
              <Link
                key={name}
                to={`/compare?${new URLSearchParams({ tickers: list.join(','), market: prefs.market, period: prefs.analysis_period })}`}
                className="glass glass-tint rounded-lg px-3 py-1.5 text-sm"
              >
                {name} →
              </Link>
            ))}
          </div>
        </Card>

        <Card title="Preferences">
          <div className="space-y-3">
            <Select label="Market" options={options.markets} value={draft.market} onChange={(e) => setDraft({ ...draft, market: e.target.value })} />
            <Select
              label="Analysis period"
              options={options.periods}
              value={draft.analysis_period}
              onChange={(e) => setDraft({ ...draft, analysis_period: e.target.value })}
            />
            <Select
              label="Experience"
              options={options.experience_levels}
              value={draft.experience_level}
              onChange={(e) => setDraft({ ...draft, experience_level: e.target.value })}
            />
            <Button onClick={savePrefs} disabled={!dirty} className="w-full">
              Save preferences
            </Button>
            {prefMsg && <Alert kind={prefMsg.kind}>{prefMsg.text}</Alert>}
          </div>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title={`Watchlist (${watchlist.length})`}>
          {watchlist.length === 0 ? (
            <div>
              <Empty>No stocks saved yet. Open a stock and click ☆ Add to watchlist.</Empty>
              <RecentStockList recent={recent} actionLabel="Add to watchlist" onAction={addToWatchlist} busyKey={busyKey} />
            </div>
          ) : (
            <ul className="divide-y divide-ink-800">
              {watchlist.map((s) => (
                <li key={s.saved_stock_id} className="flex items-center justify-between gap-2 py-2.5">
                  <Link to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`} className="min-w-0">
                    <p className="font-semibold text-beige-50">{s.ticker}</p>
                    <p className="truncate text-xs text-beige-400">
                      {s.company_name} · {s.market}
                    </p>
                  </Link>
                  <div className="flex shrink-0 gap-1">
                    <Button variant="secondary" className="px-2.5 py-1 text-xs" onClick={() => startResearch(s.ticker, s.market)}>
                      Research
                    </Button>
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => removeSaved(s.saved_stock_id)} aria-label={`Remove ${s.ticker}`}>
                      Remove
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Research history" className="lg:col-span-2">
          {history === null ? (
            <Spinner />
          ) : history.length === 0 ? (
            <div>
              <Empty>No research yet. Open a stock and click Research to create a report.</Empty>
              <RecentStockList recent={recent} actionLabel="Research →" onAction={researchRecent} busyKey={busyKey} />
            </div>
          ) : (
            <div className="-mx-5 overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase tracking-wide text-beige-400">
                  <tr>
                    <th className="px-5 py-2">Company</th>
                    <th className="px-2 py-2">Market</th>
                    <th className="px-2 py-2">Period</th>
                    <th className="px-2 py-2">Date</th>
                    <th className="px-2 py-2">Status</th>
                    <th className="px-5 py-2" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-800">
                  {history.map((t) => (
                    <tr key={t.task_id} className="hover:bg-ink-800">
                      <td className="px-5 py-2.5">
                        <span className="font-semibold">{t.ticker}</span>
                        {t.company_name && <span className="ml-2 text-beige-400">{t.company_name}</span>}
                      </td>
                      <td className="px-2">{t.market}</td>
                      <td className="px-2">{t.requested_period}</td>
                      <td className="whitespace-nowrap px-2 text-beige-400">{dateTime(t.created_at)}</td>
                      <td className="px-2">
                        <StatusBadge status={t.status} />
                      </td>
                      <td className="px-5 text-right">
                        <Link to={`/research/${t.task_id}`} className="font-medium text-orange-400 hover:underline">
                          {t.has_report ? 'Open report' : 'Details'}
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
      <RecentComparisons limit={6} title="Recent comparisons" emptyText="Compare stocks to see them here, then reopen any comparison with one click." />
    </div>
  )
}
