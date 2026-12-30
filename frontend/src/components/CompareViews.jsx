import { ArrowDown, ArrowUp, Minus } from 'lucide-react'
import ChartBlock from './ChartBlock'
import Plot from './Plot'
import { C, axis, chartLayout } from './chartTheme'
import { LINE_COLORS } from './CompareChart'
import { Card } from './ui'
import { num, pct } from '../format'
import * as S from '../compareStats'

// Components of the Compare page. Simple shows the plain-words card and a compact table; Detailed adds the charts and
// tables below. Every value comes from the compare endpoint's numbers or the daily closes it returned.

const dash = (v, f = (x) => x) => (v == null ? 'not available' : f(v))
const headerTitle = (t) => ({ title: t })

// ---------------------------------------------------------------- Simple view
export function PlainWords({ ok, periodLabel }) {
  const lines = S.plainSummary(ok, periodLabel)
  return (
    <Card title="In plain words">
      <ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed text-beige-100" data-plain-words>
        {lines.map((l) => <li key={l}>{l}</li>)}
      </ul>
      <p className="mt-3 text-xs text-beige-500">Built only from the numbers on this page. It names no winner and gives no buy or sell advice.</p>
    </Card>
  )
}

function Arrow({ kind, title }) {
  if (kind === 'up') return <ArrowUp size={13} className="text-emerald-300" aria-label={title} />
  if (kind === 'down') return <ArrowDown size={13} className="text-rose-300" aria-label={title} />
  if (kind === 'high') return <ArrowUp size={13} className="text-beige-200" aria-label={title} />
  if (kind === 'low') return <ArrowDown size={13} className="text-beige-400" aria-label={title} />
  return <Minus size={13} className="text-beige-500" aria-hidden />
}

