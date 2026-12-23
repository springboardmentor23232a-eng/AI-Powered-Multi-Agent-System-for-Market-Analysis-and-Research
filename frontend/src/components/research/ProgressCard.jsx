import { isActive } from '../../hooks/useResearchTask'
import { Card } from '../ui'
import { AGENT_NAMES } from './status'

const MARK = {
  success: { sign: '✓', style: 'bg-emerald-100 text-emerald-700', text: 'done' },
  unavailable: { sign: '–', style: 'bg-amber-100 text-amber-800', text: 'no data available' },
  failed: { sign: '✕', style: 'bg-red-100 text-red-700', text: 'failed' },
  waiting: { sign: '…', style: 'bg-blue-100 text-blue-700 animate-pulse', text: 'working' },
  blocked: { sign: '…', style: 'bg-slate-100 text-slate-500', text: 'waiting for the other analyses' },
}

const LOG_STYLE = { info: 'text-slate-600', warning: 'text-amber-700', error: 'text-red-700' }

export default function ProgressCard({ task }) {
  const steps = task.trace?.plan?.length
    ? task.trace.plan
    : task.pending_agents.map((agent) => ({ agent, purpose: '', depends_on: [] }))
  const runs = Object.fromEntries(task.agents.map((run) => [run.agent, run]))
  const active = isActive(task)

  return (
    <Card title="How the research ran" description="Planned and checked by the Supervisor. Fundamental, technical and news run at the same time; risk uses their results.">
      <ol className="divide-y divide-slate-100" aria-label="Agent progress">
        {steps.map((step) => {
          const run = runs[step.agent]
          // While the task is active, a failed agent is about to be tried again.
          const unfinished = !run || (active && run.status === 'failed')
          const blocked = !run && step.depends_on.some((agent) => !runs[agent] || runs[agent].status === 'failed')
          const key = !unfinished ? run.status : !active ? 'failed' : blocked ? 'blocked' : 'waiting'
          const mark = MARK[key]
          return (
            <li key={step.agent} className="flex gap-3 py-3">
              <span aria-hidden="true" className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-sm font-bold ${mark.style}`}>{mark.sign}</span>
              <div className="min-w-0 text-sm">
                <p>
                  <span className="font-medium">{AGENT_NAMES[step.agent]}</span>
                  <span className="ml-2 text-slate-500">
                    {mark.text}
                    {run && ` · ${run.seconds.toFixed(1)} s`}
                    {run?.attempts > 1 && ` · ${run.attempts} attempts`}
                  </span>
                </p>
                <p className="text-slate-600">{run?.error ?? run?.summary ?? step.purpose}</p>
              </div>
            </li>
          )
        })}
      </ol>

      {task.trace && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer select-none text-slate-600">Supervisor log ({task.trace.events.length} steps)</summary>
          <ol className="mt-2 space-y-1 font-mono text-xs" aria-label="Supervisor log">
            {task.trace.events.map((e, i) => (
              <li key={i} className={LOG_STYLE[e.level]}>
                {new Date(e.at).toLocaleTimeString()} <span className="font-semibold">{e.node}</span> {e.message}
              </li>
            ))}
          </ol>
        </details>
      )}
    </Card>
  )
}
