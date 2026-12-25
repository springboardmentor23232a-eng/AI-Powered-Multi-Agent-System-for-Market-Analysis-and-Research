import { Fragment } from 'react'
import { BookOpen, ClipboardList, ExternalLink, Info, Quote } from 'lucide-react'
import { Badge, ReportBadge, RouteChip } from './Badge'

// The consolidated research report (Module 8) in the browser: the same sections, labels and numbered sources as the
// Markdown / PDF / Excel downloads, read from the Report Generation Agent's stored output.

export const LABELS = {
  fact: { text: 'Fact', tone: 'neutral', title: 'Taken from the source (price history, company profile, statements, news), with its date' },
  calculated: { text: 'Calculated', tone: 'accent', title: 'Computed by code from those facts' },
  interpretation: { text: 'Automated interpretation', tone: 'warn', title: 'Levels, signals, sentiment and explanations from fixed rules or a trained model' },
}

export function LabelChip({ label }) {
  const l = LABELS[label] || LABELS.interpretation
  return <Badge tone={l.tone} size="xs" title={l.title}>{l.text}</Badge>
}

function Cite({ id }) {
  return (
    <a href={`#src-${id}`} title={`Source ${id}`} className="mx-0.5 inline-flex rounded bg-white/[0.06] px-1 align-baseline font-mono text-[10.5px] text-orange-300 ring-1 ring-white/10 hover:bg-orange-500/20">
      {id}
    </a>
  )
}

// Inline markdown: **bold**, _italic_, [text](url), (https://...) links, and [S#] / [S#]-[S#] citations
const INLINE = /(\*\*[^*]+\*\*|(?<![\w])_[^_]+_(?![\w])|\[S\d+\]-\[S\d+\]|\[S\d+\]|\[[^\]]+\]\(https?:\/\/[^)\s]+\)|\(https?:\/\/[^)\s]+\)|https?:\/\/[^\s);]+)/g
export function Inline({ text }) {
  const parts = String(text).split(INLINE)
  return parts.map((p, i) => {
    if (!p) return null
    if (p.startsWith('**') && p.endsWith('**')) return <strong key={i} className="font-semibold text-beige-50"><Inline text={p.slice(2, -2)} /></strong>
    if (/^_[^_]+_$/.test(p)) return <em key={i} className="text-beige-300"><Inline text={p.slice(1, -1)} /></em>
    let m = /^\[S(\d+)\]-\[S(\d+)\]$/.exec(p)
    if (m) return <Fragment key={i}><Cite id={`S${m[1]}`} />–<Cite id={`S${m[2]}`} /></Fragment>
    m = /^\[(S\d+)\]$/.exec(p)
    if (m) return <Cite key={i} id={m[1]} />
    m = /^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/.exec(p)
    if (m) return <a key={i} href={m[2]} target="_blank" rel="noreferrer" className="break-all text-orange-400 hover:underline">{m[1]}</a>
    m = /^\((https?:\/\/[^)\s]+)\)$/.exec(p)
    if (m) return <Fragment key={i}>(<a href={m[1]} target="_blank" rel="noreferrer" className="break-all text-orange-400 hover:underline">link<ExternalLink size={10} className="ml-0.5 inline" aria-hidden /></a>)</Fragment>
    if (/^https?:\/\//.test(p)) return <a key={i} href={p} target="_blank" rel="noreferrer" className="break-all text-orange-400 hover:underline">{p.replace(/^https?:\/\//, '').slice(0, 48)}</a>
    return <Fragment key={i}>{p}</Fragment>
  })
}

