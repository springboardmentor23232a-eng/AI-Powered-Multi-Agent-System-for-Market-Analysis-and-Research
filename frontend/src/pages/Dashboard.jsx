import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, ArrowRight, BarChart3, CheckCircle2, FileText, Gauge, Grid3x3, LineChart, ListChecks, ShieldAlert, Star } from 'lucide-react'
import { Market, Research, Watchlist } from '../api'
import { useExperience } from '../components/Experience'
import SectorTiles from '../components/SectorTiles'
import { useAuth } from '../auth'
import { RiskBadge, RouteChip, SentimentDot } from '../components/Badges'
import { RecentComparisons } from '../components/History'
import KpiTile from '../components/KpiTile'
import { Skeleton, SkeletonRows } from '../components/Skeleton'
import Sparkline from '../components/Sparkline'
import WatchlistTable, { DOWN, UP, WatchlistHeatmap, changeClass, signed } from '../components/WatchlistTable'
import { Alert, Card, StatusBadge } from '../components/ui'
import { num, timeAgo } from '../format'
import { RISK_NAMES, RISK_SCORE, useStockRows } from '../hooks/useStockRows'
import { useWatchlistActions } from './WatchlistPage'

// ---------- Market strip: NIFTY 50, SENSEX, S&P 500, NASDAQ (from /api/market/indices) ----------
function MarketStrip() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    Market.indices().then((r) => setData(r.indices)).catch((e) => setError(e.message))
  }, [])
  if (error) return <Alert kind="warning">Market indices unavailable: {error}</Alert>
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {(data || [0, 1, 2, 3]).map((ix, i) => {
        if (!data) return <div key={i} className="panel h-[104px] p-4"><Skeleton className="h-3 w-20" /><Skeleton className="mt-3 h-6 w-28" /><Skeleton className="mt-2 h-3 w-14" /></div>
        const ok = ix.status === 'available'
        const up = (ix.month_change ?? 0) >= 0
        return (
          <div key={ix.symbol} className="panel flex h-[104px] items-stretch justify-between gap-2 overflow-hidden p-4" title={ok ? `${ix.name} (${ix.symbol}), last close ${ix.last_date}. Source: Yahoo Finance` : ix.reason}>
            <div className="min-w-0">
              <p className="truncate text-[11px] font-medium uppercase tracking-[0.12em] text-beige-400">{ix.name}</p>
              {ok ? (
                <>
                  <p className="mono-num mt-1.5 text-xl font-semibold text-beige-50">{num(ix.last)}</p>
                  <p className={`tnum text-sm font-medium ${changeClass(ix.day_change)}`}>{signed(ix.day_change)} <span className="text-xs font-normal text-beige-500">day</span></p>
                </>
              ) : (
                <p className="mt-2 text-sm text-beige-500">Unavailable</p>
              )}
            </div>
            {ok && (
              <div className="flex flex-col items-end justify-end">
                <Sparkline values={ix.series.map((p) => p.close)} width={96} height={38} color={up ? UP : DOWN} />
                <span className="tnum mt-1 text-[10px] text-beige-500">1M {signed(ix.month_change, 1)}</span>
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

// ---------- Agent activity: one dot per agent for each of the last runs ----------
const COLS = [
  ['market_data', 'Mkt', 'Market data'],
  ['technical', 'Tech', 'Technical'],
  ['fundamental', 'Fund', 'Fundamental'],
  ['news', 'News', 'News'],
  ['risk', 'Risk', 'Risk'],
  ['comparison', 'Cmp', 'Comparison'],
]
const RANK = { failed: 6, unavailable: 5, completed_with_gaps: 4, running: 3, retrying: 3, pending: 2, completed: 1, skipped: 0, not_needed: -1 }

function cellStatus(steps, key) {
  const list = steps.filter((s) => s.step === key || s.step.startsWith(`${key}:`))
  if (!list.length) return null
  return list.reduce((a, b) => ((RANK[b.status] ?? 0) > (RANK[a.status] ?? 0) ? b : a)).status
}

function Dot({ status }) {
  const m = {
    completed: ['F', 'bg-emerald-500/20 text-emerald-300 ring-emerald-500/40', 'Finished'],
    completed_with_gaps: ['F*', 'bg-amber-500/15 text-amber-200 ring-amber-500/40', 'Finished with gaps'],
    not_needed: ['N', 'bg-transparent text-beige-500 ring-white/10', 'Not needed for this request'],
    failed: ['✕', 'bg-rose-500/15 text-rose-300 ring-rose-500/40', 'Failed'],
    unavailable: ['✕', 'bg-rose-500/15 text-rose-300 ring-rose-500/40', 'Unavailable'],
    skipped: ['–', 'bg-transparent text-beige-500 ring-white/10', 'Skipped'],
    running: ['…', 'bg-orange-500/15 text-orange-200 ring-orange-500/40', 'Running'],
    retrying: ['…', 'bg-orange-500/15 text-orange-200 ring-orange-500/40', 'Retrying'],
    pending: ['·', 'bg-white/[0.04] text-beige-400 ring-white/10', 'Waiting'],
  }[status] || ['', 'bg-transparent ring-white/[0.04]', 'Not part of this plan']
  return <span title={m[2]} className={`tnum grid h-6 w-7 place-items-center rounded-md text-[10px] font-semibold ring-1 ${m[1]}`}>{m[0]}<span className="sr-only">{m[2]}</span></span>
}

function AgentActivity({ recent }) {
  return (
    <div>
      <div className="-mx-5 overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="text-left text-[10px] uppercase tracking-[0.1em] text-beige-500">
            <tr>
              <th className="px-5 py-1.5 font-medium">Run</th>
              {COLS.map(([k, l, full]) => <th key={k} className="px-1 py-1.5 text-center font-medium" title={full}>{l}</th>)}
            </tr>
          </thead>
          <tbody>
            {recent.map((t) => (
              <tr key={t.task_id} className="border-t border-white/[0.05]">
                <td className="whitespace-nowrap px-5 py-2"><Link to={`/research/${t.task_id}`} className="font-semibold text-beige-100 hover:text-orange-300">{t.mode === 'comparison' ? t.companies.join(' vs ') : t.ticker}</Link><span className="block text-[10px] text-beige-500">{timeAgo(t.created_at)}</span></td>
                {COLS.map(([k]) => <td key={k} className="px-1 py-2"><div className="flex justify-center"><Dot status={cellStatus(t.steps, k)} /></div></td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-beige-500"><span>Mkt market data · Tech technical · Fund fundamental · Cmp comparison</span><span>F finished</span><span>F* finished with gaps</span><span>N not needed</span><span>✕ failed / unavailable</span></p>
    </div>
  )
}

function ResearchCard({ t }) {
  return (
    <Link to={`/research/${t.task_id}`} className="panel group flex min-h-[148px] min-w-0 flex-col justify-between p-4">
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="truncate font-semibold text-beige-50">{t.mode === 'comparison' ? t.companies.join(' vs ') : t.ticker}</p>
            <p className="truncate text-xs text-beige-500">{t.company_name && t.mode !== 'comparison' ? `${t.company_name} · ` : ''}{t.market} · {t.period} · {timeAgo(t.created_at)}</p>
          </div>
          <RouteChip mode={t.mode} scope={t.scope} size="xs" />
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {t.risk_level && <RiskBadge level={t.risk_level} size="xs" />}
          {t.sentiment && <SentimentDot label={t.sentiment} showText />}
          <StatusBadge status={t.status} />
        </div>
      </div>
      <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-orange-400 group-hover:gap-2">{t.has_report ? 'Open report' : 'Open'} <ArrowRight size={12} /></span>
    </Link>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const rows = useStockRows()
  const { watchlist, research, error } = useWatchlistActions()
  const [stats, setStats] = useState(null)
  const [statsError, setStatsError] = useState('')

  const { detailed } = useExperience()
  const [sectors, setSectors] = useState(null) // sector + day change of each saved stock (GET /api/watchlist/sectors)
  const watchCount = watchlist?.length
  useEffect(() => {
    Research.stats(6).then(setStats).catch((e) => setStatsError(e.message))
  }, [])
  useEffect(() => {
    if (watchCount == null) return
    Watchlist.sectors().then(setSectors).catch((e) => setSectors({ error: e.message }))
  }, [watchCount])

  const shown = watchlist?.slice(0, 8) || []
  // Average risk of the watchlist rows whose risk has loaded (Low=1 … High=4)
  const risk = (() => {
    const levels = shown.map((s) => rows.get(s)?.risk?.level).filter((l) => RISK_SCORE[l])
    if (!levels.length) return null
    const avg = levels.reduce((a, l) => a + RISK_SCORE[l], 0) / levels.length
    return { name: RISK_NAMES[Math.round(avg) - 1], n: levels.length, avg }
  })()
  const first = (user?.full_name || '').split(' ')[0]
  const today = new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })

  return (
    <div className="enter space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-[0.2em] text-orange-400">{today}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-beige-50 sm:text-3xl">Hi {first}, here's your market</h1>
        </div>
        <div className="flex gap-2">
          <Link to="/research" className="glass glass-orange rounded-xl px-4 py-2 text-sm">New research</Link>
          <Link to="/compare" className="glass glass-dark rounded-xl px-4 py-2 text-sm font-medium">Compare</Link>
        </div>
      </header>

      <MarketStrip />
      <Alert>{error || statsError}</Alert>

      <div className={`grid gap-3 ${detailed ? 'grid-cols-2 lg:grid-cols-4' : 'sm:grid-cols-3'}`} data-kpis={detailed ? 'detailed' : 'simple'}>
        <KpiTile to="/research#history" icon={FileText} label="Research tasks run" value={stats?.tasks_run} loading={!stats && !statsError} hint={detailed ? 'All your research requests' : 'What this means: how many research reports the agents have written for you.'} />
        <KpiTile to="/watchlist" icon={Star} label="Watchlist size" value={watchlist?.length} loading={watchlist === null} hint={detailed ? 'Saved stocks' : 'What this means: the stocks you follow; their prices and risk are below.'} />
        <KpiTile
          to="/watchlist"
          icon={ShieldAlert}
          label="Avg watchlist risk"
          text={risk ? risk.name : watchlist?.length === 0 ? '—' : null}
          loading={watchlist === null || (watchlist.length > 0 && !risk)}
          tone={risk ? { Low: 'text-emerald-300', Moderate: 'text-amber-200', Elevated: 'text-amber-200', High: 'text-rose-300' }[risk.name] : undefined}
          hint={risk ? (detailed ? `Mean of ${risk.n} risk level${risk.n === 1 ? '' : 's'} (score ${risk.avg.toFixed(1)} of 4)` : `What this means: on average your saved stocks carry ${risk.name.toLowerCase()} risk (swings, falls, debt flags).`) : watchlist?.length === 0 ? 'Add stocks to see this' : 'Loading risk per stock…'}
        />
        {detailed && <KpiTile
          to="/research#history"
          icon={CheckCircle2}
          label="Agent success rate"
          value={stats?.agent_success_rate != null ? stats.agent_success_rate * 100 : null}
          text={stats && stats.agent_success_rate == null ? '—' : null}
          format={(v) => `${v.toFixed(0)}%`}
          loading={!stats && !statsError}
          hint={stats ? (stats.steps_ran ? `${stats.steps_succeeded} of ${stats.steps_ran} agent steps finished` : 'No agent steps yet') : ''}
        />}
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card
          title="Watchlist"
          icon={LineChart}
          className="xl:col-span-2"
          actions={watchlist?.length > 0 && <Link to="/watchlist" className="text-xs font-medium text-orange-400 hover:underline">{watchlist.length > shown.length ? `All ${watchlist.length}` : 'Manage'} →</Link>}
        >
          {watchlist === null ? <SkeletonRows rows={4} className="h-[52px]" /> : watchlist.length === 0 ? (
            <div className="py-8 text-center">
              <Star className="mx-auto text-beige-500" size={22} />
              <p className="mt-2 text-sm text-beige-200">Add a stock to your watchlist</p>
              <p className="mt-1 text-xs text-beige-500">Search a stock in the top bar, open it and press ☆ Add to watchlist. Its price, trend and risk will show here.</p>
            </div>
          ) : (
            <WatchlistTable items={shown} rows={rows} onResearch={research} compact />
          )}
        </Card>
        <Card title="Sectors · day move" icon={Grid3x3}>
          {sectors === null ? <SkeletonRows rows={3} className="h-[72px]" /> : sectors.error ? <Alert kind="warning">Sector heatmap unavailable: {sectors.error}</Alert> : <SectorTiles stocks={sectors.stocks} />}
          {detailed && watchlist?.length > 0 && (
            <div className="mt-5 border-t border-white/[0.06] pt-4">
              <WatchlistHeatmap items={shown} rows={rows} />
              <p className="mt-3 text-[11px] text-beige-500">Tiles: green up, red down; full colour at ±3%.</p>
            </div>
          )}
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <section className="min-w-0 xl:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-beige-300"><BarChart3 size={14} className="text-orange-400" />Recent research</h2>
            <Link to="/research" className="text-xs font-medium text-orange-400 hover:underline">All research →</Link>
          </div>
          {!stats ? (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-[148px] rounded-2xl" />)}</div>
          ) : stats.recent.length === 0 ? (
            <div className="panel p-8 text-center">
              <Gauge className="mx-auto text-beige-500" size={22} />
              <p className="mt-2 text-sm text-beige-200">No research yet</p>
              <p className="mt-1 text-xs text-beige-500">Press Ctrl+K and type a request such as “TCS vs INFY risk”, or go to <Link to="/research" className="text-orange-400 hover:underline">Research</Link>.</p>
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{stats.recent.map((t) => <ResearchCard key={t.task_id} t={t} />)}</div>
          )}
        </section>
        {detailed && <Card title="Agent activity" icon={Activity}>
          {!stats ? <SkeletonRows rows={5} className="h-8" /> : stats.recent.length === 0 ? (
            <p className="py-6 text-center text-xs text-beige-500">Each research run will show which agents finished, had gaps or were not needed.</p>
          ) : (
            <AgentActivity recent={stats.recent.slice(0, 5)} />
          )}
        </Card>}
      </div>

      <RecentComparisons limit={6} title="Recent comparisons" emptyText="Compare stocks to see them here, then reopen any comparison with one click." />
      <p className="flex items-center gap-1.5 text-[11px] text-beige-500"><ListChecks size={12} />All figures come from your own data and Yahoo Finance; anything that could not be fetched is marked n/a.</p>
    </div>
  )
}
