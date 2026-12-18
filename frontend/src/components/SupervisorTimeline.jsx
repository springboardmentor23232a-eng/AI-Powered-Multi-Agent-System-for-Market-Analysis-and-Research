import { useEffect, useState } from 'react'
import { Research } from '../api'
import { Button, Card } from './ui'

// The mentor's sketch, one horizontal track per step:
//   O -|-|-|- (F)    ticks passed -> Finished          O -|E- . T    an attempt failed (E), the Supervisor retries (T)
//   O ------ N       gave up -> Not available
// Ticks: queued, assigned, running, validated. Each failed attempt adds an "E" mark and a "T" retry arrow before the next try.
const TICKS = [
  ['queued', 'Queued: the Supervisor planned this step'],
  ['assigned', 'Assigned: the agent was given its input'],
  ['running', 'Running: the agent worked on it'],
  ['validated', 'Validated: the result passed the Supervisor’s checks'],
]
const END = {
  completed: { letter: 'F', text: 'Finished', cls: 'bg-orange-500 text-ink-950' },
  completed_with_gaps: { letter: 'F*', text: 'Finished with gaps', cls: 'bg-amber-400 text-ink-950' },
  unavailable: { letter: 'N', text: 'Not available', cls: 'bg-beige-500/40 text-beige-100' },
  failed: { letter: '!', text: 'Failed', cls: 'bg-rose-500 text-white' },
  skipped: { letter: 'S', text: 'Skipped', cls: 'bg-ink-700 text-beige-400' },
}
const GOOD = ['completed', 'completed_with_gaps']

// why a step is in the plan; a step that is "not needed" is shown dimmed and never ran
const ROLE = {
  always: { text: 'always', cls: 'border-white/10 text-beige-400' },
  requested: { text: 'requested', cls: 'border-orange-500/60 text-orange-400' },
  supporting: { text: 'supporting (used by risk)', cls: 'border-beige-500/50 text-beige-200' },
}

function RoleChip({ role }) {
  const r = ROLE[role]
  return r ? <span className={`ml-2 rounded-full border px-2 py-0.5 text-[10px] font-medium ${r.cls}`}>{r.text}</span> : null
}

// A step that was planned but is not needed for this request: dimmed, not a failure and not "N" (not available)
function NotNeeded({ step }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-dashed border-white/[0.07] px-3 py-2 opacity-60">
      <div className="w-44 shrink-0">
        <p className="text-sm font-medium text-beige-300">{step.label}</p>
        <p className="text-[11px] text-beige-500">{step.agent}</p>
      </div>
      <span className="h-4 w-4 shrink-0 rounded-full border border-dashed border-ink-500" title="Not run" />
      <div className="min-w-[200px] flex-1">
        <p className="text-xs font-medium text-beige-300">Not needed for this request</p>
        <p className="text-[11px] text-beige-500">{step.reason.replace(/^Not needed for this request: /, '')}</p>
      </div>
    </div>
  )
}

function reached(step) {
  const s = step.status
  const done = GOOD.includes(s)
  const ran = !!step.started_at || ['running', 'retrying'].includes(s) || done || step.attempts > 0
  return [true, !!step.input_summary || ran, ran, done]
}

const failedAttempts = (step) => (step.attempt_log || []).filter((a) => ['error', 'invalid'].includes(a.outcome))

