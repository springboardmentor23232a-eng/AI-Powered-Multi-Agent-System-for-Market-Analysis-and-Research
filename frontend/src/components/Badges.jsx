// Labels from the trained models: trend (Module 4) and financial stability (Module 3). Both use the shared Badge.
import { TrendingDown, TrendingUp, MoveRight, ShieldAlert, ShieldCheck } from 'lucide-react'
import { Badge } from './Badge'

export { Badge, RiskBadge, SentimentDot, RouteChip, ReportBadge, riskTone, sentimentColor } from './Badge'

const trendStyle = {
  rising: { tone: 'up', icon: TrendingUp },
  stable: { tone: 'warn', icon: MoveRight },
  dropping: { tone: 'down', icon: TrendingDown },
}

export const trendColor = { rising: '#34d399', stable: '#fcd34d', dropping: '#f43f5e' }

export function TrendBadge({ trend, showConfidence = true, size = 'sm', prefix }) {
  if (!trend) return <Badge tone="muted" size={size}>trend n/a</Badge>
  const s = trendStyle[trend.label] || trendStyle.stable
  return (
    <Badge
      tone={s.tone}
      icon={s.icon}
      size={size}
      className="font-semibold"
      title={`Trend model (${trend.model.algorithm}, ${(trend.model.test_accuracy * 100).toFixed(1)}% test accuracy) - last ${trend.window_days} trading days`}
    >
      {prefix && <span className="font-normal opacity-70">{prefix}:</span>}
      {trend.display}
      {showConfidence && <span className="tnum font-normal opacity-75">{Math.round(trend.confidence * 100)}%</span>}
    </Badge>
  )
}

export function StabilityBadge({ stability }) {
  if (!stability) return null
  if (!stability.available) return <Badge tone="muted">Stability model n/a</Badge>
  const risky = stability.label === 'distress_risk'
  return (
    <Badge tone={risky ? 'down' : 'up'} icon={risky ? ShieldAlert : ShieldCheck} className="font-semibold">
      {stability.display}
      <span className="tnum font-normal opacity-75">risk {Math.round(stability.risk_probability * 100)}%</span>
    </Badge>
  )
}
