import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Preferences, Research, Watchlist } from '../api'
import { useAuth } from '../auth'
import StockSearch from '../components/StockSearch'
import { Alert, Button, Card, Empty, Select, Spinner, StatusBadge } from '../components/ui'
import { dateTime } from '../format'

export default function Dashboard() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [options, setOptions] = useState(null)
  const [prefs, setPrefs] = useState(null)
  const [draft, setDraft] = useState(null)
  const [prefMsg, setPrefMsg] = useState(null)
  const [watchlist, setWatchlist] = useState([])
  const [history, setHistory] = useState(null)
  const [error, setError] = useState('')

  const loadHistory = useCallback(() => Research.list().then(setHistory).catch((e) => setError(e.message)), [])
  const loadWatchlist = useCallback(() => Watchlist.list().then(setWatchlist).catch((e) => setError(e.message)), [])

  useEffect(() => {
    Promise.all([Preferences.options(), Preferences.get()])
      .then(([o, p]) => {
        setOptions(o)
        setPrefs(p)
        setDraft({ market: p.market, analysis_period: p.analysis_period })
      })
      .catch((e) => setError(e.message))
    loadWatchlist()
    loadHistory()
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

  const removeSaved = async (id) => {
    try {
      await Watchlist.remove(id)
      loadWatchlist()
    } catch (e) {
      setError(e.message)
    }
  }

  if (!options || !prefs) return error ? <Alert>{error}</Alert> : <Spinner className="mt-16" />
  const dirty = draft.market !== prefs.market || draft.analysis_period !== prefs.analysis_period

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Welcome, {user.full_name.split(' ')[0]}</h1>
        <p className="text-sm text-slate-500">
          Researching {prefs.market} stocks over{' '}
          {options.periods.find((p) => p.value === prefs.analysis_period)?.label.toLowerCase()} by default.
        </p>
      </div>
      <Alert>{error}</Alert>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Research a stock" className="lg:col-span-2">
          <p className="mb-3 text-sm text-slate-500">
            Search {prefs.market} by company name or ticker, then view prices or start a research task.
          </p>
          <StockSearch market={prefs.market} onSelect={(r) => navigate(`/stock/${r.market}/${encodeURIComponent(r.ticker)}`)} />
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
            <Empty>Save stocks from a stock page to find them here.</Empty>
          ) : (
            <ul className="divide-y divide-slate-100">
              {watchlist.map((s) => (
                <li key={s.saved_stock_id} className="flex items-center justify-between gap-2 py-2.5">
                  <Link to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`} className="min-w-0">
                    <p className="font-semibold text-slate-900">{s.ticker}</p>
                    <p className="truncate text-xs text-slate-500">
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
            <Empty>No research yet. Search for a stock to start.</Empty>
          ) : (
            <div className="-mx-5 overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-2">Company</th>
                    <th className="px-2 py-2">Market</th>
                    <th className="px-2 py-2">Period</th>
                    <th className="px-2 py-2">Date</th>
                    <th className="px-2 py-2">Status</th>
                    <th className="px-5 py-2" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {history.map((t) => (
                    <tr key={t.task_id} className="hover:bg-slate-50">
                      <td className="px-5 py-2.5">
                        <span className="font-semibold">{t.ticker}</span>
                        {t.company_name && <span className="ml-2 text-slate-500">{t.company_name}</span>}
                      </td>
                      <td className="px-2">{t.market}</td>
                      <td className="px-2">{t.requested_period}</td>
                      <td className="whitespace-nowrap px-2 text-slate-500">{dateTime(t.created_at)}</td>
                      <td className="px-2">
                        <StatusBadge status={t.status} />
                      </td>
                      <td className="px-5 text-right">
                        <Link to={`/research/${t.task_id}`} className="font-medium text-indigo-600 hover:underline">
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
    </div>
  )
}
