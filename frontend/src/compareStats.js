// Compare page: every number and sentence here is computed from the daily closes the compare endpoint returned,
// or from the index beta it reports. Nothing is invented; a value that cannot be computed says why. Describes the past only.

export const TRADING_DAYS = 252
const ROLL = 20 // rolling window in trading days (about one month)

export const pctPlain = (v, d = 1) => (v == null ? 'not available' : `${(v * 100).toFixed(d)}%`)
export const pctSigned = (v, d = 1) => (v == null ? 'not available' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(d)}%`)

// Company name without the legal suffix, for sentences ("Infosys Limited" -> "Infosys")
export function shortName(s) {
  return (s.name || s.ticker).replace(/\s+(Limited|Ltd\.?|Inc\.?|Corporation|Corp\.?|Company|Co\.?|PLC|N\.V\.)$/i, '') || s.ticker
}

const joinList = (items) => (items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`)
const mean = (a) => a.reduce((p, c) => p + c, 0) / a.length
const stdev = (a) => {
  if (a.length < 2) return null
  const m = mean(a)
  return Math.sqrt(a.reduce((p, c) => p + (c - m) ** 2, 0) / (a.length - 1))
}

// [{ date, r }]: each day's change in close (simple return)
export function dailyReturns(series = []) {
  const out = []
  for (let i = 1; i < series.length; i++) {
    if (series[i - 1].close > 0) out.push({ date: series[i].date, r: series[i].close / series[i - 1].close - 1 })
  }
  return out
}

// Close relative to its highest close so far in the period (0 at a new high, negative below it)
export function drawdownSeries(series = []) {
  let peak = -Infinity
  return series.map((p) => {
    peak = Math.max(peak, p.close)
    return { date: p.date, dd: p.close / peak - 1 }
  })
}

// Annualised volatility of the last ROLL daily changes, at each day from the 20th on
export function rollingVolatility(series = []) {
  const rets = dailyReturns(series)
  const out = []
  for (let i = ROLL; i <= rets.length; i++) {
    const sd = stdev(rets.slice(i - ROLL, i).map((x) => x.r))
    if (sd != null) out.push({ date: rets[i - 1].date, v: sd * Math.sqrt(TRADING_DAYS) })
  }
  return out
}

// Daily-change statistics for one stock. Ratios are labelled Sharpe-like / Sortino-like: no risk-free rate is subtracted.
export function riskStats(s) {
  const rets = dailyReturns(s.series)
  const r = rets.map((x) => x.r)
  const best = rets.reduce((a, b) => (!a || b.r > a.r ? b : a), null)
  const worst = rets.reduce((a, b) => (!a || b.r < a.r ? b : a), null)
  const downDev = r.length > 1 ? Math.sqrt(r.reduce((p, v) => p + Math.min(v, 0) ** 2, 0) / r.length) * Math.sqrt(TRADING_DAYS) : null
  return {
    best,
    worst,
    upDays: r.length ? r.filter((v) => v > 0).length / r.length : null,
    sharpeLike: s.period_volatility && s.period_return != null ? s.period_return / s.period_volatility : null,
    sortinoLike: downDev && s.period_return != null ? s.period_return / downDev : null,
    downDev,
  }
}

// Correlation of two stocks' daily changes over the dates they share
export function correlation(a, b) {
  const rb = new Map(dailyReturns(b.series).map((x) => [x.date, x.r]))
  const pairs = dailyReturns(a.series).filter((x) => rb.has(x.date)).map((x) => [x.r, rb.get(x.date)])
  const n = pairs.length
  if (n < 5) return null
  const mx = mean(pairs.map((p) => p[0]))
  const my = mean(pairs.map((p) => p[1]))
  let sxy = 0, sxx = 0, syy = 0
  for (const [x, y] of pairs) {
    sxy += (x - mx) * (y - my)
    sxx += (x - mx) ** 2
    syy += (y - my) ** 2
  }
  return sxx && syy ? sxy / Math.sqrt(sxx * syy) : null
}

// Average correlation over every pair (null when there is only one stock or no pair can be measured)
export function averageCorrelation(stocks) {
  const vals = []
  for (let i = 0; i < stocks.length; i++) for (let j = i + 1; j < stocks.length; j++) {
    const c = correlation(stocks[i], stocks[j])
    if (c != null) vals.push(c)
  }
  return vals.length ? mean(vals) : null
}

const trendWord = (s) => s.ml_trend?.display || null