function Track({ step, selected, onSelect, detailed }) {
  const r = reached(step)
  const end = END[step.status]
  const stopped = ['unavailable', 'failed', 'skipped'].includes(step.status)
  const errors = failedAttempts(step)
  const retrying = step.status === 'retrying'
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`block w-full rounded-lg border px-3 py-2 text-left transition ${selected ? 'border-orange-500/60 bg-white/[0.03]' : 'border-white/[0.07] hover:border-white/10'}`}
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <div className="w-44 shrink-0">
          <p className="text-sm font-medium text-beige-50">{step.label}</p>
          <p className="text-[11px] text-beige-500">{step.agent}<RoleChip role={step.role} /></p>
        </div>
        <div className="flex min-w-[260px] flex-1 items-center">
          <span className="h-3.5 w-3.5 shrink-0 rounded-full border-2 border-orange-500" title="Start" />
          {TICKS.slice(0, 3).map(([key, tip], i) => (
            <span key={key} className="flex flex-1 items-center">
              <span className={`h-0.5 flex-1 ${r[i] ? 'bg-orange-500' : 'bg-ink-700'}`} />
              <span title={tip} className={`h-4 w-0.5 ${r[i] ? 'bg-orange-500' : 'bg-ink-600'} ${step.status === 'running' && i === 2 ? 'animate-pulse' : ''}`} />
            </span>
          ))}
          {errors.map((a, idx) => (
            <span key={a.n} className="flex items-center" title={`Attempt ${a.n} failed (${a.kind || a.outcome}): ${a.error || ''}`}>
              <span className="h-0.5 w-3 bg-rose-400/70" />
              <span className="grid h-4 w-4 place-items-center rounded-sm bg-rose-500/80 text-[10px] font-bold text-white">E</span>
              <span className="h-0.5 w-2 bg-rose-400/70" />
              <span className="text-[11px] font-bold text-amber-300" title={`Retry after attempt ${a.n}`}>{stopped && idx === errors.length - 1 ? '' : 'T'}</span>
              <span className="h-0.5 w-2 bg-orange-500/70" />
            </span>
          ))}
          {retrying && <span className="ml-1 h-3 w-3 animate-pulse rounded-full bg-amber-400" title="Waiting to retry" />}
          <span className="flex flex-1 items-center">
            <span className={`h-0.5 flex-1 ${r[3] ? 'bg-orange-500' : 'bg-ink-700'}`} />
            <span title={TICKS[3][1]} className={`h-4 w-0.5 ${r[3] ? 'bg-orange-500' : 'bg-ink-600'}`} />
          </span>
          <span className={`h-0.5 w-5 ${stopped ? 'bg-ink-700' : r[3] ? 'bg-orange-500' : 'bg-ink-700'}`} />
          {end ? (
            <span title={end.text} className={`grid h-6 min-w-6 shrink-0 place-items-center rounded-full px-1 text-[11px] font-bold ${end.cls}`}>
              {end.letter}
            </span>
          ) : step.status === 'running' ? (
            <span className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-white/10 border-t-orange-500" />
          ) : (
            <span className="h-5 w-5 shrink-0 rounded-full border border-dashed border-white/10" />
          )}
        </div>
        <div className="min-w-[130px] text-right text-xs text-beige-400">
          {step.attempts > 1 ? `${step.attempts} attempts · ` : ''}
          {step.duration_ms != null ? `${(step.duration_ms / 1000).toFixed(1)} s` : step.status === 'running' ? 'running…' : retrying ? 'retrying…' : ''}
        </div>
      </div>
      <p className={`mt-1 text-xs ${['unavailable', 'failed', 'completed_with_gaps', 'retrying'].includes(step.status) ? 'text-amber-300' : 'text-beige-300'}`}>
        {retrying ? 'Retrying' : end ? end.text : step.status === 'running' ? 'Running' : 'Waiting'}
        {step.output_summary ? ` · ${step.output_summary}` : step.error_message ? ` · ${step.error_message}` : ''}
      </p>
      {detailed && (
        <p className="mt-0.5 text-[11px] text-beige-500">
          {step.role || (step.required ? 'required' : 'optional')}
          {step.depends_on?.length ? ` · after ${step.depends_on.join(', ')}` : ' · no dependencies'}
          {step.started_at ? ` · started ${new Date(step.started_at).toLocaleTimeString()}` : ''}
          {step.validation ? ` · validation: ${step.validation.status.replace(/_/g, ' ')}` : ''}
          {errors.length ? ` · errors: ${errors.map((a) => `${a.error_type} (${a.kind || a.outcome})`).join(', ')}` : ''}
        </p>
      )}
    </button>
  )
}

