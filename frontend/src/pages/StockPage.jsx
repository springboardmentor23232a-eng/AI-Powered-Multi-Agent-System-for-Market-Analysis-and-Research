import { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Activity, BarChart3, Building2, Gauge, LineChart, Newspaper, Play, ShieldAlert, Star, Wallet } from 'lucide-react'
import { History, Market, Preferences, Research, Watchlist } from '../api'
import { Badge, RiskBadge, StabilityBadge, TrendBadge } from '../components/Badges'
import { Glossary, ModeHeight, ViewToggle, useDetailed } from '../components/Experience'
import { KeyTiles, SummaryCard } from '../components/SimpleView'
import { fundamentalSimple, newsSimple, overviewSimple, riskSimple, technicalSimple } from '../simple'
import { ReturnsHistogram, TechnicalFigure } from '../components/charts/TechnicalCharts'
import { DuPontChart, PeerBubble, RatioTrends, RevenueIncomeChart } from '../components/charts/FundamentalCharts'
import { EventTimeline, PublisherSentiment, SentimentTimeline } from '../components/charts/NewsCharts'
import { CorrelationHeatmap, RiskRadar, ScenarioFanChart, VarHistogram } from '../components/charts/RiskCharts'
import { DataQualityCard } from '../components/charts/MoreCharts'
import NewsPanel from '../components/NewsPanel'
import RiskPanel from '../components/RiskPanel'
import SimilarCompanies from '../components/SimilarCompanies'
import { Skeleton } from '../components/Skeleton'
import { CandleChart, FundamentalsRadar, RiskMeter, RsiGauge, SentimentDonut } from '../components/StockCharts'
import Tabs, { TabPanel } from '../components/Tabs'
import { ConditionsTable, IndicatorTiles, SignalBadge, TrendDetails } from '../components/TechnicalPanels'
import { changeClass, signed } from '../components/WatchlistTable'
import { Alert, Button, Card, Select } from '../components/ui'
import { big, mult, num, pct } from '../format'

const PERIODS = [
  { value: '1M', label: '1 Month' },
  { value: '3M', label: '3 Months' },
  { value: '6M', label: '6 Months' },
  { value: '1Y', label: '1 Year' },
  { value: '5Y', label: '5 Years' },
]
const TABS = [
  { id: 'overview', label: 'Overview', icon: LineChart },
  { id: 'technical', label: 'Technical', icon: Activity },
  { id: 'fundamental', label: 'Fundamental', icon: Wallet },
  { id: 'news', label: 'News', icon: Newspaper },
  { id: 'risk', label: 'Risk', icon: ShieldAlert },
]

// Shown while a section's data loads, or why it is missing (never an estimate)
function Pending({ error, what, height = 260 }) {
  if (error) return <p className="py-8 text-center text-sm text-beige-300">{what} unavailable: {error}. Nothing has been estimated in its place.</p>
  return <Skeleton className="w-full rounded-xl" style={{ height }} />
}

// 52-week low ... high with a marker at today's close
function RangeBar({ low, high, value, currency }) {
  if (low == null || high == null || value == null || high <= low) return <p className="text-xs text-beige-500">52-week range not available</p>
  const k = Math.max(0, Math.min(1, (value - low) / (high - low)))
  return (
    <div className="w-full max-w-sm" title={`Lowest and highest daily close of the last 52 weeks (intraday highs and lows can go further). Today's close is ${(k * 100).toFixed(0)}% of the way from the low to the high.`}>
      <div className="flex justify-between text-[11px] uppercase tracking-[0.1em] text-beige-500"><span>52-week low</span><span>high · closes</span></div>
      <div className="relative mt-1.5 h-1.5 rounded-full bg-gradient-to-r from-rose-500/50 via-amber-300/40 to-emerald-400/60">
        <span className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink-950 bg-orange-400 shadow-[0_0_10px_rgb(215_242_90/0.6)]" style={{ left: `${k * 100}%` }} />
      </div>
      <div className="mono-num mt-1.5 flex justify-between text-xs text-beige-300"><span>{num(low)}</span><span>{num(high)} {currency}</span></div>
    </div>
  )
}

