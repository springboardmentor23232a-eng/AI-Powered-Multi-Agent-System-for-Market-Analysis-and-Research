import { Card } from './ui'
import { Badge as SharedBadge } from './Badge'
import ChartBlock from './ChartBlock'
import { LabelMark, Term } from './Experience'
import Plot from './Plot'
import { C, axis, baseLayout } from './plotly'
import { VOL_1Y, ddWindow, disagreementText, label, num, pct } from '../format'

// Risk analysis (Module 6). Used by the research page and the stock page.
// Fact = retrieved data, Calculated = computed by code from it, Automated interpretation = rule-based levels and explanations.
// Scenarios are historical ranges, not forecasts. Nothing here is investment advice.

// Tones of the shared Badge: green good / low, amber warning, red high, grey unavailable
const LEVEL = { Low: 'up', Moderate: 'warn', Elevated: 'warn', High: 'down', 'Very high': 'down', Medium: 'warn', Unavailable: 'muted' }
// For reliability, "High" is good, so its colours are reversed
const RELIABILITY = { High: 'up', Medium: 'warn', Low: 'down' }
const SEVERITY = { high: 'down', medium: 'warn', low: 'up' }
const STATUS = {
  flagged: 'text-rose-300',
  ok: 'text-emerald-300',
  not_checked: 'text-beige-500',
  not_applicable: 'text-beige-500',
}
const STATUS_TEXT = { flagged: 'Flagged', ok: 'OK', not_checked: 'Not checked', not_applicable: 'Not applicable' }

export function Badge({ children, cls, size = 'sm' }) {
  return <SharedBadge tone={cls} size={size} className="font-semibold capitalize">{children}</SharedBadge>
}

const TAGS = { Fact: 'neutral', Calculated: 'accent', 'Automated interpretation': 'muted' }
const TAG_TITLE = {
  Fact: 'Retrieved from the data provider',
  Calculated: 'Computed by code from retrieved data',
  'Automated interpretation': 'A level or explanation produced by fixed rules',
}
// Fact / Calculated / Automated interpretation: a dot in the Simple view, a chip in the Detailed view
function Tag({ kind }) {
  return TAGS[kind] && TAG_TITLE[kind] ? <LabelMark kind={kind} /> : null
}

function Tile({ title, children, sub, tag }) {
  return (
    <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2.5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] uppercase tracking-wide text-beige-500">{title}</p>
        {tag && <Tag kind={tag} />}
      </div>
      <div className="mt-1 text-lg font-semibold text-beige-50">{children}</div>
      {sub && <p className="mt-0.5 text-xs text-beige-400">{sub}</p>}
    </div>
  )
}

const dayFmt = (iso) => iso || '—'
const money = (v, cur) => (v == null ? '—' : `${num(v)} ${cur || ''}`.trim())
const signed = (v) => (v == null ? '—' : `${v > 0 ? '+' : ''}${(v * 100).toFixed(1)}%`)

// ---------- charts (shared theme, with "What this means" / exact values under each) ----------
function Chart({ data, layout, height = 280, label: aria }) {
  return <Plot data={data} layout={layout} height={height} label={aria} filename={aria} />
}

function VolatilityChart({ vol }) {
  const r = vol.rolling
  const bench = vol.benchmark
  const data = [
    { x: r.dates, y: r.stock.map((v) => (v == null ? null : v * 100)), type: 'scatter', mode: 'lines', name: 'This stock', line: { color: C.stock, width: 1.8 } },
  ]
  if (bench.status === 'available' && r.benchmark.some((v) => v != null)) {
    data.push({
      x: r.dates, y: r.benchmark.map((v) => (v == null ? null : v * 100)), type: 'scatter', mode: 'lines',
      name: bench.name, line: { color: C.ema12, width: 1.4, dash: 'dot' },
    })
  }
  const layout = baseLayout({
    xaxis: axis({ type: 'date' }),
    yaxis: axis({ ticksuffix: '%', title: { text: `${r.window_days}-day volatility, annualised`, font: { color: C.axis } } }),
  })
  const last = r.stock.filter((x) => x != null).at(-1)
  const lastB = r.benchmark.filter((x) => x != null).at(-1)
  return (
    <ChartBlock title={null} label="calculated"
      means={last == null ? null : `Lately the price has been swinging about ${(last * 100).toFixed(0)}% a year${lastB != null ? `, versus ${(lastB * 100).toFixed(0)}% for ${bench.name}` : ''}. When the lime line is higher, the stock is bumpier than the market.`}
      values={[['Latest 20-day', last == null ? 'n/a' : pct(last)], [bench.name || 'Index', lastB == null ? 'n/a' : pct(lastB)], ['Points', String(r.dates.length)]]}
      method={`Rolling ${r.window_days}-day standard deviation of daily log returns x sqrt(252).`}>
      <Chart data={data} layout={layout} label="Rolling volatility compared with the market index" />
    </ChartBlock>
  )
}