function Detail({ step, canRetry, onRetry, busy }) {
  return (
    <div className="mt-3 rounded-lg border border-white/[0.06] bg-white/[0.02] p-3 text-xs text-beige-300">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium text-beige-50">{step.label} → {step.agent}</p>
        {canRetry && (
          <Button variant="secondary" className="!px-3 !py-1 text-xs" disabled={busy} onClick={onRetry}>
            Retry this step
          </Button>
        )}
      </div>
      <p className="mt-1"><span className="text-beige-500">Why:</span> {step.reason}</p>
      <p className="mt-1"><span className="text-beige-500">Input given:</span> {step.input_summary || 'not assigned yet'}</p>
      <p className="mt-1"><span className="text-beige-500">Output:</span> {step.output_summary || step.error_message || 'none yet'}</p>
      {step.attempt_log?.length > 0 && (
        <div className="mt-2">
          <p className="text-beige-500">Attempts</p>
          <ul className="mt-0.5 space-y-0.5">
            {step.attempt_log.map((a) => (
              <li key={a.n}>
                #{a.n} ·{' '}
                <span className={a.outcome === 'ok' ? 'text-orange-400' : a.outcome === 'gaps' ? 'text-amber-300' : a.outcome === 'running' ? 'text-beige-400' : 'text-rose-300'}>
                  {a.outcome === 'ok' ? 'succeeded' : a.outcome === 'gaps' ? 'finished with gaps' : a.outcome === 'running' ? 'running' : a.outcome === 'invalid' ? 'invalid result' : 'failed'}
                </span>
                {a.error ? ` · ${a.kind ? `${a.kind} error, ` : ''}${a.error_type}: ${a.error}` : ''}
              </li>
            ))}
          </ul>
        </div>
      )}
      {step.validation && (
        <div className="mt-2">
          <p className="text-beige-500">Validation: {step.validation.status.replace(/_/g, ' ')}</p>
          {step.validation.issues.length > 0 && (
            <ul className="mt-0.5 list-disc pl-4">
              {step.validation.issues.map((i, k) => (
                <li key={k}>{i.severity === 'error' ? 'Error' : 'Gap'}: {i.detail}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

export default function SupervisorTimeline({ taskId, running, detailed, onChange }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(null)
  const [busy, setBusy] = useState(false)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    let stop = false
    const load = () =>
      Research.steps(taskId)
        .then((d) => !stop && setData(d))
        .catch((e) => !stop && setError(e.message))
    load()
    if (!running) return () => { stop = true }
    const t = setInterval(load, 1500)
    return () => {
      stop = true
      clearInterval(t)
    }
  }, [taskId, running, tick])

  if (error && !data) return null
  if (!data || !data.steps.length) return null
  const sel = data.steps.find((s) => s.step === open)
  const run = data.steps.filter((s) => s.status !== 'not_needed')
  const idle = data.steps.filter((s) => s.status === 'not_needed')
  const retry = async (step) => {
    setBusy(true)
    setError('')
    try {
      await Research.retryStep(taskId, step)
      setTick((n) => n + 1)
      onChange?.()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  const canRetry = (s) => !running && ['failed', 'unavailable'].includes(s.status) && s.step !== 'market_data' && s.attempts > 0
  const gate = data.report_note
  return (
    <Card title="Supervisor: research process">
      {data.request?.text && (
        <p className="mb-2 text-sm text-beige-200">
          <span className="text-beige-500">Request:</span> “{data.request.text}”
        </p>
      )}
      {detailed && (
        <ul className="mb-3 space-y-0.5 text-xs text-beige-400">
          {[...(data.request?.understood || []), ...(data.request?.assumptions || []).map((a) => `Assumed: ${a}`)].map((u) => (
            <li key={u}>• {u}</li>
          ))}
        </ul>
      )}
      {data.scope && (
        <p className="mb-3 flex flex-wrap items-center gap-2 text-xs text-beige-400">
          <span className="rounded-full border border-orange-500/60 px-2.5 py-0.5 font-semibold text-orange-400">{data.scope}</span>
          {data.plan_note}
        </p>
      )}
      <div className="space-y-2">
        {run.map((s) => (
          <Track key={s.step} step={s} detailed={detailed} selected={open === s.step} onSelect={() => setOpen(open === s.step ? null : s.step)} />
        ))}
      </div>
      {idle.length > 0 && (
        <div className="mt-3 space-y-1.5">
          <p className="text-[11px] uppercase tracking-wide text-beige-500">Not needed for this request (not run)</p>
          {idle.map((s) => (
            <NotNeeded key={s.step} step={s} />
          ))}
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
        {gate ? (
          <span className={`rounded-full px-3 py-1 text-xs font-semibold ${data.report_status === 'Complete' ? 'bg-orange-500 text-ink-950' : 'bg-amber-400 text-ink-950'}`}>
            Report: {gate}
          </span>
        ) : (
          <span className="text-xs text-beige-400">Report: {running ? 'waiting for the requested and supporting steps' : 'not generated'}</span>
        )}
        {data.report_triggered_at && <span className="text-xs text-beige-500">triggered {new Date(data.report_triggered_at).toLocaleTimeString()}</span>}
      </div>
      {error && <p className="mt-2 text-xs text-rose-300">{error}</p>}
      <p className="mt-3 text-[11px] text-beige-500">
        F = finished · F* = finished with gaps · N = not available (nothing was made up) · E = a failed attempt · T = the Supervisor retried · ticks: queued, assigned, running, validated. A dimmed dashed row = planned but not needed for this request, so it was never run.
      </p>
      {sel && <Detail step={sel} canRetry={canRetry(sel)} onRetry={() => retry(sel.step)} busy={busy} />}
      {detailed && data.supervisor_conflicts?.length > 0 && (
        <ul className="mt-3 space-y-1 text-xs text-beige-300">
          {data.supervisor_conflicts.map((c, i) => (
            <li key={i}>
              <span className="text-amber-300">{c.severity}</span> · {c.summary} <span className="text-beige-500">(found by the Supervisor)</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
