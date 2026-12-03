import { useMemo } from 'react'

// Purely decorative animated stock scene: faint grid, diagonal candlesticks that slowly
// scroll along their trend, and glowing dotted wave lines. No names or prices.
// Motion is switched off by the prefers-reduced-motion rule in index.css.

const W = 1600
const H = 900
const STEP = 36 // px between candles
const N = 16 // candles per repeating period
const PERIOD = STEP * N
const SLOPE = 0.45 // px risen per px travelled
const UP = '#4CAF50'
const DOWN = '#E0592A'

// Small deterministic generator, so the scene is identical on every render
function rng(seed) {
  let s = seed
  return () => {
    s = (s * 16807) % 2147483647
    return (s - 1) / 2147483646
  }
}

function buildCandles() {
  const r = rng(42)
  const base = Array.from({ length: N }, () => ({
    dev: (r() - 0.5) * 90,
    body: 8 + r() * 26,
    wickUp: 4 + r() * 16,
    wickDown: 4 + r() * 16,
    up: r() < 0.62,
  }))
  const count = Math.ceil((W + PERIOD) / STEP) + 1
  return Array.from({ length: count }, (_, i) => {
    const c = base[i % N]
    const x = i * STEP
    const y = 820 - SLOPE * x + c.dev
    return { x, ...c, y }
  })
}

function buildWaves(phase, baseY, lines, amp) {
  return Array.from({ length: lines }, (_, k) => {
    const pts = []
    for (let x = -100; x <= W + 100; x += 40) {
      const y = baseY + k * 9 + amp * Math.sin(x / 210 + phase + k * 0.06) + amp * 0.4 * Math.sin(x / 90 + phase * 2)
      pts.push(`${x},${y.toFixed(1)}`)
    }
    return `M${pts.join(' L')}`
  })
}

export default function MarketBackground() {
  const candles = useMemo(buildCandles, [])
  const wavesA = useMemo(() => buildWaves(0, 560, 12, 70), [])
  const wavesB = useMemo(() => buildWaves(2.2, 690, 10, 55), [])

  return (
    <div className="pointer-events-none fixed inset-0 overflow-hidden bg-jet" aria-hidden="true">
      <div
        className="absolute inset-0 opacity-[0.07]"
        style={{
          backgroundImage:
            'linear-gradient(to right, #fff 1px, transparent 1px), linear-gradient(to bottom, #fff 1px, transparent 1px)',
          backgroundSize: '56px 56px',
        }}
      />
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full">
        <g opacity="0.5">
          <g style={{ animation: 'candle-scroll 45s linear infinite', '--dx': `${-PERIOD}px`, '--dy': `${SLOPE * PERIOD}px` }}>
            {candles.map((c) => {
              const color = c.up ? UP : DOWN
              return (
                <g key={c.x} fill={color} stroke={color}>
                  <line x1={c.x} x2={c.x} y1={c.y - c.wickUp} y2={c.y + c.body + c.wickDown} strokeWidth="2" />
                  <rect x={c.x - 6} y={c.y} width="12" height={c.body} rx="2" />
                </g>
              )
            })}
          </g>
        </g>
        <g fill="none" strokeLinecap="round" strokeWidth="2.2" strokeDasharray="0.1 7" style={{ filter: 'drop-shadow(0 0 4px rgba(215,242,90,0.65))' }}>
          <g stroke="#D7F25A" opacity="0.5" className="animate-flow">
            {wavesA.map((d, i) => <path key={i} d={d} />)}
          </g>
          <g stroke="#7BC043" opacity="0.4" style={{ animation: 'flow 18s ease-in-out -6s infinite alternate reverse' }}>
            {wavesB.map((d, i) => <path key={i} d={d} />)}
          </g>
        </g>
      </svg>
      {/* Dim the scene behind the form so text stays readable */}
      <div
        className="absolute inset-0"
        style={{ background: 'radial-gradient(ellipse 55% 60% at 50% 50%, rgba(10,10,10,0.88) 0%, rgba(10,10,10,0.55) 55%, rgba(10,10,10,0.15) 100%)' }}
      />
    </div>
  )
}
