export const fmtDate = (d) =>
  new Date(d).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })

export function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
}

export const fmtDateTime = (d) =>
  new Date(d).toLocaleString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' })

const SYMBOL = { NSE: '₹', BSE: '₹', NASDAQ: '$', NYSE: '$' }
export const money = (v, market) =>
  v == null ? '-' : (SYMBOL[market] || '') + Number(v).toLocaleString(SYMBOL[market] === '₹' ? 'en-IN' : 'en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export const whole = (v) => (v == null ? '-' : Number(v).toLocaleString('en-US'))
export const compact = (v) =>
  v == null ? '-' : Math.abs(v) >= 1e5 ? new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 }).format(v) : Number(v).toLocaleString('en-US', { maximumFractionDigits: 2 })

export const pct = (v) => (v == null ? '-' : `${(v * 100).toFixed(1)}%`)
export const ratio = (v) => (v == null ? '-' : v.toFixed(2))
export const mult = (v) => (v == null ? '-' : v.toFixed(1))
const CUR = { INR: '₹', USD: '$' }
export const currencyMoney = (v, cur) => {
  if (v == null) return '-'
  const sym = CUR[cur] ?? `${cur} `
  const a = Math.abs(v)
  const [n, s] = a >= 1e12 ? [a / 1e12, 'T'] : a >= 1e9 ? [a / 1e9, 'B'] : a >= 1e6 ? [a / 1e6, 'M'] : a >= 1e3 ? [a / 1e3, 'K'] : [a, '']
  return `${v < 0 ? '-' : ''}${sym}${n.toFixed(s ? 2 : 2)}${s}`
}
