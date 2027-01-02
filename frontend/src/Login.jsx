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
const TAGS = ['Fundamental Agent', 'Technical Agent', 'News & Sentiment Agent', 'Risk Agent', 'Supervisor Agent', 'Research Report']

const CSS = `
@keyframes draw { from { stroke-dashoffset: 1 } to { stroke-dashoffset: 0 } }
@keyframes rise { from { opacity: 0; transform: translateY(14px) } to { opacity: 1; transform: none } }
@keyframes slide { from { transform: translateX(0) } to { transform: translateX(-50%) } }
.trend { stroke-dasharray: 1; animation: draw 2.8s ease-out both }
.candle { animation: rise .6s ease-out both }
.card-in { animation: rise .7s ease-out both }
.tape { animation: slide 26s linear infinite }
@media (prefers-reduced-motion: reduce) { .trend, .candle, .card-in, .tape { animation: none } }
`

function Chart() {
  return (
    <svg viewBox="0 0 1020 420" preserveAspectRatio="xMidYMid meet" className="w-full" aria-hidden="true">
      {[60, 140, 220, 300, 380].map((y) => <line key={y} x1="0" x2="1020" y1={y} y2={y} stroke="#1e293b" />)}
      {CANDLES.map(([x, high, low, open, close], i) => {
        const color = close < open ? '#10b981' : '#f43f5e'
        return (
          <g key={x} className="candle" style={{ animationDelay: `${i * 45}ms` }}>
            <line x1={x} x2={x} y1={high} y2={low} stroke={color} strokeWidth="2" />
            <rect x={x - 8} y={Math.min(open, close)} width="16" height={Math.abs(open - close)} rx="2" fill={color} />
          </g>
        )
      })}
      <path d={TREND} pathLength="1" className="trend" fill="none" stroke="#38bdf8" strokeWidth="3" strokeLinejoin="round" />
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
    <div className="flex min-h-screen flex-col overflow-hidden bg-slate-950 text-white">
      <style>{CSS}</style>
      <main className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-10 px-6 py-10 lg:grid-cols-[1.4fr_1fr]">
        <section className="hidden lg:block">
          <h1 className="text-4xl font-bold leading-tight">Research stocks with a team of <span className="text-emerald-400">AI agents</span></h1>
          <p className="mt-3 max-w-xl text-slate-400">Fundamentals, price trends, news and risk, combined into one report with sources.</p>
          <div className="mt-8"><Chart /></div>
        </section>

        <form onSubmit={submit} className="card-in mx-auto w-full max-w-sm rounded-2xl border border-slate-800 bg-slate-900/70 p-7 shadow-2xl shadow-emerald-950/50">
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

          {error && <p role="alert" className="mt-3 rounded-lg bg-rose-500/10 px-3 py-2 text-sm text-rose-300">{error}</p>}

          <button disabled={busy} className="mt-6 w-full rounded-lg bg-emerald-500 py-2.5 text-sm font-semibold text-emerald-950 hover:bg-emerald-400 disabled:opacity-60">
            {busy ? 'Please wait…' : register ? 'Create account' : 'Log in'}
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
