import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Market } from '../api'
import { pct } from '../format'
import { TrendBadge, trendColor } from './Badges'
import Sparkline from './Sparkline'
import { Button, Card, Spinner } from './ui'

// why a peer's period change is missing (older results carry no note)
const changeNote = (s, period) =>
  s.period_return_note || `the ${period} price change could not be calculated from the prices the data source returned`

// "Similar companies to analyse" - same-sector peers shown below any company's analysis
export default function SimilarCompanies({ ticker, market, period }) {
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!period) return
    setData(null)
    setError('')
    Market.similar(ticker, market, period)
      .then(setData)
      .catch((e) => setError(e.message))
  }, [ticker, market, period])

  const compareAll = () => {
    const list = [ticker.toUpperCase(), ...(data?.stocks || []).map((s) => s.ticker)]
    navigate(`/compare?${new URLSearchParams({ tickers: list.join(','), market, period })}`)
  }

  return (
    <Card
      title={`Similar companies to analyse${data?.sector ? ` · ${data.sector}` : ''}`}
      actions={
        data?.stocks?.length > 0 && (
          <Button variant="secondary" className="px-3 py-1 text-xs" onClick={compareAll}>
            Compare all on one chart →
          </Button>
        )
      }
    >
      {error ? (
        <p className="text-sm text-beige-400">Suggestions unavailable: {error}</p>
      ) : !data ? (
        <Spinner className="py-6" />
      ) : data.stocks.length === 0 ? (
        <p className="text-sm text-beige-400">No comparable companies found for this sector and market.</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {data.stocks.map((s) => (
            <Link
              key={s.ticker}
              to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`}
              className="group rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 transition hover:border-orange-500/60 hover:bg-ink-800"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold text-beige-50 group-hover:text-orange-300">{s.ticker}</p>
                  <p className="truncate text-xs text-beige-400">{s.name}</p>
                </div>
                <TrendBadge trend={s.ml_trend} showConfidence={false} />
              </div>
              <div className="mt-2">
                <Sparkline values={s.series.map((p) => p.close)} color={trendColor[s.ml_trend?.label] || '#D7F25A'} width={200} />
              </div>
              <div className="mt-1 flex justify-between gap-2 text-xs">
                <span className="text-beige-400">{period} change</span>
                {s.period_return == null ? (
                  <span className="text-right text-beige-500" title={changeNote(s, period)}>
                    not available
                  </span>
                ) : (
                  <span className={`font-mono font-semibold ${s.period_return >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {s.period_return >= 0 ? '+' : ''}
                    {pct(s.period_return)}
                  </span>
                )}
              </div>
              {s.period_return == null && <p className="mt-1 text-[11px] leading-snug text-beige-500">{changeNote(s, period)}</p>}
            </Link>
          ))}
        </div>
      )}
    </Card>
  )
}