function DrawdownChart({ dd }) {
  const u = dd.underwater
  const data = [
    { x: u.dates, y: u.drawdown.map((v) => v * 100), type: 'scatter', mode: 'lines', name: 'Below its previous high', fill: 'tozeroy',
      line: { color: C.down, width: 1.2 }, fillcolor: 'rgba(244, 63, 94, 0.22)' },
  ]
  const w = dd.worst
  if (w) {
    data.push({
      x: [w.peak_date, w.trough_date], y: [0, w.depth * 100], type: 'scatter', mode: 'markers+text', name: 'Worst drawdown',
      text: ['Peak', `Trough ${pct(w.depth)}`], textposition: ['top right', 'bottom right'], textfont: { color: C.text, size: 11 },
      marker: { color: C.stock, size: 9, line: { color: '#000', width: 1 } },
    })
    if (w.recovered && w.recovery_date) {
      data.push({ x: [w.recovery_date], y: [0], type: 'scatter', mode: 'markers+text', name: 'Recovered', text: ['Recovered'], textposition: 'top left',
        textfont: { color: C.text, size: 11 }, marker: { color: C.up, size: 9, symbol: 'diamond' } })
    }
  }
  const layout = baseLayout({
    xaxis: axis({ type: 'date' }),
    yaxis: axis({ ticksuffix: '%', title: { text: 'Below the highest price so far', font: { color: C.axis } } }),
  })
  return (
    <ChartBlock title={null} label="calculated"
      means={`The red area shows how far the price was below its highest point so far. The deepest dip was ${pct(dd.max_drawdown)}${w ? `, from ${w.peak_date} to ${w.trough_date}${w.recovered ? '' : ', and it has not yet climbed back'}` : ''}.`}
      values={[[`Max drawdown (${ddWindow(dd)})`, pct(dd.max_drawdown)], ['Now vs 1-year high', pct(dd.current_drawdown_from_1y_high)], ['Days', String(u.dates.length)]]}
      method="Drawdown = close / highest close so far - 1, every trading day.">
      <Chart data={data} layout={layout} label="Underwater chart: how far the price was below its previous high" />
    </ChartBlock>
  )
}

// ---------- parts ----------
function Headline({ risk }) {
  const v = risk.volatility
  const b = v.benchmark
  const dd = risk.drawdown
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Tile title="Risk level" tag="Automated interpretation" sub={`${risk.overall_risk.total_points} of ${risk.overall_risk.max_points} risk points`}>
        <Badge size="lg" cls={LEVEL[risk.overall_risk.level]}>{risk.overall_risk.level}</Badge>
      </Tile>
      <Tile title="Research reliability" tag="Automated interpretation" sub={`${risk.reliability.penalty} penalty point${risk.reliability.penalty === 1 ? '' : 's'}`}>
        <Badge size="lg" cls={RELIABILITY[risk.reliability.level]}>{risk.reliability.level}</Badge>
      </Tile>
      <Tile
        title={b.status === 'available' ? `Volatility vs ${b.name} (${VOL_1Y})` : `Volatility (${VOL_1Y})`}
        tag="Calculated"
        sub={`${pct(v.vol_1y)} a year · ${v.level}${b.status === 'available' ? '' : ' · no index data'}`}
      >
        {b.status === 'available' && b.vol_ratio != null ? `${b.vol_ratio.toFixed(2)}x as volatile` : pct(v.vol_1y)}
      </Tile>
      <Tile
        title={`Max drawdown (${ddWindow(dd)})`}
        tag="Calculated"
        sub={dd.worst ? `${dayFmt(dd.worst.peak_date)} → ${dayFmt(dd.worst.trough_date)}${dd.worst.recovered ? '' : ' · not yet recovered'}` : 'No fall of 2% or more'}
      >
        {pct(dd.max_drawdown)}
      </Tile>
    </div>
  )
}