function Chip({ icon: Icon, label, value, title }) {
  return (
    <span title={title} className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.04] px-3 py-1 text-xs ring-1 ring-white/10">
      {Icon && <Icon size={12} className="text-beige-400" aria-hidden />}
      <span className="text-beige-500">{label}</span>
      <span className="tnum font-medium text-beige-100">{value}</span>
    </span>
  )
}

const YEAR_ROWS = [
  ['Revenue', 'revenue', big], ['Net income', 'net_income', big], ['Revenue growth', 'revenue_growth', pct], ['Net income growth', 'net_income_growth', pct],
  ['Gross margin', 'gross_margin', pct], ['Operating margin', 'operating_margin', pct], ['Net margin', 'net_margin', pct], ['ROE', 'roe', pct], ['ROA', 'roa', pct],
  ['Debt-to-equity', 'debt_to_equity', mult], ['Current ratio', 'current_ratio', mult], ['Interest coverage', 'interest_coverage', mult], ['EPS', 'eps', num],
  ['Free cash flow', 'free_cash_flow', big],
]
const PEER_NAMES = { pe_ratio: 'P/E', pb_ratio: 'P/B', roe: 'ROE', net_margin: 'Net margin', debt_to_equity: 'Debt-to-equity', revenue_growth: 'Revenue growth' }

