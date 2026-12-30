export const pct = (v, digits = 1) => (v == null ? '—' : `${(v * 100).toFixed(digits)}%`)
export const mult = (v) => (v == null ? '—' : `${v.toFixed(2)}x`)
export const num = (v, digits = 2) =>
  v == null ? '—' : v.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })

export function big(v) {
  if (v == null) return '—'
  const a = Math.abs(v)
  const sign = v < 0 ? '-' : ''
  if (a >= 1e12) return `${sign}${(a / 1e12).toFixed(2)}T`
  if (a >= 1e9) return `${sign}${(a / 1e9).toFixed(2)}B`
  if (a >= 1e6) return `${sign}${(a / 1e6).toFixed(2)}M`
  return `${sign}${a.toLocaleString(undefined, { maximumFractionDigits: 0 })}`
}

export const dateTime = (iso) => (iso ? new Date(iso).toLocaleString() : '—')
export const dateOnly = (iso) => (iso ? new Date(iso).toLocaleDateString() : '—')
export const label = (s) => (s ? s.replace(/_/g, ' ') : '')

export function timeAgo(iso) {
  if (!iso) return ''
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  if (s < 7 * 86400) return `${Math.floor(s / 86400)} d ago`
  return new Date(iso).toLocaleDateString()
}

// One wording for the disagreement count everywhere (same rule as the backend's disagreement_text):
// "6 disagreements between agents + 1 Supervisor check"
export function disagreementText(agents, supervisor = 0) {
  const n = (k, w) => `${k} ${w}${k === 1 ? '' : 's'}`
  let s = agents ? `${n(agents, 'disagreement')} between agents` : 'No disagreements between agents'
  if (supervisor) s += ` + ${n(supervisor, 'Supervisor check')}`
  return s
}

// The window a figure was measured over, so a 6-month technical drawdown is never confused with a 5-year risk one
export const techWindow = (a) => (a?.period ? `${a.period} window` : 'analysis window')
export const VOL_1Y = '1 year'
export function ddWindow(dd) {
  if (dd?.window_label) return dd.window_label
  const d = dd?.underwater?.dates || [] // results stored before window_label existed
  if (!d.length) return 'full history'
  const years = (new Date(d.at(-1)) - new Date(d[0])) / (365.25 * 864e5)
  return years >= 0.95 ? `${Math.round(years)}-year history` : `${Math.max(1, Math.round(years * 12))}-month history`
}

// P/E and P/B: the number, or "not available" with the reason (e.g. no exchange rate for a cross-listed share)
export const valuationNote = (v) => v?.basis || (v?.unavailable_reason ? `not available: ${v.unavailable_reason}` : '')
