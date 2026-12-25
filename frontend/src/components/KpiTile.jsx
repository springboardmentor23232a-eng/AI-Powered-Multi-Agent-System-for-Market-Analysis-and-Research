import { Link } from 'react-router-dom'
import CountUp from './CountUp'
import { Skeleton } from './Skeleton'

// A dashboard number: label, value (counts up), and a line saying where it comes from. `to` makes the tile a link to its page.
export default function KpiTile({ icon: Icon, label, value, format, text, hint, loading, tone, to }) {
  const Box = to ? Link : 'div'
  return (
    <Box {...(to ? { to } : {})} className={`panel flex min-h-[112px] flex-col justify-between p-4 ${to ? 'transition hover:ring-1 hover:ring-orange-500/30' : ''}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium uppercase tracking-[0.12em] text-beige-400">{label}</span>
        {Icon && <span className="grid h-7 w-7 place-items-center rounded-lg bg-orange-500/10 text-orange-300 ring-1 ring-orange-500/20"><Icon size={14} aria-hidden /></span>}
      </div>
      <div className={`mt-2 text-3xl font-semibold tracking-tight ${tone || 'text-beige-50'}`}>
        {loading ? <Skeleton className="h-8 w-20" /> : text != null ? <span className="tnum">{text}</span> : <CountUp value={value} format={format} />}
      </div>
      {hint && <p className="mt-1 text-xs text-beige-500">{hint}</p>}
    </Box>
  )
}
