import { useState } from 'react'
import { api, token } from './api.js'

export default function Login({ onDone }) {
  const [email, setEmail] = useState(''), [password, setPassword] = useState(''), [error, setError] = useState('')
  const submit = async (mode) => {
    try {
      const r = await api(`/api/auth/${mode}`, { method: 'POST', body: { email, password } })
      token.set(r.access_token); onDone()
    } catch (e) { setError(e.message) }
  }
  return (
    <form className="card mx-auto mt-24 flex max-w-sm flex-col gap-3" onSubmit={(e) => { e.preventDefault(); submit('login') }}>
      <h1 className="text-lg font-semibold">Multi-Agent Stock Research</h1>
      <input className="input" type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      <input className="input" type="password" placeholder="Password (min 8)" minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} required />
      {error && <p className="text-sm text-red-600">{error}</p>}
      <button className="btn">Log in</button>
      <button type="button" className="text-sm text-indigo-600" onClick={() => submit('register')}>Create account</button>
    </form>
  )
}
