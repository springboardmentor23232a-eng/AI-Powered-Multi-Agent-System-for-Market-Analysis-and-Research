import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { TrendBadge } from './Badges'
import { LINE_COLORS } from './CompareChart'
import { label, num, pct } from '../format'

const signed = (v) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`)

// Bar centred on zero (returns): green right, red left
function DivergingBar({ value, maxAbs }) {
  if (value == null || !maxAbs) return <span className="text-xs text-beige-500">n/a</span>
  const w = (Math.abs(value) / maxAbs) * 50
  return (
    <div className="flex items-center gap-2">
      <div className="relative h-1.5 w-24 rounded-full bg-white/[0.05]" aria-hidden>
        <span className="absolute inset-y-0 left-1/2 w-px bg-white/20" />
        <span className={`absolute inset-y-0 rounded-full ${value >= 0 ? 'bg-emerald-400/80' : 'bg-rose-400/80'}`} style={value >= 0 ? { left: '50%', width: `${w}%` } : { right: '50%', width: `${w}%` }} />
      </div>
      <span className={`tnum w-16 text-right font-medium ${value >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{signed(value)}</span>
    </div>
  )
}

// Bar from zero (volatility, drawdown depth): longer = bigger
function MagnitudeBar({ value, max, color, text }) {
  if (value == null || !max) return <span className="text-xs text-beige-500">n/a</span>
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-white/[0.05]" aria-hidden>
        <span className="block h-full rounded-full" style={{ width: `${(Math.abs(value) / max) * 100}%`, background: color }} />
      </div>
      <span className="tnum w-14 text-right text-beige-100">{text}</span>
    </div>
  )
}

const COLUMNS = [
  { key: 'period_return', label: 'Change', dir: -1 },
  { key: 'period_volatility', label: 'Swings (% a year)', dir: -1, title: 'Annualised volatility over the period' },
  { key: 'max_drawdown', label: 'Worst fall (%)', dir: 1, title: 'Deepest fall from a peak within the period' },
  { key: 'last_close', label: 'Last close (own currency)', dir: -1 },
]

const PERIOD_WORDS = { '1M': '1 month', '3M': '3 months', '6M': '6 months', '1Y': '1 year', '5Y': '5 years' }

// Side-by-side table, ordered by the column you choose. Ordering is by the number only: it does not pick a winner.
export default function RankedTable({ stocks, period, detailed }) {
  const [sort, setSort] = useState({ key: 'period_return', dir: -1 })
  const colour = Object.fromEntries(stocks.map((s, i) => [s.ticker, LINE_COLORS[i % LINE_COLORS.length]]))
  const rows = [...stocks].sort((a, b) => {
    const x = a[sort.key], y = b[sort.key]
    if (x == null) return 1
    if (y == null) return -1
    return sort.dir < 0 ? y - x : x - y // missing values always go last
  })
  const maxAbsRet = Math.max(0, ...stocks.map((s) => Math.abs(s.period_return ?? 0)))
  const maxVol = Math.max(0, ...stocks.map((s) => s.period_volatility ?? 0))
  const maxDd = Math.max(0, ...stocks.map((s) => Math.abs(s.max_drawdown ?? 0)))
  const click = (c) => setSort((s) => (s.key === c.key ? { key: c.key, dir: -s.dir } : { key: c.key, dir: c.dir }))
  const Head = ({ c }) => {
    const on = sort.key === c.key
    const Icon = !on ? ArrowUpDown : sort.dir < 0 ? ArrowDown : ArrowUp
    return (
      <th className="px-3 py-2 font-medium" aria-sort={on ? (sort.dir < 0 ? 'descending' : 'ascending') : 'none'} title={c.title}>
        <button onClick={() => click(c)} className={`inline-flex items-center gap-1 uppercase tracking-[0.1em] hover:text-beige-100 ${on ? 'text-orange-300' : ''}`}>
          {c.key === 'period_return' ? `Change over ${PERIOD_WORDS[period] || period} (%)` : c.label} <Icon size={11} aria-hidden />
        </button>
      </th>
    )
  }
  return (
    <div className="-mx-5 -mb-5 overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-[11px] text-beige-500">
          <tr>
            <th className="w-10 px-5 py-2 font-medium uppercase tracking-[0.1em]">#</th>
            <th className="px-3 py-2 font-medium uppercase tracking-[0.1em]">Stock</th>
            <th className="px-3 py-2 font-medium uppercase tracking-[0.1em]">Trend · 20 days</th>
            {COLUMNS.map((c) => <Head key={c.key} c={c} />)}
            {detailed && (
              <>
                <th className="px-3 py-2 text-right font-medium uppercase tracking-[0.1em]">RSI 14</th>
                <th className="px-3 py-2 font-medium uppercase tracking-[0.1em]">MACD</th>
                <th className="px-3 py-2 font-medium uppercase tracking-[0.1em]">Signal</th>
              </>
            )}
            <th className="px-5 py-2" />
          </tr>
        </thead>
        <tbody>
          {rows.map((s, i) => (
            <tr key={s.ticker} className="h-[56px] border-t border-white/[0.05] hover:bg-white/[0.03]">
              <td className="tnum px-5 text-beige-500">{i + 1}</td>
              <td className="px-3">
                <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ background: colour[s.ticker] }} />
                <span className="font-semibold text-beige-50">{s.ticker}</span>
                <span className="ml-2 hidden max-w-[12rem] truncate align-bottom text-beige-400 xl:inline-block">{s.name}</span>
              </td>
              <td className="px-3"><TrendBadge trend={s.ml_trend} showConfidence={false} /></td>
              <td className="px-3"><DivergingBar value={s.period_return} maxAbs={maxAbsRet} /></td>
              <td className="px-3"><MagnitudeBar value={s.period_volatility} max={maxVol} color="rgba(252,211,77,0.75)" text={pct(s.period_volatility)} /></td>
              <td className="px-3"><MagnitudeBar value={s.max_drawdown} max={maxDd} color="rgba(244,63,94,0.75)" text={pct(s.max_drawdown)} /></td>
              <td className="mono-num px-3 text-beige-100">{num(s.last_close)} <span className="text-[10px] text-beige-500">{s.currency}</span></td>
              {detailed && (
                <>
                  <td className="tnum px-3 text-right">{num(s.rsi_14, 1)}</td>
                  <td className="px-3 text-xs">{label(s.macd_state) || '—'}</td>
                  <td className="px-3 text-xs capitalize">{label(s.rule_signal) || '—'}</td>
                </>
              )}
              <td className="whitespace-nowrap px-5 text-right"><Link to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`} className="text-orange-400 hover:underline">Analyse →</Link></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
