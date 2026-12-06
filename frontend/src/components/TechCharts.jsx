import { useState } from 'react'

const W = 720
const PAD = { l: 8, r: 52, t: 10, b: 20 }

function scaleOf(vals, h, pad = 0.05) {
  const v = vals.filter((x) => x != null)
  let lo = Math.min(...v), hi = Math.max(...v)
  const sp = (hi - lo || 1) * pad
  lo -= sp; hi += sp
  return { lo, hi, y: (x) => PAD.t + (1 - (x - lo) / (hi - lo)) * (h - PAD.t - PAD.b) }
}
const path = (xs, ys, sc) => xs.map((x, i) => (ys[i] == null ? null : `${x.toFixed(1)},${sc.y(ys[i]).toFixed(1)}`)).filter(Boolean).map((p, i) => (i ? 'L' : 'M') + p).join(' ')

// Shared frame: hover crosshair, axis labels
function Frame({ dates, h, sc, children, fmt = (v) => v.toFixed(2), hoverRows }) {
  const [i, setI] = useState(null)
  const n = dates.length
  const xs = dates.map((_, k) => PAD.l + (k / (n - 1)) * (W - PAD.l - PAD.r))
  const ticks = [0, 1, 2, 3, 4].map((k) => sc.lo + ((sc.hi - sc.lo) * k) / 4)
  const dl = [0, Math.floor(n / 2), n - 1]
  function move(e) {
    const r = e.currentTarget.getBoundingClientRect()
    const f = ((e.clientX - r.left) / r.width) * W
    setI(Math.max(0, Math.min(n - 1, Math.round(((f - PAD.l) / (W - PAD.l - PAD.r)) * (n - 1)))))
  }
  return (
    <svg viewBox={`0 0 ${W} ${h}`} className="w-full" onMouseMove={move} onMouseLeave={() => setI(null)} role="img">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={PAD.l} x2={W - PAD.r} y1={sc.y(t)} y2={sc.y(t)} stroke="#0C1030" strokeOpacity="0.08" />
          <text x={W - PAD.r + 6} y={sc.y(t) + 4} fontSize="11" fill="#5B6180">{fmt(t)}</text>
        </g>
      ))}
      {dl.map((k) => <text key={k} x={xs[k]} y={h - 5} fontSize="11" fill="#5B6180" textAnchor={k === 0 ? 'start' : k === n - 1 ? 'end' : 'middle'}>{dates[k]}</text>)}
      {children(xs)}
      {i != null && (
        <g pointerEvents="none">
          <line x1={xs[i]} x2={xs[i]} y1={PAD.t} y2={h - PAD.b} stroke="#0C1030" strokeOpacity="0.4" />
          <text x={Math.min(xs[i] + 6, W - 190)} y={PAD.t + 12} fontSize="11" fontWeight="600" fill="#0C1030">{dates[i]}  {hoverRows(i)}</text>
        </g>
      )}
    </svg>
  )
}

export function Legend({ items }) {
  return <div className="mb-1 flex flex-wrap gap-x-5 gap-y-1 text-sm">{items.map(([c, l, dash]) => <span key={l} className="flex items-center gap-2"><i className="inline-block h-0.5 w-5" style={{ background: dash ? 'transparent' : c, borderTop: dash ? `2px dashed ${c}` : 0 }} />{l}</span>)}</div>
}

export function PriceChart({ c, show }) {
  const h = 300
  const keys = ['close', ...Object.keys(show).filter((k) => show[k])]
  const all = keys.flatMap((k) => c[k])
  const sc = scaleOf(all, h)
  const col = { close: '#0C1030', sma20: '#2430D6', sma50: '#E08A00', sma200: '#C0392B', ema12: '#2E9E6B', ema26: '#8E44AD', bb_up: '#8A90B0', bb_low: '#8A90B0' }
  return (
    <Frame dates={c.dates} h={h} sc={sc} hoverRows={(i) => `Close ${c.close[i]?.toFixed(2)}`}>
      {(xs) => (
        <>
          {show.bb_up && <path d={path(xs, c.bb_up, sc) + ' ' + [...xs].reverse().map((x, k) => { const j = xs.length - 1 - k; return c.bb_low[j] == null ? '' : `L${x.toFixed(1)},${sc.y(c.bb_low[j]).toFixed(1)}` }).join(' ') + ' Z'} fill="#2430D6" fillOpacity="0.06" stroke="none" />}
          {keys.map((k) => <path key={k} d={path(xs, c[k], sc)} fill="none" stroke={col[k]} strokeWidth={k === 'close' ? 2 : 1.4} strokeDasharray={k.startsWith('bb') ? '4 3' : undefined} strokeLinejoin="round" />)}
        </>
      )}
    </Frame>
  )
}

export function RsiChart({ c }) {
  const h = 150
  const sc = { lo: 0, hi: 100, y: (x) => PAD.t + (1 - x / 100) * (h - PAD.t - PAD.b) }
  return (
    <Frame dates={c.dates} h={h} sc={sc} fmt={(v) => v.toFixed(0)} hoverRows={(i) => `RSI ${c.rsi14[i]?.toFixed(1)}`}>
      {(xs) => (
        <>
          <rect x={PAD.l} width={W - PAD.l - PAD.r} y={sc.y(100)} height={sc.y(70) - sc.y(100)} fill="#C0392B" fillOpacity="0.08" />
          <rect x={PAD.l} width={W - PAD.l - PAD.r} y={sc.y(30)} height={sc.y(0) - sc.y(30)} fill="#2E9E6B" fillOpacity="0.08" />
          <path d={path(xs, c.rsi14, sc)} fill="none" stroke="#2430D6" strokeWidth="1.6" />
        </>
      )}
    </Frame>
  )
}

