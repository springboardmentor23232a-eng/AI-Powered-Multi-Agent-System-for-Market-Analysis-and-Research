import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

// Adds the "in" class once the element scrolls into view (CSS handles the transition).
function Reveal({ as: Tag = 'div', delay = 0, className = '', children, ...rest }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (typeof IntersectionObserver === 'undefined') {
      el.classList.add('in')
      return
    }
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          el.classList.add('in')
          io.disconnect()
        }
      },
      { threshold: 0.12 },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [])
  return (
    <Tag ref={ref} className={`reveal ${className}`} style={{ '--reveal-delay': `${delay}ms` }} {...rest}>
      {children}
    </Tag>
  )
}

// Counts up from 0 when scrolled into view. Screen readers get the final value straight away.
function CountUp({ to, decimals = 0, suffix = '', duration = 1800 }) {
  const ref = useRef(null)
  const [val, setVal] = useState(0)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || typeof IntersectionObserver === 'undefined') {
      setVal(to)
      return
    }
    let raf = 0
    const io = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return
        io.disconnect()
        const start = performance.now()
        const tick = (now) => {
          const t = Math.min((now - start) / duration, 1)
          setVal(to * (1 - Math.pow(1 - t, 3)))
          if (t < 1) raf = requestAnimationFrame(tick)
        }
        raf = requestAnimationFrame(tick)
      },
      { threshold: 0.4 },
    )
    io.observe(el)
    return () => {
      io.disconnect()
      cancelAnimationFrame(raf)
    }
  }, [to, duration])
  const final = `${to.toFixed(decimals)}${suffix}`
  return (
    <span ref={ref}>
      <span className="sr-only">{final}</span>
      <span aria-hidden className="tabular-nums">{val.toFixed(decimals)}{suffix}</span>
    </span>
  )
}

const focus = 'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-jet'

function Logo() {
  return (
    <Link to="/" className={`flex items-center gap-2 rounded-full ${focus}`}>
      <span className="grid h-8 w-8 place-items-center rounded-full bg-lime" aria-hidden>
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="#0A0A0A">
          <rect x="3" y="13" width="4" height="8" rx="1" />
          <rect x="10" y="8" width="4" height="13" rx="1" />
          <rect x="17" y="3" width="4" height="18" rx="1" />
        </svg>
      </span>
      <span className="leading-tight">
        <span className="block text-base font-bold tracking-tight text-jet">StockIT</span>
        <span className="hidden text-[10px] uppercase tracking-wider text-mute sm:block">Multi-Agent Stock Research</span>
      </span>
    </Link>
  )
}

function Navbar() {
  const link = `rounded-full px-3 py-1.5 text-sm text-mute transition hover:text-jet ${focus}`
  return (
    <header className="sticky top-0 z-30 border-b border-black/5 bg-white/80 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
        <Logo />
        <nav className="hidden items-center gap-1 md:flex" aria-label="Sections">
          <a href="#features" className={link}>Features</a>
          <a href="#how" className={link}>How it works</a>
          <a href="#models" className={link}>Models</a>
        </nav>
        <div className="flex items-center gap-2">
          <Link to="/login" className="glass glass-outline rounded-full px-4 py-2 text-sm font-medium">
            Sign in
          </Link>
          <Link to="/register" className="glass glass-jet rounded-full px-4 py-2 text-sm">
            Get started
          </Link>
        </div>
      </div>
    </header>
  )
}

const BADGE = {
  Rising: 'bg-up/15 text-[#2e7d32]',
  Stable: 'bg-amber-400/20 text-amber-800',
  Dropping: 'bg-down/15 text-[#b8421a]',
}

