import { useState } from 'react'

const GAIN = '#2E9E6B', LOSS = '#C0392B', MUTE = '#8A90B0'
export const toneColor = (l) => (l === 'positive' ? GAIN : l === 'negative' ? LOSS : MUTE)

// Overall score on a -1..+1 scale
export function ScoreBar({ score }) {
  const x = ((score + 1) / 2) * 100
  return (
    <div>
      <div className="relative h-4 bg-gradient-to-r from-loss/70 via-line to-gain/70">
        <span className="absolute -top-1 h-6 w-1 bg-ink" style={{ left: `calc(${x}% - 2px)` }} />
      </div>
      <div className="mt-1 flex justify-between text-xs text-mute"><span>Negative −1</span><span>Neutral 0</span><span>Positive +1</span></div>
    </div>
  )
}

export function Distribution({ counts }) {
  const total = (counts.positive || 0) + (counts.neutral || 0) + (counts.negative || 0) || 1
  const parts = [['positive', GAIN], ['neutral', MUTE], ['negative', LOSS]]
  return (
    <div>
      <div className="flex h-6 w-full overflow-hidden">
        {parts.map(([k, c]) => (counts[k] ? <span key={k} title={`${k}: ${counts[k]}`} style={{ width: `${(counts[k] / total) * 100}%`, background: c }} /> : null))}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-5 text-sm">{parts.map(([k, c]) => <span key={k} className="flex items-center gap-2"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: c }} />{k} <b className="num">{counts[k] || 0}</b> <span className="text-mute">({Math.round(((counts[k] || 0) / total) * 100)}%)</span></span>)}</div>
    </div>
  )
}

// Daily average sentiment: bars up (positive) or down (negative), with the story count underneath on hover
export function Timeline({ data }) {
  const [i, setI] = useState(null)
  const W = 720, H = 190, p = { l: 34, r: 8, t: 12, b: 22 }
  const n = data.length, bw = Math.min(28, ((W - p.l - p.r) / n) * 0.7)
  const x = (k) => p.l + ((k + 0.5) / n) * (W - p.l - p.r)
  const y = (v) => p.t + (1 - (v + 1) / 2) * (H - p.t - p.b)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Daily average sentiment">
      {[-1, -0.5, 0, 0.5, 1].map((t) => <g key={t}><line x1={p.l} x2={W - p.r} y1={y(t)} y2={y(t)} stroke="#0C1030" strokeOpacity={t === 0 ? 0.5 : 0.08} /><text x={p.l - 5} y={y(t) + 4} fontSize="10" textAnchor="end" fill="#5B6180">{t}</text></g>)}
      {data.map((d, k) => <rect key={d.date} x={x(k) - bw / 2} width={bw} y={Math.min(y(d.score), y(0))} height={Math.max(1, Math.abs(y(d.score) - y(0)))} fill={d.score >= 0.15 ? GAIN : d.score <= -0.15 ? LOSS : MUTE} onMouseEnter={() => setI(k)} onMouseLeave={() => setI(null)} />)}
      {[0, Math.floor((n - 1) / 2), n - 1].filter((v, k, a) => a.indexOf(v) === k).map((k) => <text key={k} x={x(k)} y={H - 6} fontSize="10" textAnchor="middle" fill="#5B6180">{data[k].date.slice(5)}</text>)}
      {i != null && <text x={Math.min(Math.max(x(i), 110), W - 110)} y={p.t + 2} fontSize="11" fontWeight="600" textAnchor="middle" fill="#0C1030">{data[i].date}: {data[i].score >= 0 ? '+' : ''}{data[i].score.toFixed(2)} from {data[i].count} {data[i].count === 1 ? 'story' : 'stories'}</text>}
    </svg>
  )
}

export function EventBars({ rows }) {
  const max = Math.max(...rows.map((r) => r.count))
  return (
    <ul className="space-y-1.5">
      {rows.map((r) => (
        <li key={r.event} className="grid grid-cols-[180px_1fr_96px] items-center gap-3 text-sm">
          <span>{r.event}</span>
          <span className="h-3 bg-line"><span className="block h-3" style={{ width: `${(r.count / max) * 100}%`, background: toneColor(r.avg_score >= 0.15 ? 'positive' : r.avg_score <= -0.15 ? 'negative' : 'neutral') }} /></span>
          <span className="num text-mute">{r.count} · {r.avg_score >= 0 ? '+' : ''}{r.avg_score.toFixed(2)}</span>
        </li>
      ))}
    </ul>
  )
}

export function Badge({ children, color }) {
  return <span className="inline-flex items-center gap-1.5 border px-2 py-0.5 text-xs font-semibold" style={{ borderColor: color, color }}><i className="inline-block h-1.5 w-1.5 rounded-full" style={{ background: color }} />{children}</span>
}
