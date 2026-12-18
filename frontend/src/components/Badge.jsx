// One badge for the whole app. Tones: green/red only for up/down, amber for warnings, grey for unavailable.
const tones = {
  up: 'bg-emerald-500/12 text-emerald-300 ring-emerald-500/30',
  down: 'bg-rose-500/12 text-rose-300 ring-rose-500/30',
  warn: 'bg-amber-500/12 text-amber-200 ring-amber-500/30',
  accent: 'bg-orange-500/12 text-orange-200 ring-orange-500/35',
  neutral: 'bg-white/[0.05] text-beige-200 ring-white/12',
  muted: 'bg-white/[0.03] text-beige-400 ring-white/10',
}

export function Badge({ tone = 'neutral', icon: Icon, size = 'sm', title, className = '', children }) {
  const pad = size === 'lg' ? 'px-3 py-1 text-sm' : size === 'xs' ? 'px-1.5 py-px text-[10px]' : 'px-2 py-0.5 text-xs'
  return (
    <span title={title} className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full font-medium ring-1 ${tones[tone] || tones.neutral} ${pad} ${className}`}>
      {Icon && <Icon size={size === 'lg' ? 14 : 12} aria-hidden />}
      {children}
    </span>
  )
}

// Risk level from the Risk agent's points table
export const riskTone = { Low: 'up', Moderate: 'warn', Elevated: 'warn', High: 'down' }
export function RiskBadge({ level, size, prefix = 'Risk' }) {
  if (!level) return <Badge tone="muted" size={size}>{prefix} n/a</Badge>
  return <Badge tone={riskTone[level] || 'neutral'} size={size} title="Overall risk level from the Risk agent's points table">{prefix ? `${prefix}: ` : ''}{level}</Badge>
}

export const sentimentColor = { positive: '#34d399', negative: '#f43f5e', neutral: '#9a9a95', mixed: '#fcd34d' }
export function SentimentDot({ label, showText = false }) {
  const known = label && label !== 'unavailable'
  const color = known ? sentimentColor[label] || '#9a9a95' : '#3d3d3d'
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-beige-300" title={known ? `News sentiment: ${label}` : 'News sentiment not available'}>
      <span className="h-2 w-2 rounded-full" style={{ background: color, boxShadow: known ? `0 0 8px ${color}66` : 'none' }} />
      {showText && <span className="capitalize">{known ? label : 'n/a'}</span>}
      {!showText && <span className="sr-only">{known ? label : 'not available'}</span>}
    </span>
  )
}

// How the Supervisor routed a request: Full / Focus / Comparison
export function RouteChip({ mode, scope, size }) {
  const name = mode === 'comparison' ? 'Comparison' : mode === 'focus' ? 'Focus' : 'Full'
  return <Badge tone={mode === 'full' || !mode ? 'neutral' : 'accent'} size={size} title={scope || name}>{name}{mode === 'focus' && scope ? `: ${scope.replace(/^Focus:\s*/, '')}` : ''}</Badge>
}

export function ReportBadge({ status, size }) {
  if (!status) return null
  return <Badge tone={status === 'Complete' ? 'up' : 'warn'} size={size}>{status}</Badge>
}
