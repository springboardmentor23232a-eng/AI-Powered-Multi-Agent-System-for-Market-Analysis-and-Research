import { useMemo } from 'react'
import ChartBlock from '../ChartBlock'
import Plot from '../Plot'
import { C, axis, chartLayout } from '../chartTheme'
import { pct } from '../../format'
import { agentInfo } from '../../agents'
import { LINE_COLORS } from '../CompareChart'

// ---------------------------------------------------------------- Module 7: Gantt of the Supervisor's steps (task_steps)
// One bar per attempt (from the step's attempt log), so a retry shows as a second bar on the same row.
const OUTCOME = { ok: C.lime, completed: C.lime, completed_with_gaps: C.warn, retry: C.warn, error: C.down, failed: C.down, unavailable: C.na }

export function SupervisorGantt({ steps, taskId }) {
  const bars = useMemo(() => {
    const out = []
    ;(steps || []).forEach((s) => {
      const name = s.subject ? `${agentInfo(s.agent).name} (${s.subject})` : s.label || agentInfo(s.agent).name
      const log = s.attempt_log || []
      if (log.length) {
        log.forEach((a, i) => {
          if (!a.started) return
          const last = i === log.length - 1
          const kind = a.outcome === 'ok' ? (last && s.status === 'completed_with_gaps' ? 'completed_with_gaps' : 'ok') : last ? (s.status === 'unavailable' ? 'unavailable' : 'failed') : 'retry'
          out.push({ row: name, start: new Date(a.started).getTime(), end: new Date(a.ended || a.started).getTime(), n: a.n || i + 1, of: log.length, kind, note: a.error ? `${a.error_type || 'error'}: ${String(a.error).slice(0, 80)}` : a.outcome })
        })
      } else if (s.started_at) {
        out.push({ row: name, start: new Date(s.started_at).getTime(), end: new Date(s.finished_at || s.started_at).getTime(), n: 1, of: 1, kind: s.status === 'failed' ? 'failed' : 'ok', note: s.status })
      }
    })
    return out
  }, [steps])
  const notRun = (steps || []).filter((s) => ['not_needed', 'skipped', 'pending'].includes(s.status) && !s.started_at)
  if (!bars.length) return <ChartBlock title="Step timeline (Gantt)" label="fact" unavailable="No step has start and finish times yet (older tasks did not record them)." />
  const t0 = Math.min(...bars.map((b) => b.start))
  const total = (Math.max(...bars.map((b) => b.end)) - t0) / 1000
  const rows = [...new Set(bars.map((b) => b.row))]
  const groups = Object.keys(OUTCOME).filter((k) => bars.some((b) => b.kind === k))
  const NAMES = { ok: 'Finished', completed: 'Finished', completed_with_gaps: 'Finished with gaps', retry: 'Attempt failed, retried', failed: 'Failed', error: 'Failed', unavailable: 'Not available' }
  const data = groups.map((k) => {
    const bs = bars.filter((b) => b.kind === k)
    return { type: 'bar', orientation: 'h', name: NAMES[k], y: bs.map((b) => b.row), base: bs.map((b) => (b.start - t0) / 1000), x: bs.map((b) => Math.max(0.05, (b.end - b.start) / 1000)),
      marker: { color: OUTCOME[k], line: { color: '#0a0a0a', width: 1 } }, text: bs.map((b) => (b.of > 1 ? `#${b.n}` : '')), textposition: 'inside', insidetextanchor: 'middle', textfont: { color: '#0a0a0a', size: 10 },
      customdata: bs.map((b) => [b.n, b.of, ((b.end - b.start) / 1000).toFixed(2), ((b.start - t0) / 1000).toFixed(2), b.note]),
      hovertemplate: '<b>%{y}</b><br>attempt %{customdata[0]} of %{customdata[1]}<br>start +%{customdata[3]} s · %{customdata[2]} s<br>%{customdata[4]}<extra></extra>' }
  })
  const layout = chartLayout({ barmode: 'overlay', hovermode: 'closest', bargap: 0.35, margin: { l: 10, r: 12, t: 8, b: 36 },
    xaxis: axis({ title: { text: 'seconds since the first step started' }, rangemode: 'tozero', showspikes: false }), yaxis: axis({ type: 'category', categoryorder: 'array', categoryarray: [...rows].reverse(), automargin: true, showspikes: false }) })
  const slow = bars.reduce((a, b) => (b.end - b.start > a.end - a.start ? b : a))
  const retried = bars.filter((b) => b.of > 1)
  return (
    <ChartBlock title="Step timeline (Gantt)" label="fact"
      means={`The whole run took ${total.toFixed(1)} s; the slowest step was ${slow.row}. ${retried.length ? 'Some steps needed more than one attempt.' : 'Every step worked on its first attempt.'}`}
      values={[['Total', `${total.toFixed(2)} s`], ['Slowest', `${slow.row} ${((slow.end - slow.start) / 1000).toFixed(2)} s`], ['Attempts', String(bars.length)], ['Retried steps', String(new Set(retried.map((b) => b.row)).size)], ...(notRun.length ? [['Not run', notRun.map((s) => s.label || s.step).join(', ')]] : [])]}
      method="Start and finish of each attempt from the task's step records (task_steps.attempt_log); steps run in parallel where the plan allows. Bars of one row are that step's attempts.">
      <Plot data={data} layout={layout} height={Math.max(180, 70 + rows.length * 34)} label={`Task ${taskId} step timeline`} filename={`task_${taskId}_gantt`} />
    </ChartBlock>
  )
}

