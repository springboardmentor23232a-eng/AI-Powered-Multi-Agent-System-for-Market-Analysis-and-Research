import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useApiErrorHandler } from '../auth/useApiErrorHandler'
import FundamentalPanel from '../components/analysis/FundamentalPanel'
import NewsPanel from '../components/analysis/NewsPanel'
import RiskPanel from '../components/analysis/RiskPanel'
import TechnicalPanel from '../components/analysis/TechnicalPanel'
import AppHeader from '../components/AppHeader'
import PriceChart from '../components/charts/PriceChart'
import CompanyProfileCard from '../components/stock/CompanyProfileCard'
import DataQualityCard from '../components/stock/DataQualityCard'
import FinancialStatementsCard from '../components/stock/FinancialStatementsCard'
import SourceNote from '../components/stock/SourceNote'
import { Alert, Button, Card } from '../components/ui'
import { ANALYSIS_PERIODS } from '../constants'
import { useApiData } from '../hooks/useApiData'
import { changeClass, formatLarge, formatPercent, formatPrice } from '../utils/format'

const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'fundamentals', label: 'Fundamentals' },
  { key: 'technical', label: 'Technical' },
  { key: 'news', label: 'News' },
  { key: 'risk', label: 'Risk' },
]

function periodStats(bars) {
  if (!bars?.length) return null
  const first = bars[0]
  const last = bars[bars.length - 1]
  const high = Math.max(...bars.map((b) => b.high))
  const low = Math.min(...bars.map((b) => b.low))
  const avgVolume = bars.reduce((sum, b) => sum + b.volume, 0) / bars.length
  return { last, change: last.close - first.close, changePct: last.close / first.close - 1, high, low, avgVolume }
}