// Block markdown used by the report: paragraphs, bullet lists (with continuation lines) and tables
export function MiniMarkdown({ text }) {
  const lines = String(text).split('\n')
  const out = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (line.startsWith('|')) {
      const rows = []
      while (i < lines.length && lines[i].startsWith('|')) {
        if (!/^\|[\s:|-]+\|?$/.test(lines[i])) rows.push(lines[i].replace(/^\||\|$/g, '').split('|').map((c) => c.trim()))
        i++
      }
      const [head, ...body] = rows
      out.push(
        <div key={`t${i}`} className="my-2 overflow-x-auto rounded-lg ring-1 ring-white/[0.06]">
          <table className="tnum w-full text-left text-[13px]">
            <thead className="bg-white/[0.03] text-[11px] uppercase tracking-[0.06em] text-beige-400"><tr>{head.map((h, k) => <th key={k} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
            <tbody>{body.map((r, k) => <tr key={k} className="border-t border-white/[0.05]">{r.map((c, j) => <td key={j} className={`px-3 py-1.5 ${j === 0 ? 'text-beige-200' : 'text-beige-300'} ${c === 'not provided by source' ? 'italic text-beige-500' : ''}`}><Inline text={c} /></td>)}</tr>)}</tbody>
          </table>
        </div>,
      )
      continue
    }
    if (line.startsWith('- ')) {
      const items = []
      while (i < lines.length && (lines[i].startsWith('- ') || (lines[i].startsWith('  ') && items.length))) {
        if (lines[i].startsWith('- ')) items.push([lines[i].slice(2)])
        else items[items.length - 1].push(lines[i].trim())
        i++
      }
      out.push(
        <ul key={`u${i}`} className="my-2 list-disc space-y-1.5 pl-5 text-sm text-beige-300 marker:text-beige-600">
          {items.map((it, k) => <li key={k}>{it.map((t, j) => <span key={j} className={j ? 'mt-0.5 block text-[13px] text-beige-400' : ''}><Inline text={t} /></span>)}</li>)}
        </ul>,
      )
      continue
    }
    if (line.trim()) {
      const para = []
      while (i < lines.length && lines[i].trim() && !lines[i].startsWith('|') && !lines[i].startsWith('- ')) para.push(lines[i++])
      out.push(<p key={`p${i}`} className="my-1.5 text-sm leading-relaxed text-beige-300"><Inline text={para.join(' ')} /></p>)
      continue
    }
    i++
  }
  return out
}

function Block({ b }) {
  const inline = (b.text.match(/\[S\d+\]/g) || []).length > 0
  return (
    <div className="mt-3">
      {b.heading && <h4 className="mb-1.5 text-sm font-semibold text-beige-100">{b.heading}</h4>}
      <div className="rounded-xl border-l-2 border-white/[0.08] pl-3">
        <div className="mb-1 flex flex-wrap items-center gap-1.5">
          <LabelChip label={b.label} />
          {!inline && b.citations.length > 0 && <span className="text-[11px] text-beige-500">sources</span>}
          {!inline && b.citations.slice(0, 12).map((c) => <Cite key={c} id={c} />)}
          {!inline && b.citations.length > 12 && <span className="text-[11px] text-beige-500">+{b.citations.length - 12} more</span>}
          {inline && <span className="text-[11px] text-beige-500">source given on each line</span>}
        </div>
        <MiniMarkdown text={b.text} />
      </div>
    </div>
  )
}

export const sectionAnchor = (id) => `report-${id}`

export function ReportSummary({ report }) {
  return (
    <section id={sectionAnchor('summary')} className="panel scroll-mt-32 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-beige-300"><ClipboardList size={14} className="text-orange-400" />Executive summary</h2>
        <div className="flex flex-wrap items-center gap-2">
          <RouteChip mode={report.mode} scope={report.scope} />
          <ReportBadge status={report.report_status} />
        </div>
      </div>
      <p className="mt-2 text-sm text-beige-400">{report.scope}{report.report_note && report.report_note !== report.report_status ? ` · ${report.report_note}` : ''}</p>
      {report.executive_summary.length === 0 ? (
        <p className="mt-4 text-sm text-beige-500">No findings could be summarised: the requested analyses did not produce results.</p>
      ) : (
        <ul className="mt-4 grid gap-2 md:grid-cols-2">
          {report.executive_summary.map((f, k) => (
            <li key={k} className="rounded-xl bg-white/[0.02] px-3.5 py-3 ring-1 ring-white/[0.05]">
              <div className="mb-1 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-beige-500">{f.topic}</span>
                <LabelChip label={f.label} />
                {f.citations.slice(0, 6).map((c) => <Cite key={c} id={c} />)}
                {f.citations.length > 6 && <span className="text-[11px] text-beige-500">+{f.citations.length - 6}</span>}
              </div>
              <p className="tnum text-sm text-beige-100">{f.text}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3 text-xs text-beige-400">
      <Info size={14} className="text-orange-400" aria-hidden />
      <span className="font-medium text-beige-200">How to read this report:</span>
      {Object.entries(LABELS).map(([k, l]) => <span key={k} className="inline-flex items-center gap-1.5"><LabelChip label={k} /> {l.title.toLowerCase()}</span>)}
      <span className="inline-flex items-center gap-1.5"><Cite id="S1" /> a citation: it points to the numbered list of sources at the end</span>
    </div>
  )
}

export default function ReportView({ report }) {
  const sections = report.sections
  return (
    <div className="space-y-6">
      <Legend />
      {sections.map((s) => (
        <section key={s.id} id={sectionAnchor(s.id)} className="panel scroll-mt-32 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-beige-200"><span className="h-3 w-1 rounded-full bg-orange-500" />{s.title}</h2>
            {s.role === 'supporting' && <Badge tone="muted" size="xs">Supporting</Badge>}
            {s.status === 'not_requested' && <Badge tone="muted" size="xs">Not requested</Badge>}
            {s.status === 'unavailable' && <Badge tone="down" size="xs">Unavailable</Badge>}
          </div>
          {s.status !== 'present' ? (
            <p className="mt-3 text-sm text-beige-400">{s.reason}</p>
          ) : (
            <>
              {s.reason && <p className="mt-2 text-sm text-beige-400">{s.reason}</p>}
              {s.blocks.map((b, k) => <Block key={k} b={b} />)}
              {s.id === 'limitations' && (
                <p className="mt-4 text-sm text-beige-300"><strong className="text-beige-50">Not investment advice.</strong> This report describes historical and reported data; it does not recommend buying or selling any security.</p>
              )}
            </>
          )}
        </section>
      ))}
      <section id={sectionAnchor('sources')} className="panel scroll-mt-32 p-5">
        <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-beige-200"><BookOpen size={14} className="text-orange-400" />Sources</h2>
        <p className="mt-2 text-xs text-beige-500">Published = when the article or release came out; data as of = the last date the data covers; retrieved = when StockIT fetched it.</p>
        <ol className="mt-3 space-y-2">
          {report.sources.map((s) => (
            <li key={s.id} id={`src-${s.id}`} className="scroll-mt-32 rounded-lg px-2 py-1.5 text-sm target:bg-orange-500/10 target:ring-1 target:ring-orange-500/30">
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="font-mono text-xs font-semibold text-orange-300">[{s.id}]</span>
                <Badge tone="muted" size="xs">{s.type_label}</Badge>
                {s.url ? <a href={s.url} target="_blank" rel="noreferrer" className="text-beige-100 hover:text-orange-300 hover:underline">{s.title}<ExternalLink size={11} className="ml-1 inline" aria-hidden /></a> : <span className="text-beige-100">{s.title}</span>}
                {s.publisher && <span className="text-xs text-beige-400">{s.publisher}</span>}
              </div>
              <div className="tnum mt-0.5 flex flex-wrap gap-x-3 pl-9 text-[11px] text-beige-500">
                {s.published_at && <span>published {s.published_at.slice(0, 16).replace('T', ' ')}</span>}
                {s.data_as_of && <span>data as of {s.data_as_of.slice(0, 10)}</span>}
                {s.retrieved_at && <span>retrieved {s.retrieved_at.slice(0, 16).replace('T', ' ')} UTC</span>}
                {s.content_hash && <span title={s.content_hash} className="font-mono"><Quote size={9} className="mr-0.5 inline" aria-hidden />sha256 {s.content_hash.slice(0, 12)}…</span>}
              </div>
            </li>
          ))}
          {report.sources.length === 0 && <li className="text-sm text-beige-500">No sources were stored.</li>}
        </ol>
      </section>
    </div>
  )
}
