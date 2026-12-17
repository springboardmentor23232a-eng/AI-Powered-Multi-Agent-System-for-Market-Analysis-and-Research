import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { History, Market, Preferences, Research, Watchlist } from '../api'
import PriceChart from '../components/PriceChart'
import TechnicalChart from '../components/TechnicalChart'
import { TrendBadge } from '../components/Badges'
import { Glossary, ViewToggle, useDetailed } from '../components/Experience'
import NewsPanel from '../components/NewsPanel'
import { RiskSummaryCard } from '../components/RiskPanel'
import SimilarCompanies from '../components/SimilarCompanies'
import { ConditionsTable, IndicatorTiles, SignalBadge, TrendDetails } from '../components/TechnicalPanels'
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
  const [tech, setTech] = useState(null)
  const [techError, setTechError] = useState('')
  const [news, setNews] = useState(null)
  const [newsError, setNewsError] = useState('')
  const [risk, setRisk] = useState(null)
  const [riskError, setRiskError] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(null)
  const [saved, setSaved] = useState(null)
  const [peers, setPeers] = useState('')
  const [busy, setBusy] = useState(false)
  const [detailed, setDetailed] = useDetailed()

  useEffect(() => {
    Preferences.get().then((p) => setPeriod(p.analysis_period)).catch(() => setPeriod('1Y'))
    // Save this stock in the user's "recently viewed" list exactly once: with the company name
    // when the profile loads, or without it if the profile fails or the user leaves first
    // (for example by clicking Research straight away).
    let recorded = false
    const record = (name) => {
      if (recorded) return
      recorded = true
      History.recordSearch({ ticker, market, ...(name ? { company_name: name } : {}) }).catch(() => {})
    }
    Market.profile(ticker, market)
      .then((p) => {
        setProfile(p)
        record(p.name)
      })
      .catch((e) => {
        setError(e.message)
        record(null)
      })
    Watchlist.list()
      .then((items) => setSaved(items.find((s) => s.ticker === ticker.toUpperCase() && s.market === market) || null))
      .catch(() => {})
    return () => record(null)
  }, [ticker, market])

  // Risk analysis runs the other agents too (rule-based, nothing stored), so it loads on its own and never blocks the page
  useEffect(() => {
    let live = true
    setRisk(null)
    setRiskError('')
    Market.risk(ticker, market, '1Y')
      .then((r) => live && setRisk(r))
      .catch((e) => live && setRiskError(e.message))
    return () => {
      live = false
    }
  }, [ticker, market])

  // News does not depend on the analysis period, so it loads on its own and never blocks the page
  useEffect(() => {
    let live = true
    setNews(null)
    setNewsError('')
    Market.news(ticker, market, 20)
      .then((n) => live && setNews(n))
      .catch((e) => live && setNewsError(e.message))
    return () => {
      live = false
    }
  }, [ticker, market])

  useEffect(() => {
    if (!period) return
    setPrices(null)
    setTech(null)
    setTechError('')
    Market.prices(ticker, market, period).then(setPrices).catch((e) => setError(e.message))
    Market.technicals(ticker, market, period).then(setTech).catch((e) => setTechError(e.message))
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
          <p className="text-sm text-beige-400">{market}</p>
          <h1 className="text-2xl font-semibold text-beige-50">
            {ticker.toUpperCase()} {profile && <span className="font-normal text-beige-400">· {profile.name}</span>}
          </h1>
          {profile && (
            <p className="text-sm text-beige-400">
              {[profile.sector, profile.industry, profile.country].filter(Boolean).join(' · ')}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ViewToggle detailed={detailed} onChange={setDetailed} />
          <Button variant="secondary" onClick={toggleWatchlist} disabled={!profile}>
            {saved ? '★ In watchlist' : '☆ Add to watchlist'}
          </Button>
        </div>
      </div>
      <Alert>{error}</Alert>
      {notice && <Alert kind={notice.kind}>{notice.text}</Alert>}

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <Card
          title={detailed ? 'Price & indicators' : 'Price'}
          className="lg:col-span-2"
          actions={
            period && (
              <div className="w-36">
                <Select options={PERIODS} value={period} onChange={(e) => setPeriod(e.target.value)} />
              </div>
            )
          }
        >
          {tech && detailed ? (
            <TechnicalChart series={tech.series} currency={tech.currency} />
          ) : tech ? (
            <PriceChart bars={tech.series} currency={tech.currency} />
          ) : prices && techError ? (
            <PriceChart bars={prices.bars} currency={prices.currency} />
          ) : (
            <Spinner className="py-24" />
          )}
          {techError && <p className="mt-2 text-xs text-amber-300">Indicators unavailable: {techError}</p>}
          {prices && (
            <p className="mt-2 text-xs text-beige-500">
              Source: {prices.source.provider} · retrieved {new Date(prices.source.retrieved_at).toLocaleString()}
            </p>
          )}
        </Card>

        <div className="space-y-6">
          <Card title="Run research">
            <p className="mb-3 text-sm text-beige-400">
              Collects validated market data, then runs the Technical, Fundamental, News and Risk Analysis Agents for the selected period.
            </p>
            <label className="mb-3 block">
              <span className="mb-1 block text-sm font-medium text-beige-200">Peers (optional)</span>
              <input
                value={peers}
                onChange={(e) => setPeers(e.target.value)}
                placeholder="e.g. MSFT, GOOGL"
                className="w-full rounded-lg border border-ink-600 bg-ink-950 px-3 text-beige-50 placeholder:text-beige-500 py-2 text-sm outline-none focus:border-orange-500"
              />
              <span className="mt-1 block text-xs text-beige-500">Leave empty to use default sector peers.</span>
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
                <p className="text-sm text-emerald-400">No missing values, duplicate dates or inconsistent bars found.</p>
              ) : (
                <ul className="max-h-48 space-y-1 overflow-auto text-sm">
                  {issues.map((i, k) => (
                    <li key={k} className={i.severity === 'error' ? 'text-rose-400' : 'text-amber-400'}>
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

      {tech && (
        <div className="grid items-start gap-6 lg:grid-cols-3">
          <Card
            title="Technical snapshot"
            className="lg:col-span-2"
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <TrendBadge trend={tech.ml_trend} prefix="Last 20 days" />
                <SignalBadge signal={tech.signals.overall_signal} prefix={`Indicators (${tech.period})`} />
              </div>
            }
          >
            {tech.ml_trend && (
              <p className="mb-3 text-sm text-beige-200">
                Over the last {tech.ml_trend.window_days} trading days this stock has been{' '}
                <b className="text-beige-50">{tech.ml_trend.display.toLowerCase()}</b>, according to our trend model (
                {Math.round(tech.ml_trend.confidence * 100)}% confidence). The indicators below give the detail.
              </p>
            )}
            <IndicatorTiles analysis={tech} />
            <div className="mt-4">
              <TrendDetails trend={tech.trend} />
            </div>
            {tech.issues.length > 0 && (
              <ul className="mt-3 space-y-1 text-xs text-amber-300">
                {tech.issues.map((i) => (
                  <li key={i}>• {i}</li>
                ))}
              </ul>
            )}
            <p className="mt-3 text-xs text-beige-500">
              Window {tech.analysis_start} to {tech.analysis_end} · {tech.bars_in_window} trading days. Run research for a
              written explanation. Indicators describe past prices and are not predictions.
            </p>
          </Card>
          <Card title={detailed ? 'Technical conditions' : 'Signals present now'}>
            <ConditionsTable conditions={detailed ? tech.conditions : tech.conditions.filter((c) => c.status === 'met')} />
          </Card>
        </div>
      )}

      {!detailed && tech && (
        <Card title="New to these terms?">
          <Glossary keys={['trend', 'ema', 'rsi', 'macd', 'volatility']} />
        </Card>
      )}

      {news ? (
        <NewsPanel news={news} detailed={detailed} limit={5} />
      ) : (
        <Card title="News & sentiment">
          {newsError ? (
            <p className="text-sm text-beige-300">News analysis unavailable: {newsError}. Nothing has been estimated in its place.</p>
          ) : (
            <Spinner />
          )}
        </Card>
      )}

      {risk ? (
        <RiskSummaryCard risk={risk} />
      ) : (
        <Card title="Risk">
          {riskError ? (
            <p className="text-sm text-beige-300">Risk analysis unavailable: {riskError}. Nothing has been estimated in its place.</p>
          ) : (
            <Spinner />
          )}
        </Card>
      )}

      {period && <SimilarCompanies ticker={ticker} market={market} period={period} />}

      {profile?.description && (
        <Card title="About">
          <p className="text-sm leading-relaxed text-beige-300">{profile.description}</p>
        </Card>
      )}
    </div>
  )
}

function Stat({ label, value, tone }) {
  const color = tone === 'up' ? 'text-emerald-400' : tone === 'down' ? 'text-rose-400' : 'text-beige-50'
  return (
    <div>
      <dt className="text-xs text-beige-400">{label}</dt>
      <dd className={`font-semibold ${color}`}>{value}</dd>
    </div>
  )
}