export function MacdChart({ c }) {
  const h = 170
  const sc = scaleOf([...c.macd, ...c.macd_signal, ...c.macd_hist], h)
  const bw = Math.max(1, ((W - PAD.l - PAD.r) / c.dates.length) * 0.7)
  return (
    <Frame dates={c.dates} h={h} sc={sc} hoverRows={(i) => `MACD ${c.macd[i]?.toFixed(2)}  signal ${c.macd_signal[i]?.toFixed(2)}`}>
      {(xs) => (
        <>
          {c.macd_hist.map((v, i) => v == null ? null : <rect key={i} x={xs[i] - bw / 2} width={bw} y={Math.min(sc.y(v), sc.y(0))} height={Math.abs(sc.y(v) - sc.y(0))} fill={v >= 0 ? '#2E9E6B' : '#C0392B'} fillOpacity="0.55" />)}
          <path d={path(xs, c.macd, sc)} fill="none" stroke="#2430D6" strokeWidth="1.5" />
          <path d={path(xs, c.macd_signal, sc)} fill="none" stroke="#E08A00" strokeWidth="1.5" />
        </>
      )}
    </Frame>
  )
}

export function VolumeChart({ c }) {
  const h = 110
  const sc = scaleOf([0, ...c.volume], h, 0.02)
  const bw = Math.max(1, ((W - PAD.l - PAD.r) / c.dates.length) * 0.7)
  return (
    <Frame dates={c.dates} h={h} sc={{ ...sc, lo: 0 }} fmt={(v) => (v >= 1e6 ? (v / 1e6).toFixed(0) + 'M' : (v / 1e3).toFixed(0) + 'K')} hoverRows={(i) => `Volume ${(c.volume[i] / 1e6).toFixed(2)}M`}>
      {(xs) => c.volume.map((v, i) => v == null ? null : <rect key={i} x={xs[i] - bw / 2} width={bw} y={sc.y(v)} height={sc.y(0) - sc.y(v)} fill={i && c.close[i] < c.close[i - 1] ? '#C0392B' : '#2E9E6B'} fillOpacity="0.6" />)}
    </Frame>
  )
}

export function VolChart({ c }) {
  const h = 130
  const sc = scaleOf(c.vol_ann20, h)
  return (
    <Frame dates={c.dates} h={h} sc={sc} fmt={(v) => (v * 100).toFixed(0) + '%'} hoverRows={(i) => `Volatility ${(c.vol_ann20[i] * 100).toFixed(0)}%`}>
      {(xs) => <path d={path(xs, c.vol_ann20, sc)} fill="none" stroke="#8E44AD" strokeWidth="1.6" />}
    </Frame>
  )
}

// Model quality visuals
export function RocChart({ roc, auc }) {
  const S = 220
  const p = roc.fpr.map((x, i) => `${i ? 'L' : 'M'}${(x * (S - 30) + 25).toFixed(1)},${((1 - roc.tpr[i]) * (S - 30) + 5).toFixed(1)}`).join(' ')
  return (
    <svg viewBox={`0 0 ${S} ${S}`} className="w-full max-w-[260px]" role="img" aria-label="ROC curve">
      <rect x="25" y="5" width={S - 30} height={S - 30} fill="none" stroke="#0C1030" strokeOpacity="0.25" />
      <line x1="25" y1={S - 25} x2={S - 5} y2="5" stroke="#8A90B0" strokeDasharray="4 3" />
      <path d={p} fill="none" stroke="#2430D6" strokeWidth="2" />
      <text x="30" y="20" fontSize="12" fontWeight="600">AUC {auc}</text>
      <text x={S / 2 + 10} y={S - 8} fontSize="10" fill="#5B6180" textAnchor="middle">False positive rate</text>
    </svg>
  )
}

export function Confusion({ m, labels }) {
  const max = Math.max(...m.flat())
  return (
    <div className="inline-grid grid-cols-[auto_1fr_1fr] gap-1 text-center text-sm">
      <span /><span className="text-mute">Pred. {labels[0]}</span><span className="text-mute">Pred. {labels[1]}</span>
      {m.map((row, i) => [<span key={'l' + i} className="self-center pr-2 text-right text-mute">Actual {labels[i]}</span>, ...row.map((v, j) => <span key={i + '-' + j} className="num px-4 py-3 font-semibold" style={{ background: `rgba(36,48,214,${0.08 + 0.6 * (v / max)})`, color: v / max > 0.55 ? '#fff' : '#0C1030' }}>{v.toLocaleString()}</span>)])}
    </div>
  )
}

export function Importance({ rows }) {
  const max = Math.max(...rows.map((r) => r.importance))
  return (
    <ul className="space-y-1.5">
      {rows.map((r) => (
        <li key={r.feature} className="grid grid-cols-[190px_1fr_48px] items-center gap-3 text-sm">
          <span>{r.label}</span>
          <span className="h-3 bg-line"><span className="block h-3 bg-cobalt" style={{ width: `${(r.importance / max) * 100}%` }} /></span>
          <span className="num text-mute">{(r.importance * 100).toFixed(1)}%</span>
        </li>
      ))}
    </ul>
  )
}
