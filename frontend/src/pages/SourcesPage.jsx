import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Sources } from '../api'
import { Alert, Card, Empty, Spinner } from '../components/ui'
import { dateOnly, label } from '../format'

const FILTERS = [
  ['', 'All'],
  ['prices', 'Prices'],
  ['profile', 'Profile'],
  ['financials', 'Financials'],
  ['news', 'News'],
]
const TYPE_NAMES = {
  price_history: 'Prices',
  company_profile: 'Profile',
  financial_statements: 'Financials',
  news: 'News',
  press_release: 'Press release',
  third_party_release: 'Third-party release',
}

export default function SourcesPage() {
  const [type, setType] = useState('')
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let live = true
    setRows(null)
    setError('')
    Sources.list(type)
      .then((r) => live && setRows(r))
      .catch((e) => live && setError(e.message))
    return () => {
      live = false
    }
  }, [type])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-beige-50">Data sources</h1>
        <p className="mt-1 text-sm text-beige-400">
          Every source your research tasks used: where it came from, when it was published or retrieved, and which task used it.
        </p>
      </div>
      <Alert>{error}</Alert>
      <Card
        title="Stored sources"
        actions={
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by type">
            {FILTERS.map(([value, text]) => (
              <button
                key={value}
                aria-pressed={type === value}
                onClick={() => setType(value)}
                className={`glass rounded-md px-3 py-1 text-xs font-medium ${type === value ? 'glass-orange' : 'glass-ghost'}`}
              >
                {text}
              </button>
            ))}
          </div>
        }
      >
        {rows === null && !error && <Spinner />}
        {rows?.length === 0 && (
          <Empty>
            {type
              ? 'No stored sources of this type yet.'
              : 'No sources yet. Sources appear here after you run a research task, because each task stores everything it used.'}{' '}
            <Link to="/" className="text-orange-400 hover:underline">
              Run a research task
            </Link>
          </Empty>
        )}
        {rows?.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-beige-500">
                <tr>
                  <th className="py-2 pr-3 font-medium">Type</th>
                  <th className="py-2 pr-3 font-medium">Title</th>
                  <th className="py-2 pr-3 font-medium">Published</th>
                  <th className="py-2 pr-3 font-medium">Retrieved</th>
                  <th className="py-2 pr-3 font-medium">Research task</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-700">
                {rows.map((r) => (
                  <tr key={r.source_id} className="align-top">
                    <td className="py-2 pr-3">
                      <span className="rounded bg-ink-800 px-1.5 py-0.5 text-xs text-beige-300">
                        {TYPE_NAMES[r.source_type] || label(r.source_type)}
                      </span>
                    </td>
                    <td className="max-w-md py-2 pr-3">
                      {r.source_url ? (
                        <a href={r.source_url} target="_blank" rel="noreferrer" className="text-orange-400 hover:underline">
                          {r.title}
                        </a>
                      ) : (
                        <span className="text-beige-200">{r.title}</span>
                      )}
                    </td>
                    <td className="whitespace-nowrap py-2 pr-3 text-beige-300">{r.published_at ? dateOnly(r.published_at) : '—'}</td>
                    <td className="whitespace-nowrap py-2 pr-3 text-beige-400">{dateOnly(r.retrieved_at)}</td>
                    <td className="py-2 pr-3">
                      <Link to={`/research/${r.task_id}`} className="text-orange-400 hover:underline">
                        {r.ticker}
                      </Link>
                      <span className="text-xs text-beige-500"> · {r.market} · #{r.task_id}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
