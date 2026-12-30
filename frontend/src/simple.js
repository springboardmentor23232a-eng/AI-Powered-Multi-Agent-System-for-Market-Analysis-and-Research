// Plain-language summaries and key numbers for the Simple view, built only from values the agents computed.
// Each function returns { summary: [sentences], tiles: [{ label, value, means, tone, term }] } or null when the input is missing.
// Nothing is rounded away: percentages keep one decimal, and a missing value says "not available".
import { VOL_1Y, ddWindow, disagreementText, techWindow } from './format'

const p1 = (v) => (v == null ? 'not available' : `${(v * 100).toFixed(1)}%`)
const sp = (v) => (v == null ? 'not available' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`)
const x2 = (v) => (v == null ? 'not available' : `${v.toFixed(2)}x`)
const n2 = (v) => (v == null ? 'not available' : v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }))
const tone = (v) => (v == null ? null : v >= 0 ? 'up' : 'down')

export function technicalSimple(a, name) {
  if (!a) return null
  const t = a.trend || {}
  const l = a.latest || {}
  const rsi = l.rsi_14
  const s = []
  s.push(`Over ${a.analysis_start} to ${a.analysis_end} ${name} ${t.period_return == null ? 'has no full price change' : t.period_return >= 0 ? `rose ${p1(t.period_return)}` : `fell ${p1(-t.period_return)}`}.`)
  if (a.ml_trend) s.push(`Over the last ${a.ml_trend.window_days} trading days the trend model reads it as ${a.ml_trend.display.toLowerCase()} (${Math.round(a.ml_trend.confidence * 100)}% confidence).`)
  if (rsi != null) s.push(rsi > 70 ? `Its RSI of ${rsi.toFixed(1)} says the price rose quickly and may cool off.` : rsi < 30 ? `Its RSI of ${rsi.toFixed(1)} says the price fell quickly and may bounce.` : `Its RSI of ${rsi.toFixed(1)} is in the neutral zone: no strong rush to buy or sell.`)
  if (l.close != null && l.sma_50 != null) s.push(`The price is ${l.close >= l.sma_50 ? 'above' : 'below'} its 50-day average, which usually goes with ${l.close >= l.sma_50 ? 'an upward' : 'a weaker'} trend.`)
  return {
    summary: s.slice(0, 4),
    tiles: [
      { label: `Change (${a.period})`, value: sp(t.period_return), tone: tone(t.period_return), means: 'How much the price moved over the period you chose.' },
      { label: '20-day trend', value: a.ml_trend?.display || 'not available', means: 'What the trend model sees in the last month: rising, stable or dropping. Not a prediction.', term: 'trend' },
      { label: 'RSI', value: rsi == null ? 'not available' : rsi.toFixed(1), means: rsi == null ? 'Needs at least 14 trading days.' : rsi > 70 ? 'Above 70: rose fast, may cool off.' : rsi < 30 ? 'Below 30: fell fast, may bounce.' : 'Between 30 and 70: neutral.', term: 'rsi' },
      { label: `Swings (volatility, ${techWindow(a)})`, value: p1(t.period_volatility), means: `How much the price jumped around over the ${techWindow(a)}, as a yearly rate. Higher means a bumpier ride.`, term: 'volatility' },
      { label: `Worst fall (${techWindow(a)})`, value: p1(t.max_drawdown), tone: t.max_drawdown == null ? null : 'down', means: 'The biggest drop from a high to a low within the period you chose.', term: 'drawdown' },
    ],
  }
}

export function fundamentalSimple(m, interp) {
  if (!m) return null
  const y = m.years?.at(-1) || {}
  const v = m.valuation || {}
  const name = m.company_name || m.ticker
  const s = []
  if (y.revenue != null) s.push(`${name} had sales of ${(y.revenue / 1e9).toFixed(2)} billion ${m.currency || ''} in its latest fiscal year (${y.period_end}), ${y.revenue_growth == null ? 'with no earlier year to compare' : `${y.revenue_growth >= 0 ? 'up' : 'down'} ${p1(Math.abs(y.revenue_growth))} on the year before`}.`)
  if (y.net_margin != null) s.push(`It kept ${p1(y.net_margin)} of its sales as profit${y.roe != null ? ` and earned ${p1(y.roe)} on its owners' money (ROE)` : ''}.`)
  if (y.debt_to_equity != null) s.push(`It has borrowed ${x2(y.debt_to_equity)} its equity, ${y.debt_to_equity < 0.5 ? 'a low amount of debt' : y.debt_to_equity <= 1.5 ? 'a moderate amount of debt' : 'a lot of debt'}.`)
  if (interp?.overall_assessment) s.push(`Overall the rules rate its financials as ${interp.overall_assessment.replace('_', ' ')} (${interp.confidence} confidence).`)
  return {
    summary: s.slice(0, 4),
    tiles: [
      { label: 'Sales growth', value: sp(y.revenue_growth), tone: tone(y.revenue_growth), means: 'Change in yearly sales compared with the year before.' },
      { label: 'Net margin', value: p1(y.net_margin), means: 'Profit left from every 100 of sales.', term: 'margin' },
      { label: 'ROE', value: p1(y.roe), means: 'Profit as a share of the owners’ money. Higher is better.', term: 'roe' },
      { label: 'Debt-to-equity', value: x2(y.debt_to_equity), means: 'Borrowing compared with owners’ money. Above 1 means more debt than equity.', term: 'debt' },
      { label: 'P/E', value: v.pe_ratio == null ? 'not available' : v.pe_ratio.toFixed(1), means: v.pe_ratio == null && v.unavailable_reason ? `Not available: ${v.unavailable_reason}.` : `Years of current profit the share price pays for. Higher can mean more expensive.${v.fx_rate ? ` EPS ${v.basis.replace('Calculated - ', '')}.` : ''}`, term: 'pe' },
    ],
  }
}

export function newsSimple(news) {
  if (!news) return null
  const o = news.overall || {}
  if (!o.total) return { summary: ['No relevant headlines were found for this company in the recent news feed.'], tiles: [] }
  const s = [`Of ${o.total} recent headlines (${o.date_range}), ${o.positive} read as good news, ${o.negative} as bad news and ${o.neutral} as neutral.`]
  const ev = news.event_summaries?.[0]
  if (ev) s.push(`The most common topic was ${ev.label.toLowerCase()} (${ev.item_count} item${ev.item_count === 1 ? '' : 's'}).`)
  if (news.conflicts?.length) s.push(`${news.conflicts.length} story/stories had conflicting reports, so treat them with care.`)
  s.push('Sentiment is read automatically from headlines; it is not investment advice.')
  return {
    summary: s.slice(0, 4),
    tiles: [
      { label: 'Overall tone', value: o.label || 'not available', means: 'The balance of good and bad headlines.', term: 'sentiment' },
      { label: 'Good news', value: String(o.positive), tone: 'up', means: 'Headlines read as positive for the company.' },
      { label: 'Bad news', value: String(o.negative), tone: o.negative ? 'down' : null, means: 'Headlines read as negative for the company.' },
      { label: 'Headlines', value: String(o.total), means: `Relevant items found, ${o.date_range}.` },
    ],
  }
}

export function riskSimple(risk, supervisorChecks = 0) {
  if (!risk) return null
  const v = risk.volatility || {}
  const dd = risk.drawdown || {}
  const nConf = risk.conflicts?.conflicts?.length || 0
  const s = [`Overall the risk level is ${risk.overall_risk.level.toLowerCase()} (${risk.overall_risk.total_points} of ${risk.overall_risk.max_points} risk points).`]
  s.push(`The price swings ${v.level ? `are ${v.level.toLowerCase()}` : 'could not be measured'} (${p1(v.vol_1y)} a year, ${VOL_1Y}), and its worst fall from a peak was ${p1(dd.max_drawdown == null ? null : -dd.max_drawdown)} (${ddWindow(dd)})${dd.worst && !dd.worst.recovered ? ', which it has not yet recovered from' : ''}.`)
  s.push(`${disagreementText(nConf, supervisorChecks)}${nConf || supervisorChecks ? '; each is listed, not averaged away' : ''}.`)
  s.push(`How far to trust this research: ${risk.reliability.level.toLowerCase()}.`)
  return {
    summary: s,
    tiles: [
      { label: 'Risk level', value: risk.overall_risk.level, tone: { Low: 'up', High: 'down' }[risk.overall_risk.level] || 'warn', means: 'Adds up points for swings, falls, debt flags, sector and disagreements.' },
      { label: `Yearly swings (${VOL_1Y})`, value: p1(v.vol_1y), means: 'Volatility: how much the price moved over the last year.', term: 'volatility' },
      { label: `Worst fall (${ddWindow(dd)})`, value: p1(dd.max_drawdown), tone: 'down', means: `The biggest drop from a high to a low over the ${ddWindow(dd)} the risk check uses.`, term: 'drawdown' },
      { label: 'Trust in this research', value: risk.reliability.level, tone: { High: 'up', Medium: 'warn', Low: 'down' }[risk.reliability.level], means: 'Lower when data is missing, old, or the agents disagree.' },
    ],
  }
}

export function overviewSimple(md, name) {
  const s0 = md?.summary
  if (!s0) return null
  return {
    summary: [`${name} last closed at ${n2(s0.last_close)} ${md.currency || ''} on ${s0.last_date}, ${s0.period_return >= 0 ? 'up' : 'down'} ${p1(Math.abs(s0.period_return))} since ${s0.first_date}.`,
      `Over that time it traded between ${n2(s0.period_low)} and ${n2(s0.period_high)}.`],
    tiles: [
      { label: 'Last close', value: `${n2(s0.last_close)} ${md.currency || ''}`, means: `Price at the end of ${s0.last_date}.` },
      { label: 'Change', value: sp(s0.period_return), tone: tone(s0.period_return), means: `From ${s0.first_date} to ${s0.last_date}.` },
      { label: 'Range', value: `${n2(s0.period_low)} – ${n2(s0.period_high)}`, means: 'Lowest and highest price in the period.' },
    ],
  }
}

// Comparison: verdict-free bullets and a compact table of 5 measures (no winner, no advice)
export const COMPARE_MEASURES = [
  ['period_return', 'Price change', 'pct', 'higher = rose more'],
  ['vol_1y', 'Day-to-day swings', 'pct', 'higher = bumpier'],
  ['max_drawdown', 'Worst fall', 'pct', 'more negative = deeper fall'],
  ['net_margin', 'Profit per 100 of sales', 'pct', 'higher = more profitable'],
  ['debt_to_equity', 'Debt vs owners’ money', 'x', 'higher = more borrowing'],
]

export function comparisonSimple(cmp) {
  if (!cmp?.rows) return null
  const row = (k) => cmp.rows.find((r) => r.key === k)
  const names = Object.fromEntries((cmp.companies || []).map((c) => [c.ticker, c.ticker]))
  const pick = (k, dir) => {
    const r = row(k)
    if (!r) return null
    const vals = Object.entries(r.values || {}).filter(([, v]) => typeof v === 'number')
    if (vals.length < 2) return null
    return vals.reduce((a, b) => (dir > 0 ? (b[1] > a[1] ? b : a) : b[1] < a[1] ? b : a))
  }
  const fmtRow = (k, f) => Object.entries(row(k)?.values || {}).filter(([, v]) => typeof v === 'number').map(([t, v]) => `${names[t] || t} ${f(v)}`).join(', ')
  const bullets = []
  const up = pick('period_return', 1)
  const dn = pick('period_return', -1)
  if (up && dn && up[0] !== dn[0]) bullets.push(`Over ${cmp.period}: ${fmtRow('period_return', sp)}. ${up[1] >= 0 ? `${up[0]} rose more than ${dn[0]}` : `${up[0]} fell less than ${dn[0]}`}.`)
  const calm = pick('vol_1y', -1)
  if (calm) bullets.push(`${calm[0]} moved less day to day (${fmtRow('vol_1y', p1)} yearly swings).`)
  const debt = pick('debt_to_equity', 1)
  if (debt) bullets.push(`${debt[0]} has more debt compared with its owners’ money (${fmtRow('debt_to_equity', x2)}).`)
  const marg = pick('net_margin', 1)
  if (marg) bullets.push(`${marg[0]} keeps more of each sale as profit (${fmtRow('net_margin', p1)}).`)
  bullets.push('News tone: news is not part of a comparison request, so no tone is compared.')
  return { bullets, measures: COMPARE_MEASURES.map(([k, l, f, hint]) => ({ key: k, label: l, fmt: f, hint, values: row(k)?.values || {} })).filter((m) => Object.values(m.values).some((v) => typeof v === 'number')) }
}

export function formatMeasure(v, f) {
  if (typeof v !== 'number') return 'not available'
  return f === 'pct' ? `${(v * 100).toFixed(1)}%` : f === 'x' ? `${v.toFixed(2)}x` : v.toFixed(2)
}
