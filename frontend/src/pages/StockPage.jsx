import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Market, Preferences, Research, Watchlist } from '../api'
import PriceChart from '../components/PriceChart'
import { Alert, Button, Card, Select, Spinner } from '../components/ui'
import { big, num, pct } from '../format'

const PERIODS = [
  { value: '1M', label: '1 Month' },
  { value: '3M', label: '3 Months' },
  { value: '6M', label: '6 Months' },
  { value: '1Y', label: '1 Year' },
  { value: '5Y', label: '5 Years' },
]

export default function StockPage() {
  const { market, ticker } = useParams()
  const navigate = useNavigate()
  const [period, setPeriod] = useState(null)
  const [profile, setProfile] = useState(null)
  const [prices, setPrices] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(null)
  const [saved, setSaved] = useState(null)
  const [peers, setPeers] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    Preferences.get().then((p) => setPeriod(p.analysis_period)).catch(() => setPeriod('1Y'))
    Market.profile(ticker, market).then(setProfile).catch((e) => setError(e.message))
    Watchlist.list()
      .then((items) => setSaved(items.find((s) => s.ticker === ticker.toUpperCase() && s.market === market) || null))
      .catch(() => {})
  }, [ticker, market])

  useEffect(() => {
    if (!period) return
    setPrices(null)
    Market.prices(ticker, market, period).then(setPrices).catch((e) => setError(e.message))
  }, [ticker, market, period])

  const toggleWatchlist = async () => {
    try {
      if (saved) {
        await Watchlist.remove(saved.saved_stock_id)
        setSaved(null)
        setNotice({ kind: 'info', text: 'Removed from watchlist' })
      } else {
        setSaved(await Watchlist.add({ ticker, market }))
        setNotice({ kind: 'success', text: 'Added to watchlist' })
      }
    } catch (e) {
      setNotice({ kind: 'error', text: e.message })
    }
  }

  const runResearch = async () => {
    setBusy(true)
    try {
      const peerList = peers.split(/[,\s]+/).map((p) => p.trim()).filter(Boolean)
      const task = await Research.start({ ticker, market, period, ...(peerList.length ? { peers: peerList } : {}) })
      navigate(`/research/${task.task_id}`)
    } catch (e) {
      setNotice({ kind: 'error', text: e.message })
      setBusy(false)
    }
  }

  const s = prices?.summary
  const issues = prices?.validation?.issues || []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-slate-500">{market}</p>
          <h1 className="text-2xl font-semibold text-slate-900">
            {ticker.toUpperCase()} {profile && <span className="font-normal text-slate-500">· {profile.name}</span>}
          </h1>
          {profile && (
            <p className="text-sm text-slate-500">
              {[profile.sector, profile.industry, profile.country].filter(Boolean).join(' · ')}
            </p>
          )}
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={toggleWatchlist} disabled={!profile}>
            {saved ? '★ In watchlist' : '☆ Add to watchlist'}
          </Button>
        </div>
      </div>
      <Alert>{error}</Alert>
      {notice && <Alert kind={notice.kind}>{notice.text}</Alert>}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card
          title="Price history"
          className="lg:col-span-2"
          actions={
            period && (
              <div className="w-36">
                <Select options={PERIODS} value={period} onChange={(e) => setPeriod(e.target.value)} />
              </div>
            )
          }
        >
          {!prices ? <Spinner className="py-24" /> : <PriceChart bars={prices.bars} currency={prices.currency} />}
          {prices && (
            <p className="mt-2 text-xs text-slate-400">
              Source: {prices.source.provider} · retrieved {new Date(prices.source.retrieved_at).toLocaleString()}
            </p>
          )}
        </Card>

        <div className="space-y-6">
          <Card title="Run research">
            <p className="mb-3 text-sm text-slate-500">
              Collects validated market data and runs the Fundamental Analysis Agent for the selected period.
            </p>
            <label className="mb-3 block">
              <span className="mb-1 block text-sm font-medium text-slate-700">Peers (optional)</span>
              <input
                value={peers}
                onChange={(e) => setPeers(e.target.value)}
                placeholder="e.g. MSFT, GOOGL"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-indigo-500"
              />
              <span className="mt-1 block text-xs text-slate-400">Leave empty to use default sector peers.</span>
            </label>
            <Button onClick={runResearch} disabled={busy || !profile} className="w-full">
              {busy ? 'Starting…' : `Research ${ticker.toUpperCase()} (${period || ''})`}
            </Button>
          </Card>

          {s && (
            <Card title="Period summary">
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <Stat label="Last close" value={`${num(s.last_close)} ${s.currency || ''}`} />
                <Stat label="Period return" value={pct(s.period_return)} tone={s.period_return >= 0 ? 'up' : 'down'} />
                <Stat label="High" value={num(s.period_high)} />
                <Stat label="Low" value={num(s.period_low)} />
                <Stat label="Trading days" value={s.observations} />
                <Stat label="Market cap" value={big(profile?.market_cap)} />
              </dl>
            </Card>
          )}

          {prices && (
            <Card title="Data checks">
              {issues.length === 0 ? (
                <p className="text-sm text-emerald-700">No missing values, duplicate dates or inconsistent bars found.</p>
              ) : (
                <ul className="max-h-48 space-y-1 overflow-auto text-sm">
                  {issues.map((i, k) => (
                    <li key={k} className={i.severity === 'error' ? 'text-rose-700' : 'text-amber-700'}>
                      {i.date && <span className="font-mono text-xs">{i.date} </span>}
                      {i.message}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          )}
        </div>
      </div>

      {profile?.description && (
        <Card title="About">
          <p className="text-sm leading-relaxed text-slate-600">{profile.description}</p>
        </Card>
      )}
    </div>
  )
}

function Stat({ label, value, tone }) {
  const color = tone === 'up' ? 'text-emerald-700' : tone === 'down' ? 'text-rose-700' : 'text-slate-900'
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className={`font-semibold ${color}`}>{value}</dd>
    </div>
  )
}
