import { useMemo, useState } from 'react'

import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthContext'
import { useApiErrorHandler } from '../../auth/useApiErrorHandler'
import { useApiData } from '../../hooks/useApiData'
import { formatDateTime } from '../../utils/format'
import { KindBadge } from '../analysis/common'
import Plot from '../charts/Plot'
import { Alert, Button, Card } from '../ui'

const TEXT_STYLE = { positive: 'text-emerald-800', negative: 'text-red-700', neutral: 'text-slate-700' }
const SOURCE_KIND = { market_data: 'Data', news: 'News', filing: 'Official filing' }

// Numbered links to the source list at the end of the report.
function Citations({ ids }) {
  if (!ids.length) return null
  return (
    <span className="ml-1 whitespace-nowrap text-xs text-slate-500">
      [{ids.map((id, i) => (
        <span key={id}>{i > 0 && ', '}<a href={`#source-${id}`} aria-label={`Source ${id}`} className="text-indigo-600 hover:underline">{id}</a></span>
      ))}]
    </span>
  )
}

function ReportTable({ table }) {
  if (!table.rows.length) return null
  return (
    <div className="mt-4">
      <h3 className="text-sm font-semibold">{table.title} <KindBadge kind={table.kind} /><Citations ids={table.sources} /></h3>
      <div className="mt-1 overflow-x-auto">
        <table className="w-full text-sm" aria-label={table.title}>
          <thead>
            <tr className="border-b border-slate-200 text-left text-slate-500">
              {table.columns.map((c) => <th key={c} className="py-1.5 pr-4 font-medium">{c}</th>)}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row, i) => (
              <tr key={i} className="border-b border-slate-100 align-top">
                {row.map((cell, j) => <td key={j} className={`py-1.5 pr-4 ${j === 0 ? 'font-medium' : ''}`}>{cell}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function ReportChart({ chart, currency }) {
  const data = useMemo(() => [
    ['Close', chart.close, '#334155'],
    ['50-day average', chart.sma50, '#f59e0b'],
    ['200-day average', chart.sma200, '#8b5cf6'],
  ].map(([name, y, color]) => ({ type: 'scatter', mode: 'lines', name, x: chart.dates, y, line: { color, width: 1.5 } })), [chart])
  const layout = useMemo(() => ({ yaxis: { title: { text: currency } } }), [currency])
  return <Plot data={data} layout={layout} height={300} label="Price and moving averages" />
}

function ReportSection({ section, report }) {
  return (
    <Card title={section.title}>
      {section.status === 'unavailable' ? (
        <p className="text-sm text-amber-800">Not available in this report. {section.claims[0]?.text}</p>
      ) : (
        <>
          <ul className="space-y-2 text-sm">
            {section.claims.map((claim, i) => (
              <li key={i} className={TEXT_STYLE[claim.signal]}>
                <span className="mr-2"><KindBadge kind={claim.kind} /></span>{claim.text}<Citations ids={claim.sources} />
              </li>
            ))}
          </ul>
          {section.key === 'technical' && report.chart && <ReportChart chart={report.chart} currency={report.currency} />}
          {section.tables.map((table) => <ReportTable key={table.title} table={table} />)}
        </>
      )}
    </Card>
  )
}

export default function ReportView({ taskId }) {
  const { token } = useAuth()
  const handleError = useApiErrorHandler()
  const { data: report, error, loading } = useApiData(`report/${taskId}`, () => api.getReport(token, taskId))
  const [downloading, setDownloading] = useState('')
  const [downloadError, setDownloadError] = useState('')

  async function download(format) {
    setDownloadError('')
    setDownloading(format)
    try {
      const { blob, filename } = await api.downloadReport(token, taskId, format)
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename ?? `research-report.${format}`
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      setDownloadError(handleError(err))
    } finally {
      setDownloading('')
    }
  }

  if (loading) return <p className="text-sm text-slate-500">Loading the report…</p>
  if (error) return <Alert>{error}</Alert>
  const { quality } = report

  return (
    <article className="space-y-6" aria-label="Research report">
      <Card title="Executive summary">
        <p className="leading-relaxed text-slate-800">{report.summary.text}</p>
        <p className="mt-2 text-xs text-slate-500">{report.summary.note}</p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button onClick={() => download('pdf')} disabled={downloading !== ''}>{downloading === 'pdf' ? 'Preparing…' : 'Download PDF'}</Button>
          <Button variant="secondary" onClick={() => download('md')} disabled={downloading !== ''}>Download Markdown</Button>
          <span className="text-xs text-slate-500">
            {quality.sections_complete} of {quality.sections_required} sections · {report.sources.length} sources ·{' '}
            {quality.statements_cited} of {quality.statements_to_cite} facts and calculations cited
          </span>
        </div>
        <div className="mt-3"><Alert>{downloadError}</Alert></div>
        <p className="mt-3 border-t border-slate-100 pt-3 text-xs text-slate-500">
          <KindBadge kind="fact" /> taken from a source · <KindBadge kind="calculated" /> computed from sourced data ·{' '}
          <KindBadge kind="interpretation" /> a judgement. {report.disclaimer}
        </p>
      </Card>

      {report.sections.map((section) => <ReportSection key={section.key} section={section} report={report} />)}

      <Card title="Data limitations and uncertainty">
        {report.gaps.length > 0 && (
          <ul className="mb-3 list-disc space-y-1 pl-5 text-sm text-amber-800" aria-label="Gaps in this run">
            {report.gaps.map((text) => <li key={text}>{text}</li>)}
          </ul>
        )}
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
          {report.limitations.map((text) => <li key={text}>{text}</li>)}
        </ul>
      </Card>

      <Card title="Sources">
        <ol className="space-y-1.5 text-sm" aria-label="Sources">
          {report.sources.map((s) => (
            <li key={s.id} id={`source-${s.id}`} className="flex scroll-mt-24 gap-2 rounded target:bg-amber-100">
              <span className="w-8 shrink-0 text-right tabular-nums text-slate-500">[{s.id}]</span>
              <span>
                {s.url ? <a href={s.url} target="_blank" rel="noreferrer" className="text-indigo-700 hover:underline">{s.title}</a> : s.title}
                <span className="block text-xs text-slate-500">
                  {SOURCE_KIND[s.kind]}{s.published_at && ` · published ${s.published_at.slice(0, 10)}`} · retrieved {formatDateTime(s.retrieved_at)}
                </span>
              </span>
            </li>
          ))}
        </ol>
      </Card>
    </article>
  )
}
