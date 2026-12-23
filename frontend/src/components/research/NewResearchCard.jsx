import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApiErrorHandler } from '../../auth/useApiErrorHandler'
import { Alert, Button, Card, fieldBaseClass } from '../ui'

const EXAMPLES = ['Analyse Infosys over 6 months', 'Apple for the last 2 years', 'Reliance on NSE, only risk and news']

export default function NewResearchCard() {
  const { token } = useAuth()
  const handleError = useApiErrorHandler()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function start(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const task = await api.startResearch(token, { query: query.trim() })
      navigate(`/research/${task.task_id}`)
    } catch (err) {
      setError(handleError(err))
      setBusy(false)
    }
  }

  return (
    <Card title="New research" description="Say what you want in your own words. The Supervisor plans the work and runs the agents.">
      <form onSubmit={start} className="flex flex-wrap gap-2">
        <input aria-label="Research request" placeholder="e.g. Analyse Infosys over 6 months" maxLength={200}
          className={`${fieldBaseClass} min-w-0 flex-1`} value={query} onChange={(e) => setQuery(e.target.value)} />
        <Button type="submit" disabled={busy || query.trim().length < 2}>{busy ? 'Starting…' : 'Start research'}</Button>
      </form>
      <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
        Try:
        {EXAMPLES.map((text) => (
          <button key={text} type="button" onClick={() => setQuery(text)}
            className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-700 hover:bg-slate-200">{text}</button>
        ))}
      </p>
      <div className="mt-3"><Alert>{error}</Alert></div>
    </Card>
  )
}