function Disagreements({ conflicts, detailed, supervisorChecks = 0 }) {
  const list = detailed ? conflicts.conflicts : conflicts.conflicts.slice(0, 3)
  if (!conflicts.conflicts.length) {
    return (
      <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
        <p className="font-semibold">
          {conflicts.all_agree ? 'All agents point the same way' : 'No disagreement found'} <Tag kind="Automated interpretation" />
        </p>
        <p className="mt-1 text-emerald-100/80">{supervisorChecks ? `${disagreementText(0, supervisorChecks)}; see the Supervisor timeline.` : conflicts.summary}</p>
      </div>
    )
  }
  return (
    <div id="risk-conflicts" className="scroll-mt-20 rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-3">
      <p className="flex flex-wrap items-center gap-2 text-sm font-semibold text-amber-100">
        {disagreementText(conflicts.conflicts.length, supervisorChecks)} <Tag kind="Automated interpretation" />
      </p>
      <p className="mt-1 text-xs text-amber-100/70">The disagreement is shown, not averaged away. It is a prompt to look closer, not a verdict.</p>
      <ul className="mt-3 space-y-3">
        {list.map((c) => (
          <li key={c.id} className="rounded-md border border-amber-500/20 bg-ink-900/60 p-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <Badge cls={SEVERITY[c.severity]}>{c.severity}</Badge>
              <span className="text-xs uppercase tracking-wide text-beige-500">{label(c.kind)}</span>
            </div>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              <p className="rounded border border-emerald-500/20 bg-emerald-500/5 p-2 text-beige-200">
                <span className="font-semibold text-emerald-300">{c.first.agent} · {c.first.stance}</span>
                <br />
                {c.first.statement}
              </p>
              {c.second ? (
                <p className="rounded border border-rose-500/20 bg-rose-500/5 p-2 text-beige-200">
                  <span className="font-semibold text-rose-300">{c.second.agent} · {c.second.stance}</span>
                  <br />
                  {c.second.statement}
                </p>
              ) : (
                <p className="rounded border border-white/10 bg-white/5 p-2 text-beige-300">{c.summary}</p>
              )}
            </div>
            <p className="mt-2 text-xs text-beige-400"><span className="font-semibold text-beige-300">Why it matters: </span>{c.why_it_matters}</p>
          </li>
        ))}
      </ul>
      {!detailed && conflicts.conflicts.length > 3 && <p className="mt-2 text-xs text-amber-200/70">+{conflicts.conflicts.length - 3} more in the detailed view.</p>}
    </div>
  )
}

function TopRisks({ risks, limit = 3 }) {
  if (!risks.length) return <p className="text-sm text-beige-400">No notable risk flags were found in the data that was retrieved.</p>
  return (
    <ul className="space-y-2">
      {risks.slice(0, limit).map((r, i) => (
        <li key={i} className="flex items-start gap-2 text-sm">
          <Badge cls={SEVERITY[r.severity]}>{r.severity}</Badge>
          <span className="text-beige-200"><span className="font-semibold">{r.title}.</span> <span className="text-beige-400">{r.detail}</span></span>
        </li>
      ))}
    </ul>
  )
}

