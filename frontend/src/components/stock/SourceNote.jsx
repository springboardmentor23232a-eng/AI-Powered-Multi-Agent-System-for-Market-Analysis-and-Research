import { formatDateTime } from '../../utils/format'

// "Source: Yahoo Finance · retrieved 3 Dec 2026, 19:40" with a link to the source page.
export default function SourceNote({ source }) {
  if (!source) return null
  return (
    <p className="text-xs text-slate-500">
      Source:{' '}
      {source.url ? (
        <a href={source.url} target="_blank" rel="noreferrer" className="underline hover:text-slate-700">
          {source.provider}
        </a>
      ) : (
        source.provider
      )}
      {' · '}retrieved {formatDateTime(source.retrieved_at)}
      {source.note && ` · ${source.note}`}
    </p>
  )
}
