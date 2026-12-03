import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { Auth } from '../api'
import { useAuth } from '../auth'
import { Alert, Button, Field } from '../components/ui'

function AuthShell({ title, subtitle, children }) {
  return (
    <div className="grid min-h-screen place-items-center px-4">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <span className="mx-auto mb-3 grid h-11 w-11 place-items-center rounded-xl bg-orange-500 font-bold text-ink-950">SR</span>
          <h1 className="text-2xl font-semibold text-beige-50">{title}</h1>
          <p className="mt-1 text-sm text-beige-400">{subtitle}</p>
        </div>
        <div className="rounded-xl border border-ink-700 bg-ink-900 p-6 shadow-sm">{children}</div>
      </div>
    </div>
  )
}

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
    <AuthShell title="Sign in" subtitle="Multi-Agent Stock Research Analyst">
      <form onSubmit={submit} className="space-y-4">
        {justRegistered && <Alert kind="success">Registration successful. Please sign in.</Alert>}
        <Alert>{error}</Alert>
        <Field label="Email address" type="email" autoComplete="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <Field label="Password" type="password" autoComplete="current-password" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? 'Signing in…' : 'Sign in'}
        </Button>
        <p className="text-center text-sm text-beige-400">
          No account?{' '}
          <Link to="/register" className="font-medium text-orange-400 hover:underline">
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
    <AuthShell title="Create your account" subtitle="Save research, watchlists and preferences">
      <form onSubmit={submit} className="space-y-4">
        <Alert>{error}</Alert>
        <Field label="Full name" required autoComplete="name" value={form.full_name} onChange={set('full_name')} />
        <Field label="Email address" type="email" required autoComplete="email" value={form.email} onChange={set('email')} />
        <Field
          label="Password"
          type="password"
          required
          autoComplete="new-password"
          value={form.password}
          onChange={set('password')}
          error={weak ? 'At least 8 characters, with a letter and a number' : ''}
        />
        <Field
          label="Confirm password"
          type="password"
          required
          autoComplete="new-password"
          value={form.confirm_password}
          onChange={set('confirm_password')}
          error={mismatch ? 'Passwords do not match' : ''}
        />
        <Button type="submit" disabled={busy || mismatch || weak} className="w-full">
          {busy ? 'Creating account…' : 'Create account'}
        </Button>
        <p className="text-center text-sm text-beige-400">
          Already registered?{' '}
          <Link to="/login" className="font-medium text-orange-400 hover:underline">
            Sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}