// The "In plain words" card: what happened, how much each stock swung, the trend labels and how closely they move
export function plainSummary(ok, periodLabel) {
  const lines = []
  const priced = ok.filter((s) => s.period_return != null)
  if (priced.length) {
    const parts = priced.map((s) => `${shortName(s)} ${s.period_return >= 0 ? 'rose' : 'fell'} ${pctPlain(Math.abs(s.period_return))}`)
    lines.push(`Over ${periodLabel.toLowerCase()}, ${joinList(parts)}.`)
  }
  const vols = ok.filter((s) => s.period_volatility != null)
  if (vols.length > 1) {
    const lo = Math.min(...vols.map((s) => s.period_volatility))
    const hi = Math.max(...vols.map((s) => s.period_volatility))
    if (hi <= lo * 1.15) {
      const avg = Math.round(mean(vols.map((s) => s.period_volatility)) * 100)
      lines.push(`${joinList(vols.map(shortName))} moved about the same amount day to day (about ${avg}% a year).`)
    } else {
      const big = vols.find((s) => s.period_volatility === hi)
      const small = vols.find((s) => s.period_volatility === lo)
      lines.push(`${shortName(big)} moved more day to day (${pctPlain(hi, 0)} a year) than ${shortName(small)} (${pctPlain(lo, 0)} a year).`)
    }
  } else if (vols.length === 1) {
    lines.push(`${shortName(vols[0])} moved about ${pctPlain(vols[0].period_volatility, 0)} a year day to day.`)
  }
  const labelled = ok.filter((s) => trendWord(s))
  if (labelled.length) {
    const days = labelled[0].ml_trend.window_days || 20
    const byWord = {}
    labelled.forEach((s) => { (byWord[trendWord(s)] ||= []).push(shortName(s)) })
    const words = Object.entries(byWord)
    if (words.length === 1) {
      const [word, names] = words[0]
      const subject = ok.length === 1 ? `${names[0]} is` : names.length === ok.length ? (ok.length === 2 ? 'Both are' : `All ${ok.length} are`) : `${joinList(names)} ${names.length === 1 ? 'is' : 'are'}`
      lines.push(`${subject} labelled ${word} over the last ${days} trading days.`)
    } else {
      lines.push(`Over the last ${days} trading days ${words.map(([w, n]) => `${joinList(n)} ${n.length === 1 ? 'is' : 'are'} labelled ${w}`).join('; ')}.`)
    }
  }
  const avg = averageCorrelation(ok)
  if (avg != null) {
    const both = ok.length === 2 ? 'both' : 'these together'
    const how = avg < 0 ? 'tend to move in opposite directions' : avg >= 0.7 ? 'move closely together' : avg >= 0.4 ? 'move somewhat together' : 'move mostly on their own'
    const spread = avg < 0 ? `so holding ${both} offsets some risk` : avg >= 0.7 ? `so holding ${both} spreads little risk` : avg >= 0.4 ? `so holding ${both} spreads some risk` : `so holding ${both} spreads risk more`
    lines.push(`They ${how} (correlation ${avg.toFixed(2)}), ${spread}.`)
  }
  return lines
}

// One sentence for the Simple view of the correlation matrix (it is hidden there)
export function correlationSentence(stocks) {
  const avg = averageCorrelation(stocks)
  if (avg == null) return 'Not enough shared trading days to say how closely these stocks move together.'
  return `Their daily moves are ${avg >= 0.7 ? 'closely linked' : avg >= 0.4 ? 'somewhat linked' : avg >= 0 ? 'loosely linked' : 'opposite'} (average correlation ${avg.toFixed(2)}).`
}

// "What this means" under the performance chart (Simple view)
export function performanceMeans(ok, periodLabel) {
  const priced = ok.filter((s) => s.period_return != null)
  if (priced.length < 2) return `Each line starts at 100 at the start of ${periodLabel.toLowerCase()}, so it shows the % change of each stock.`
  const top = priced.reduce((a, b) => (b.period_return > a.period_return ? b : a))
  const bot = priced.reduce((a, b) => (b.period_return < a.period_return ? b : a))
  return `Each line starts at 100. ${shortName(top)} ended at ${pctSigned(top.period_return)} and ${shortName(bot)} at ${pctSigned(bot.period_return)} over ${periodLabel.toLowerCase()}.`
}

// "What this means" under the risk vs return chart (Simple view)
export function riskReturnMeans(ok) {
  const both = ok.filter((s) => s.period_return != null && s.period_volatility != null)
  if (both.length < 2) return 'Needs two stocks with both a price change and swings to compare.'
  const top = both.reduce((a, b) => (b.period_return > a.period_return ? b : a))
  const lo = Math.min(...both.map((s) => s.period_volatility))
  const hi = Math.max(...both.map((s) => s.period_volatility))
  const who = shortName(top)
  if (hi <= lo * 1.15) {
    return `${who} earned more for about the same swings (${pctPlain(top.period_volatility, 0)} a year). Higher and further left means more gain for less swing; this describes the past, not a recommendation.`
  }
  const calm = both.find((s) => s.period_volatility === lo)
  return `${who} earned ${top.period_return >= calm.period_return ? 'more' : 'less'} with ${top.period_volatility > calm.period_volatility ? 'bigger' : 'smaller'} swings than ${shortName(calm)}. Higher and further left means more gain for less swing; this describes the past, not a recommendation.`
}
