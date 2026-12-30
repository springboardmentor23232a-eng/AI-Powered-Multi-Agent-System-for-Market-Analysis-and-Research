import { Badge } from './Badge'
import { label, num, pct, techWindow } from '../format'

export const signalTone = { upward: 'up', downward: 'down', mixed: 'warn', insufficient_data: 'muted' }

export function SignalBadge({ signal, confidence, prefix }) {
  return (
    <Badge tone={signalTone[signal] || 'muted'} className="font-semibold">
      {prefix && <span className="font-normal opacity-70">{prefix}:</span>}
      <span className="capitalize">{label(signal)}</span>
      {confidence ? ` · ${confidence} confidence` : ''}
    </Badge>
  )
}

function rsiZone(v) {
  if (v == null) return ''
  return v > 70 ? 'overbought' : v < 30 ? 'oversold' : 'neutral'
}

export function IndicatorTiles({ analysis }) {
  const L = analysis.latest
  const T = analysis.trend
  const tiles = [
    ['Close', num(L.close), L.date],
    ['RSI 14', num(L.rsi_14, 1), rsiZone(L.rsi_14)],
    ['MACD hist', num(L.macd_hist, 3), L.macd != null && L.macd_signal != null ? (L.macd > L.macd_signal ? 'above signal' : 'below signal') : ''],
    ['SMA 50', num(L.sma_50), L.sma_50 != null ? (L.close > L.sma_50 ? 'price above' : 'price below') : 'n/a'],
    ['SMA 200', num(L.sma_200), L.sma_200 != null ? (L.close > L.sma_200 ? 'price above' : 'price below') : 'n/a'],
    [`Period return (${techWindow(analysis)})`, pct(T.period_return), `trend ${label(T.direction)}`],
    [`Volatility (${techWindow(analysis)})`, pct(T.period_volatility), `20-day ${pct(L.volatility_20d)}`],
    [`Max drawdown (${techWindow(analysis)})`, pct(T.max_drawdown), T.high_52w != null ? `${pct(T.pct_from_52w_high)} from 52w high` : ''],
  ]
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {tiles.map(([k, v, sub]) => (
        <div key={k} className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
          <p className="text-[11px] uppercase tracking-wide text-beige-500">{k}</p>
          <p className="font-mono text-base font-semibold text-beige-50">{v}</p>
          <p className="truncate text-[11px] text-beige-400">{sub}</p>
        </div>
      ))}
    </div>
  )
}

const statusIcon = { met: '●', not_met: '○', unavailable: '–' }
const signalColor = { bullish: 'text-emerald-300', bearish: 'text-rose-300', neutral: 'text-amber-200' }

export function ConditionsTable({ conditions }) {
  const order = { met: 0, not_met: 1, unavailable: 2 }
  const rows = [...conditions].sort((a, b) => order[a.status] - order[b.status])
  return (
    <ul className="divide-y divide-white/[0.05] text-sm">
      {rows.map((c) => (
        <li key={c.id} className={`flex items-start justify-between gap-3 py-2 ${c.status !== 'met' ? 'opacity-55' : ''}`}>
          <div className="min-w-0">
            <p className="text-beige-100">
              <span className={`mr-2 ${c.status === 'met' ? signalColor[c.signal] : 'text-beige-500'}`}>{statusIcon[c.status]}</span>
              {c.name}
            </p>
            <p className="ml-5 text-xs text-beige-500">{c.detail}</p>
          </div>
          <div className="shrink-0 text-right">
            <p className={`text-xs font-medium capitalize ${signalColor[c.signal]}`}>{c.signal}</p>
            <p className="text-[11px] text-beige-500">{label(c.status)}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}

export function TrendDetails({ trend }) {
  const rows = [
    ['Trend line (annualised)', pct(trend.annualized_trend)],
    ['Trend fit (R²)', num(trend.trend_r2)],
    ['Period high / low', `${num(trend.period_high)} / ${num(trend.period_low)}`],
    ['52-week high / low', `${num(trend.high_52w)} / ${num(trend.low_52w)}`],
    ['From 52-week high', pct(trend.pct_from_52w_high)],
  ]
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
      {rows.map(([k, v]) => (
        <div key={k} className="flex justify-between border-b border-white/[0.05] py-1">
          <dt className="text-beige-400">{k}</dt>
          <dd className="font-mono text-beige-100">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

