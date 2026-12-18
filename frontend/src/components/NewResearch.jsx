import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Research } from '../api'
import { Sparkles } from 'lucide-react'
import { Alert, Button, Card } from './ui'

function Chip({ label, value }) {
  return (
    <span className="rounded-full border border-white/10 bg-white/[0.03] px-2.5 py-1 text-xs text-beige-200">
      <span className="text-beige-500">{label}:</span> {value}
    </span>
  )
}

// Which agents will run, which only support another one, and which are not needed (and why)
function Routing({ plan }) {
  const groups = [
    ['Will run', plan.steps.filter((s) => s.role === 'requested' || s.role === 'always'), 'text-orange-400'],
    ['Supporting: used by the risk analysis, not the focus', plan.steps.filter((s) => s.role === 'supporting'), 'text-beige-200'],
    ['Not needed for this request (will not run)', plan.steps.filter((s) => s.role === 'not_needed'), 'text-beige-500'],
  ].filter(([, list]) => list.length)
  let n = 0
  return (
    <div>
      <p className="mb-2 text-xs uppercase tracking-wide text-beige-500">Routing</p>
      <div className="space-y-3">
        {groups.map(([title, list, cls]) => (
          <div key={title}>
            <p className={`mb-1 text-xs font-medium ${cls}`}>{title}</p>
            <ol className={`space-y-1.5 ${title.startsWith('Not needed') ? 'opacity-60' : ''}`}>
              {list.map((s) => {
                const ran = title.startsWith('Not needed') ? null : ++n
                return (
                  <li key={s.step} className="flex gap-3 text-sm">
                    <span className="w-5 text-right text-beige-500">{ran ? `${ran}.` : '–'}</span>
                    <span>
                      <span className="font-medium text-beige-50">{s.label}</span> <span className="text-beige-500">→ {s.agent}</span>
                      {s.availability === 'unavailable' && <span className="text-[11px] text-amber-300"> · not available for this data source</span>}
                      <span className="block text-xs text-beige-400">{s.reason}</span>
                    </span>
                  </li>
                )
              })}
            </ol>
          </div>
        ))}
      </div>
      {plan.note && <p className="mt-2 text-xs text-beige-400">{plan.note}</p>}
    </div>
  )
}

