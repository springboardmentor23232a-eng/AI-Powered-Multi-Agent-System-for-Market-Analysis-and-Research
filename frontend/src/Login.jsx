import { useState } from 'react'
import { api, token } from './api.js'

// Decorative candlesticks (not real market data): [x, high, low, open, close]
const CANDLES = Array.from({ length: 34 }, (_, i) => {
  const mid = 330 - i * 6.5 + Math.sin(i * 1.1) * 34
  const up = Math.sin(i * 2.3) > -0.45
  const body = 16 + Math.abs(Math.cos(i * 1.7)) * 30
  const top = mid - body / 2, bottom = mid + body / 2
  return [i * 30 + 14, top - 16, bottom + 18, up ? bottom : top, up ? top : bottom]
})
const TREND = CANDLES.map(([x, , , o, c], i) => `${i ? 'L' : 'M'}${x} ${(o + c) / 2}`).join(' ')
const LAST = CANDLES[CANDLES.length - 1]
const END = [LAST[0], (LAST[3] + LAST[4]) / 2]
const TAGS = ['Fundamental Agent', 'Technical Agent', 'News & Sentiment Agent', 'Risk Agent', 'Supervisor Agent', 'Research Report']

const CSS = `
@keyframes draw { from { stroke-dashoffset: 1 } to { stroke-dashoffset: 0 } }
@keyframes rise { from { opacity: 0; transform: translateY(14px) } to { opacity: 1; transform: none } }
@keyframes grow { from { opacity: 0; transform: scaleY(0) } to { opacity: 1; transform: scaleY(1) } }
@keyframes breathe { 0%,100% { transform: scaleY(1) } 50% { transform: scaleY(1.18) } }
@keyframes drift { 0%,100% { transform: translate(0,0) scale(1) } 50% { transform: translate(60px,-40px) scale(1.2) } }
@keyframes ping2 { 0% { r: 6; opacity: .9 } 100% { r: 22; opacity: 0 } }
@keyframes run { to { stroke-dashoffset: -1 } }
@keyframes shine { 0%,60% { transform: translateX(-160%) skewX(-20deg) } 100% { transform: translateX(460%) skewX(-20deg) } }
@keyframes shake { 0%,100% { transform: translateX(0) } 20%,60% { transform: translateX(-8px) } 40%,80% { transform: translateX(8px) } }
@keyframes slide { from { transform: translateX(0) } to { transform: translateX(-50%) } }
.trend { stroke-dasharray: 1; animation: draw 2.8s ease-out both }
.candle { transform-box: fill-box; transform-origin: center bottom; animation: grow .6s cubic-bezier(.2,1.4,.4,1) both }
.breathe { transform-box: fill-box; transform-origin: center; animation: breathe 2.6s ease-in-out infinite }
.glow { position: absolute; border-radius: 9999px; filter: blur(90px); opacity: .22; animation: drift 12s ease-in-out infinite; pointer-events: none }
.ping2 { animation: ping2 1.6s ease-out infinite }
.run { stroke-dasharray: .06 .94; animation: run 3.5s 2.8s linear infinite; opacity: 0 ; animation-name: run, fade; animation-duration: 3.5s, .4s; animation-delay: 2.8s, 2.8s; animation-iteration-count: infinite, 1; animation-fill-mode: none, forwards }
@keyframes fade { to { opacity: 1 } }
.in { animation: rise .8s ease-out both }
.shine { position: absolute; inset: 0 auto 0 0; width: 25%; background: rgba(255,255,255,.35); animation: shine 3.2s ease-in-out infinite }
.shake { animation: shake .45s }
.card-in { animation: rise .7s ease-out both }
.tape { animation: slide 26s linear infinite }
@media (prefers-reduced-motion: reduce) { .trend, .candle, .card-in, .tape, .breathe, .glow, .ping2, .run, .in, .shine, .shake { animation: none } }
`

function Chart() {
  return (
    <svg viewBox="0 0 1020 420" preserveAspectRatio="xMidYMid meet" className="w-full" aria-hidden="true">
      {[60, 140, 220, 300, 380].map((y) => <line key={y} x1="0" x2="1020" y1={y} y2={y} stroke="#1e293b" />)}
      {CANDLES.map(([x, high, low, open, close], i) => {
        const color = close < open ? '#10b981' : '#f43f5e'
        return (
          <g key={x} className="candle" style={{ animationDelay: `${i * 45}ms` }}>
            <g className="breathe" style={{ animationDelay: `${-i * 0.23}s` }}>
            <line x1={x} x2={x} y1={high} y2={low} stroke={color} strokeWidth="2" />
            <rect x={x - 8} y={Math.min(open, close)} width="16" height={Math.abs(open - close)} rx="2" fill={color} />
            </g>
          </g>
        )
      })}
      <path d={TREND} pathLength="1" className="trend" fill="none" stroke="#38bdf8" strokeWidth="3" strokeLinejoin="round" />
      <path d={TREND} pathLength="1" className="run" fill="none" stroke="#fff" strokeWidth="4" strokeLinecap="round" />
      <g className="in" style={{ animationDelay: '2.6s' }}>
        <circle cx={END[0]} cy={END[1]} r="6" fill="#38bdf8" className="ping2" />
        <circle cx={END[0]} cy={END[1]} r="6" fill="#38bdf8" />
      </g>
    </svg>
  )
}

