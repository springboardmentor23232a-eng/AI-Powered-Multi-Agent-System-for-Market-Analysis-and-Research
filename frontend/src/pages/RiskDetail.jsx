import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'
import { CategoryBars, Drawdown, Fan, Gauge, Histogram, Relative, RollVol, lvlColor } from '../components/RiskCharts.jsx'

const TABS = ['Summary', 'Volatility and drawdown', 'Financial and sector risks', 'Agent conflicts', 'Missing or outdated data', 'Scenarios', 'Uncertainty and limits']
const SEV = { high: '#C0392B', moderate: '#E08A00', low: '#5B6180' }
const STANCE = { positive: ['Positive', '#2E9E6B'], negative: ['Negative', '#C0392B'], neutral: ['Neutral', '#5B6180'] }
const pc = (v, d = 1) => (v == null ? 'n/a' : (v * 100).toFixed(d) + '%')
const sp = (v) => (v >= 0 ? '+' : '') + (v * 100).toFixed(1) + '%'
const Stat = ({ label, value }) => <div className="border-t border-ink pt-2"><p className="text-sm text-mute">{label}</p><p className="num mt-0.5 text-xl font-semibold">{value}</p></div>
const Tag = ({ c, children }) => <span className="mr-2 inline-block border px-2 py-0.5 text-xs font-semibold capitalize" style={{ color: c, borderColor: c }}>{children}</span>
const Prose = ({ lines }) => <div className="max-w-prose space-y-2 font-serif text-[17px] leading-[1.7]">{lines.map((x, i) => <p key={i}>{x}</p>)}</div>
const AGENT_PATH = { Fundamental: 'fundamental', Technical: 'technical', News: 'news' }

function Summary({ r }) {
  const s = r.stats
  return (
    <div>
      <div className="grid gap-8 sm:grid-cols-2">
        <div><h3 className="mb-1 text-lg font-semibold">Risk</h3><Gauge score={r.risk.score} label="Risk score" /><p className="text-xl font-semibold" style={{ color: lvlColor(r.risk.level) }}>{r.risk.verdict}</p><div className="mt-4"><CategoryBars cats={r.risk.categories} /></div></div>
        <div><h3 className="mb-1 text-lg font-semibold">Reliability of the combined research</h3><Gauge score={r.reliability.score} invert label="Reliability score" /><p className="text-xl font-semibold" style={{ color: lvlColor(r.reliability.level === 'High' ? 'low' : r.reliability.level === 'Moderate' ? 'moderate' : 'high') }}>{r.reliability.level} reliability</p>
          <ul className="mt-4 space-y-1 text-sm">{Object.entries(r.reliability.penalties).filter(([, v]) => v > 0).map(([k, v]) => <li key={k} className="flex justify-between border-b border-line py-1"><span>{k}</span><span className="num text-loss">−{v}</span></li>)}{Object.values(r.reliability.penalties).every((v) => v === 0) && <li className="text-mute">No deductions.</li>}</ul></div>
      </div>
      <h3 className="mb-2 mt-10 text-lg font-semibold">What each agent says</h3>
      <div className="grid gap-3 sm:grid-cols-3">{['Fundamental', 'Technical', 'News'].map((a) => { const st = r.stances[a]; return (
        <div key={a} className="border border-line p-3"><p className="text-sm text-mute">{a} agent</p>{st ? <p className="mt-1 font-semibold" style={{ color: STANCE[st][1] }}>{STANCE[st][0]}</p> : <p className="mt-1 font-semibold text-loss">Not available</p>}
          {r.links[a] ? <Link to={`/dashboard/${AGENT_PATH[a]}/${r.links[a]}`} className="mt-1 inline-block text-sm underline">Open analysis</Link> : <p className="mt-1 text-xs text-mute">{r.errors[a]}</p>}</div>) })}</div>
      <div className="my-8 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4"><Stat label="Volatility (1y)" value={pc(s.vol_1y, 0)} /><Stat label="Max drawdown (1y)" value={pc(s.max_dd_1y, 0)} /><Stat label="1-day VaR (95%)" value={pc(s.var95)} /><Stat label={s.beta == null ? 'Beta' : `Beta vs ${r.benchmark}`} value={s.beta == null ? 'n/a' : s.beta.toFixed(2)} /></div>
      <div className="space-y-8">{Object.entries(r.sections).map(([t, lines]) => <section key={t}><h3 className="mb-2 text-xl font-semibold tracking-tight">{t}</h3><Prose lines={lines} /></section>)}</div>
      <p className="mt-10 max-w-prose border-l-4 border-line pl-4 text-sm text-mute">{r.disclaimer}</p>
    </div>
  )
}