// ---------------------------------------------------------------- Module 9: risk vs return of the compared stocks
// The dates a set of compare snapshots covers (first and last point of their rebased series)
export function seriesWindow(stocks) {
  const ss = (stocks || []).filter((s) => s.series?.length)
  if (!ss.length) return null
  const first = ss.map((s) => s.series[0].date).sort()[0]
  const last = ss.map((s) => s.series.at(-1).date).sort().at(-1)
  return { first, last }
}

// Points are padded so none sits on an edge; the axes include zero for the return. Labels alternate around each
// marker so close points stay readable, and the margins leave room for them (a label outside the plot is clipped).
export function riskReturnRanges(xs, ys) {
  const pad = (lo, hi, min) => {
    const p = Math.max(min, (hi - lo) * 0.35)
    return [lo - p, hi + p]
  }
  const [x0, x1] = pad(Math.min(...xs), Math.max(...xs), 2.5)
  const [y0, y1] = pad(Math.min(0, ...ys), Math.max(0, ...ys), 2)
  return { x: [Math.max(0, x0), x1], y: [y0, y1] }
}

export function RiskReturnScatter({ stocks, period, note, means }) {
  const ok = (stocks || []).filter((s) => s.period_volatility != null && s.period_return != null)
  if (ok.length < 2) return <ChartBlock title="Risk vs return" unavailable={`Needs at least two companies with both a period return and volatility; ${ok.length} had both.`} />
  const span = (period || 'period').toLowerCase()
  const xs = ok.map((s) => s.period_volatility * 100)
  const ys = ok.map((s) => s.period_return * 100)
  const r = riskReturnRanges(xs, ys)
  const POS = ['top center', 'bottom center', 'middle right', 'middle left']
  const data = ok.map((s, i) => ({ type: 'scatter', mode: 'markers+text', name: s.ticker, x: [xs[i]], y: [ys[i]], text: [s.ticker], textposition: POS[i % POS.length], cliponaxis: false,
    textfont: { color: C.text, size: 12 }, marker: { size: 14, color: LINE_COLORS[i % LINE_COLORS.length], line: { color: '#0a0a0a', width: 1.5 } },
    hovertemplate: `<b>${s.ticker}</b><br>price change over ${span} %{y:+.1f}%<br>swings %{x:.1f}% a year<extra></extra>` }))
  const layout = chartLayout({ hovermode: 'closest', showlegend: false, margin: { l: 64, r: 64, t: 28, b: 52 },
    xaxis: axis({ title: { text: `swings: volatility over ${span} (% a year)` }, ticksuffix: '%', range: r.x, showspikes: false }),
    yaxis: axis({ title: { text: `price change over ${span} (%)` }, ticksuffix: '%', range: r.y, zeroline: true, zerolinecolor: 'rgba(255,255,255,0.25)', showspikes: false }) })
  const best = ok.reduce((a, b) => (b.period_return > a.period_return ? b : a))
  const calm = ok.reduce((a, b) => (b.period_volatility < a.period_volatility ? b : a))
  const win = seriesWindow(ok)
  return (
    <ChartBlock title="Risk vs return" label="calculated"
      means={means ?? `${win ? `From ${win.first} to ${win.last}: ` : ''}${best.ticker} had the highest price change (${pct(best.period_return)}); ${calm.ticker} moved the least day to day (${pct(calm.period_volatility)} volatility). Up and to the left is more gain for less swing; this describes the past, not a recommendation.${note ? ` ${note}` : ''}`}
      values={ok.map((s) => [s.ticker, `price change ${pct(s.period_return)} · swings ${pct(s.period_volatility)} a year`])}
      method={`x = annualised standard deviation of daily log returns over the period; y = first-to-last close change over the same period${win ? ` (${win.first} to ${win.last})` : ''}. Axes are padded around the points and include zero for the price change.${note ? ` ${note}` : ''}`}>
      <Plot data={data} layout={layout} height={320} label="Risk vs return scatter" filename="risk_vs_return" />
    </ChartBlock>
  )
}

