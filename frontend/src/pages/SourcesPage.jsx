import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Sources } from '../api'
import { Alert, Card, Empty, Spinner } from '../components/ui'
import { label } from '../format'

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

const NEWS_TYPES = ['news', 'press_release', 'third_party_release']
const dayFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
// Dates from the backend are UTC; show them as that calendar day in every time zone
const day = (iso) => dayFmt.format(new Date(iso))
const retrievedFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

// What the "Published" column shows: the article date for news, the date the data covers for market data
export function publishedCell(r) {
  if (NEWS_TYPES.includes(r.source_type)) {
    return r.published_at
      ? { text: day(r.published_at) }
      : { text: 'Not provided by source', warn: true, title: 'Yahoo Finance gave no publication date for this item (flagged as a data gap in the report)' }
  }
  if (r.source_type === 'price_history') {
    return r.data_as_of ? { text: `Data up to ${day(r.data_as_of)}` } : { text: 'Live snapshot' }
  }
  if (r.source_type === 'financial_statements') {
    return r.data_as_of ? { text: `Period ${day(r.data_as_of)}` } : { text: 'Live snapshot' }
  }
  return { text: 'Live snapshot' } // company profile
}

const PUBLISHED_TIP =
  'Publication date for news; for market data, the date the data covers. Retrieved = when StockIT fetched it.'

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
                className={`glass rounded-md px-3 py-1 text-xs font-medium ${type === value ? 'glass-flame' : 'glass-ghost'}`}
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
                  <th className="py-2 pr-3 font-medium" title={PUBLISHED_TIP}>
                    <span className="cursor-help underline decoration-dotted underline-offset-4">Published</span>{' '}
                    <span aria-label={PUBLISHED_TIP} className="cursor-help text-beige-500">ⓘ</span>
                  </th>
                  <th className="py-2 pr-3 font-medium" title={PUBLISHED_TIP}>
                    Retrieved
                  </th>
                  <th className="py-2 pr-3 font-medium">Research task</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05]">
                {rows.map((r) => {
                  const published = publishedCell(r)
                  return (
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
                    <td className={`whitespace-nowrap py-2 pr-3 ${published.warn ? 'text-amber-300' : 'text-beige-300'}`} title={published.title}>
                      {published.text}
                    </td>
                    <td className="whitespace-nowrap py-2 pr-3 text-beige-400">{retrievedFmt.format(new Date(r.retrieved_at))}</td>
                    <td className="py-2 pr-3">
                      <Link to={`/research/${r.task_id}`} className="text-orange-400 hover:underline">
                        {r.ticker}
                      </Link>
                      <span className="text-xs text-beige-500"> · {r.market} · #{r.task_id}</span>
                    </td>
                  </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
