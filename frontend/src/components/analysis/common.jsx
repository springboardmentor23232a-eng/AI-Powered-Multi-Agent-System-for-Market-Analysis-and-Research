// Pieces shared by the analysis tabs (fundamental and technical).

import { formatDateTime } from '../../utils/format'
import { Card } from '../ui'
import { SIGNAL_STYLE } from './styles'

const KIND_LABEL = {
  fact: { text: 'FACT', style: 'bg-sky-100 text-sky-800' },
  calculated: { text: 'CALC', style: 'bg-violet-100 text-violet-800' },
  interpretation: { text: 'INTERP', style: 'bg-amber-100 text-amber-800' },
}

export function Badge({ children, className = '' }) {
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${className}`}>{children}</span>
}

export function KindBadge({ kind }) {
  const label = KIND_LABEL[kind]
  return <Badge className={label.style}>{label.text}</Badge>
}

export function FindingsCard({ findings }) {
  if (!findings.length) return null
  return (
    <Card title="Findings" description="FACT = taken from the data, CALC = calculated from it, INTERP = rule-based interpretation.">
      <ul className="space-y-2 text-sm" aria-label="Findings">
        {findings.map((f, i) => (
          <li key={i} className="flex gap-2">
            <span className="shrink-0"><KindBadge kind={f.kind} /></span>
            <span className={f.signal === 'negative' ? 'text-red-700' : f.signal === 'positive' ? 'text-emerald-800' : 'text-slate-700'}>
              {f.category && <span className="font-medium">{f.category}: </span>}{f.text}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

export function IssuesCard({ issues, title = 'Data checks' }) {
  return (
    <Card title={title}>
      {issues.length === 0 ? (
        <p className="text-sm text-emerald-700">No missing or inconsistent data was found.</p>
      ) : (
        <ul className="space-y-2" aria-label="Data issues">
          {issues.map((issue, i) => (
            <li key={`${issue.code}-${i}`} className={`rounded-lg border px-3 py-2 text-sm ${
              issue.severity === 'info' ? SIGNAL_STYLE.neutral : issue.severity === 'warning' ? 'border-amber-200 bg-amber-50 text-amber-800' : SIGNAL_STYLE.negative}`}>
              {issue.message}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

export function AboutCard({ result }) {
  return (
    <Card title="About this analysis">
      <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
        {result.limitations.map((text) => <li key={text}>{text}</li>)}
      </ul>
      <div className="mt-3 space-y-1 text-xs text-slate-500">
        <p>Generated {formatDateTime(result.generated_at)} by {result.agent} v{result.version}.</p>
        {result.sources.map((s, i) => (
          <p key={i}>
            Source: <a href={s.url} target="_blank" rel="noreferrer" className="underline">{s.provider}</a>
            {' · '}retrieved {formatDateTime(s.retrieved_at)}{s.note && ` · ${s.note}`}
          </p>
        ))}
      </div>
    </Card>
  )
}
