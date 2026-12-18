import { useEffect, useState } from 'react'

// Regular trading hours, Monday to Friday, in each exchange's own time zone. Holidays are not known to the app.
export const EXCHANGES = [
  { id: 'NSE', zone: 'Asia/Kolkata', open: [9, 15], close: [15, 30], zoneLabel: 'IST' },
  { id: 'NYSE', zone: 'America/New_York', open: [9, 30], close: [16, 0], zoneLabel: 'ET' },
]

function localParts(zone, now) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-US', { timeZone: zone, weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
      .formatToParts(now)
      .map((p) => [p.type, p.value]),
  )
  return { day: parts.weekday, minutes: Number(parts.hour) * 60 + Number(parts.minute), time: `${parts.hour}:${parts.minute}` }
}

export function exchangeStatus(ex, now = new Date()) {
  const { day, minutes, time } = localParts(ex.zone, now)
  const weekday = !['Sat', 'Sun'].includes(day)
  const o = ex.open[0] * 60 + ex.open[1], c = ex.close[0] * 60 + ex.close[1]
  return { open: weekday && minutes >= o && minutes < c, time, weekday }
}

const hhmm = ([h, m]) => `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`

export default function MarketStatus({ compact = false }) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(t)
  }, [])
  return (
    <div className="flex items-center gap-3">
      {EXCHANGES.map((ex) => {
        const s = exchangeStatus(ex, now)
        const title = `${ex.id} is ${s.open ? 'open' : 'closed'} (local time ${s.time} ${ex.zoneLabel}). Regular hours ${hhmm(ex.open)}-${hhmm(ex.close)} ${ex.zoneLabel}, Monday to Friday. Exchange holidays are not known to the app, so on a holiday this may say open.`
        return (
          <span key={ex.id} title={title} className="flex items-center gap-1.5 text-xs text-beige-300">
            <span className={`relative h-2 w-2 rounded-full ${s.open ? 'bg-emerald-400' : 'bg-beige-500'}`}>
              {s.open && <span className="absolute inset-0 animate-ping rounded-full bg-emerald-400/60" />}
            </span>
            <span className="font-medium">{ex.id}</span>
            {!compact && <span className="text-beige-500">{s.open ? 'open' : 'closed'}</span>}
            <span className="sr-only">{title}</span>
          </span>
        )
      })}
    </div>
  )
}