function ScenarioCards({ sc, currency, plain }) {
  if (!sc.available) return <p className="text-sm text-beige-400">Scenario ranges unavailable: {sc.unavailable_reason}</p>
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-2">
        {sc.bands.map((b) => (
          <div key={b.horizon} className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-beige-400">{b.horizon}</p>
            {plain ? (
              <p className="mt-1 text-sm text-beige-200">
                Over any {b.horizon} in the past, this stock moved between <b>{signed(b.bear_return)}</b> and <b>{signed(b.bull_return)}</b> in 8 of 10 cases; the
                typical result was <b>{signed(b.base_return)}</b>.
              </p>
            ) : (
              <div className="mt-2 space-y-1 text-sm">
                {[['Bear · 10th percentile', b.bear_return, b.bear_price, 'text-rose-300'], ['Base · median', b.base_return, b.base_price, 'text-beige-100'], ['Bull · 90th percentile', b.bull_return, b.bull_price, 'text-emerald-300']].map(([n, r, p, c]) => (
                  <div key={n} className="flex items-baseline justify-between gap-2">
                    <span className="text-beige-400">{n}</span>
                    <span className={`font-semibold ${c}`}>{signed(r)} <span className="font-normal text-beige-400">· {money(p, currency)}</span></span>
                  </div>
                ))}
                <p className="pt-1 text-[11px] text-beige-500">{b.samples} rolling windows, {b.sample_period}</p>
              </div>
            )}
          </div>
        ))}
      </div>
      <p className="rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
        <b>Historical ranges, not forecasts.</b> {sc.note}
      </p>
    </div>
  )
}

function StressTests({ tests, currency }) {
  return (
    <ul className="space-y-2 text-sm">
      {tests.map((s) => (
        <li key={s.id} className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <span className="font-semibold text-beige-100">{s.name}</span>
            <span className={s.status === 'computed' ? 'font-semibold text-rose-300' : 'text-beige-500'}>
              {s.status === 'computed' ? `${signed(s.move)} · ${money(s.price, currency)}` : 'not computed'}
            </span>
          </div>
          <p className="mt-0.5 text-xs text-beige-400">{s.explanation}</p>
        </li>
      ))}
    </ul>
  )
}