export default function Login({ onDone }) {
  const [email, setEmail] = useState(''), [password, setPassword] = useState(''), [error, setError] = useState('')
  const [mode, setMode] = useState('login'), [show, setShow] = useState(false), [busy, setBusy] = useState(false)
  const register = mode === 'register'

  const submit = async (e) => {
    e.preventDefault(); setError(''); setBusy(true)
    try {
      const r = await api(`/api/auth/${mode}`, { method: 'POST', body: { email, password } })
      token.set(r.access_token); onDone()
    } catch (err) { setError(err.message); setBusy(false) }
  }

  const field = 'w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2.5 text-sm text-white placeholder-slate-500 outline-none focus:border-emerald-400 focus:ring-2 focus:ring-emerald-400/30'

  return (
    <div className="relative isolate flex min-h-screen flex-col overflow-hidden bg-slate-950 text-white">
      <style>{CSS}</style>
      <div aria-hidden="true" className="glow -z-10 h-96 w-96 bg-emerald-500" style={{ top: '-6rem', left: '-4rem' }} />
      <div aria-hidden="true" className="glow -z-10 h-96 w-96 bg-sky-500" style={{ bottom: '-8rem', right: '-4rem', animationDelay: '-6s' }} />
      <main className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-10 px-6 py-10 lg:grid-cols-[1.4fr_1fr]">
        <section className="hidden lg:block">
          <h1 className="in text-4xl font-bold leading-tight">Research stocks with a team of <span className="text-emerald-400">AI agents</span></h1>
          <p className="in mt-3 max-w-xl text-slate-400" style={{ animationDelay: '.25s' }}>Fundamentals, price trends, news and risk, combined into one report with sources.</p>
          <div className="mt-8"><Chart /></div>
        </section>

        <form onSubmit={submit} className="card-in backdrop-blur mx-auto w-full max-w-sm rounded-2xl border border-slate-800 bg-slate-900/70 p-7 shadow-2xl shadow-emerald-950/50">
          <div className="mb-6 flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500">
              <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="#022c22" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 17l6-6 4 4 8-8M15 7h6v6" /></svg>
            </span>
            <div>
              <p className="font-semibold">Multi-Agent Stock Research</p>
              <p className="text-xs text-slate-400">NSE · BSE · US markets</p>
            </div>
          </div>

          <div className="mb-5 grid grid-cols-2 rounded-lg bg-slate-950 p-1 text-sm">
            {[['login', 'Log in'], ['register', 'Create account']].map(([m, label]) => (
              <button key={m} type="button" aria-pressed={mode === m} onClick={() => { setMode(m); setError('') }}
                className={`rounded-md py-1.5 ${mode === m ? 'bg-slate-800 font-medium text-emerald-400' : 'text-slate-400'}`}>{label}</button>
            ))}
          </div>

          <label className="mb-1 block text-xs text-slate-400" htmlFor="email">Email</label>
          <input id="email" className={field} type="email" autoComplete="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} required />

          <label className="mb-1 mt-4 block text-xs text-slate-400" htmlFor="password">Password</label>
          <div className="relative">
            <input id="password" className={`${field} pr-14`} type={show ? 'text' : 'password'} autoComplete={register ? 'new-password' : 'current-password'}
              placeholder="At least 8 characters" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} required />
            <button type="button" onClick={() => setShow(!show)} className="absolute right-3 top-2.5 text-xs text-slate-400 hover:text-white">{show ? 'Hide' : 'Show'}</button>
          </div>

          {error && <p role="alert" className="shake mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-300">{error}</p>}

          <button disabled={busy} className="relative mt-6 w-full overflow-hidden rounded-lg transition-transform hover:-translate-y-0.5 active:scale-95 bg-emerald-500 py-2.5 text-sm font-semibold text-emerald-950 hover:bg-emerald-400 disabled:opacity-60">
            <span className="shine" aria-hidden="true" />
            <span className="relative flex items-center justify-center gap-2">
              {busy && <span className="h-4 w-4 animate-spin rounded-full border-2 border-emerald-950 border-t-transparent" />}
              {busy ? 'Please wait…' : register ? 'Create account' : 'Log in'}
            </span>
          </button>
          <p className="mt-4 text-center text-xs text-slate-500">Research support only, not investment advice.</p>
        </form>
      </main>

      <footer className="overflow-hidden border-t border-slate-800 py-3" aria-hidden="true">
        <div className="tape flex w-max text-xs uppercase tracking-widest text-slate-500">
          {[0, 1, 2, 3].map((n) => TAGS.map((t) => <span key={n + t} className="px-6"><span className="mr-2 text-emerald-400">▲</span>{t}</span>))}
        </div>
      </footer>
    </div>
  )
}
