import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Auth } from '../api'
import { useAuth } from '../auth'
import { Alert } from '../components/ui'
import MarketBackground from '../components/MarketBackground'

const ICONS = {
  mail: 'M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Zm1.5.5 7.5 5.5 7.5-5.5',
  lock: 'M7 11V8a5 5 0 0 1 10 0v3M6 11h12a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1Z',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 8a7 7 0 0 1 14 0',
  eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z',
  eyeOff: 'M3 3l18 18M10.6 6.1A9.7 9.7 0 0 1 12 6c6.5 0 10 6 10 6a17 17 0 0 1-3.2 3.9M6.6 7.6C3.9 9.4 2 12 2 12s3.5 7 10 7c1.5 0 2.9-.4 4.1-.9M9.9 9.9a3 3 0 0 0 4.2 4.2',
}

function Icon({ name, className = 'h-4 w-4' }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={ICONS[name]} />
    </svg>
  )
}

// Dark input with a left icon, lime focus ring and (for passwords) a show/hide toggle
function AuthField({ label, icon, error, type = 'text', ...props }) {
  const [show, setShow] = useState(false)
  const isPassword = type === 'password'
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-semibold text-white">{label}</span>
      <span className="relative block">
        <span className="pointer-events-none absolute inset-y-0 left-3.5 grid place-items-center text-white/50">
          <Icon name={icon} />
        </span>
        <input
          type={isPassword && show ? 'text' : type}
          className={`w-full rounded-xl border border-white/10 bg-white/[0.06] py-3 pl-10 text-sm text-white outline-none transition placeholder:text-white/40 focus:border-lime focus:ring-2 focus:ring-lime/30 ${isPassword ? 'pr-11' : 'pr-3'}`}
          {...props}
        />
        {isPassword && (
          <button
            type="button"
            onClick={() => setShow((v) => !v)}
            aria-label={show ? 'Hide password' : 'Show password'}
            aria-pressed={show}
            className="absolute inset-y-0 right-1.5 my-1.5 grid w-9 place-items-center rounded-lg text-white/60 transition hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-lime"
          >
            <Icon name={show ? 'eyeOff' : 'eye'} />
          </button>
        )}
      </span>
      {error && <span className="mt-1 block text-xs text-rose-400">{error}</span>}
    </label>
  )
}

function SubmitButton({ children, ...props }) {
  return (
    <button
      type="submit"
      className="glass glass-lime inline-flex w-full items-center justify-center gap-2 rounded-xl px-4 py-3 text-sm"
      {...props}
    >
      {children}
    </button>
  )
}

function AuthShell({ title, subtitle, children }) {
  return (
    <div className="relative grid min-h-screen place-items-center px-4 py-10">
      <MarketBackground />
      <div className="relative w-full max-w-md rounded-3xl border border-white/10 bg-jet-card/70 p-6 shadow-2xl shadow-black/60 backdrop-blur-xl sm:p-8">
        <div className="mb-6 text-center">
          <Link to="/" aria-label="Back to home" className="mx-auto mb-4 grid h-11 w-11 place-items-center rounded-xl text-lime focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-lime">
            <svg viewBox="0 0 24 24" className="h-9 w-9" fill="currentColor" aria-hidden>
              <rect x="3" y="13" width="4" height="8" rx="1.2" />
              <rect x="10" y="8" width="4" height="13" rx="1.2" />
              <rect x="17" y="3" width="4" height="18" rx="1.2" />
            </svg>
          </Link>
          <p className="-mt-2 mb-4 text-xl font-extrabold tracking-tight text-white">Stock<span className="text-lime">IT</span></p>
          <h1 className="text-3xl font-bold tracking-tight text-white">{title}</h1>
          <p className="mt-2 text-sm text-white/60">{subtitle}</p>
        </div>
        {children}
      </div>
    </div>
  )
}

const lime = (t) => <span className="text-lime">{t}</span>
const switchLink = 'font-medium text-lime hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-lime rounded'

export function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const justRegistered = location.state?.registered

  if (user) return <Navigate to="/" replace />

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(form.email, form.password)
      navigate(location.state?.from || '/', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell title={<>Welcome {lime('back')}</>} subtitle="Log in to access your research dashboard">
      <form onSubmit={submit} className="space-y-4">
        {justRegistered && <Alert kind="success">Registration successful. Please sign in.</Alert>}
        <Alert>{error}</Alert>
        <AuthField label="Email address" icon="mail" type="email" autoComplete="email" placeholder="you@example.com" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <AuthField label="Password" icon="lock" type="password" autoComplete="current-password" placeholder="Enter your password" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <SubmitButton disabled={busy}>
          {busy ? 'Signing in…' : <>Access Dashboard <span aria-hidden>→</span></>}
        </SubmitButton>
        <p className="text-center text-sm text-white/60">
          No account?{' '}
          <Link to="/register" className={switchLink}>
            Register
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}

export function Register() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', password: '', confirm_password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/" replace />

  const mismatch = form.confirm_password && form.password !== form.confirm_password
  const weak = form.password && (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    if (mismatch || weak) return
    setBusy(true)
    setError('')
    try {
      await Auth.register(form)
      navigate('/login', { state: { registered: true } })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell title={<>Create your {lime('account')}</>} subtitle="Save research, watchlists and preferences">
      <form onSubmit={submit} className="space-y-4">
        <Alert>{error}</Alert>
        <AuthField label="Full name" icon="user" placeholder="Your name" required autoComplete="name" value={form.full_name} onChange={set('full_name')} />
        <AuthField label="Email address" icon="mail" placeholder="you@example.com" type="email" required autoComplete="email" value={form.email} onChange={set('email')} />
        <AuthField
          label="Password"
          icon="lock"
          type="password"
          required
          autoComplete="new-password"
          value={form.password}
          onChange={set('password')}
          error={weak ? 'At least 8 characters, with a letter and a number' : ''}
        />
        <AuthField
          label="Confirm password"
          icon="lock"
          type="password"
          required
          autoComplete="new-password"
          value={form.confirm_password}
          onChange={set('confirm_password')}
          error={mismatch ? 'Passwords do not match' : ''}
        />
        <SubmitButton disabled={busy || mismatch || weak}>
          {busy ? 'Creating account…' : <>Create account <span aria-hidden>→</span></>}
        </SubmitButton>
        <p className="text-center text-sm text-white/60">
          Already registered?{' '}
          <Link to="/login" className={switchLink}>
            Sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}