function RiskTable({ checks, detailed }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-[11px] uppercase tracking-wide text-beige-500">
          <tr>
            <th className="py-1.5 pr-3">Check</th>
            <th className="pr-3">Result</th>
            <th className="pr-3">Value</th>
            {detailed && <th className="pr-3">Threshold</th>}
            <th className="pr-3">Severity</th>
            <th>Period</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-white/[0.05]">
          {checks.map((c) => (
            <tr key={c.id} className="align-top" title={c.explanation}>
              <td className="py-1.5 pr-3 text-beige-100">
                {c.name}
                {(c.status === 'flagged' || detailed) && <p className="max-w-md text-xs font-normal text-beige-400">{c.explanation}</p>}
              </td>
              <td className={`pr-3 font-medium ${STATUS[c.status]}`}>{STATUS_TEXT[c.status]}</td>
              <td className="pr-3 text-beige-200">{c.value_text || '—'}</td>
              {detailed && <td className="max-w-[16rem] pr-3 text-xs text-beige-400">{c.threshold}</td>}
              <td className="pr-3">{c.status === 'flagged' || c.status === 'ok' ? <Badge cls={SEVERITY[c.severity || 'low']}>{c.severity}</Badge> : <span className="text-beige-600">—</span>}</td>
              <td className="text-beige-400">{c.period || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function PointsTable({ rows, total, max, head, note }) {
  return (
    <div className="overflow-x-auto" data-points-table={head}>
      <table className="w-full text-left text-sm">
        <thead className="text-[11px] uppercase tracking-wide text-beige-500">
          <tr><th className="py-1.5 pr-3">Factor</th><th className="pr-3">{head}</th><th className="pr-3">Max</th><th>Reason</th></tr>
        </thead>
        <tbody className="divide-y divide-white/[0.05]">
          {rows.map((r) => (
            <tr key={r.factor} className="align-top">
              <td className="py-1.5 pr-3 text-beige-100">{r.factor}</td>
              <td className="pr-3 font-semibold text-beige-50">{r.points}</td>
              <td className="pr-3 text-beige-500">{r.max_points}</td>
              <td className="text-beige-300">{r.reason}</td>
            </tr>
          ))}
          <tr><td className="py-1.5 pr-3 font-semibold text-beige-100">Total</td><td className="pr-3 font-semibold text-orange-300">{total}</td><td className="pr-3 text-beige-500">{max}</td><td className="text-xs text-beige-400">{note}</td></tr>
        </tbody>
      </table>
    </div>
  )
}

function Section({ title, tags = [], children, id }) {
  return (
    <div id={id} className="scroll-mt-20">
      <h3 className="mb-2 flex flex-wrap items-center gap-2 text-sm font-semibold text-beige-100">
        {title}
        {tags.map((t) => <Tag key={t} kind={t} />)}
      </h3>
      {children}
    </div>
  )
}

function Bullets({ items, empty }) {
  if (!items.length) return <p className="text-sm text-beige-400">{empty}</p>
  return <ul className="list-disc space-y-1 pl-5 text-sm text-beige-300">{items.map((t, i) => <li key={i}>{t}</li>)}</ul>
}

// ---------- main panel ----------
// supervisorChecks: consistency checks found by the Supervisor (counted apart from the agents' disagreements)
export default function RiskPanel({ risk, detailed = false, className = '', supervisorChecks = 0 }) {
  if (!risk) return null
  const v = risk.volatility
  const b = v.benchmark
  const dd = risk.drawdown
  const cur = risk.currency
  const sec = risk.sector_risks
  const sc = risk.scenarios
  return (
    <Card title="Risk analysis" className={className} id="risk">
      <div className="space-y-6">
        {detailed && <Headline risk={risk} />}
        <Disagreements conflicts={risk.conflicts} detailed={detailed} supervisorChecks={supervisorChecks} />

        {!detailed && (
          <>
            <Section title="Top risks" tags={['Automated interpretation']}><TopRisks risks={risk.top_risks} /></Section>
            <Section title="What the past says could happen" tags={['Calculated']}><ScenarioCards sc={sc} currency={cur} plain /></Section>
            {risk.data_issues.length > 0 && (
              <p className="text-xs text-beige-400">
                {risk.data_issues.length} data issue(s) limit how far this can be trusted
                {risk.data_issues.some((i) => i.severity === 'high') ? ' (including high-severity ones)' : ''}. Switch to Detailed to see them.
              </p>
            )}
          </>
        )}

        {detailed && (
          <>
            <Section id="risk-level" title="Why this risk level" tags={['Calculated', 'Automated interpretation']}>
              <PointsTable rows={risk.overall_risk.rows} total={risk.overall_risk.total_points} max={risk.overall_risk.max_points} head="Points"
                note={risk.overall_risk.level_table.join(' · ')} />
              <p className="mb-1 mt-4 text-xs font-semibold uppercase tracking-wide text-beige-400">Why this reliability ({risk.reliability.level})</p>
              <PointsTable rows={risk.reliability.rows} total={risk.reliability.penalty} max={risk.reliability.rows.reduce((a, r) => a + r.max_points, 0)} head="Penalty"
                note={risk.reliability.level_table.join(' · ')} />
            </Section>

            <Section id="risk-volatility" title="Historical volatility" tags={['Fact', 'Calculated']}>
              <p className="mb-2 text-xs text-beige-500">Daily closes: {v.period_used}.</p>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Tile title="20-day" sub="annualised">{pct(v.vol_20d)}</Tile>
                <Tile title="60-day" sub="annualised">{pct(v.vol_60d)}</Tile>
                <Tile title={`1-year (${VOL_1Y})`} sub={`level ${v.level}`}>{pct(v.vol_1y)}</Tile>
                <Tile title="Downside deviation" sub="1 year, annualised; only falls count">{pct(v.downside_deviation_1y)}</Tile>
                <Tile title="1-day VaR 95%" sub={`5th-percentile daily return, last ${v.var_window_days} days`}>{pct(v.var_95_1d)}</Tile>
                <Tile title="Beta" sub={b.status === 'available' ? `vs ${b.name}` : 'no index data'}>{b.beta != null ? num(b.beta) : '—'}</Tile>
                <Tile title="Correlation" sub={b.status === 'available' ? `${b.aligned_days} matching days` : ''}>{b.correlation != null ? num(b.correlation) : '—'}</Tile>
                <Tile title={`${b.name || 'Index'} 1-year`} sub="annualised volatility">{pct(b.benchmark_vol_1y)}</Tile>
              </div>
              <p className="mt-2 text-xs text-beige-500">
                Level cut-offs (1-year volatility): {v.cutoffs.map((c) => (c.upper ? `${c.level} below ${(c.upper * 100).toFixed(0)}%` : `${c.level} above`)).join(' · ')}.
                {b.note && <> <b className="text-amber-200">{b.note}.</b></>}
                {b.status !== 'available' && <> Index comparison unavailable: {b.reason}.</>}
              </p>
            </Section>
          </>
        )}

        <Section title={<><Term k="volatility">Rolling volatility</Term>{b.status === 'available' ? ` vs ${b.name}` : ''}</>} tags={['Calculated']}>
          <VolatilityChart vol={v} />
        </Section>

        <Section id="risk-drawdown" title={<Term k="drawdown">Drawdown</Term>} tags={['Calculated']}>
          <p className="mb-2 text-sm text-beige-300">
            {dd.worst ? (
              <>
                Worst fall <b>{pct(dd.max_drawdown)}</b> ({ddWindow(dd)}): from the peak on <b>{dd.worst.peak_date}</b> ({money(dd.worst.peak_price, cur)}) to the trough on <b>{dd.worst.trough_date}</b> ({money(dd.worst.trough_price, cur)}),{' '}
                {dd.worst.recovered ? <>recovered on <b>{dd.worst.recovery_date}</b> ({dd.worst.days_to_recover} days after the trough).</> : <b className="text-rose-300">not yet recovered.</b>}
              </>
            ) : (
              'No fall of 2% or more from a previous high in this period.'
            )}{' '}
            Now <b>{pct(dd.current_drawdown_from_1y_high)}</b> from its 1-year high ({money(dd.high_1y_price, cur)} on {dd.high_1y_date}).
          </p>
          <DrawdownChart dd={dd} />
          {detailed && dd.top.length > 0 && (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-[11px] uppercase tracking-wide text-beige-500"><tr><th className="py-1.5 pr-3">#</th><th className="pr-3">Depth</th><th className="pr-3">Peak</th><th className="pr-3">Trough</th><th>Recovered</th></tr></thead>
                <tbody className="divide-y divide-white/[0.05]">
                  {dd.top.map((e, i) => (
                    <tr key={e.peak_date}><td className="py-1.5 pr-3 text-beige-400">{i + 1}</td><td className="pr-3 font-semibold text-rose-300">{pct(e.depth)}</td><td className="pr-3">{e.peak_date}</td><td className="pr-3">{e.trough_date}</td><td>{e.recovery_date || 'not yet recovered'}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>

        {detailed && (
          <>
            <Section id="risk-financial" title="Financial risks" tags={['Calculated']}>
              <RiskTable checks={risk.financial_risks} detailed />
              {risk.financial_not_applicable.length > 0 && (
                <p className="mt-2 text-xs text-beige-500">Some checks do not apply to this type of company; see the notes in the table.</p>
              )}
            </Section>

            <Section id="risk-sector" title={`Sector risks · ${sec.sector_label}`}>
              <p className="mb-2 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-100">{sec.label} (matched on {sec.matched_on}).</p>
              <Bullets items={sec.risks} empty="" />
            </Section>

            {risk.peer_comparison.length > 0 && (
              <Section title="Peer comparison" tags={['Calculated']}>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="text-[11px] uppercase tracking-wide text-beige-500"><tr><th className="py-1.5 pr-3">Metric</th><th className="pr-3">Company</th><th className="pr-3">Peer median</th><th className="pr-3">Peers</th><th>Flag</th></tr></thead>
                    <tbody className="divide-y divide-white/[0.05]">
                      {risk.peer_comparison.map((p) => (
                        <tr key={p.id} title={p.note}>
                          <td className="py-1.5 pr-3 text-beige-100">{p.metric}</td>
                          <td className="pr-3">{p.metric === 'Debt-to-equity' ? num(p.company_value) : pct(p.company_value)}</td>
                          <td className="pr-3">{p.metric === 'Debt-to-equity' ? num(p.peer_median) : pct(p.peer_median)}</td>
                          <td className="pr-3 text-beige-400">{p.peers_with_data}</td>
                          <td>{p.flagged ? <Badge cls={SEVERITY.medium}>above peers' risk</Badge> : <span className="text-beige-500">no</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Bullets items={risk.peer_comparison.map((p) => p.note)} empty="" />
              </Section>
            )}
          </>
        )}

        {!detailed && risk.financial_risks.some((c) => c.status === 'flagged') && (
          <Section title="Financial flags" tags={['Calculated']}>
            <RiskTable checks={risk.financial_risks.filter((c) => c.status === 'flagged')} detailed={false} />
          </Section>
        )}

        {detailed && (
          <>
            <Section id="risk-scenarios" title="Scenarios" tags={['Calculated']}><ScenarioCards sc={sc} currency={cur} /></Section>
            <Section id="risk-stress-tests" title="Stress tests" tags={['Calculated']}><StressTests tests={sc.stress_tests} currency={cur} /></Section>
            <Section title="What could change this" tags={['Automated interpretation']}>
              <Bullets items={sc.triggers} empty="No specific triggers were found in the other agents' findings." />
            </Section>
            <Section id="risk-data-issues" title="Missing or outdated information" tags={['Fact']}>
              {risk.data_issues.length === 0 ? (
                <p className="text-sm text-beige-400">No missing or outdated data was found.</p>
              ) : (
                <ul className="space-y-2">
                  {risk.data_issues.map((i) => (
                    <li key={i.id} className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-sm">
                      <div className="flex flex-wrap items-center gap-2"><Badge cls={SEVERITY[i.severity]}>{i.severity}</Badge><span className="font-semibold text-beige-100">{i.what}</span><span className="text-xs text-beige-500">{i.category}</span></div>
                      <p className="mt-1 text-beige-300">{i.detail}</p>
                      <p className="text-xs text-beige-400"><span className="font-semibold">Effect: </span>{i.effect}</p>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
            <Section title="Findings compared" tags={['Automated interpretation']}>
              <ul className="space-y-1 text-sm text-beige-300">
                {risk.conflicts.signals.map((s) => (
                  <li key={s.key}><span className="font-semibold text-beige-100">{s.agent}</span> · <span className={s.stance === 'positive' ? 'text-emerald-300' : s.stance === 'negative' ? 'text-rose-300' : 'text-beige-400'}>{s.stance}</span>: {s.statement}</li>
                ))}
              </ul>
            </Section>
          </>
        )}

        <Section title="Uncertainty and limitations">
          <Bullets items={detailed ? [...risk.uncertainty, ...risk.limitations] : risk.uncertainty.slice(0, 2).concat(risk.limitations.slice(0, 1))} empty="" />
          {!detailed && <p className="mt-1 text-xs text-beige-500">Switch to Detailed for the full list of limitations.</p>}
        </Section>

        <p className="border-t border-white/[0.05] pt-3 text-xs text-beige-500">{risk.disclaimer} Scenarios are historical ranges, not forecasts.</p>
      </div>
    </Card>
  )
}

// Compact card for the stock page
export function RiskSummaryCard({ risk, className = '' }) {
  const v = risk.volatility
  const b = v.benchmark
  const dd = risk.drawdown
  return (
    <Card title="Risk" className={className}>
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Tile title="Risk level"><Badge size="lg" cls={LEVEL[risk.overall_risk.level]}>{risk.overall_risk.level}</Badge></Tile>
          <Tile title="Research reliability"><Badge size="lg" cls={RELIABILITY[risk.reliability.level]}>{risk.reliability.level}</Badge></Tile>
          <Tile title={b.status === 'available' ? `Volatility vs ${b.name} (${VOL_1Y})` : `Volatility (${VOL_1Y})`} sub={`${pct(v.vol_1y)} a year`}>
            {b.status === 'available' && b.vol_ratio != null ? `${b.vol_ratio.toFixed(2)}x` : pct(v.vol_1y)}
          </Tile>
          <Tile title={`Max drawdown (${ddWindow(dd)})`} sub={dd.worst ? `${dd.worst.peak_date} → ${dd.worst.trough_date}` : ''}>{pct(dd.max_drawdown)}</Tile>
        </div>
        <p className="text-sm text-beige-300">
          <b className={risk.conflicts.conflicts.length ? 'text-amber-200' : 'text-emerald-300'}>
            {disagreementText(risk.conflicts.conflicts.length)}
          </b>
          {' · '}reliability reasons: {risk.reliability.reasons.filter((r) => !/^(.*): (All|No|Prices)/.test(r)).slice(0, 2).join('; ') || 'no problems found'}
        </p>
        <TopRisks risks={risk.top_risks} />
        <p className="text-xs text-beige-500">{risk.disclaimer}</p>
      </div>
    </Card>
  )
}
