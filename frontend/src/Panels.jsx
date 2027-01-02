import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import Charts from './Charts.jsx'

const pct = (x) => (x == null ? 'n/a' : `${(x * 100).toFixed(1)}%`)
const num = (x) => (x == null ? 'n/a' : x.toFixed(2))
const safe = (u) => (/^https?:\/\//.test(u) ? u : undefined)

function Findings({ agent }) {
  if (!agent) return <p className="card">Not run for this task.</p>
  return (
    <div className="card space-y-1 text-sm">
      <p className="text-slate-500">Status: {agent.status}{agent.signal && ` · signal: ${agent.signal}`}</p>
      {agent.error && <p className="text-rose-400">{agent.error}</p>}
      {agent.findings.map((f, i) => <p key={i}><span className="mr-2 rounded bg-slate-800 px-1 text-xs">{f.kind}</span>{f.claim} <span className="text-slate-400">{f.source_ids.join(', ')}</span></p>)}
      {agent.limitations.map((l, i) => <p key={`l${i}`} className="text-amber-300">⚠ {l}</p>)}
      {agent.sources.map((s) => <p key={s.id} className="text-xs text-slate-500">{s.id}: <a className="text-sky-400 underline" href={safe(s.url)} target="_blank" rel="noreferrer">{s.title}</a> · retrieved {s.retrieved_at.slice(0, 16)}</p>)}
    </div>
  )
}

function Fundamentals({ agent }) {
  const years = agent?.data?.years
  if (!years) return <Findings agent={agent} />
  const rows = [['Revenue', 'revenue', (v) => v?.toLocaleString() ?? 'n/a'], ['Net income', 'net_income', (v) => v?.toLocaleString() ?? 'n/a'],
    ['Revenue growth', 'revenue_growth', pct], ['Operating margin', 'operating_margin', pct], ['Net margin', 'net_margin', pct],
    ['ROE', 'roe', pct], ['Debt / equity', 'debt_to_equity', num], ['Current ratio', 'current_ratio', num]]
  return (
    <div className="space-y-3">
      <div className="card overflow-x-auto"><table className="w-full text-right text-sm">
        <thead><tr><th className="text-left">Metric</th>{years.map((y) => <th key={y.period}>{y.period}</th>)}</tr></thead>
        <tbody>{rows.map(([label, k, f]) => <tr key={k} className="border-t border-slate-800"><td className="text-left">{label}</td>{years.map((y) => <td key={y.period}>{f(y[k])}</td>)}</tr>)}</tbody>
      </table></div>
      <Findings agent={agent} />
    </div>
  )
}

function News({ agent }) {
  const color = { positive: 'text-emerald-400', negative: 'text-rose-400', neutral: 'text-slate-400' }
  if (!agent?.data?.items) return <Findings agent={agent} />
  return (
    <div className="card space-y-2 text-sm">
      {agent.data.items.map((n) => (
        <p key={n.source_id}><span className={`mr-2 font-medium ${color[n.sentiment]}`}>{n.sentiment}</span>
          <a className="underline" href={safe(n.url)} target="_blank" rel="noreferrer">{n.title}</a>
          <span className="text-slate-400"> · {n.publisher} · {n.published_at?.slice(0, 10)}{n.uncertain && ' · unconfirmed'}</span></p>
      ))}
      {agent.limitations.map((l, i) => <p key={i} className="text-amber-300">⚠ {l}</p>)}
    </div>
  )
}

function Risk({ agent }) {
  if (!agent?.data?.risks) return <Findings agent={agent} />
  const d = agent.data
  const list = (title, items) => <div className="card"><h3 className="font-semibold">{title}</h3><ul className="list-disc pl-5 text-sm">{items.length ? items.map((x) => <li key={x}>{x}</li>) : <li>None detected</li>}</ul></div>
  return <div className="space-y-3">{list('Risks', d.risks)}{list('Conflicting findings', d.conflicts)}{list('Missing or outdated data', d.gaps)}<Findings agent={agent} /></div>
}

export default function Panel({ tab, task }) {
  const a = task.agents
  if (tab === 'Report') return task.report
    ? <article className="card prose-report"><ReactMarkdown remarkPlugins={[remarkGfm]}>{task.report.content}</ReactMarkdown></article>
    : <p className="card">No report yet.</p>
  if (tab === 'Technical') return <div className="space-y-3">{a.technical?.data?.series && <Charts s={a.technical.data.series} />}<Findings agent={a.technical} /></div>
  if (tab === 'Fundamentals') return <Fundamentals agent={a.fundamental} />
  if (tab === 'News') return <News agent={a.news} />
  return <Risk agent={a.risk} />
}
