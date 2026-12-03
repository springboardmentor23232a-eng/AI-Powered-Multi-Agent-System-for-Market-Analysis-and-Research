import { Card } from '../ui'

const SEVERITY_STYLE = {
  error: 'bg-red-50 text-red-700 border-red-200',
  warning: 'bg-amber-50 text-amber-800 border-amber-200',
  info: 'bg-slate-50 text-slate-700 border-slate-200',
}

export default function DataQualityCard({ quality }) {
  const { rows_received: received, rows_returned: returned, issues } = quality
  return (
    <Card title="Data quality" description="Checks run on the price data before it is used.">
      <p className="text-sm text-slate-700">
        {returned} of {received} daily rows passed the checks.
      </p>
      {issues.length === 0 ? (
        <p className="mt-2 text-sm text-emerald-700">No problems found: no missing values, duplicate dates or inconsistent prices.</p>
      ) : (
        <ul className="mt-3 space-y-2" aria-label="Data quality issues">
          {issues.map((issue) => (
            <li key={issue.code} className={`rounded-lg border px-3 py-2 text-sm ${SEVERITY_STYLE[issue.severity]}`}>
              <span className="font-medium capitalize">{issue.severity}:</span> {issue.message}
              {issue.affected_rows > 0 && (
                <span className="block text-xs opacity-80">
                  {issue.affected_rows} row(s){issue.examples.length > 0 && `, e.g. ${issue.examples.join(', ')}`}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