function Vol({ r }) {
  const s = r.stats, ser = r.series
  return (
    <div className="space-y-10">
      <div className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4"><Stat label="Volatility 1 year" value={pc(s.vol_1y, 1)} /><Stat label="Volatility 3 months" value={pc(s.vol_3m, 1)} /><Stat label="Volatility (EWMA)" value={pc(s.ewma_vol, 1)} /><Stat label="Downside volatility" value={pc(s.downside_dev, 1)} />
        <Stat label="Max drawdown (1y)" value={pc(s.max_dd_1y, 1)} /><Stat label={`Max drawdown (${s.years}y)`} value={pc(s.max_dd_all, 1)} /><Stat label="Current drawdown" value={pc(s.current_dd, 1)} /><Stat label="Sharpe ratio" value={s.sharpe == null ? 'n/a' : s.sharpe.toFixed(2)} /></div>
      <p className="max-w-prose">Worst fall over the history: peak on {s.dd_peak}, low on {s.dd_trough}, {s.dd_recovered ? `recovered on ${s.dd_recovered}` : 'not yet recovered'}. {s.vol_percentile != null && `Current 21-day volatility is higher than ${(s.vol_percentile * 100).toFixed(0)}% of past readings.`}</p>
      <section><h3 className="mb-1 text-lg font-semibold">Drawdown from the previous peak (1 year)</h3><Drawdown s={ser} /></section>
      <section><h3 className="mb-1 text-lg font-semibold">Rolling volatility (21-day, annualised)</h3><RollVol s={ser} /></section>
      <section><h3 className="mb-1 text-lg font-semibold">Distribution of daily returns</h3><p className="mb-1 text-sm text-mute">Red bars are the worst 5% of days.</p><Histogram h={ser.hist} /></section>
      {ser.rel && <section><h3 className="mb-1 text-lg font-semibold">Growth of 1 versus {r.benchmark}</h3><Relative rel={ser.rel} name={r.benchmark} /></section>}
      <section><h3 className="mb-2 text-lg font-semibold">Market risk factors</h3><ul className="divide-y divide-line border-y border-line">{r.factors.filter((f) => f.category === 'Market risk').map((f) => <li key={f.name} className="grid gap-1 py-3 sm:grid-cols-[250px_80px_1fr]"><span className="font-semibold">{f.name}</span><span className="num">{f.shown}</span><span><Tag c={lvlColor(f.level)}>{f.level} {f.score}</Tag>{f.text}</span></li>)}</ul></section>
    </div>
  )
}