// ---------------------------------------------------------------- Dashboard: watchlist by sector, coloured by the day's change
export function SectorHeatmap({ stocks }) {
  const ok = (stocks || []).filter((s) => s.day_change != null)
  const missing = (stocks || []).filter((s) => s.day_change == null)
  if (!(stocks || []).length) return <ChartBlock title="Watchlist by sector" unavailable="Your watchlist is empty. Add stocks to see them grouped by sector." />
  if (!ok.length) return <ChartBlock title="Watchlist by sector" unavailable={`No day change could be fetched: ${missing.map((s) => `${s.ticker} (${s.reason})`).join('; ')}.`} />
  const sectors = [...new Set(ok.map((s) => s.sector || 'Sector not given'))]
  const ids = [...sectors.map((s) => `sec:${s}`), ...ok.map((s) => `${s.market}:${s.ticker}`)]
  const labels = [...sectors, ...ok.map((s) => s.ticker)]
  const parents = [...sectors.map(() => ''), ...ok.map((s) => `sec:${s.sector || 'Sector not given'}`)]
  const values = [...sectors.map((sec) => ok.filter((s) => (s.sector || 'Sector not given') === sec).length), ...ok.map(() => 1)]
  const colors = [...sectors.map(() => 0), ...ok.map((s) => s.day_change * 100)]
  const lim = Math.max(1, ...ok.map((s) => Math.abs(s.day_change * 100)))
  const text = [...sectors.map(() => ''), ...ok.map((s) => `${s.day_change >= 0 ? '+' : ''}${(s.day_change * 100).toFixed(2)}%`)]
  const data = [{ type: 'treemap', ids, labels, parents, values, branchvalues: 'total', text, textinfo: 'label+text', textfont: { color: '#f2f2f0', size: 13 },
    marker: { colors, colorscale: [[0, C.down], [0.5, '#2a2a28'], [1, C.up]], cmin: -lim, cmax: lim, line: { color: '#0a0a0a', width: 2 } },
    customdata: [...sectors.map(() => ''), ...ok.map((s) => `${s.company_name || s.ticker} · close ${s.last_close?.toFixed(2)} ${s.currency || ''} on ${s.last_date}`)],
    hovertemplate: '<b>%{label}</b> %{text}<br>%{customdata}<extra></extra>', pathbar: { visible: false } }]
  const layout = chartLayout({ margin: { l: 4, r: 4, t: 4, b: 4 }, hovermode: 'closest' })
  const up = ok.filter((s) => s.day_change > 0).length
  return (
    <ChartBlock title="Watchlist by sector" label="calculated"
      means={`${up} of ${ok.length} saved stocks rose on their last trading day (green), ${ok.length - up} fell or were flat (red/grey). Boxes are grouped by sector.${missing.length ? ` No data for ${missing.map((s) => s.ticker).join(', ')}.` : ''}`}
      values={ok.map((s) => [s.ticker, `${s.sector || 'n/a'} · ${(s.day_change * 100).toFixed(2)}% (${s.last_date})`])}
      method="Sector from each company profile; day change = last close / previous close - 1 from validated daily prices. Every stock has the same box size.">
      <Plot data={data} layout={layout} height={260} label="Watchlist sector heatmap" filename="watchlist_sectors" />
    </ChartBlock>
  )
}

