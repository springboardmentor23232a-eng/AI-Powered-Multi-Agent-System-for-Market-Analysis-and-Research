// Diagram of the Supervisor's LangGraph workflow. Visit counts and task states come from this run's trace, so it shows what really happened.
const N = { understand_request: [20, 20], plan_steps: [220, 20], select_task: [420, 20], check_conflicts: [620, 20], run_agent: [420, 110], validate_output: [420, 200], write_report: [620, 110] }
const W = 160, H = 46
const ST = { done: '#2E9E6B', done_with_warnings: '#E08A00', unavailable: '#C0392B', skipped: '#5B6180', pending: '#5B6180' }

export default function WorkflowGraph({ r }) {
  const visits = {}
  r.log.forEach((e) => { visits[e.node] = (visits[e.node] || 0) + 1 })
  const runs = Object.values(r.tasks).reduce((a, t) => a + t.attempts, 0)
  const retries = Object.values(r.tasks).reduce((a, t) => a + Math.max(0, t.attempts - 1), 0)
  const count = { understand_request: 1, plan_steps: 1, select_task: Object.keys(r.tasks).length + 1, run_agent: runs, validate_output: runs, check_conflicts: 1, write_report: 1 }
  const arrow = 'M0,0 L8,4 L0,8 z'
  const Box = ({ id }) => {
    const [x, y] = N[id], hit = (visits[id] || 0) > 0
    return (
      <g>
        <rect x={x} y={y} width={W} height={H} rx="4" fill={hit ? '#2430D6' : '#f4f5fa'} fillOpacity={hit ? 0.08 : 1} stroke={hit ? '#2430D6' : '#8A90B0'} strokeWidth="1.5" />
        <text x={x + W / 2} y={y + 20} textAnchor="middle" fontSize="12" fontWeight="600" fontFamily="monospace" fill="#0C1030">{id}</text>
        <text x={x + W / 2} y={y + 36} textAnchor="middle" fontSize="11" fill="#5B6180">{hit ? `ran ${count[id]}×` : 'not reached'}</text>
      </g>
    )
  }
  const line = (d, label, lx, ly, anchor = 'middle', dashed) => (
    <g><path d={d} fill="none" stroke="#0C1030" strokeWidth="1.4" strokeLinejoin="round" strokeDasharray={dashed ? '5 4' : undefined} markerEnd="url(#ah)" />{label && <text x={lx} y={ly} fontSize="11" fill="#5B6180" textAnchor={anchor}>{label}</text>}</g>
  )
  return (
    <div>
      <div className="overflow-x-auto"><svg viewBox="0 0 800 275" className="w-full min-w-[640px]" role="img" aria-label="Supervisor LangGraph workflow">
        <defs><marker id="ah" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d={arrow} fill="#0C1030" /></marker></defs>
        <text x="8" y="12" fontSize="11" fill="#5B6180">START</text>
        {line('M180,43 L220,43')}{line('M380,43 L420,43')}
        {line('M580,43 L620,43', 'no tasks left', 600, 14)}
        {line('M500,66 L500,110', 'next task', 508, 92, 'start')}
        {line('M500,156 L500,200')}
        {line('M420,223 L385,223 L385,133 L420,133', 'retry', 378, 182, 'end', retries === 0)}
        {line('M420,236 L250,236 L250,84 L450,84 L450,66', 'task finished: select next', 244, 160, 'end')}
        {line('M700,66 L700,110')}
        {line('M700,156 L700,200')}
        <rect x="660" y="200" width="80" height="30" rx="15" fill="#f4f5fa" stroke="#8A90B0" /><text x="700" y="219" fontSize="11" textAnchor="middle" fill="#5B6180">END</text>
        {Object.keys(N).map((id) => <Box key={id} id={id} />)}
      </svg></div>
      <p className="mb-2 mt-2 text-sm text-mute">This run: {runs} agent execution{runs === 1 ? '' : 's'}, {retries} retr{retries === 1 ? 'y' : 'ies'}. Highlighted boxes ran; the dashed retry arrow means no retry was needed.</p>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {r.plan.filter((p) => r.tasks[p.name]).map((p, i, a) => { const t = r.tasks[p.name], c = ST[t.status] || '#5B6180'; return (
          <span key={p.name} className="flex items-center gap-2"><span className="border px-3 py-1.5" style={{ borderColor: c, color: c }}><b>{p.name}</b> · {t.status.replace(/_/g, ' ')}{t.attempts > 1 ? ` · ${t.attempts} attempts` : ''}</span>{i < a.length - 1 && <span className="text-mute">→</span>}</span>) })}
      </div>
    </div>
  )
}
