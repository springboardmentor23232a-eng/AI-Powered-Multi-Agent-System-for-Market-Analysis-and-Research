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