// ---------------------------------------------------------------- Module 2: data-quality scorecard of the validated prices
export function DataQualityCard({ prices, bars }) {
  const v = prices?.validation
  if (!v) return <ChartBlock title="Data-quality scorecard" label="fact" unavailable="No validation report was returned with the prices." />
  const count = (check) => v.issues.filter((i) => i.check === check).length
  const rows = bars || prices.bars || []
  let big = 0
  for (let i = 1; i < rows.length; i++) if (rows[i - 1].close > 0 && Math.abs(rows[i].close / rows[i - 1].close - 1) > 0.1) big++
  const items = [
    ['Rows checked', v.input_rows, `${v.output_rows} kept, ${v.removed_rows} removed`],
    ['Missing values', count('missing_value'), 'close / volume missing'],
    ['Duplicate dates', count('duplicate_date'), 'same day twice'],
    ['Gaps', count('gap'), 'more than 7 days without a price'],
    ['Inconsistent bars', count('inconsistent_bar') + count('non_positive_price') + count('negative_volume'), 'high < low, price ≤ 0, ...'],
    ['Flagged moves', big, 'daily moves over ±10% (kept, worth a look)'],
  ]
  const cov = v.coverage_ratio
  const maxIssue = Math.max(1, ...items.slice(1).map((i) => i[1]))
  const problems = items.slice(1).reduce((a, i) => a + i[1], 0)
  return (
    <ChartBlock title="Data-quality scorecard" label="fact"
      means={problems === 0 ? `All ${v.input_rows} daily rows passed the checks and they cover ${cov == null ? 'an unknown share' : pct(cov, 0)} of the requested period, so the charts rest on complete data.` : `${problems} item(s) were flagged in ${v.input_rows} rows; ${v.removed_rows} row(s) were removed before any calculation. Coverage of the requested period: ${cov == null ? 'n/a' : pct(cov, 0)}.`}
      values={[...items.map(([k, n]) => [k, String(n)]), ['Coverage', cov == null ? 'n/a' : pct(cov, 1)], ['Range', `${v.first_date} to ${v.last_date}`]]}
      method="Checks run by the market data validation on every fetch (missing values, duplicate dates, ordering, inconsistent bars, gaps over 7 days, coverage of the requested span). Flagged moves are counted here from the kept closes.">
      <div className="space-y-2">
        <div>
          <div className="flex justify-between text-xs"><span className="text-beige-300">Coverage of the requested period</span><span className="tnum font-semibold text-beige-50">{cov == null ? 'n/a' : pct(cov, 0)}</span></div>
          <div className="mt-1 h-2 rounded-full bg-white/[0.05]"><div className="h-2 rounded-full bg-orange-500" style={{ width: `${Math.min(100, (cov || 0) * 100)}%` }} /></div>
        </div>
        <ul className="grid gap-1.5 sm:grid-cols-2">
          {items.map(([k, n, hint], i) => (
            <li key={k} className="rounded-lg bg-white/[0.02] px-2.5 py-1.5 ring-1 ring-white/[0.05]" title={hint}>
              <div className="flex justify-between text-xs"><span className="text-beige-300">{k}</span><span className={`tnum font-semibold ${i === 0 ? 'text-beige-50' : n ? 'text-amber-200' : 'text-emerald-300'}`}>{n}</span></div>
              {i > 0 && <div className="mt-1 h-1 rounded-full bg-white/[0.05]"><div className={`h-1 rounded-full ${n ? 'bg-amber-300' : 'bg-emerald-400/60'}`} style={{ width: n ? `${Math.max(6, (n / maxIssue) * 100)}%` : '100%' }} /></div>}
            </li>
          ))}
        </ul>
      </div>
    </ChartBlock>
  )
}
