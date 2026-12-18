import { useRef } from 'react'

// Accessible tabs: arrow keys move between tabs, the active panel is labelled by its tab
export default function Tabs({ tabs, value, onChange, idBase = 'tab' }) {
  const refs = useRef([])
  const onKey = (e, i) => {
    const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!d) return
    e.preventDefault()
    const j = (i + d + tabs.length) % tabs.length
    onChange(tabs[j].id)
    refs.current[j]?.focus()
  }
  return (
    <div role="tablist" className="flex gap-1 overflow-x-auto rounded-xl border border-white/[0.08] bg-ink-900/70 p-1 backdrop-blur">
      {tabs.map((t, i) => {
        const on = t.id === value
        const Icon = t.icon
        return (
          <button
            key={t.id}
            ref={(el) => (refs.current[i] = el)}
            role="tab"
            id={`${idBase}-${t.id}`}
            aria-selected={on}
            aria-controls={`${idBase}-panel-${t.id}`}
            tabIndex={on ? 0 : -1}
            onClick={() => onChange(t.id)}
            onKeyDown={(e) => onKey(e, i)}
            className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-sm font-medium transition-colors ${
              on ? 'bg-orange-500 text-ink-950 shadow-[0_0_18px_rgb(215_242_90/0.25)]' : 'text-beige-300 hover:bg-white/[0.06] hover:text-beige-50'
            }`}
          >
            {Icon && <Icon size={14} aria-hidden />}
            {t.label}
          </button>
        )
      })}
    </div>
  )
}

export function TabPanel({ id, value, idBase = 'tab', children }) {
  if (id !== value) return null
  return (
    <div role="tabpanel" id={`${idBase}-panel-${id}`} aria-labelledby={`${idBase}-${id}`} className="enter">
      {children}
    </div>
  )
}
