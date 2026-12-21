const COL = { low: '#2E9E6B', moderate: '#E08A00', high: '#C0392B' }
export const lvlColor = (l) => COL[l]
export const lvl = (s) => (s < 33 ? 'low' : s < 66 ? 'moderate' : 'high')

// invert: for scores where high is good (reliability)
export function Gauge({ score, invert = false, label }) {
  const a = Math.PI * (1 - score / 100), cx = 110, cy = 100, r = 80
  const pt = (t) => [cx + r * Math.cos(Math.PI * (1 - t)), cy - r * Math.sin(Math.PI * (1 - t))]
  const cols = invert ? [COL.high, COL.moderate, COL.low] : [COL.low, COL.moderate, COL.high]
  const arc = (t0, t1, c) => { const [x0, y0] = pt(t0), [x1, y1] = pt(t1); return <path d={`M${x0},${y0} A${r},${r} 0 0 1 ${x1},${y1}`} stroke={c} strokeWidth="16" fill="none" /> }
  return (
    <svg viewBox="0 0 220 128" className="w-full max-w-[250px]" role="img" aria-label={`${label} ${score} of 100`}>
      {arc(0, 0.33, cols[0])}{arc(0.33, 0.66, cols[1])}{arc(0.66, 1, cols[2])}
      <line x1={cx} y1={cy} x2={cx + (r - 10) * Math.cos(a)} y2={cy - (r - 10) * Math.sin(a)} stroke="#0C1030" strokeWidth="3" strokeLinecap="round" /><circle cx={cx} cy={cy} r="5" fill="#0C1030" />
      <text x={cx} y={cy + 20} textAnchor="middle" fontSize="22" fontWeight="700" fill="#0C1030">{score}</text>
    </svg>
  )
}

export function CategoryBars({ cats }) {
  return <ul className="space-y-2">{Object.entries(cats).map(([k, v]) => <li key={k} className="grid grid-cols-[150px_1fr_36px] items-center gap-3 text-sm"><span>{k}</span><span className="h-3 bg-line"><span className="block h-3" style={{ width: `${v}%`, background: COL[lvl(v)] }} /></span><span className="num text-right font-semibold">{v}</span></li>)}</ul>
}

const W = 720, P = { l: 48, r: 10, t: 10, b: 20 }
function frame(h, lo, hi, fmt) {
  const y = (v) => P.t + (1 - (v - lo) / (hi - lo)) * (h - P.t - P.b)
  return { y, grid: [0, 1, 2, 3, 4].map((k) => lo + ((hi - lo) * k) / 4).map((t) => <g key={t}><line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} stroke="#0C1030" strokeOpacity="0.08" /><text x={P.l - 5} y={y(t) + 4} fontSize="10" textAnchor="end" fill="#5B6180">{fmt(t)}</text></g>) }
}
const xs = (n) => (k) => P.l + (k / Math.max(1, n - 1)) * (W - P.l - P.r)
const labels = (d, h) => [0, Math.floor((d.length - 1) / 2), d.length - 1].map((k) => <text key={k} x={xs(d.length)(k)} y={h - 5} fontSize="10" fill="#5B6180" textAnchor={k === 0 ? 'start' : k === d.length - 1 ? 'end' : 'middle'}>{d[k]}</text>)
const line = (vals, x, y) => vals.map((v, i) => (v == null ? null : `${x(i).toFixed(1)},${y(v).toFixed(1)}`)).filter(Boolean).map((p, i) => (i ? 'L' : 'M') + p).join(' ')

export function Drawdown({ s }) {
  const h = 190, f = frame(h, Math.min(...s.drawdown) * 1.1 - 0.001, 0, (v) => (v * 100).toFixed(0) + '%'), x = xs(s.dates.length)
  return <svg viewBox={`0 0 ${W} ${h}`} className="w-full" role="img" aria-label="Drawdown from peak">{f.grid}<path d={line(s.drawdown, x, f.y) + ` L${x(s.dates.length - 1)},${f.y(0)} L${x(0)},${f.y(0)} Z`} fill="#C0392B" fillOpacity="0.2" /><path d={line(s.drawdown, x, f.y)} fill="none" stroke="#C0392B" strokeWidth="1.5" />{labels(s.dates, h)}</svg>
}