// Module 9 fundamental dashboard: ratios by year, growth, peers, the stability model and the data notes
function FundamentalDashboard({ fm, peers, assessment, ticker }) {
  const years = fm.years.slice(-4)
  const g = fm.growth || {}
  const sm = fm.stability_model
  return (
    <>
      <Card title="Ratios by fiscal year" className="lg:col-span-5" actions={assessment && <Badge tone={{ strong: 'up', weak: 'down', mixed: 'warn' }[assessment.overall] || 'neutral'} title={assessment.summary}>Overall: {assessment.overall.replace('_', ' ')} · confidence {assessment.confidence}</Badge>}>
        {years.length === 0 ? <p className="text-sm text-beige-400">No annual statements were returned.</p> : (
          <div className="-mx-5 overflow-x-auto">
            <table className="tnum w-full min-w-[560px] text-sm">
              <thead className="text-left text-[11px] uppercase tracking-[0.08em] text-beige-500">
                <tr><th className="px-5 py-2 font-medium">Metric</th>{years.map((y) => <th key={y.period_end} className="px-3 py-2 text-right font-medium">FY {y.period_end}</th>)}</tr>
              </thead>
              <tbody>
                {YEAR_ROWS.map(([lab, key, fmt]) => (
                  <tr key={key} className="border-t border-white/[0.05]">
                    <td className="px-5 py-1.5 text-beige-300">{lab}</td>
                    {years.map((y) => <td key={y.period_end} className={`px-3 py-1.5 text-right ${key.endsWith('growth') && y[key] != null ? (y[key] >= 0 ? 'text-emerald-300' : 'text-rose-300') : 'text-beige-100'}`}>{fmt(y[key])}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-xs text-beige-400">
          Growth over {g.years_covered || 0} fiscal year(s): revenue {pct(g.revenue_cagr)} a year ({(g.revenue_trend || 'n/a').replace('_', ' ')}), net income {pct(g.net_income_cagr)} a year ({(g.earnings_trend || 'n/a').replace('_', ' ')}).
        </p>
      </Card>
      <Card title="Peer comparison" className="lg:col-span-3">
        {peers?.peers?.length ? (
          <>
            <p className="mb-2 text-xs text-beige-400">Peers: {peers.peers.map((p) => p.ticker).join(', ')}. {peers.note}</p>
            <div className="-mx-5 overflow-x-auto">
              <table className="tnum w-full text-sm">
                <thead className="text-left text-[11px] uppercase tracking-[0.08em] text-beige-500"><tr><th className="px-5 py-2 font-medium">Metric</th><th className="px-3 py-2 text-right font-medium">{ticker}</th><th className="px-3 py-2 text-right font-medium">Peer median</th><th className="px-5 py-2 font-medium">Position</th></tr></thead>
                <tbody>
                  {peers.comparisons.map((c) => {
                    const f = ['pe_ratio', 'pb_ratio', 'debt_to_equity'].includes(c.metric) ? mult : pct
                    return (
                      <tr key={c.metric} className="border-t border-white/[0.05]">
                        <td className="px-5 py-1.5 text-beige-300">{PEER_NAMES[c.metric] || c.metric}</td>
                        <td className="px-3 py-1.5 text-right text-beige-100">{f(c.company_value)}</td>
                        <td className="px-3 py-1.5 text-right text-beige-300">{f(c.peer_median)}</td>
                        <td className="px-5 py-1.5 text-beige-400">{c.position.replace('_', ' ')}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : <p className="text-sm text-beige-400">No peer data was available for a comparison. Nothing has been estimated in its place.</p>}
      </Card>
      <Card title="Stability model and data notes" className="lg:col-span-2">
        {sm?.available ? (
          <p className="text-sm text-beige-200"><StabilityBadge stability={sm} /> <span className="mt-2 block text-xs text-beige-400">Distress-risk score {Math.round(sm.risk_probability * 100)}% (flagged at {Math.round(sm.threshold * 100)}%), {sm.model?.algorithm}. Trained on Taiwanese companies 1999-2009: indicative only.</span></p>
        ) : <p className="text-sm text-beige-400">Stability model not applied{sm?.reason ? `: ${sm.reason}` : ''}.</p>}
        <p className="mt-4 text-[11px] font-semibold uppercase tracking-[0.1em] text-beige-500">Data issues</p>
        {fm.issues?.length ? (
          <ul className="mt-1 space-y-1 text-xs text-amber-200">{fm.issues.map((i, k) => <li key={k}>• {i.message}</li>)}</ul>
        ) : <p className="mt-1 text-xs text-beige-400">No data issues found in the statements.</p>}
      </Card>
    </>
  )
}

function Stat({ label, value, tone }) {
  const color = tone === 'up' ? 'text-emerald-300' : tone === 'down' ? 'text-rose-300' : 'text-beige-50'
  return (
    <div className="rounded-xl bg-white/[0.02] px-3 py-2 ring-1 ring-white/[0.05]">
      <dt className="text-[11px] uppercase tracking-[0.08em] text-beige-500">{label}</dt>
      <dd className={`tnum mt-0.5 font-semibold ${color}`}>{value}</dd>
    </div>
  )
}

export default function StockPage() {
  const { market, ticker } = useParams()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const tab = TABS.some((t) => t.id === params.get('tab')) ? params.get('tab') : 'overview'
  const setTab = (id) => setParams((p) => { const n = new URLSearchParams(p); n.set('tab', id); return n }, { replace: true })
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
    setProfile(null)
    setError('')
    Preferences.get().then((p) => setPeriod(p.analysis_period)).catch(() => setPeriod('1Y'))
    // Save this stock in "recently viewed" exactly once: with the name when the profile loads, without it otherwise
    let recorded = false
    const record = (name) => {
      if (recorded) return
      recorded = true
      History.recordSearch({ ticker, market, ...(name ? { company_name: name } : {}) }).catch(() => {})
    }
    Market.profile(ticker, market)
      .then((p) => { setProfile(p); record(p.name) })
      .catch((e) => { setError(e.message); record(null) })
    Watchlist.list().then((items) => setSaved(items.find((s) => s.ticker === ticker.toUpperCase() && s.market === market) || null)).catch(() => {})
    return () => record(null)
  }, [ticker, market])

  // Risk runs the other agents too (rule-based, nothing stored); it also returns the fundamental ratios for the radar
  useEffect(() => {
    let live = true
    setRisk(null)
    setRiskError('')
    Market.risk(ticker, market, '1Y').then((r) => live && setRisk(r)).catch((e) => live && setRiskError(e.message))
    return () => { live = false }
  }, [ticker, market])

  useEffect(() => {
    let live = true
    setNews(null)
    setNewsError('')
    Market.news(ticker, market, 20).then((n) => live && setNews(n)).catch((e) => live && setNewsError(e.message))
    return () => { live = false }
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
  const closes = (tech?.series || []).map((p) => p.close)
  const last = tech?.latest?.close ?? s?.last_close ?? profile?.current_price
  const dayChange = closes.length >= 2 ? closes.at(-1) / closes.at(-2) - 1 : null
  const currency = tech?.currency || s?.currency || profile?.currency
  const fm = risk?.fundamental_metrics
  const pe = fm?.valuation?.pe_ratio
  const T = ticker.toUpperCase()

  return (
    <div className="enter space-y-6">
      {/* Hero */}
      <section className="panel relative overflow-hidden p-5 sm:p-6">
        <div className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-orange-500/[0.07] blur-3xl" />
        <div className="relative flex flex-wrap items-start justify-between gap-6">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-xs uppercase tracking-[0.16em] text-beige-500">{market}{profile?.exchange ? ` · ${profile.exchange}` : ''}</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight text-beige-50 sm:text-3xl">
              {T} {profile ? <span className="font-normal text-beige-400">· {profile.name}</span> : !error && <Skeleton className="inline-block h-6 w-48 align-middle" />}
            </h1>
            <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
              {last != null ? <span className="mono-num text-4xl font-semibold tracking-tight text-beige-50">{num(last)}</span> : <Skeleton className="h-10 w-40" />}
              <span className="text-sm text-beige-500">{currency}</span>
              {tech && <span className={`tnum text-lg font-semibold ${changeClass(dayChange)}`}>{signed(dayChange)} <span className="text-xs font-normal text-beige-500">day</span></span>}
              {s && <span className={`tnum text-sm ${changeClass(s.period_return)}`}>{signed(s.period_return)} <span className="text-xs text-beige-500">{period}</span></span>}
            </div>
            {tech?.latest?.date && <p className="mt-1 text-xs text-beige-500">Close of {tech.latest.date}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              <Chip icon={Building2} label="Mkt cap" value={profile ? big(profile.market_cap) : '…'} />
              <Chip icon={BarChart3} label="P/E" value={risk ? (pe != null ? mult(pe).replace('x', '') : 'n/a') : riskError ? 'n/a' : '…'} title={fm?.valuation?.unavailable_reason ? `Not available: ${fm.valuation.unavailable_reason}` : fm?.valuation?.eps_basis ? `EPS basis: ${fm.valuation.eps_basis}` : 'Price / earnings per share'} />
              {profile?.sector && <Chip label="Sector" value={profile.sector} />}
              {profile?.industry && <Chip label="Industry" value={profile.industry} />}
            </div>
          </div>
          <div className="flex w-full flex-col items-start gap-4 sm:w-auto sm:items-end">
            <div className="flex flex-wrap items-center gap-2">
              <ViewToggle detailed={detailed} onChange={setDetailed} />
              <Button variant="secondary" onClick={toggleWatchlist} disabled={!profile}>
                <Star size={14} className={saved ? 'fill-orange-400 text-orange-400' : ''} /> {saved ? 'In watchlist' : 'Add to watchlist'}
              </Button>
            </div>
            {tech ? <RangeBar low={tech.trend.low_52w} high={tech.trend.high_52w} value={last} currency={currency} /> : <Skeleton className="h-12 w-72" />}
            <div className="flex flex-wrap gap-2">
              {tech && <TrendBadge trend={tech.ml_trend} prefix="20 days" />}
              {risk && <RiskBadge level={risk.overall_risk.level} />}
            </div>
          </div>
        </div>
      </section>
      <Alert>{error}</Alert>
      {notice && <Alert kind={notice.kind}>{notice.text}</Alert>}

      <div className="sticky top-16 z-10 -mx-1 bg-ink-950/60 px-1 py-2 backdrop-blur-xl">
        <Tabs tabs={TABS} value={tab} onChange={setTab} idBase="stock" />
      </div>

      <TabPanel id="overview" value={tab} idBase="stock">
        <ModeHeight className="space-y-6">
          <SummaryCard data={overviewSimple(prices, profile?.name || T)} title={`${T} in plain words`} />
          <KeyTiles tiles={overviewSimple(prices, profile?.name || T)?.tiles} />
          <div className="grid items-start gap-6 lg:grid-cols-3">
            <Card
              title={detailed ? 'Price & volume' : 'Price'}
              icon={LineChart}
              className="lg:col-span-2"
              actions={period && <div className="w-36"><Select options={PERIODS} value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Chart period" /></div>}
            >
              {detailed ? (
                tech ? <CandleChart series={tech.series} currency={tech.currency} /> : prices && techError ? <CandleChart series={prices.bars} currency={prices.currency} /> : <Skeleton className="h-[476px] w-full rounded-xl" />
              ) : tech ? <TechnicalFigure series={tech.series} conditions={tech.conditions} currency={tech.currency} ticker={T} height={320} /> : prices && techError ? <TechnicalFigure series={prices.bars} currency={prices.currency} ticker={T} height={320} /> : <Skeleton className="h-[340px] w-full rounded-xl" />}
              {techError && <p className="mt-2 text-xs text-amber-300">Indicators unavailable: {techError}</p>}
              {prices && detailed && <p className="mt-2 text-xs text-beige-500">Source: {prices.source.provider} · retrieved {new Date(prices.source.retrieved_at).toLocaleString()}</p>}
            </Card>
            <div className="space-y-6">
              <Card title="Run research" icon={Play}>
                <p className="mb-3 text-sm text-beige-400">Validated market data, then the Technical, Fundamental, News and Risk agents for the selected period.</p>
                <label className="mb-3 block">
                  <span className="mb-1 block text-sm font-medium text-beige-200">Peers (optional)</span>
                  <input value={peers} onChange={(e) => setPeers(e.target.value)} placeholder="e.g. MSFT, GOOGL" className="w-full rounded-xl border border-white/10 bg-ink-950/70 px-3 py-2 text-sm text-beige-50 outline-none placeholder:text-beige-500 focus:border-orange-500" />
                  <span className="mt-1 block text-xs text-beige-500">Leave empty to use default sector peers.</span>
                </label>
                <Button onClick={runResearch} disabled={busy || !profile} className="w-full">{busy ? 'Starting…' : `Research ${T} (${period || ''})`}</Button>
              </Card>
              {detailed && (
                <Card title="Period summary" icon={Gauge}>
                  {s ? (
                    <dl className="grid grid-cols-2 gap-2 text-sm">
                      <Stat label="Last close" value={`${num(s.last_close)} ${s.currency || ''}`} />
                      <Stat label="Period return" value={pct(s.period_return)} tone={s.period_return >= 0 ? 'up' : 'down'} />
                      <Stat label="High" value={num(s.period_high)} />
                      <Stat label="Low" value={num(s.period_low)} />
                      <Stat label="Trading days" value={s.observations} />
                      <Stat label="Market cap" value={big(profile?.market_cap)} />
                    </dl>
                  ) : <Skeleton className="h-[188px] w-full rounded-xl" />}
                </Card>
              )}
            </div>
          </div>
          <Card title="Market data quality" id="data-quality">
            {!prices ? <Skeleton className="h-32 w-full" /> : (
              <div className="grid gap-6 lg:grid-cols-2">
                <DataQualityCard prices={prices} />
                {detailed && (issues.length === 0 ? (
                  <p className="text-sm text-emerald-300">No missing values, duplicate dates or inconsistent bars found.</p>
                ) : (
                  <ul className="max-h-60 space-y-1 overflow-auto text-sm">
                    {issues.map((i, k) => <li key={k} className={i.severity === 'error' ? 'text-rose-300' : 'text-amber-300'}>{i.date && <span className="font-mono text-xs">{i.date} </span>}<span className="text-beige-500">[{i.check}]</span> {i.message}</li>)}
                  </ul>
                ))}
              </div>
            )}
          </Card>
          {profile?.description && (
            <Card title="About"><p className="text-sm leading-relaxed text-beige-300">{detailed ? profile.description : `${profile.description.split('. ').slice(0, 2).join('. ')}.`}</p></Card>
          )}
        </ModeHeight>
      </TabPanel>

      <TabPanel id="technical" value={tab} idBase="stock">
        {!tech ? <Pending error={techError} what="Technical analysis" height={420} /> : (
          <ModeHeight className="space-y-6">
            <SummaryCard data={technicalSimple(tech, profile?.name || T)} />
            <KeyTiles tiles={technicalSimple(tech, profile?.name || T)?.tiles} />
            {detailed && (
              <div className="grid items-start gap-6 lg:grid-cols-3">
                <Card
                  title="Technical snapshot"
                  className="lg:col-span-2"
                  actions={<div className="flex flex-wrap items-center gap-2"><TrendBadge trend={tech.ml_trend} prefix="Last 20 days" /><SignalBadge signal={tech.signals.overall_signal} prefix={`Indicators (${tech.period})`} /></div>}
                >
                  <IndicatorTiles analysis={tech} />
                  <div className="mt-4"><TrendDetails trend={tech.trend} /></div>
                  {tech.issues.length > 0 && <ul className="mt-3 space-y-1 text-xs text-amber-300">{tech.issues.map((i) => <li key={i}>• {i}</li>)}</ul>}
                  <p className="mt-3 text-xs text-beige-500">Window {tech.analysis_start} to {tech.analysis_end} · {tech.bars_in_window} trading days, indicators warmed up on {tech.bars_total} days. RSI 14 (Wilder smoothing); MACD 12/26/9; volatility = annualised std of daily log returns (252 days). Indicators describe past prices and are not predictions.</p>
                </Card>
                <Card title="RSI (14)" icon={Gauge}>
                  <RsiGauge value={tech.latest.rsi_14} />
                  <p className="mt-2 text-xs text-beige-500">Relative Strength Index on {tech.latest.date}. Under 30 is called oversold, over 70 overbought.</p>
                </Card>
              </div>
            )}
            <Card title={detailed ? 'Price & indicators' : 'Price chart'}>
              <TechnicalFigure series={tech.series} conditions={tech.conditions} currency={tech.currency} ticker={T} />
            </Card>
            {detailed ? (
              <div className="grid items-start gap-6 lg:grid-cols-2">
                <Card title="Daily returns"><ReturnsHistogram series={tech.series} ticker={T} /></Card>
                <Card title="Technical conditions"><ConditionsTable conditions={tech.conditions} /></Card>
              </div>
            ) : (
              <Card title="Signals present now"><ConditionsTable conditions={tech.conditions.filter((c) => c.status === 'met')} /></Card>
            )}
            {!detailed && <Card title="New to these terms?"><Glossary keys={['trend', 'sma', 'rsi', 'macd', 'volatility']} /></Card>}
          </ModeHeight>
        )}
      </TabPanel>

      <TabPanel id="fundamental" value={tab} idBase="stock">
        {!risk ? <Pending error={riskError} what="Fundamental data" height={360} /> : !fm ? (
          <Card title="Fundamentals"><p className="text-sm text-beige-300">The fundamental agent could not get financial statements for {T}. Nothing has been estimated in its place.</p></Card>
        ) : (
          <ModeHeight className="space-y-6">
            <SummaryCard data={fundamentalSimple(fm, risk.fundamental_assessment && { overall_assessment: risk.fundamental_assessment.overall, confidence: risk.fundamental_assessment.confidence })} />
            <KeyTiles tiles={fundamentalSimple(fm)?.tiles} />
            <div className="grid items-start gap-6 lg:grid-cols-2">
              <Card title="Revenue and profit"><RevenueIncomeChart years={fm.years} currency={fm.currency} ticker={T} /></Card>
              <Card title="Compared with peers"><PeerBubble metrics={fm} peers={risk.fundamental_peers} ticker={T} /></Card>
            </div>
            {detailed && (
              <>
                <Card title="Ratio trends"><RatioTrends years={fm.years} ticker={T} /></Card>
                <div className="grid items-start gap-6 lg:grid-cols-5">
                  <Card title="Fundamentals radar" icon={Wallet} className="lg:col-span-3" actions={<StabilityBadge stability={fm.stability_model} />}>
                    <FundamentalsRadar metrics={fm} />
                  </Card>
                  <Card title="DuPont ROE breakdown" className="lg:col-span-2"><DuPontChart years={fm.years} ticker={T} /></Card>
                  <FundamentalDashboard fm={fm} peers={risk.fundamental_peers} assessment={risk.fundamental_assessment} ticker={T} />
                </div>
              </>
            )}
            {!detailed && <Card title="New to these terms?"><Glossary keys={['margin', 'roe', 'debt', 'pe', 'stability']} /></Card>}
          </ModeHeight>
        )}
      </TabPanel>

      <TabPanel id="news" value={tab} idBase="stock">
        {!news ? <Pending error={newsError} what="News analysis" height={300} /> : (
          <ModeHeight className="space-y-6">
            <SummaryCard data={newsSimple(news)} />
            <KeyTiles tiles={newsSimple(news)?.tiles} />
            <Card title="News tone over time" icon={Newspaper}><SentimentTimeline items={news.items} bars={prices?.bars} currency={currency} ticker={T} /></Card>
            {detailed && (
              <div className="grid items-start gap-6 lg:grid-cols-3">
                <Card title="Sentiment mix">
                  <SentimentDonut overall={news.overall} />
                  {news.overall?.date_range && <p className="mt-2 text-center text-xs text-beige-500">Headlines dated {news.overall.date_range}</p>}
                </Card>
                <Card title="Events" className="lg:col-span-2"><EventTimeline news={news} ticker={T} /></Card>
                <Card title="Publishers" className="lg:col-span-3"><PublisherSentiment items={news.items} ticker={T} /></Card>
              </div>
            )}
            <NewsPanel news={news} detailed={detailed} limit={detailed ? 12 : 5} />
          </ModeHeight>
        )}
      </TabPanel>

      <TabPanel id="risk" value={tab} idBase="stock">
        {!risk ? <Pending error={riskError} what="Risk analysis" height={360} /> : (
          <ModeHeight className="space-y-6">
            <SummaryCard data={riskSimple(risk, 0)} />
            <KeyTiles tiles={riskSimple(risk)?.tiles} />
            <div className="grid items-start gap-6 lg:grid-cols-2">
              <Card title="Risk radar" icon={ShieldAlert} actions={detailed && <Badge tone={risk.reliability.level === 'High' ? 'up' : risk.reliability.level === 'Medium' ? 'warn' : 'down'}>Reliability {risk.reliability.level}</Badge>}>
                <RiskRadar risk={risk} ticker={T} />
              </Card>
              <Card title="Scenario range"><ScenarioFanChart scenarios={risk.scenarios} series={tech?.series} ticker={T} /></Card>
            </div>
            {detailed && (
              <div className="grid items-start gap-6 lg:grid-cols-2">
                <Card title="Value at Risk"><VarHistogram vol={risk.volatility} currency={risk.currency} ticker={T} /></Card>
                <Card title="Correlation"><CorrelationHeatmap tickers={[T, ...((risk.fundamental_peers?.peers || []).filter((p) => p.market === market).map((p) => p.ticker))]} market={market} /></Card>
                <Card title="Risk meter"><RiskMeter assessment={risk.overall_risk} /></Card>
              </div>
            )}
            <RiskPanel risk={risk} detailed={detailed} />
          </ModeHeight>
        )}
      </TabPanel>

      {period && <SimilarCompanies ticker={ticker} market={market} period={period} />}
    </div>
  )
}
