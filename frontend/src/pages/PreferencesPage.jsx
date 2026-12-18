import { useEffect, useState } from 'react'
import { Settings2 } from 'lucide-react'
import { Preferences } from '../api'
import { Skeleton } from '../components/Skeleton'
import { Alert, Button, Card, Select } from '../components/ui'

export default function PreferencesPage() {
  const [options, setOptions] = useState(null)
  const [prefs, setPrefs] = useState(null)
  const [draft, setDraft] = useState(null)
  const [msg, setMsg] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([Preferences.options(), Preferences.get()])
      .then(([o, p]) => {
        setOptions(o)
        setPrefs(p)
        setDraft({ market: p.market, analysis_period: p.analysis_period, experience_level: p.experience_level })
      })
      .catch((e) => setError(e.message))
  }, [])

  const save = async () => {
    try {
      const p = await Preferences.update(draft)
      setPrefs(p)
      setMsg({ kind: 'success', text: 'Preferences saved' })
    } catch (e) {
      setMsg({ kind: 'error', text: e.message })
    }
    setTimeout(() => setMsg(null), 2500)
  }

  const dirty = prefs && draft && (draft.market !== prefs.market || draft.analysis_period !== prefs.analysis_period || draft.experience_level !== prefs.experience_level)
  return (
    <div className="enter mx-auto max-w-2xl space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-beige-50">Preferences</h1>
        <p className="mt-1 text-sm text-beige-400">Defaults for search, charts and new research. Experience changes how much detail reports show first.</p>
      </header>
      <Alert>{error}</Alert>
      <Card title="Research defaults" icon={Settings2}>
        {!draft ? (
          <div className="space-y-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-[62px] w-full" />)}</div>
        ) : (
          <div className="space-y-4">
            <Select label="Market" options={options.markets} value={draft.market} onChange={(e) => setDraft({ ...draft, market: e.target.value })} />
            <Select label="Analysis period" options={options.periods} value={draft.analysis_period} onChange={(e) => setDraft({ ...draft, analysis_period: e.target.value })} />
            <Select label="Experience" options={options.experience_levels} value={draft.experience_level} onChange={(e) => setDraft({ ...draft, experience_level: e.target.value })} />
            <Button onClick={save} disabled={!dirty} className="w-full">Save preferences</Button>
            {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
          </div>
        )}
      </Card>
    </div>
  )
}