export function RollVol({ s }) {
  const v = s.roll_vol.filter((q) => q != null), h = 170, f = frame(h, 0, Math.max(...v) * 1.1, (q) => (q * 100).toFixed(0) + '%'), x = xs(s.dates.length)
  return <svg viewBox={`0 0 ${W} ${h}`} className="w-full" role="img" aria-label="Rolling volatility">{f.grid}<path d={line(s.roll_vol, x, f.y)} fill="none" stroke="#8E44AD" strokeWidth="1.6" />{labels(s.dates, h)}</svg>
}

export function Relative({ rel, name }) {
  const all = [...rel.stock, ...rel.bench], h = 200, f = frame(h, Math.min(...all) * 0.97, Math.max(...all) * 1.03, (q) => q.toFixed(2)), x = xs(rel.dates.length)
  return <div><div className="mb-1 flex gap-5 text-sm"><span className="flex items-center gap-2"><i className="inline-block h-0.5 w-5 bg-cobalt" />Stock</span><span className="flex items-center gap-2"><i className="inline-block h-0.5 w-5 bg-mute" />{name}</span></div>
    <svg viewBox={`0 0 ${W} ${h}`} className="w-full" role="img" aria-label="Growth of 1 versus the index">{f.grid}<path d={line(rel.bench, x, f.y)} fill="none" stroke="#8A90B0" strokeWidth="1.5" /><path d={line(rel.stock, x, f.y)} fill="none" stroke="#2430D6" strokeWidth="1.8" />{labels(rel.dates, h)}</svg></div>
}

export function Histogram({ h: hist }) {
  const H = 170, max = Math.max(...hist.counts), n = hist.counts.length, lo = hist.edges[0], hi = hist.edges[n]
  const X = (v) => P.l + ((v - lo) / (hi - lo)) * (W - P.l - P.r), Y = (c) => P.t + (1 - c / max) * (H - P.t - P.b)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Distribution of daily returns">
      {hist.counts.map((c, i) => <rect key={i} x={X(hist.edges[i]) + 1} width={Math.max(1, X(hist.edges[i + 1]) - X(hist.edges[i]) - 2)} y={Y(c)} height={Y(0) - Y(c)} fill={hist.edges[i + 1] <= hist.var95 ? '#C0392B' : '#2430D6'} fillOpacity="0.7" />)}
      <line x1={X(hist.var95)} x2={X(hist.var95)} y1={P.t} y2={H - P.b} stroke="#C0392B" strokeDasharray="4 3" /><text x={X(hist.var95) + 4} y={P.t + 10} fontSize="10" fill="#C0392B">95% VaR {hist.var95}%</text>
      {[lo, 0, hi].map((v, k) => <text key={k} x={X(v)} y={H - 5} fontSize="10" textAnchor="middle" fill="#5B6180">{v.toFixed(1)}%</text>)}
    </svg>
  )
}

// Fan of simulated price paths: 5-95% and 25-75% bands with the median
export function Fan({ fan }) {
  const h = 230, all = [...fan.p5, ...fan.p95], f = frame(h, Math.min(...all) * 0.97, Math.max(...all) * 1.03, (q) => q.toFixed(0)), x = xs(fan.days.length)
  const band = (lo, hi) => line(hi, x, f.y) + ' ' + [...lo].map((v, i) => `L${x(lo.length - 1 - i).toFixed(1)},${f.y(lo[lo.length - 1 - i]).toFixed(1)}`).join(' ') + ' Z'
  return (
    <svg viewBox={`0 0 ${W} ${h}`} className="w-full" role="img" aria-label="Simulated price range over three months">
      {f.grid}<path d={band(fan.p5, fan.p95)} fill="#2430D6" fillOpacity="0.10" /><path d={band(fan.p25, fan.p75)} fill="#2430D6" fillOpacity="0.20" />
      <line x1={x(0)} x2={x(fan.days.length - 1)} y1={f.y(fan.price)} y2={f.y(fan.price)} stroke="#8A90B0" strokeDasharray="4 3" /><path d={line(fan.p50, x, f.y)} fill="none" stroke="#2430D6" strokeWidth="2" />
      {[0, Math.floor((fan.days.length - 1) / 2), fan.days.length - 1].map((k) => <text key={k} x={x(k)} y={h - 5} fontSize="10" textAnchor={k === 0 ? 'start' : k === fan.days.length - 1 ? 'end' : 'middle'} fill="#5B6180">day {fan.days[k]}</text>)}
    </svg>
  )
}
