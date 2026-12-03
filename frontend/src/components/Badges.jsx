// Labels from the trained models: trend (Module 4) and financial stability (Module 3)

const trendStyle = {
  rising: { cls: 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30', icon: '↗' },
  stable: { cls: 'bg-amber-500/15 text-amber-200 ring-amber-500/30', icon: '→' },
  dropping: { cls: 'bg-rose-500/15 text-rose-300 ring-rose-500/30', icon: '↘' },
}

export const trendColor = { rising: '#34d399', stable: '#fcd34d', dropping: '#f43f5e' }

export function TrendBadge({ trend, showConfidence = true, size = 'sm', prefix }) {
  if (!trend) return <span className="text-xs text-beige-500">trend n/a</span>
  const s = trendStyle[trend.label] || trendStyle.stable
  const pad = size === 'lg' ? 'px-3 py-1 text-sm' : 'px-2 py-0.5 text-xs'
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full font-semibold ring-1 ${s.cls} ${pad}`}
      title={`Trend model (${trend.model.algorithm}, ${(trend.model.test_accuracy * 100).toFixed(1)}% test accuracy) - last ${trend.window_days} trading days`}
    >
      {prefix && <span className="font-normal opacity-70">{prefix}:</span>}
      <span aria-hidden>{s.icon}</span>
      {trend.display}
      {showConfidence && <span className="font-normal opacity-75">{Math.round(trend.confidence * 100)}%</span>}
    </span>
  )
}

export function StabilityBadge({ stability }) {
  if (!stability) return null
  if (!stability.available)
    return <span className="rounded-full bg-ink-800 px-2.5 py-0.5 text-xs text-beige-400 ring-1 ring-ink-600">Stability model n/a</span>
  const risky = stability.label === 'distress_risk'
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${
        risky ? 'bg-rose-500/15 text-rose-300 ring-rose-500/30' : 'bg-emerald-500/15 text-emerald-300 ring-emerald-500/30'
      }`}
    >
      {risky ? '⚠' : '✓'} {stability.display}
      <span className="font-normal opacity-75">risk {Math.round(stability.risk_probability * 100)}%</span>
    </span>
  )
}