function Fin({ r }) {
  return (
    <div className="space-y-10">
      <section><h3 className="mb-2 text-xl font-semibold tracking-tight">Financial risks {r.financial.latest_year && <span className="text-base font-normal text-mute">(fiscal year {r.financial.latest_year})</span>}</h3>
        {r.financial.risks.length === 0 ? <p className="text-mute">No financial risk above the moderate threshold was found{r.financial.latest_year ? '.' : ', but no statements were available to check.'}</p> : <ul className="divide-y divide-line border-y border-line">{r.financial.risks.map((x, i) => <li key={i} className="grid gap-1 py-3 sm:grid-cols-[200px_1fr]"><span><Tag c={SEV[x.severity]}>{x.severity}</Tag><b>{x.area}</b></span><span>{x.text}</span></li>)}</ul>}
        <ul className="mt-5 divide-y divide-line border-y border-line">{r.factors.filter((f) => f.category === 'Financial risk').map((f) => <li key={f.name} className="grid gap-1 py-2.5 text-sm sm:grid-cols-[200px_80px_1fr]"><span className="font-semibold">{f.name}</span><span className="num">{f.shown}</span><span><Tag c={lvlColor(f.level)}>{f.level} {f.score}</Tag>{f.text}</span></li>)}</ul></section>
      <section><h3 className="mb-2 text-xl font-semibold tracking-tight">Sector risks {r.sector.name && <span className="text-base font-normal text-mute">({r.sector.name})</span>}</h3>
        {r.sector.risks.length === 0 ? <p className="text-mute">The company's sector is not available, so sector risks could not be listed.</p> : <ul className="divide-y divide-line border-y border-line">{r.sector.risks.map((x) => <li key={x.risk} className="grid gap-1 py-3 sm:grid-cols-[240px_1fr]"><b>{x.risk}</b><span>{x.text}</span></li>)}</ul>}
        <p className="mt-2 text-sm text-mute">Sector risks are general to the industry, not measurements of this company.</p></section>
    </div>
  )
}

function Conflicts({ r }) {
  return (
    <div>
      <p className="mb-5 max-w-prose">The Risk Agent compares the Fundamental, Technical and News findings (and each agent's rules against its model) and reports disagreements instead of averaging them away.</p>
      {r.conflicts.length === 0 ? <p className="border-l-4 border-gain bg-gain/10 px-4 py-3">No contradictions were found between the agents{r.reliability.agreement ? '. They all point the same way, but they share the same price data, so this is weaker evidence than it looks.' : '.'}</p> :
        <ul className="space-y-4">{r.conflicts.map((c, i) => <li key={i} className="border-l-4 px-4 py-3" style={{ borderColor: SEV[c.severity], background: SEV[c.severity] + '14' }}>
          <p><Tag c={SEV[c.severity]}>{c.severity}</Tag><b>{c.title}</b></p><p className="mt-1 text-sm text-mute">Between: {c.agents.join(' and ')}</p><p className="mt-2 max-w-prose">{c.text}</p><p className="mt-2 max-w-prose text-sm"><b>What to check:</b> {c.check}</p></li>)}</ul>}
    </div>
  )
}

function Gaps({ r }) {
  if (!r.gaps.length) return <p className="border-l-4 border-gain bg-gain/10 px-4 py-3">No missing or outdated information was found.</p>
  return <ul className="divide-y divide-line border-y border-line">{r.gaps.map((g, i) => <li key={i} className="grid gap-1 py-3 sm:grid-cols-[210px_1fr]"><span><Tag c={SEV[g.severity]}>{g.kind}</Tag><b>{g.item}</b></span><span>{g.text}<span className="mt-1 block text-sm text-mute">Effect: {g.impact}</span></span></li>)}</ul>
}

function Scenarios({ r }) {
  return (
    <div className="space-y-8">
      <p className="max-w-prose">Alternative scenarios for the next {r.horizon_days} trading days (about 3 months), simulated 5,000 times by resampling the stock's own daily moves. The range shown is the 5th to 95th percentile. These are what-if cases, not forecasts.</p>
      <section><h3 className="mb-1 text-lg font-semibold">Base case price range</h3><p className="mb-1 text-sm text-mute">Dark band: 25th to 75th percentile. Light band: 5th to 95th. Line: median. Dotted: today's price.</p><Fan fan={r.fan} /></section>
      <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="text-mute"><tr><th className="py-2 pr-3 font-medium">Scenario</th><th className="py-2 pr-3 font-medium">Median</th><th className="py-2 pr-3 font-medium">Range (5% to 95%)</th><th className="py-2 pr-3 font-medium">Loss over 10%</th><th className="py-2 font-medium">Loss over 20%</th></tr></thead>
        <tbody className="divide-y divide-line border-y border-line">{r.scenarios.map((s) => <tr key={s.name}><td className="py-3 pr-3"><p className="font-semibold">{s.name}</p><p className="max-w-xs text-mute">{s.description}</p><p className="max-w-xs text-xs text-mute">{s.assumption}</p></td>
          <td className="num py-3 pr-3">{s.median.toFixed(2)}<br /><span className="text-mute">{sp(s.median_pct)}</span></td><td className="num py-3 pr-3">{s.low.toFixed(2)} to {s.high.toFixed(2)}<br /><span className="text-mute">{sp(s.low_pct)} to {sp(s.high_pct)}</span></td>
          <td className="num py-3 pr-3">{(s.p_loss_10 * 100).toFixed(0)}%</td><td className="num py-3">{(s.p_loss_20 * 100).toFixed(0)}%</td></tr>)}</tbody></table></div>
    </div>
  )
}

function Limits({ r }) {
  return (
    <div className="max-w-prose space-y-8">
      <section><h3 className="mb-2 text-xl font-semibold tracking-tight">Uncertainty and limitations</h3><ul className="list-disc space-y-2 pl-5">{r.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul></section>
      <section><h3 className="mb-2 text-lg font-semibold">How the scores are built</h3><p className="text-sm">{r.method}</p></section>
      <p className="border-l-4 border-line pl-4 text-sm text-mute">{r.disclaimer}</p>
    </div>
  )
}

export default function RiskDetail() {
  const { id } = useParams()
  const [a, setA] = useState(null)
  const [err, setErr] = useState('')
  const [tab, setTab] = useState(TABS[0])
  useEffect(() => { api.riskItem(id).then(setA).catch((e) => setErr(e.message)) }, [id])
  if (err) return <Page title="Risk analysis"><p className="text-loss">{err}</p><Link to="/dashboard/risk" className="btn-line mt-4 inline-block">Back</Link></Page>
  if (!a) return <Page title="Risk analysis"><p className="text-mute">Loading…</p></Page>
  const r = a.result
  const body = { Summary: Summary, 'Volatility and drawdown': Vol, 'Financial and sector risks': Fin, 'Agent conflicts': Conflicts, 'Missing or outdated data': Gaps, Scenarios: Scenarios, 'Uncertainty and limits': Limits }[tab]
  const Body = body
  return (
    <Page title={`${a.company_name} (${a.ticker})`} aside={`Prices up to ${a.as_of}`}>
      <p className="mb-4 text-sm text-mute"><Link to="/dashboard/risk" className="underline">All risk analyses</Link> · {a.market} · {a.source} · run {fmtDateTime(a.created_at)}</p>
      {r.live && <p className="mb-6 border-l-4 border-cobalt bg-cobalt/10 px-4 py-3 text-sm"><b>Live price {r.live.price.toFixed(2)} {r.live.currency || ''}</b> · {r.live.source} · fetched {fmtDateTime(r.live.fetched_at)}</p>}
      <div role="tablist" className="mb-8 flex flex-wrap gap-1 border-b border-ink">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={'px-3 py-2.5 text-sm font-semibold ' + (tab === t ? 'bg-ink text-white' : 'hover:bg-line')}>{t}{t === 'Agent conflicts' && r.conflicts.length ? ` (${r.conflicts.length})` : ''}{t === 'Missing or outdated data' && r.gaps.length ? ` (${r.gaps.length})` : ''}</button>)}</div>
      <Body r={r} />
    </Page>
  )
}