// Decorative mock of the comparison page. Generic labels and shapes only, no real data.
function MockCompare() {
  const rows = [
    { name: 'Stock A', label: 'Rising', color: '#4CAF50', d: 'M0 46 L20 42 L40 44 L60 34 L80 30 L100 20 L120 12' },
    { name: 'Stock B', label: 'Stable', color: '#D9A400', d: 'M0 32 L20 34 L40 31 L60 33 L80 31 L100 32 L120 31' },
    { name: 'Stock C', label: 'Dropping', color: '#E0592A', d: 'M0 14 L20 18 L40 22 L60 21 L80 32 L100 40 L120 48' },
  ]
  return (
    <div className="w-full max-w-[19rem] rounded-3xl bg-white p-4 shadow-2xl shadow-black/15" aria-hidden>
      <p className="text-xs font-semibold text-jet">Compare stocks</p>
      <p className="text-[10px] text-mute">Each line starts at 100</p>
      <svg viewBox="0 0 120 60" className="mt-2 h-24 w-full" preserveAspectRatio="none">
        {[15, 30, 45].map((y) => (
          <line key={y} x1="0" x2="120" y1={y} y2={y} stroke="#0A0A0A" strokeOpacity="0.07" />
        ))}
        {rows.map((r) => (
          <path key={r.name} d={r.d} fill="none" stroke={r.color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      <ul className="mt-2 space-y-1.5">
        {rows.map((r) => (
          <li key={r.name} className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-2 text-jet">
              <span className="h-2 w-2 rounded-full" style={{ background: r.color }} />
              {r.name}
            </span>
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${BADGE[r.label]}`}>{r.label}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

// [x, wick top, wick bottom, body top, body bottom, up?]
const CANDLES = [
  [10, 52, 78, 58, 72, 0], [24, 46, 74, 50, 68, 1], [38, 50, 70, 54, 64, 0], [52, 40, 66, 44, 60, 1],
  [66, 34, 60, 38, 54, 1], [80, 38, 62, 42, 58, 0], [94, 26, 54, 30, 48, 1], [108, 18, 46, 22, 40, 1],
  [122, 22, 44, 26, 38, 0], [136, 10, 36, 14, 30, 1],
]

function MockCandles() {
  return (
    <div className="w-full max-w-[16rem] rounded-3xl bg-jet-card p-4 text-white shadow-2xl shadow-black/30" aria-hidden>
      <div className="flex items-center justify-between">
        <p className="text-xs font-semibold">Stock A</p>
        <span className="rounded-full bg-lime px-2 py-0.5 text-[10px] font-semibold text-jet">Rising</span>
      </div>
      <svg viewBox="0 0 146 90" className="mt-2 h-24 w-full">
        {CANDLES.map(([x, wt, wb, bt, bb, up]) => (
          <g key={x} fill={up ? '#4CAF50' : '#E0592A'} stroke={up ? '#4CAF50' : '#E0592A'}>
            <line x1={x} x2={x} y1={wt} y2={wb} strokeWidth="1.5" />
            <rect x={x - 4} y={bt} width="8" height={bb - bt} rx="1.5" />
          </g>
        ))}
      </svg>
      <p className="mt-1 text-[10px] text-white/50">Trend model · last 20 trading days</p>
    </div>
  )
}

function Doodle() {
  return (
    <svg viewBox="0 0 220 160" className="pointer-events-none absolute -bottom-6 left-[58%] hidden h-24 w-40 text-jet lg:block" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M10 118 C 50 150, 150 140, 196 48" />
      <path d="M196 48 L 176 60 M196 48 L 203 72" />
    </svg>
  )
}

function Hero() {
  return (
    <section className="mx-auto max-w-6xl px-4 pt-6 sm:pt-8">
      <div className="relative overflow-hidden rounded-[2rem] bg-lime px-6 py-10 sm:px-12 sm:py-16 lg:rounded-[2.5rem]">
        <div className="grid items-center gap-10 lg:grid-cols-[1.1fr_1fr]">
          <div className="relative">
            <h1 className="text-6xl font-extrabold leading-none tracking-tighter text-jet sm:text-8xl">StockIT</h1>
            <p className="mt-4 text-2xl font-bold leading-tight tracking-tight text-jet sm:text-4xl">
              Research stocks with a team of AI agents <span aria-hidden>✦</span>
            </p>
            <p className="mt-5 max-w-md text-base text-jet/80 sm:text-lg">
              Market data, financial health and technical trends in one place, every number backed by a source.
            </p>
            <Link to="/register" className="glass glass-jet mt-8 inline-flex items-center gap-2 rounded-full px-7 py-3.5 text-sm">
              Get started <span aria-hidden>→</span>
            </Link>
            <Doodle />
          </div>
          <div className="relative flex min-h-[19rem] items-center justify-center sm:min-h-[22rem]">
            <div className="animate-float sm:-translate-x-10">
              <MockCompare />
            </div>
            <div className="animate-float-slow absolute -bottom-4 right-0 hidden sm:block lg:right-[-1rem]">
              <MockCandles />
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

const AGENTS = [
  { name: 'Market Data', text: 'Prices, company profiles and data-quality checks.', state: 'Active' },
  { name: 'Fundamental Analysis', text: 'Financial ratios plus a bankruptcy-risk model.', state: 'Active', highlight: true },
  { name: 'Technical Analysis', text: 'RSI, MACD, moving averages and a trend model.', state: 'Active' },
  { name: 'News & Sentiment', text: 'Yahoo Finance headlines and press releases, tagged by event and tone, with links and dates.', state: 'Active' },
  { name: 'Risk', text: 'Volatility, drawdown, scenarios and a check for agents that disagree.', state: 'Active', highlight: true },
  { name: 'Supervisor', text: 'Understands your request, plans the steps, assigns them to the agents, validates each result, retries temporary failures and writes the report only when the required analyses are done.', state: 'Active' },
]

const FLOW = ['Your request', 'Plan', 'Agents', 'Validate / retry', 'Report']

function HowItWorks() {
  return (
    <section id="how" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:py-28">
      <Reveal>
        <h2 className="text-3xl font-bold tracking-tight text-jet sm:text-5xl">How it works</h2>
        <p className="mt-3 max-w-xl text-mute">Each agent owns one part of the analysis. Together they write the report.</p>
      </Reveal>
      <div className="mt-6 flex flex-wrap items-center gap-2 text-sm font-semibold text-jet">
        {FLOW.map((f, i) => (
          <span key={f} className="flex items-center gap-2">
            <span className="rounded-full bg-lime px-4 py-1.5">{f}</span>
            {i < FLOW.length - 1 && <span className="text-jet/40">→</span>}
          </span>
        ))}
      </div>
      <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {AGENTS.map((a, i) => {
          const soon = a.state === 'Coming soon'
          return (
            <Reveal
              key={a.name}
              delay={i * 80}
              className={`rounded-[1.75rem] p-6 sm:p-7 ${a.highlight ? 'bg-lime text-jet' : soon ? 'border border-dashed border-black/15 bg-white text-jet/60' : 'bg-paper text-jet'}`}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-jet/50">0{i + 1}</span>
                <span className={`rounded-full px-3 py-1 text-xs font-semibold ${a.highlight ? 'bg-jet text-white' : soon ? 'bg-black/5 text-mute' : 'bg-jet text-lime'}`}>
                  {a.state}
                </span>
              </div>
              <h3 className="mt-8 text-xl font-semibold">{a.name}</h3>
              <p className={`mt-2 text-sm ${a.highlight ? 'text-jet/80' : 'text-mute'}`}>{a.text}</p>
            </Reveal>
          )
        })}
      </div>
    </section>
  )
}

const STATS = [
  { to: 94.3, decimals: 1, suffix: '%', label: 'Trend model', text: 'Test accuracy on prices it never saw during training.' },
  { to: 96, decimals: 1, suffix: '%', label: 'Financial-stability model', text: 'Test accuracy at flagging weak balance sheets.' },
  { to: 345, label: 'Automated tests', text: 'Backend checks run on every change.' },
  { to: 100, suffix: '%', label: 'Sourced numbers', text: 'Every figure in a report links back to its source.' },
]

function Validated() {
  return (
    <section id="models" className="scroll-mt-16 bg-jet py-20 text-white sm:py-28">
      <div className="mx-auto max-w-6xl px-4">
        <Reveal>
          <p className="text-sm font-semibold text-lime">Models</p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight sm:text-5xl">Built on validated data</h2>
          <p className="mt-3 max-w-xl text-white/60">Models are scored on held-out data, and the numbers you see are traceable.</p>
        </Reveal>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STATS.map((s, i) => (
            <Reveal key={s.label} delay={i * 80} className="rounded-[1.75rem] bg-jet-card p-6 ring-1 ring-white/10">
              <p className="text-4xl font-bold tracking-tight text-lime sm:text-5xl"><CountUp to={s.to} decimals={s.decimals} suffix={s.suffix} /></p>
              <p className="mt-4 text-sm font-semibold text-white">{s.label}</p>
              <p className="mt-1 text-sm text-white/60">{s.text}</p>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  )
}

const dot = { Rising: 'bg-up', Stable: 'bg-amber-400', Dropping: 'bg-down' }

function CompareDemo() {
  const rows = [
    { name: 'Stock A', label: 'Rising', color: '#4CAF50', d: 'M0 70 L30 62 L60 66 L90 48 L120 40 L150 26 L180 18 L210 8', delay: 0.1 },
    { name: 'Stock B', label: 'Stable', color: '#D9A400', d: 'M0 44 L30 46 L60 42 L90 45 L120 43 L150 45 L180 44 L210 45', delay: 0.5 },
    { name: 'Stock C', label: 'Dropping', color: '#E0592A', d: 'M0 20 L30 26 L60 34 L90 32 L120 48 L150 58 L180 66 L210 78', delay: 0.9 },
  ]
  return (
    <div className="rounded-2xl bg-white p-4 shadow-lg shadow-black/10" aria-hidden>
      <svg viewBox="0 0 210 86" className="h-auto w-full overflow-visible">
        {[22, 44, 66].map((y) => <line key={y} x1="0" x2="210" y1={y} y2={y} stroke="#0A0A0A" strokeOpacity="0.07" />)}
        {rows.map((r) => (
          <path key={r.name} d={r.d} pathLength="1" className="draw" style={{ '--d': `${r.delay}s` }} fill="none" stroke={r.color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
        ))}
      </svg>
      <div className="mt-3 flex flex-wrap gap-2">
        {rows.map((r) => (
          <span key={r.name} className={`pop inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${BADGE[r.label]}`} style={{ '--d': `${r.delay + 1.2}s` }}>
            <span className={`h-1.5 w-1.5 animate-pulse rounded-full ${dot[r.label]}`} />
            {r.name} · {r.label}
          </span>
        ))}
      </div>
    </div>
  )
}

function SimilarDemo() {
  // Peers sit around the centre stock; lines draw out, then the peers pop in with a match bar.
  const peers = [
    { x: 16, y: 20, pct: 92 },
    { x: 84, y: 20, pct: 86 },
    { x: 16, y: 80, pct: 79 },
    { x: 84, y: 80, pct: 71 },
  ]
  return (
    <div className="relative h-52 rounded-2xl bg-white p-4 shadow-lg shadow-black/10" aria-hidden>
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 h-full w-full">
        {peers.map((p, i) => (
          <line key={i} x1="50" y1="50" x2={p.x} y2={p.y} pathLength="1" className="draw" style={{ '--d': `${0.2 + i * 0.2}s` }} stroke="#0A0A0A" strokeOpacity="0.25" strokeWidth="1.2" strokeDasharray="0" vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      <div className="pop absolute left-1/2 top-1/2 grid h-16 w-16 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-lime text-xs font-bold text-jet shadow-lg ring-4 ring-lime/40" style={{ '--d': '0s' }}>
        Stock A
      </div>
      {peers.map((p, i) => (
        <div key={i} className="bob absolute -translate-x-1/2 -translate-y-1/2" style={{ left: `${p.x}%`, top: `${p.y}%`, animationDelay: `${i * 0.7}s` }}>
          <div className="pop w-[4.6rem] rounded-xl bg-paper px-2 py-1.5 text-center shadow" style={{ '--d': `${0.9 + i * 0.2}s` }}>
            <p className="text-[10px] font-semibold text-jet">Peer {i + 1}</p>
            <div className="mt-1 h-1 overflow-hidden rounded-full bg-black/10">
              <div className="bar h-full rounded-full bg-jet" style={{ width: `${p.pct}%`, '--d': `${1.2 + i * 0.2}s` }} />
            </div>
            <p className="mt-0.5 text-[9px] text-mute">{p.pct}% similar</p>
          </div>
        </div>
      ))}
    </div>
  )
}

function ReportDemo() {
  const lines = [92, 100, 78, 96, 60]
  return (
    <div className="rounded-2xl bg-white p-4 shadow-lg shadow-black/10" aria-hidden>
      <div className="flex items-center justify-between">
        <p className="text-xs font-semibold text-jet">Research report</p>
        <span className="pop rounded-full bg-up/15 px-2 py-0.5 text-[10px] font-semibold text-[#2e7d32]" style={{ '--d': '0.2s' }}>Completed</span>
      </div>
      <div className="mt-3 space-y-2">
        {lines.map((w, i) => (
          <div key={i} className="h-2 overflow-hidden rounded-full bg-black/5" style={{ width: `${w}%` }}>
            <div className="bar h-full rounded-full bg-black/20" style={{ '--d': `${0.3 + i * 0.25}s` }} />
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {['[1] Price data', '[2] Financials', '[3] Model output'].map((t, i) => (
          <span key={t} className="pop rounded-full border border-black/10 bg-paper px-2.5 py-1 text-[10px] font-medium text-jet" style={{ '--d': `${1.6 + i * 0.25}s` }}>{t}</span>
        ))}
        <span className="pop ml-auto inline-flex items-center gap-1 rounded-full bg-lime px-3 py-1 text-[10px] font-semibold text-jet" style={{ '--d': '2.5s' }}>
          Download <span className="nudge" aria-hidden>↓</span>
        </span>
      </div>
    </div>
  )
}

function ViewDemo() {
  const [detailed, setDetailed] = useState(false)
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const t = setInterval(() => setDetailed((d) => !d), 3200)
    return () => clearInterval(t)
  }, [])
  const seg = (on) => `relative z-10 rounded-full px-4 py-1 text-xs font-semibold transition-colors duration-300 ${on ? 'text-jet' : 'text-white/60'}`
  return (
    <div className="rounded-2xl bg-black/40 p-4 ring-1 ring-white/10" aria-hidden>
      <div className="relative inline-flex rounded-full bg-white/10 p-1">
        <span className={`absolute bottom-1 top-1 w-[calc(50%-4px)] rounded-full bg-lime transition-transform duration-300 ${detailed ? 'translate-x-full' : 'translate-x-0'}`} />
        <span className={seg(!detailed)}>Simple</span>
        <span className={seg(detailed)}>Detailed</span>
      </div>
      <div key={String(detailed)} className="fade-in mt-4 min-h-[7.5rem]">
        {detailed ? (
          <div className="space-y-2.5">
            {[['RSI', 62], ['MACD', 74], ['Volatility', 38], ['Debt / equity', 46]].map(([k, w], i) => (
              <div key={k} className="flex items-center gap-3 text-xs">
                <span className="w-24 text-white/70">{k}</span>
                <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/10">
                  <div className="grow-now h-full rounded-full bg-lime" style={{ width: `${w}%`, animationDelay: `${i * 0.12}s` }} />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="flex items-center gap-4">
            <span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-up/20 text-2xl text-up">↗</span>
            <div>
              <p className="text-lg font-semibold text-white">Rising</p>
              <p className="text-xs text-white/60">The price has been going up over the last month.</p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

const FEATURES = [
  { title: 'Multi-stock comparison', text: 'Put up to several stocks on one chart and see at a glance which are rising, stable or dropping.', tone: 'lime', demo: <CompareDemo /> },
  { title: 'Similar companies', text: 'Open any stock and get suggestions for peers worth comparing it with.', tone: 'paper', demo: <SimilarDemo /> },
  { title: 'Research reports with sources', text: 'Agents write a report you can download, and every number points back to where it came from.', tone: 'paper', demo: <ReportDemo /> },
  { title: 'Simple or detailed view', text: 'Plain-language explanations for new traders, full indicators and ratios for professionals.', tone: 'dark', demo: <ViewDemo /> },
]
const TONES = {
  lime: 'bg-lime text-jet',
  paper: 'bg-paper text-jet',
  dark: 'bg-jet-card text-white',
}

function Features() {
  return (
    <section id="features" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:py-28">
      <Reveal>
        <h2 className="text-3xl font-bold tracking-tight text-jet sm:text-5xl">Everything you need to research a stock</h2>
      </Reveal>
      <div className="mt-10 grid gap-4 md:grid-cols-2">
        {FEATURES.map((f, i) => (
          <Reveal key={f.title} delay={(i % 2) * 100} className={`demo flex flex-col rounded-[2rem] p-7 sm:p-9 ${TONES[f.tone]}`}>
            <h3 className="text-2xl font-semibold tracking-tight">{f.title}</h3>
            <p className={`mt-2 max-w-sm text-sm ${f.tone === 'dark' ? 'text-white/70' : 'text-jet/70'}`}>{f.text}</p>
            <div className="mt-6 flex-1">{f.demo}</div>
          </Reveal>
        ))}
      </div>
    </section>
  )
}

const STACK = ['React', 'FastAPI', 'PostgreSQL', 'LangGraph', 'scikit-learn', 'Yahoo Finance data']

function BuiltWith() {
  return (
    <section className="mx-auto max-w-6xl px-4 pb-20">
      <Reveal className="text-center">
        <p className="text-sm font-semibold uppercase tracking-widest text-mute">Built with</p>
        <ul className="mt-5 flex flex-wrap justify-center gap-2.5">
          {STACK.map((t) => (
            <li key={t} className="rounded-full border border-black/10 bg-white px-4 py-2 text-sm font-medium text-jet">{t}</li>
          ))}
        </ul>
        <Link to="/register" className="glass glass-lime mt-10 inline-flex items-center gap-2 rounded-full px-7 py-3.5 text-sm">
          Create your free account <span aria-hidden>→</span>
        </Link>
      </Reveal>
    </section>
  )
}

function Footer() {
  return (
    <footer className="border-t border-black/5 bg-paper">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 py-8 text-sm text-mute sm:flex-row">
        <Logo />
        <p>For research and education. Not investment advice.</p>
      </div>
    </footer>
  )
}

export default function Landing() {
  return (
    <div className="min-h-screen bg-white text-jet" style={{ colorScheme: 'light' }}>
      <Navbar />
      <main>
        <Hero />
        <HowItWorks />
        <Validated />
        <Features />
        <BuiltWith />
      </main>
      <Footer />
    </div>
  )
}