export default function NewResearch({ initialText = '', footer = true }) {
  const navigate = useNavigate()
  const [text, setText] = useState(initialText)
  const [pick, setPick] = useState(null) // {ticker, market} chosen from an ambiguous list
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [demo, setDemo] = useState(false)
  const [sim, setSim] = useState({ technical: 'none', fundamental: 'none', news: 'none' })

  useEffect(() => {
    Research.capabilities().then((c) => setDemo(!!c.demo_faults_enabled)).catch(() => {})
  }, [])

  const understand = async (choice = null, override = null) => {
    const requestText = override ?? text
    setBusy(true)
    setError('')
    try {
      const r = await Research.parse({ request_text: requestText, ...(choice ? { choice_ticker: choice.ticker, choice_market: choice.market } : {}) })
      setPick(choice)
      setRes(r)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  // A request typed in the command palette (Ctrl+K) arrives here and goes straight to "Understand request"
  const asked = useRef('')
  useEffect(() => {
    const q = initialText.trim()
    if (!q || asked.current === q) return
    asked.current = q
    setText(q)
    setRes(null)
    setPick(null)
    understand(null, q)
  }, [initialText])

  const start = async () => {
    setBusy(true)
    setError('')
    try {
      const task = await Research.start({
        request_text: text,
        ...(pick ? { choice_ticker: pick.ticker, choice_market: pick.market } : {}),
        ...(demo && Object.values(sim).some((v) => v !== 'none')
          ? { simulate: Object.fromEntries(Object.entries(sim).filter(([, v]) => v !== 'none')) }
          : {}),
      })
      navigate(`/research/${task.task_id}`)
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  const o = res?.outcome
  const p = o?.parsed
  return (
    <Card title="New research" icon={Sparkles}>
      <p className="mb-3 text-sm text-beige-400">Describe what you want in your own words. The Supervisor works out the steps and assigns them to the agents.</p>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          value={text}
          onChange={(e) => {
            setText(e.target.value)
            setRes(null)
            setPick(null)
          }}
          onKeyDown={(e) => e.key === 'Enter' && text.trim() && understand()}
          maxLength={500}
          placeholder="e.g. Analyse Infosys vs TCS, focus on risk, last 1 year"
          className="w-full rounded-xl border border-white/10 bg-ink-950/70 px-3 py-2 text-sm text-beige-50 placeholder:text-beige-500 focus:border-orange-500 focus:outline-none"
        />
        <Button onClick={() => understand()} disabled={busy || !text.trim()}>
          Understand request
        </Button>
      </div>
      {demo && (
        <div className="mt-3 rounded-lg border border-dashed border-white/10 p-3 text-xs text-beige-400">
          <p className="mb-2 font-medium text-beige-300">Demo mode · Simulate failure (to show retries and gaps)</p>
          <div className="flex flex-wrap gap-4">
            {[['technical', 'Technical'], ['fundamental', 'Fundamental'], ['news', 'News']].map(([k, label]) => (
              <label key={k} className="flex items-center gap-2">
                {label}
                <select value={sim[k]} onChange={(e) => setSim({ ...sim, [k]: e.target.value })} className="rounded border border-white/10 bg-white/[0.03] px-2 py-1 text-beige-100">
                  <option value="none">none</option>
                  <option value="fail_once">fail once</option>
                  <option value="fail_always">always fail</option>
                  <option value="incomplete">incomplete</option>
                </select>
              </label>
            ))}
          </div>
        </div>
      )}
      <div className="mt-3">
        <Alert>{error}</Alert>
      </div>

      {o?.status === 'not_understood' && <Alert kind="warning">{o.message}</Alert>}
      {o?.status === 'ambiguous' && (
        <div className="mt-3">
          <p className="text-sm text-beige-200">{o.message || 'Which company did you mean?'}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {o.choices.map((c) => (
              <button key={`${c.ticker}:${c.market}`} onClick={() => understand(c)} className="glass glass-dark rounded-lg px-3 py-1.5 text-sm">
                {c.name} <span className="text-beige-400">({c.ticker}, {c.market})</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {o?.status === 'ok' && res.plan && (
        <div className="mt-4 space-y-4">
          <div>
            <p className="mb-2 text-xs uppercase tracking-wide text-beige-500">What I understood</p>
            <div className="flex flex-wrap gap-2">
              <Chip label="Company" value={`${p.company_name || p.ticker} (${p.ticker})`} />
              <Chip label="Market" value={p.market} />
              <Chip label="Period" value={p.period} />
              <Chip label="Request" value={res.plan.scope} />
              {p.peers.length > 0 && <Chip label="Compare with" value={p.peers.map((x) => x.name || x.ticker).join(', ')} />}
            </div>
            {p.assumptions
              .filter((a) => !a.startsWith('Also listed on'))
              .map((a) => (
                <p key={a} className="mt-1 text-xs text-amber-300">Assumed: {a}</p>
              ))}
            {p.also_listed?.length > 0 && (
              <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-beige-400">
                Also listed on:
                {p.also_listed.map((c) => (
                  <button key={`${c.ticker}:${c.market}`} type="button" onClick={() => understand(c)} className="rounded-full border border-white/10 px-2 py-0.5 text-beige-200 hover:border-orange-500 hover:text-orange-400" title={`Use ${c.name} on ${c.market} instead`}>
                    {c.market} - change
                  </button>
                ))}
              </p>
            )}
            {p.not_understood.map((a) => (
              <p key={a} className="mt-1 text-xs text-rose-300">Not understood: {a}</p>
            ))}
          </div>
          <Routing plan={res.plan} />
          <Button onClick={start} disabled={busy}>
            Start research
          </Button>
        </div>
      )}
      {footer && <p className="mt-4 text-xs text-beige-500">Prefer to pick a stock directly? Use “Research a stock” (advanced) below.</p>}
    </Card>
  )
}
