import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { History, Market, Preferences } from '../api'
import { TrendBadge } from '../components/Badges'
import CompareChart, { LINE_COLORS } from '../components/CompareChart'
import { CorrelationCard, RiskReturnCard } from '../components/CompareDetails'
import { Glossary, ViewToggle, useDetailed } from '../components/Experience'
import { RecentComparisons } from '../components/History'
import StockSearch from '../components/StockSearch'
import { Alert, Card, Select, Spinner } from '../components/ui'
import { label, num, pct } from '../format'

const PERIODS = [
  { value: '1M', label: '1 Month' },
  { value: '3M', label: '3 Months' },
  { value: '6M', label: '6 Months' },
  { value: '1Y', label: '1 Year' },
  { value: '5Y', label: '5 Years' },
]
const MARKETS = ['NSE', 'BSE', 'NASDAQ', 'NYSE'].map((m) => ({ value: m, label: m }))
const MAX = 6

export default function ComparePage() {
  const [params, setParams] = useSearchParams()
  const [defaults, setDefaults] = useState(null)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [detailed, setDetailed] = useDetailed()
  const [saved, setSaved] = useState(0)

  useEffect(() => {
    Preferences.get()
      .then(setDefaults)
      .catch(() => setDefaults({ market: 'NSE', analysis_period: '1Y' }))
  }, [])

  const market = params.get('market') || defaults?.market
  const period = params.get('period') || defaults?.analysis_period
  const tickers = useMemo(() => (params.get('tickers') || '').split(',').filter(Boolean), [params])

  const update = (patch) => {
    const next = { tickers: tickers.join(','), market, period, ...patch }
    setParams(Object.fromEntries(Object.entries(next).filter(([, v]) => v)))
  }

  useEffect(() => {
    if (!market || !period || tickers.length === 0) {
      setData(null)
      return
    }
    setLoading(true)
    setError('')
    Market.compare(tickers, market, period)
      .then((res) => {
        setData(res)
        const ok = res.stocks.filter((s) => s.status === 'ok')
        if (ok.length === 0) return
        // Save to the user's comparison history (same stocks + period updates the existing entry)
        History.recordComparison({
          tickers: ok.map((s) => s.ticker),
          market,
          period,
          results: ok.map((s) => ({ ticker: s.ticker, name: s.name, label: s.ml_trend?.label ?? null, period_return: s.period_return })),
        })
          .then(() => setSaved((n) => n + 1))
          .catch(() => {})
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [tickers, market, period])

  if (!defaults) return <Spinner className="mt-16" />
  const stocks = data?.stocks || []
  const ok = stocks.filter((s) => s.status === 'ok')
  const failed = stocks.filter((s) => s.status !== 'ok')
  const counts = ok.reduce((acc, s) => ({ ...acc, [s.ml_trend?.label]: (acc[s.ml_trend?.label] || 0) + 1 }), {})

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-orange-400">Module 4 · Technical Analysis Agent</p>
          <h1 className="mt-1 text-2xl font-semibold text-beige-50">Compare stocks</h1>
          <p className="text-sm text-beige-400">
            See which stocks are rising, stable or dropping on one chart. Each line starts at 100, so it shows % change.
          </p>
        </div>
        <ViewToggle detailed={detailed} onChange={setDetailed} />
      </div>

      <Card title="Choose stocks">
        <div className="grid gap-4 md:grid-cols-[1fr_160px_160px]">
          <div>
            <StockSearch
              market={market}
              placeholder={tickers.length >= MAX ? `Up to ${MAX} stocks` : 'Add a company or ticker…'}
              onSelect={(r) => tickers.length < MAX && !tickers.includes(r.ticker) && update({ tickers: [...tickers, r.ticker].join(',') })}
            />
            <div className="mt-3 flex flex-wrap gap-2">
              {tickers.map((t, i) => (
                <span key={t} className="glass glass-dark inline-flex cursor-default items-center gap-2 rounded-full py-1 pl-3 pr-1.5 text-sm">
                  <span className="h-2 w-2 rounded-full" style={{ background: LINE_COLORS[i % LINE_COLORS.length] }} />
                  {t}
                  <button
                    onClick={() => update({ tickers: tickers.filter((x) => x !== t).join(',') })}
                    className="grid h-5 w-5 place-items-center rounded-full text-beige-400 hover:bg-ink-700 hover:text-beige-50"
                    aria-label={`Remove ${t}`}
                  >
                    ×
                  </button>
                </span>
              ))}
              {tickers.length === 0 && <span className="text-sm text-beige-500">No stocks yet - search above, e.g. INFY, TCS, WIPRO.</span>}
            </div>
          </div>
          <Select label="Market" options={MARKETS} value={market} onChange={(e) => update({ market: e.target.value, tickers: '' })} />
          <Select label="Period" options={PERIODS} value={period} onChange={(e) => update({ period: e.target.value })} />
        </div>
      </Card>

      <Alert>{error}</Alert>
      {failed.length > 0 && (
        <Alert kind="warning">
          Not shown: {failed.map((s) => `${s.ticker} (${s.error})`).join('; ')}
        </Alert>
      )}

      {tickers.length === 0 ? (
        <RecentComparisons
          limit={10}
          refreshKey={saved}
          title="Previous comparisons"
          emptyText="Add two or more stocks above to compare them. Your comparisons are saved here."
        />
      ) : loading && !data ? (
        <Card>
          <Spinner className="py-24" />
        </Card>
      ) : (
        ok.length > 0 && (
          <>
            <Card
              title={`Performance · ${PERIODS.find((p) => p.value === period)?.label}`}
              actions={
                <div className="flex gap-3 text-xs text-beige-400">
                  {['rising', 'stable', 'dropping'].map((k) => (
                    <span key={k}>
                      {label(k)}: <b className="text-beige-100">{counts[k] || 0}</b>
                    </span>
                  ))}
                </div>
              }
            >
              <CompareChart stocks={stocks} />
              <p className="mt-2 text-xs text-beige-500">{data.note}</p>
            </Card>

            <Card title="Stock by stock">
              <div className="-mx-5 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-xs uppercase tracking-wide text-beige-500">
                    <tr>
                      <th className="px-5 py-2">Stock</th>
                      <th className="px-2 py-2">Trend · last 20 days</th>
                      <th className="px-2 py-2 text-right">{period} change</th>
                      <th className="px-2 py-2 text-right">Last close</th>
                      {detailed && (
                        <>
                          <th className="px-2 py-2 text-right">RSI 14</th>
                          <th className="px-2 py-2">MACD</th>
                          <th className="px-2 py-2 text-right">Volatility</th>
                          <th className="px-2 py-2">Indicator signal</th>
                        </>
                      )}
                      <th className="px-5 py-2" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-ink-800">
                    {ok.map((s, i) => (
                      <tr key={s.ticker} className="hover:bg-ink-850">
                        <td className="px-5 py-2.5">
                          <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: LINE_COLORS[i % LINE_COLORS.length] }} />
                          <span className="font-semibold text-beige-50">{s.ticker}</span>
                          <span className="ml-2 text-beige-400">{s.name}</span>
                        </td>
                        <td className="px-2">
                          <TrendBadge trend={s.ml_trend} />
                        </td>
                        <td className={`px-2 text-right font-mono ${s.period_return >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                          {s.period_return >= 0 ? '+' : ''}
                          {pct(s.period_return)}
                        </td>
                        <td className="px-2 text-right font-mono text-beige-100">
                          {num(s.last_close)} <span className="text-xs text-beige-500">{s.currency}</span>
                        </td>
                        {detailed && (
                          <>
                            <td className="px-2 text-right font-mono">{num(s.rsi_14, 1)}</td>
                            <td className="px-2 text-xs">{label(s.macd_state) || '—'}</td>
                            <td className="px-2 text-right font-mono">{pct(s.period_volatility)}</td>
                            <td className="px-2 text-xs capitalize">{label(s.rule_signal)}</td>
                          </>
                        )}
                        <td className="px-5 text-right">
                          <Link to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`} className="text-orange-400 hover:underline">
                            Analyse →
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {ok[0]?.ml_trend && (
                <p className="mt-3 text-xs text-beige-500">
                  Trend labels come from a {ok[0].ml_trend.model.algorithm} model trained on NIFTY-50 data (
                  {(ok[0].ml_trend.model.test_accuracy * 100).toFixed(1)}% accuracy on 2017-2021 test data). They describe the
                  last {ok[0].ml_trend.window_days} trading days and are not predictions.
                </p>
              )}
            </Card>

            {detailed && <RiskReturnCard stocks={ok} />}
            {detailed && <CorrelationCard stocks={ok} />}

            <RecentComparisons limit={5} refreshKey={saved} title="Previous comparisons" />

            {!detailed && (
              <Card title="What these terms mean">
                <Glossary keys={['trend', 'rsi', 'macd', 'volatility']} />
              </Card>
            )}
          </>
        )
      )}
    </div>
  )
}
