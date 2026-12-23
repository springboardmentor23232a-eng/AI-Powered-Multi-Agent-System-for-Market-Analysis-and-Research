import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { api } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useApiErrorHandler } from '../auth/useApiErrorHandler'
import AppHeader from '../components/AppHeader'
import ReportView from '../components/report/ReportView'
import ProgressCard from '../components/research/ProgressCard'
import { TASK_STATUS } from '../components/research/status'
import { Alert, Button, Card } from '../components/ui'
import { isActive, useResearchTask } from '../hooks/useResearchTask'
import { formatDateTime } from '../utils/format'

export default function ResearchPage() {
  const { taskId } = useParams()
  const { token } = useAuth()
  const handleError = useApiErrorHandler()
  const navigate = useNavigate()
  const { task, error } = useResearchTask(token, taskId)
  const [actionError, setActionError] = useState('')
  const [confirming, setConfirming] = useState(false)

  async function runAgain() {
    setActionError('')
    try {
      const started = await api.startResearch(token, {
        ticker: task.ticker, market: task.market, period: task.requested_period,
        agents: task.trace?.request.agents,
      })
      navigate(`/research/${started.task_id}`)
    } catch (err) {
      setActionError(handleError(err))
    }
  }

  async function remove() {
    try {
      await api.deleteResearch(token, task.task_id)
      navigate('/')
    } catch (err) {
      setActionError(handleError(err))
    }
  }

  const status = task && TASK_STATUS[task.status]
  const conflicts = task?.trace?.conflicts ?? []

  return (
    <div className="min-h-screen">
      <AppHeader />
      <main className="mx-auto max-w-5xl space-y-6 px-4 py-6">
        <Link to="/" className="text-sm text-indigo-600 hover:underline">← Workspace</Link>
        <Alert>{error || actionError}</Alert>
        {!task && !error && <p className="text-sm text-slate-500">Loading research…</p>}

        {task && (
          <>
            <section className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h1 className="text-2xl font-semibold">Research on {task.trace?.request.company_name ?? task.ticker}</h1>
                <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-500">
                  <span role="status" className={`rounded px-2 py-0.5 text-xs font-medium ${status.style}`}>{status.text}</span>
                  {task.ticker} · {task.market} · {task.requested_period} · requested {formatDateTime(task.created_at)}
                  {task.completed_at && task.trace && ` · took ${task.trace.total_seconds.toFixed(1)} s`}
                </p>
              </div>
              {!isActive(task) && (
                <div className="flex gap-2">
                  <Button variant="secondary" onClick={runAgain}>Run again</Button>
                  {confirming ? (
                    <>
                      <Button variant="danger" onClick={remove}>Delete for good</Button>
                      <Button variant="secondary" onClick={() => setConfirming(false)}>Keep</Button>
                    </>
                  ) : (
                    <Button variant="danger" onClick={() => setConfirming(true)}>Delete</Button>
                  )}
                </div>
              )}
            </section>

            {task.trace?.request.notes.length > 0 && (
              <p className="text-sm text-slate-600">{task.trace.request.notes.join(' ')}</p>
            )}

            {/* While it runs, the progress is what matters; afterwards the report comes first. */}
            {!task.has_report && <ProgressCard task={task} />}
            {task.has_report && <ReportView taskId={task.task_id} />}
            {task.has_report && <ProgressCard task={task} />}
            {!task.has_report && !isActive(task) && (
              <p className="text-sm text-slate-600">
                {task.status === 'failed' ? 'There is no report, because no analysis succeeded. ' : 'This run has no report. '}
                Use "Run again" to try once more.
              </p>
            )}

            {/* The report has its own section for conflicts. */}
            {conflicts.length > 0 && !isActive(task) && !task.has_report && (
              <Card title="Conflicting findings" description="Where the analyses disagree. This is shown, not hidden.">
                <ul className="list-disc space-y-1 pl-5 text-sm text-amber-900" aria-label="Conflicting findings">
                  {conflicts.map((text) => <li key={text}>{text}</li>)}
                </ul>
              </Card>
            )}

            <p className="text-sm">
              <Link to={`/stocks/${task.market}/${encodeURIComponent(task.ticker)}`} className="text-indigo-600 hover:underline">
                Open {task.ticker} with live data and charts →
              </Link>
            </p>
          </>
        )}
      </main>
    </div>
  )
}
