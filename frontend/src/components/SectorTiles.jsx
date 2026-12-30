import { Link } from 'react-router-dom'
import { ArrowDown, ArrowUp, Minus } from 'lucide-react'

// Dashboard "Sectors · day move": one tile per saved stock, grouped by sector. Every tile is the same fixed size, so one
// stock is a small tile, not a box that fills the card. Colour = the day's move: green up, red down, deeper with a bigger
// move, full colour at +/-3%, and grey within +/-0.1%. Numbers are the day's real change from the sectors endpoint.
export const SECTOR_CAP = 0.03
export const SECTOR_NEUTRAL = 0.001

const signed = (v) => `${v > 0 ? '+' : ''}${(v * 100).toFixed(2)}%`

export function tileTone(change) {
  if (Math.abs(change) <= SECTOR_NEUTRAL) return { bg: 'rgba(255,255,255,0.07)', fg: '#e0e0dc', dir: 'flat' }
  const t = Math.min(Math.abs(change) / SECTOR_CAP, 1)
  const a = (0.2 + 0.6 * t).toFixed(3)
  return change > 0
    ? { bg: `rgba(52, 211, 153, ${a})`, fg: t > 0.5 ? '#06130d' : '#eafff5', dir: 'up' }
    : { bg: `rgba(244, 63, 94, ${a})`, fg: '#fff5f7', dir: 'down' }
}

function Tile({ s }) {
  const tone = tileTone(s.day_change)
  const Icon = tone.dir === 'up' ? ArrowUp : tone.dir === 'down' ? ArrowDown : Minus
  return (
    <Link
      to={`/stock/${s.market}/${encodeURIComponent(s.ticker)}`}
      className="flex h-[90px] w-[140px] shrink-0 flex-col justify-between rounded-xl p-3 ring-1 ring-white/10 transition hover:ring-orange-400/70 focus-visible:outline focus-visible:outline-2 focus-visible:outline-orange-400"
      style={{ background: tone.bg, color: tone.fg }}
      aria-label={`${s.ticker}, ${s.sector || 'sector not given'}, day change ${signed(s.day_change)}. Open the stock page.`}
      data-tile={s.ticker}
    >
      <span className="min-w-0">
        <span className="block truncate text-sm font-semibold leading-tight">{s.ticker}</span>
        <span className="block truncate text-[11px] opacity-75">{s.company_name || s.market}</span>
      </span>
      <span className="flex items-center gap-1.5 font-mono text-base font-semibold tabular-nums">
        <Icon size={14} aria-hidden />
        {signed(s.day_change)}
      </span>
    </Link>
  )
}

function Legend() {
  return (
    <div className="mt-5" data-legend>
      <div className="h-2 w-full rounded-full" style={{ background: 'linear-gradient(to right, rgba(244,63,94,0.8), rgba(255,255,255,0.07) 50%, rgba(52,211,153,0.8))' }} aria-hidden />
      <div className="mt-1 flex justify-between text-[11px] text-beige-500">
        <span>−3%</span>
        <span>0</span>
        <span>+3%</span>
      </div>
      <p className="mt-2 text-[11px] text-beige-500">Colour shows the size of the day's move (full colour at ±3%); grey is within ±0.1%.</p>
    </div>
  )
}

export default function SectorTiles({ stocks }) {
  const all = stocks || []
  if (!all.length) return <p className="text-sm text-beige-400">Your watchlist is empty. Add stocks to see them grouped by sector.</p>
  const ok = all.filter((s) => s.day_change != null)
  const missing = all.filter((s) => s.day_change == null)
  const groups = new Map()
  ok.forEach((s) => {
    const k = s.sector || 'Sector not given'
    if (!groups.has(k)) groups.set(k, [])
    groups.get(k).push(s)
  })
  return (
    <div data-sector-tiles>
      {ok.length === 0 ? (
        <p className="text-sm text-beige-300">No day change could be fetched for your stocks: {missing.map((s) => `${s.ticker} (${s.reason || 'no data'})`).join('; ')}.</p>
      ) : (
        [...groups.entries()].map(([sector, list]) => (
          <section key={sector} className="mb-4 last:mb-0">
            <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-beige-500">{sector}</h3>
            <div className="flex flex-wrap gap-2">
              {list.map((s) => <Tile key={`${s.market}:${s.ticker}`} s={s} />)}
            </div>
          </section>
        ))
      )}
      {ok.length > 0 && <Legend />}
      {missing.length > 0 && ok.length > 0 && (
        <p className="mt-3 text-xs text-beige-500">No day change for {missing.map((s) => `${s.ticker} (${s.reason || 'no data'})`).join('; ')}, so no tile is shown for them.</p>
      )}
      {all.length < 3 && (
        <p className="mt-4 text-sm text-beige-300">
          Add stocks from other sectors to your watchlist to compare sectors here.{' '}
          <Link to="/research" className="text-orange-300 underline underline-offset-2 hover:text-orange-200">Search for a stock</Link>
        </p>
      )}
    </div>
  )
}
