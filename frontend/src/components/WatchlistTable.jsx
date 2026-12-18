import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { Play, Trash2 } from 'lucide-react'
import { RiskBadge, SentimentDot, TrendBadge } from './Badges'
import { Skeleton } from './Skeleton'
import Sparkline from './Sparkline'
import { useVisible } from '../hooks/useStockRows'
import { num } from '../format'

export const UP = '#34d399'
export const DOWN = '#f43f5e'
export const changeClass = (v) => (v == null ? 'text-beige-500' : v > 0 ? 'text-emerald-300' : v < 0 ? 'text-rose-300' : 'text-beige-300')
export const signed = (v, d = 2) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(d)}%`)

const Na = ({ why }) => <span className="text-xs text-beige-500" title={why}>n/a</span>

function Row({ s, data, load, onResearch, onRemove, compact }) {
  const onVisible = useCallback(() => load(s), [load, s])
  const ref = useVisible(onVisible)
  const tech = data?.tech, risk = data?.risk, news = data?.news
  const loading = (x) => !x || x === 'loading'
  return (
    <tr ref={ref} className="h-[60px] border-t border-white/[0.05] transition-colors hover:bg-white/[0.03]">
      <td className="px-4">
        <Link to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`} className="group block min-w-0">
          <span className="font-semibold text-beige-50 group-hover:text-orange-300">{s.ticker}</span>
          <span className={`block truncate text-xs text-beige-500 ${compact ? 'max-w-[9rem]' : 'max-w-[14rem]'}`}>{s.company_name || '—'} · {s.market}</span>
        </Link>
      </td>
      <td className="mono-num px-3 text-right text-beige-50">
        {loading(tech) ? <Skeleton className="ml-auto h-4 w-16" /> : tech.error ? <Na why={tech.error} /> : <>{num(tech.price)}<span className="ml-1 text-[10px] text-beige-500">{tech.currency}</span></>}
      </td>
      <td className={`tnum px-3 text-right font-medium ${changeClass(tech?.dayChange)}`}>
        {loading(tech) ? <Skeleton className="ml-auto h-4 w-12" /> : tech.error ? <Na why={tech.error} /> : signed(tech.dayChange)}
      </td>
      <td className="hidden px-3 md:table-cell">
        {loading(tech) ? <Skeleton className={`h-7 ${compact ? 'w-[84px]' : 'w-[110px]'}`} /> : tech.error ? <Na why={tech.error} /> : (
          <span title={`1-month change ${signed(tech.monthChange, 1)}`}><Sparkline values={tech.closes} width={compact ? 84 : 110} height={28} color={(tech.monthChange ?? 0) >= 0 ? UP : DOWN} /></span>
        )}
      </td>
      <td className="hidden px-3 lg:table-cell">
        {loading(tech) ? <Skeleton className="h-5 w-20" /> : tech.error ? <Na why={tech.error} /> : <TrendBadge trend={tech.trend} showConfidence={false} />}
      </td>
      <td className="hidden px-3 sm:table-cell">
        {loading(risk) ? <Skeleton className="h-5 w-20" /> : risk.error ? <Na why={risk.error} /> : <RiskBadge level={risk.level} prefix="" />}
      </td>
      <td className="hidden px-3 sm:table-cell">
        {loading(news) ? <Skeleton className="h-3 w-3 rounded-full" /> : news.error ? <SentimentDot label={null} /> : <SentimentDot label={news.label} showText />}
      </td>
      {(onResearch || onRemove) && (
        <td className="px-4 text-right">
          <div className="flex justify-end gap-1">
            {onResearch && (
              <button onClick={() => onResearch(s)} className="rounded-lg p-1.5 text-beige-400 hover:bg-orange-500/10 hover:text-orange-300" title={`Run research on ${s.ticker}`} aria-label={`Run research on ${s.ticker}`}>
                <Play size={15} />
              </button>
            )}
            {onRemove && (
              <button onClick={() => onRemove(s)} className="rounded-lg p-1.5 text-beige-400 hover:bg-rose-500/10 hover:text-rose-300" title={`Remove ${s.ticker}`} aria-label={`Remove ${s.ticker} from watchlist`}>
                <Trash2 size={15} />
              </button>
            )}
          </div>
        </td>
      )}
    </tr>
  )
}

export default function WatchlistTable({ items, rows, onResearch, onRemove, compact = false }) {
  return (
    <div className="-mx-5 -mb-5 overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-[11px] uppercase tracking-[0.1em] text-beige-500">
          <tr>
            <th className="px-4 py-2 font-medium">Stock</th>
            <th className="px-3 py-2 text-right font-medium">Price</th>
            <th className="px-3 py-2 text-right font-medium">Day</th>
            <th className="hidden px-3 py-2 font-medium md:table-cell">1 month</th>
            <th className="hidden whitespace-nowrap px-3 py-2 font-medium lg:table-cell" title="Trend model over the last 20 trading days">20-day trend</th>
            <th className="hidden px-3 py-2 font-medium sm:table-cell" title="Risk agent, 1-year window">Risk</th>
            <th className="hidden px-3 py-2 font-medium sm:table-cell" title="News sentiment from recent headlines">News</th>
            {(onResearch || onRemove) && <th className="px-4 py-2" />}
          </tr>
        </thead>
        <tbody>
          {items.map((s) => (
            <Row key={s.saved_stock_id} s={s} data={rows.get(s)} load={rows.load} onResearch={onResearch} onRemove={onRemove} compact={compact} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

// Tiles sized equally, coloured by the day's % change (stronger colour = bigger move, capped at 3%)
export function WatchlistHeatmap({ items, rows }) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4">
      {items.map((s) => {
        const t = rows.get(s)?.tech
        const ready = t && t !== 'loading' && !t.error
        const v = ready ? t.dayChange : null
        const k = v == null ? 0 : Math.min(1, Math.abs(v) / 0.03)
        const bg = v == null ? 'rgb(255 255 255 / 0.03)' : v >= 0 ? `rgb(52 211 153 / ${0.08 + k * 0.42})` : `rgb(244 63 94 / ${0.08 + k * 0.42})`
        return (
          <Link
            key={s.saved_stock_id}
            to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`}
            className="flex h-[72px] flex-col justify-between rounded-xl p-2.5 ring-1 ring-white/[0.06] transition hover:ring-orange-500/30"
            style={{ background: bg }}
            title={ready ? `${s.ticker}: ${signed(v)} on ${t.date}` : t?.error ? `${s.ticker}: price data unavailable` : `${s.ticker}: loading`}
          >
            <span className="truncate text-xs font-semibold text-beige-50">{s.ticker}</span>
            {!t || t === 'loading' ? <Skeleton className="h-4 w-12" /> : <span className="tnum text-sm font-semibold text-beige-50">{t.error ? 'n/a' : signed(v)}</span>}
          </Link>
        )
      })}
    </div>
  )
}
