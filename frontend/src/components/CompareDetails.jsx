import { LINE_COLORS } from './CompareChart'
import { Card } from './ui'
import { num, pct } from '../format'

// Everything here is computed from the daily closes of the comparison itself, nothing is invented.

function dailyReturns(series) {
  const out = new Map()
  for (let i = 1; i < series.length; i++) {
    if (series[i - 1].close > 0) out.set(series[i].date, series[i].close / series[i - 1].close - 1)
  }
  return out
}

function riskStats(s) {
  const r = [...dailyReturns(s.series).entries()]
  const closes = s.series.map((p) => p.close)
  let peak = closes[0]
  let maxDd = 0
  for (const c of closes) {
    peak = Math.max(peak, c)
    maxDd = Math.min(maxDd, c / peak - 1)
  }
  const best = r.reduce((a, b) => (b[1] > a[1] ? b : a), r[0] || [null, null])
  const worst = r.reduce((a, b) => (b[1] < a[1] ? b : a), r[0] || [null, null])
  return {
    maxDd,
    best,
    worst,
    upDays: r.length ? r.filter(([, v]) => v > 0).length / r.length : null,
    ratio: s.period_volatility ? s.period_return / s.period_volatility : null,
  }
}

function correlation(a, b) {
  const ra = dailyReturns(a.series)
  const rb = dailyReturns(b.series)
  const xs = []
  const ys = []
  for (const [d, v] of ra) if (rb.has(d)) (xs.push(v), ys.push(rb.get(d)))
  const n = xs.length
  if (n < 5) return null
  const mx = xs.reduce((p, c) => p + c, 0) / n
  const my = ys.reduce((p, c) => p + c, 0) / n
  let sxy = 0, sxx = 0, syy = 0
  for (let i = 0; i < n; i++) {
    sxy += (xs[i] - mx) * (ys[i] - my)
    sxx += (xs[i] - mx) ** 2
    syy += (ys[i] - my) ** 2
  }
  return sxx && syy ? sxy / Math.sqrt(sxx * syy) : null
}

const shortDate = (d) => (d ? new Date(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : '')

export function RiskReturnCard({ stocks }) {
  const rows = stocks.map((s) => ({ s, ...riskStats(s) }))
  const maxAbs = Math.max(...rows.map((r) => Math.abs(r.s.period_return ?? 0)), 0.0001)
  const maxVol = Math.max(...rows.map((r) => r.s.period_volatility ?? 0), 0.0001)
  return (
    <Card title="Risk and return side by side">
      <div className="-mx-5 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-beige-500">
            <tr>
              <th className="px-5 py-2">Stock</th>
              <th className="px-2 py-2">Return</th>
              <th className="px-2 py-2">Volatility (yearly)</th>
              <th className="px-2 py-2 text-right" title="Return divided by volatility: how much return per unit of price swing">Return / risk</th>
              <th className="px-2 py-2 text-right">Max drawdown</th>
              <th className="px-2 py-2 text-right">Best day</th>
              <th className="px-2 py-2 text-right">Worst day</th>
              <th className="px-5 py-2 text-right">Up days</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.05]">
            {rows.map(({ s, maxDd, best, worst, upDays, ratio }, i) => (
              <tr key={s.ticker}>
                <td className="px-5 py-2.5 font-semibold text-beige-50">
                  <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: LINE_COLORS[i % LINE_COLORS.length] }} />
                  {s.ticker}
                </td>
                <td className="px-2">
                  <div className="flex items-center gap-2">
                    <div className="h-1.5 w-20 overflow-hidden rounded-full bg-ink-800">
                      <div className={`h-full rounded-full ${s.period_return >= 0 ? 'bg-emerald-400' : 'bg-rose-400'}`} style={{ width: `${(Math.abs(s.period_return) / maxAbs) * 100}%` }} />
                    </div>
                    <span className={`font-mono ${s.period_return >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {s.period_return >= 0 ? '+' : ''}{pct(s.period_return)}
                    </span>
                  </div>
                </td>
                <td className="px-2">
                  <div className="flex items-center gap-2">
                    <div className="h-1.5 w-20 overflow-hidden rounded-full bg-ink-800">
                      <div className="h-full rounded-full bg-orange-500" style={{ width: `${((s.period_volatility ?? 0) / maxVol) * 100}%` }} />
                    </div>
                    <span className="font-mono text-beige-100">{pct(s.period_volatility)}</span>
                  </div>
                </td>
                <td className="px-2 text-right font-mono text-beige-100">{ratio == null ? '—' : num(ratio, 2)}</td>
                <td className="px-2 text-right font-mono text-rose-300">{pct(maxDd)}</td>
                <td className="px-2 text-right font-mono text-emerald-300">
                  {pct(best[1])} <span className="text-xs text-beige-500">{shortDate(best[0])}</span>
                </td>
                <td className="px-2 text-right font-mono text-rose-300">
                  {pct(worst[1])} <span className="text-xs text-beige-500">{shortDate(worst[0])}</span>
                </td>
                <td className="px-5 text-right font-mono text-beige-100">{pct(upDays, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-beige-500">
        Max drawdown is the biggest fall from a peak during the period. Return / risk is the period return divided by yearly volatility.
        All figures come from the daily closes of this comparison and describe the past only.
      </p>
    </Card>
  )
}

export function CorrelationCard({ stocks }) {
  if (stocks.length < 2) return null
  const cell = (v) => {
    if (v == null) return { background: 'transparent', color: '#9a9a95' }
    const a = Math.min(Math.abs(v), 1)
    return v >= 0
      ? { background: `rgba(215, 242, 90, ${0.12 + a * 0.75})`, color: a > 0.55 ? '#0a0a0a' : '#fafafa' }
      : { background: `rgba(224, 89, 42, ${0.15 + a * 0.7})`, color: '#fafafa' }
  }
  return (
    <Card title="How closely they move together">
      <div className="overflow-x-auto">
        <table className="mx-auto text-sm">
          <thead>
            <tr>
              <th />
              {stocks.map((s) => (
                <th key={s.ticker} className="px-1 pb-2 text-xs font-semibold text-beige-300">{s.ticker}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {stocks.map((a) => (
              <tr key={a.ticker}>
                <th className="pr-3 text-right text-xs font-semibold text-beige-300">{a.ticker}</th>
                {stocks.map((b) => {
                  const v = a === b ? 1 : correlation(a, b)
                  return (
                    <td key={b.ticker} className="p-0.5">
                      <div className="grid h-11 w-16 place-items-center rounded-md font-mono text-xs" style={cell(v)}>
                        {v == null ? '—' : v.toFixed(2)}
                      </div>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-beige-500">
        Correlation of daily price changes: +1 means two stocks move together, 0 means unrelated, below 0 means they tend to move
        in opposite directions. Lower values between holdings spread risk more.
      </p>
    </Card>
  )
}