export default function StockPage() {
  const { market, ticker } = useParams()
  const { token } = useAuth()
  const handleError = useApiErrorHandler()
  const navigate = useNavigate()
  const stockKey = `${market}/${ticker}`

  const [chosenPeriod, setChosenPeriod] = useState(null)
  const [tab, setTab] = useState('overview')
  const [watchMessage, setWatchMessage] = useState({ stockKey: null })

  // The default analysis period comes from the user's preferences (Module 1).
  const preferences = useApiData(token, () => api.getPreferences(token))
  const period = chosenPeriod ?? preferences.data?.analysis_period ?? (preferences.error ? '1Y' : null)

  const profileState = useApiData(stockKey, () => api.getProfile(token, market, ticker))
  const financialsState = useApiData(stockKey, () => api.getFinancials(token, market, ticker))
  const historyState = useApiData(period ? `${stockKey}/${period}` : null, () =>
    api.getPriceHistory(token, market, ticker, period),
  )
  const profile = profileState.data
  const history = historyState.data
  const financials = financialsState.data
  const error = profileState.error || historyState.error

  const stats = useMemo(() => periodStats(history?.bars), [history])
  const currency = history?.currency ?? profile?.currency

  async function startResearch() {
    try {
      const task = await api.startResearch(token, { ticker, market, period })
      navigate(`/research/${task.task_id}`)
    } catch (err) {
      setWatchMessage({ stockKey, kind: 'error', text: handleError(err) })
    }
  }

  async function addToWatchlist() {
    try {
      await api.addToWatchlist(token, ticker, market)
      setWatchMessage({ stockKey, kind: 'success', text: `${ticker} was added to your watchlist.` })
    } catch (err) {
      const text = err.status === 409 ? `${ticker} is already in your watchlist.` : handleError(err)
      setWatchMessage({ stockKey, kind: err.status === 409 ? 'success' : 'error', text })
    }
  }

  if (error && !profile && !history) {
    return (
      <div className="min-h-screen">
        <AppHeader />
        <main className="mx-auto max-w-6xl px-4 py-8">
          <Alert>{error}</Alert>
          <Link to="/" className="mt-4 inline-block text-sm text-indigo-600 hover:underline">← Back to workspace</Link>
        </main>
      </div>
    )
  }

  return (
    <div className="min-h-screen">
      <AppHeader />
      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6">
        <Link to="/" className="text-sm text-indigo-600 hover:underline">← Workspace</Link>

        {/* Title row */}
        <section className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-semibold">{profile?.name ?? ticker}</h1>
              <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">{market}</span>
            </div>
            <p className="text-sm text-slate-500">{ticker}{profile?.sector && ` · ${profile.sector}`}{profile?.industry && ` · ${profile.industry}`}</p>
          </div>
          {stats && (
            <div className="text-right">
              <p className="text-2xl font-semibold tabular-nums">{formatPrice(stats.last.close, currency)}</p>
              <p className={`text-sm tabular-nums ${changeClass(stats.change)}`}>
                {stats.change >= 0 ? '+' : ''}{formatPrice(stats.change, currency)} ({formatPercent(stats.changePct, 2)}) over {period}
              </p>
              <p className="text-xs text-slate-500">Last close {stats.last.date}</p>
            </div>
          )}
        </section>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div role="tablist" aria-label="Stock sections" className="flex gap-1 rounded-lg bg-slate-100 p-1 text-sm">
            {TABS.map((t) => (
              <button key={t.key} role="tab" type="button" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
                className={`rounded-md px-4 py-1.5 ${tab === t.key ? 'bg-white font-medium shadow-sm' : 'text-slate-600'}`}>
                {t.label}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2">
            <div aria-label="Analysis period" className={`flex gap-1 text-sm ${tab === 'fundamentals' || tab === 'news' ? 'invisible' : ''}`}>
              {ANALYSIS_PERIODS.map((p) => (
                <button key={p.value} type="button" onClick={() => setChosenPeriod(p.value)} aria-pressed={period === p.value}
                  className={`rounded-md px-2.5 py-1 ${period === p.value ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                  {p.value}
                </button>
              ))}
            </div>
            <Button variant="secondary" onClick={addToWatchlist}>+ Watchlist</Button>
            <Button onClick={startResearch} disabled={!period}>Run full research</Button>
          </div>
        </div>
        {watchMessage.stockKey === stockKey && <Alert kind={watchMessage.kind}>{watchMessage.text}</Alert>}

        {tab === 'overview' && (
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Card title="Price history" description="Daily candles (open, high, low, close) with trading volume.">
                {history ? (
                  <>
                    <PriceChart bars={history.bars} currency={currency} />
                    <SourceNote source={history.source} />
                  </>
                ) : historyState.error ? (
                  <Alert>{historyState.error}</Alert>
                ) : (
                  <p className="text-sm text-slate-500">Loading prices…</p>
                )}
              </Card>
              {financials && <FinancialStatementsCard financials={financials} />}
              {financialsState.error && <Card title="Financial statements"><Alert>{financialsState.error}</Alert></Card>}
            </div>

            <div className="space-y-6">
              {stats && (
                <Card title={`Key figures (${period})`}>
                  <dl className="grid grid-cols-2 gap-3 text-sm">
                    <div><dt className="text-slate-500">Period high</dt><dd className="font-medium tabular-nums">{formatPrice(stats.high, currency)}</dd></div>
                    <div><dt className="text-slate-500">Period low</dt><dd className="font-medium tabular-nums">{formatPrice(stats.low, currency)}</dd></div>
                    <div><dt className="text-slate-500">Return</dt><dd className={`font-medium tabular-nums ${changeClass(stats.changePct)}`}>{formatPercent(stats.changePct, 2)}</dd></div>
                    <div><dt className="text-slate-500">Avg. volume</dt><dd className="font-medium tabular-nums">{formatLarge(stats.avgVolume)}</dd></div>
                  </dl>
                </Card>
              )}
              {history && <DataQualityCard quality={history.quality} />}
              {profile && <CompanyProfileCard profile={profile} />}
            </div>
          </div>
        )}
        {tab === 'fundamentals' && <FundamentalPanel market={market} ticker={ticker} />}
        {tab === 'technical' && period && <TechnicalPanel market={market} ticker={ticker} period={period} />}
        {tab === 'news' && <NewsPanel market={market} ticker={ticker} />}
        {tab === 'risk' && period && <RiskPanel market={market} ticker={ticker} period={period} />}
      </main>
    </div>
  )
}