// Compact table: plain column names with the unit and period, a tooltip per column, arrows for direction or extremes
export function CompactTable({ stocks, periodLabel }) {
  const p = periodLabel.toLowerCase()
  const values = (k) => stocks.map((s) => s[k]).filter((v) => typeof v === 'number')
  const extreme = (v, k) => {
    const all = values(k)
    if (typeof v !== 'number' || all.length < 2) return null
    if (v === Math.max(...all)) return 'high'
    if (v === Math.min(...all)) return 'low'
    return null
  }
  const cols = [
    { key: 'trend', head: 'Trend (last 20 days)', tip: 'Rising, Stable or Dropping, from the trend model over the last 20 trading days. A description, not a prediction.' },
    { key: 'period_return', head: `Change over ${p} (%)`, tip: 'How much the price moved from the first to the last close of the period.' },
    { key: 'period_volatility', head: 'Swings (% a year)', tip: 'How much the price jumps around day to day, as a yearly rate. Higher means a bumpier ride.' },
    { key: 'max_drawdown', head: 'Worst fall (% from a peak)', tip: 'The biggest drop from a high to a low within the period. Shown as a negative number.' },
  ]
  return (
    <div className="overflow-x-auto" data-compact-table>
      <table className="tnum w-full text-sm">
        <thead className="text-left text-[11px] uppercase tracking-[0.08em] text-beige-500">
          <tr>
            <th className="py-2 pr-3 font-medium">Stock</th>
            {cols.map((c) => <th key={c.key} className="px-3 py-2 text-right font-medium" {...headerTitle(c.tip)}>{c.head}</th>)}
          </tr>
        </thead>
        <tbody>
          {stocks.map((s, i) => (
            <tr key={s.ticker} className="border-t border-white/[0.05]">
              <td className="py-2.5 pr-3 font-semibold text-beige-50">
                <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: LINE_COLORS[i % LINE_COLORS.length] }} aria-hidden />
                {s.ticker}
                <span className="block text-[11px] font-normal text-beige-500">{S.shortName(s)}</span>
              </td>
              <td className="px-3 py-2.5 text-right" title={cols[0].tip}>
                <span className="text-beige-100">{dash(s.ml_trend?.display)}</span>
              </td>
              <td className="px-3 py-2.5 text-right" title={cols[1].tip}>
                <span className={`inline-flex items-center gap-1.5 ${s.period_return == null ? 'text-beige-500' : s.period_return >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                  {s.period_return != null && <Arrow kind={s.period_return >= 0 ? 'up' : 'down'} title={s.period_return >= 0 ? 'rose' : 'fell'} />}
                  {dash(s.period_return, (v) => S.pctSigned(v))}
                </span>
              </td>
              <td className="px-3 py-2.5 text-right" title={cols[2].tip}>
                <span className="inline-flex items-center gap-1.5 text-beige-100">
                  <Arrow kind={extreme(s.period_volatility, 'period_volatility')} title={extreme(s.period_volatility, 'period_volatility') === 'high' ? 'highest swings' : 'lowest swings'} />
                  {dash(s.period_volatility, (v) => pct(v, 0))}
                </span>
              </td>
              <td className="px-3 py-2.5 text-right" title={cols[3].tip}>
                <span className="inline-flex items-center gap-1.5 text-beige-100">
                  <Arrow kind={extreme(s.max_drawdown, 'max_drawdown')} title={extreme(s.max_drawdown, 'max_drawdown') === 'high' ? 'smallest fall' : 'deepest fall'} />
                  {dash(s.max_drawdown, (v) => pct(v, 1))}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-[11px] text-beige-500">Arrows show a rise or fall for the change, and the highest or lowest value in each other column. They are not a ranking or a recommendation.</p>
    </div>
  )
}

// ---------------------------------------------------------------- Detailed view
const shortDate = (d) => (d ? new Date(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '')

export function RiskReturnTable({ stocks, periodLabel }) {
  const p = periodLabel.toLowerCase()
  const rows = stocks.map((s, i) => ({ s, i, ...S.riskStats(s) }))
  return (
    <Card title={`Risk and return detail · ${p}`}>
      <div className="-mx-5 overflow-x-auto">
        <table className="tnum w-full text-sm">
          <thead className="text-left text-[11px] uppercase tracking-[0.08em] text-beige-500">
            <tr>
              <th className="px-5 py-2 font-medium">Stock</th>
              <th className="px-2 py-2 text-right font-medium" title="Price change from the first to the last close of the period">Change over {p} (%)</th>
              <th className="px-2 py-2 text-right font-medium" title="Annualised standard deviation of daily changes">Swings (% a year)</th>
              <th className="px-2 py-2 text-right font-medium" title="Period change divided by yearly swings. Sharpe-like: no risk-free rate is subtracted.">Return / swings (Sharpe-like, x)</th>
              <th className="px-2 py-2 text-right font-medium" title="Period change divided by downside swings only (daily falls). Sortino-like: no risk-free rate.">Return / downside (Sortino-like, x)</th>
              <th className="px-2 py-2 text-right font-medium" title="Biggest drop from a peak within the period">Worst fall (%)</th>
              <th className="px-2 py-2 text-right font-medium">Best day (%, date)</th>
              <th className="px-2 py-2 text-right font-medium">Worst day (%, date)</th>
              <th className="px-5 py-2 text-right font-medium">Up days (% of days)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.05]">
            {rows.map(({ s, i, best, worst, upDays, sharpeLike, sortinoLike }) => (
              <tr key={s.ticker}>
                <td className="px-5 py-2.5 font-semibold text-beige-50">
                  <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: LINE_COLORS[i % LINE_COLORS.length] }} aria-hidden />
                  {s.ticker}
                </td>
                <td className={`px-2 text-right ${s.period_return == null ? 'text-beige-500' : s.period_return >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{dash(s.period_return, (v) => S.pctSigned(v))}</td>
                <td className="px-2 text-right text-beige-100">{dash(s.period_volatility, (v) => pct(v))}</td>
                <td className="px-2 text-right text-beige-100">{dash(sharpeLike, (v) => num(v, 2))}</td>
                <td className="px-2 text-right text-beige-100">{dash(sortinoLike, (v) => num(v, 2))}</td>
                <td className="px-2 text-right text-rose-300">{dash(s.max_drawdown, (v) => pct(v))}</td>
                <td className="px-2 text-right text-emerald-300">{best ? <>{pct(best.r)} <span className="text-xs text-beige-500">{shortDate(best.date)}</span></> : 'not available'}</td>
                <td className="px-2 text-right text-rose-300">{worst ? <>{pct(worst.r)} <span className="text-xs text-beige-500">{shortDate(worst.date)}</span></> : 'not available'}</td>
                <td className="px-5 text-right text-beige-100">{dash(upDays, (v) => pct(v, 0))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-beige-500">
        Sharpe-like = change over {p} ÷ swings. Sortino-like = change ÷ downside swings (daily falls only). Neither subtracts a risk-free rate, so
        they compare stocks with each other but are not the textbook Sharpe or Sortino ratios. Describes the past only.
      </p>
    </Card>
  )
}

export function CorrelationGrid({ stocks, periodLabel }) {
  if (stocks.length < 2) return null
  const cell = (v) => {
    if (v == null) return { background: 'transparent', color: '#9a9a95' }
    const a = Math.min(Math.abs(v), 1)
    return v >= 0
      ? { background: `rgba(215, 242, 90, ${0.12 + a * 0.75})`, color: a > 0.55 ? '#0a0a0a' : '#fafafa' }
      : { background: `rgba(224, 89, 42, ${0.15 + a * 0.7})`, color: '#fafafa' }
  }
  return (
    <Card title={`How closely the daily moves match · ${periodLabel.toLowerCase()}`}>
      <div className="overflow-x-auto">
        <table className="mx-auto text-sm" data-correlation>
          <thead>
            <tr>
              <th className="text-xs text-beige-500">correlation</th>
              {stocks.map((s) => <th key={s.ticker} className="px-1 pb-2 text-xs font-semibold text-beige-300">{s.ticker}</th>)}
            </tr>
          </thead>
          <tbody>
            {stocks.map((a) => (
              <tr key={a.ticker}>
                <th className="pr-3 text-right text-xs font-semibold text-beige-300">{a.ticker}</th>
                {stocks.map((b) => {
                  const v = a === b ? 1 : S.correlation(a, b)
                  return (
                    <td key={b.ticker} className="p-0.5">
                      <div className="grid h-11 w-16 place-items-center rounded-md font-mono text-xs" style={cell(v)} title={`${a.ticker} vs ${b.ticker}`}>
                        {v == null ? 'n/a' : v.toFixed(2)}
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
        Correlation of the daily % changes, from -1 to +1: +1 means two stocks move together, 0 means unrelated, below 0 means they tend to move in opposite
        directions. Computed over the days both stocks traded. Lower values between holdings spread risk more.
      </p>
    </Card>
  )
}

const series = (stocks, fn, mode = 'lines') => stocks.map((s, i) => {
  const pts = fn(s)
  return { type: 'scatter', mode, name: s.ticker, x: pts.map((p) => p.date), y: pts.map((p) => p.y), line: { color: LINE_COLORS[i % LINE_COLORS.length], width: 1.6 }, hovertemplate: `<b>${s.ticker}</b> %{y:.1f}% <span style="color:#9a9a95">%{x|%d %b %Y}</span><extra></extra>` }
})

export function RollingVolatilityChart({ stocks, periodLabel }) {
  const any = stocks.map((s) => S.rollingVolatility(s.series)).some((r) => r.length)
  if (!any) return <ChartBlock title="Rolling 20-day volatility" unavailable="Needs more than 20 trading days of prices in the period." />
  const data = series(stocks, (s) => S.rollingVolatility(s.series).map((p) => ({ date: p.date, y: p.v * 100 })))
  const layout = chartLayout({ hovermode: 'x unified', xaxis: axis({ type: 'date' }), yaxis: axis({ ticksuffix: '%', rangemode: 'tozero', title: { text: '% a year', font: { color: C.axis } } }) })
  const latest = stocks.map((s) => { const r = S.rollingVolatility(s.series); return r.length ? `${s.ticker} ${pct(r.at(-1).v)} on ${shortDate(r.at(-1).date)}` : `${s.ticker} not available` })
  return (
    <ChartBlock title={`Rolling 20-day volatility · ${periodLabel.toLowerCase()}`} label="calculated"
      values={stocks.map((s) => { const r = S.rollingVolatility(s.series); return [s.ticker, r.length ? `${pct(r.at(-1).v)} a year on ${shortDate(r.at(-1).date)}` : 'not available'] })}
      method={`Standard deviation of the last 20 daily % changes in close, times the square root of 252, computed each day. Latest: ${latest.join(' · ')}.`}>
      <Plot data={data} layout={layout} height={300} label="Rolling 20-day volatility chart" filename="rolling_volatility" />
    </ChartBlock>
  )
}

export function DrawdownOverlayChart({ stocks, periodLabel }) {
  const data = series(stocks, (s) => S.drawdownSeries(s.series).map((p) => ({ date: p.date, y: p.dd * 100 })))
  const layout = chartLayout({ hovermode: 'x unified', xaxis: axis({ type: 'date' }), yaxis: axis({ ticksuffix: '%', rangemode: 'tozero', title: { text: 'below its peak (%)', font: { color: C.axis } } }) })
  return (
    <ChartBlock title={`Drawdown from the peak · ${periodLabel.toLowerCase()}`} label="calculated"
      values={stocks.map((s) => [s.ticker, `worst ${pct(s.max_drawdown)}`])}
      method="Each day: close / highest close so far in the period - 1. Zero means the stock is at its peak; the lower the line, the deeper the fall at that day.">
      <Plot data={data} layout={layout} height={300} label="Drawdown overlay chart" filename="drawdown_overlay" />
    </ChartBlock>
  )
}

export function ReturnDistributionChart({ stocks, periodLabel }) {
  const data = stocks.map((s, i) => ({
    type: 'histogram', name: s.ticker, opacity: 0.55, histnorm: 'percent', x: S.dailyReturns(s.series).map((x) => x.r * 100),
    marker: { color: LINE_COLORS[i % LINE_COLORS.length] }, hovertemplate: `<b>${s.ticker}</b> %{x:.1f}% a day: %{y:.1f}% of days<extra></extra>`,
  }))
  const layout = chartLayout({ barmode: 'overlay', hovermode: 'closest', xaxis: axis({ ticksuffix: '%', title: { text: 'change in close on one day (%)', font: { color: C.axis } } }), yaxis: axis({ ticksuffix: '%', title: { text: '% of days', font: { color: C.axis } } }) })
  return (
    <ChartBlock title={`Daily changes · ${periodLabel.toLowerCase()}`} label="calculated"
      values={stocks.map((s) => { const st = S.riskStats(s); return [s.ticker, `${st.upDays == null ? 'n/a' : pct(st.upDays, 0)} up days · best ${st.best ? pct(st.best.r) : 'n/a'} · worst ${st.worst ? pct(st.worst.r) : 'n/a'}`] })}
      method="Histogram of each stock's one-day changes in close over the period, as a % of days. A wider spread means bigger daily moves; the curves overlap where the two stocks move alike.">
      <Plot data={data} layout={layout} height={300} label="Daily change distribution" filename="daily_change_distribution" />
    </ChartBlock>
  )
}

export function BetaTable({ stocks, benchmark, periodLabel }) {
  const p = periodLabel.toLowerCase()
  const ok = benchmark?.status === 'available'
  return (
    <Card title={`Beta against the market index · ${p}`}>
      {!ok && <p className="mb-3 text-sm text-beige-300"><span className="font-medium text-beige-200">Not available.</span> {benchmark?.reason || 'the market index was not returned.'}</p>}
      <div className="overflow-x-auto">
        <table className="tnum w-full text-sm">
          <thead className="text-left text-[11px] uppercase tracking-[0.08em] text-beige-500">
            <tr>
              <th className="py-2 pr-3 font-medium">Stock</th>
              <th className="px-3 py-2 text-right font-medium" title="1.0 moves about with the index; above 1 swings more; below 1 swings less">Beta (x the index)</th>
              <th className="px-3 py-2 text-right font-medium">Correlation with index</th>
              <th className="px-3 py-2 text-right font-medium">Matching trading days</th>
            </tr>
          </thead>
          <tbody>
            {stocks.map((s) => (
              <tr key={s.ticker} className="border-t border-white/[0.05]">
                <td className="py-2.5 pr-3 font-semibold text-beige-50">{s.ticker}</td>
                <td className="px-3 py-2.5 text-right text-beige-100" colSpan={s.beta == null ? 3 : 1}>
                  {s.beta != null ? num(s.beta, 2) : <span className="text-beige-400">not available: {s.beta_note || (ok ? 'no reason was given' : benchmark?.reason)}</span>}
                </td>
                {s.beta != null && (
                  <>
                    <td className="px-3 py-2.5 text-right text-beige-100">{dash(s.beta_correlation, (v) => num(v, 2))}</td>
                    <td className="px-3 py-2.5 text-right text-beige-100">{dash(s.beta_aligned_days)}</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-beige-500">
        {ok ? `Index: ${benchmark.name} (${benchmark.symbol}). ` : ''}Beta = how much the stock's daily % changes moved with the index's, per 1% of index move. Measured on the days both have prices in this period.
      </p>
    </Card>
  )
}

export function RangeTable({ stocks, periodLabel }) {
  const p = periodLabel.toLowerCase()
  const wk = 'not available: needs about a year of daily prices'
  return (
    <Card title={`Price range · ${p} and 52 weeks`}>
      <div className="overflow-x-auto">
        <table className="tnum w-full text-sm">
          <thead className="text-left text-[11px] uppercase tracking-[0.08em] text-beige-500">
            <tr>
              <th className="py-2 pr-3 font-medium">Stock</th>
              <th className="px-3 py-2 text-right font-medium">High in {p} (price)</th>
              <th className="px-3 py-2 text-right font-medium">Low in {p} (price)</th>
              <th className="px-3 py-2 text-right font-medium">52-week high (price)</th>
              <th className="px-3 py-2 text-right font-medium">52-week low (price)</th>
              <th className="px-3 py-2 text-right font-medium" title="Last close compared with the 52-week high. 0% means the stock is at its high.">Last close vs 52-week high (%)</th>
            </tr>
          </thead>
          <tbody>
            {stocks.map((s) => (
              <tr key={s.ticker} className="border-t border-white/[0.05]">
                <td className="py-2.5 pr-3 font-semibold text-beige-50">{s.ticker} <span className="text-xs font-normal text-beige-500">{s.currency || ''}</span></td>
                <td className="px-3 text-right text-beige-100">{dash(s.period_high, (v) => num(v))}</td>
                <td className="px-3 text-right text-beige-100">{dash(s.period_low, (v) => num(v))}</td>
                <td className="px-3 text-right text-beige-100">{s.high_52w != null ? num(s.high_52w) : wk}</td>
                <td className="px-3 text-right text-beige-100">{s.low_52w != null ? num(s.low_52w) : wk}</td>
                <td className="px-3 text-right text-beige-100">{dash(s.pct_from_52w_high, (v) => pct(v))}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-beige-500">Prices are in each stock's own currency. The 52-week range uses the closes of the last year; the period range uses the closes of the period shown.</p>
    </Card>
  )
}
