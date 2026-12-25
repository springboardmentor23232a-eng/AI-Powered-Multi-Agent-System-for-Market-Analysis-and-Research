import { Badge } from './Badge'

export function Card({ title, actions, children, className = '', id, icon: Icon, bodyClass = 'p-5' }) {
  return (
    <section id={id} className={`panel min-w-0 scroll-mt-24 ${className}`}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] px-5 py-3.5">
          <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-beige-300">
            {Icon ? <Icon size={14} className="text-orange-400" aria-hidden /> : <span className="h-3 w-1 rounded-full bg-orange-500" />}
            {title}
          </h2>
          {actions}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

// Colours come from the glass utilities in index.css
const variants = {
  primary: 'glass glass-orange',
  secondary: 'glass glass-dark',
  danger: 'glass glass-danger',
  ghost: 'glass glass-ghost',
}

export function Button({ variant = 'primary', className = '', ...props }) {
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium ${variants[variant]} ${className}`}
      {...props}
    />
  )
}

export function Field({ label, error, ...props }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-beige-200">{label}</span>
      <input
        className="w-full rounded-xl border border-white/10 bg-ink-950/80 px-3 text-beige-50 placeholder:text-beige-500 py-2 text-sm outline-none focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20"
        {...props}
      />
      {error && <span className="mt-1 block text-xs text-rose-400">{error}</span>}
    </label>
  )
}

export function Select({ label, options, ...props }) {
  return (
    <label className="block">
      {label && <span className="mb-1 block text-sm font-medium text-beige-200">{label}</span>}
      <select
        className="w-full rounded-xl border border-white/10 bg-ink-900 px-3 py-2 text-sm outline-none focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20"
        {...props}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  )
}

export function Alert({ kind = 'error', children }) {
  if (!children) return null
  const styles = {
    error: 'border-rose-500/30 bg-rose-500/10 text-rose-300',
    success: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    info: 'border-orange-500/30 bg-orange-500/10 text-orange-200',
    warning: 'border-amber-500/30 bg-amber-500/10 text-amber-200',
  }
  return <div className={`rounded-lg border px-3 py-2 text-sm ${styles[kind]}`}>{children}</div>
}

export function Spinner({ className = '' }) {
  return (
    <div className={`flex justify-center ${className}`}>
      <div className="h-6 w-6 animate-spin rounded-full border-2 border-white/10 border-t-orange-500" />
    </div>
  )
}

const statusTone = { Pending: 'muted', Processing: 'accent', Completed: 'up', Partial: 'warn', Failed: 'down' }
const statusTitle = { Partial: 'Completed, but at least one requested analysis was unavailable' }

export function StatusBadge({ status }) {
  return (
    <Badge tone={statusTone[status] || 'neutral'} title={statusTitle[status]}>
      {status === 'Processing' && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-orange-400" />}
      {status}
    </Badge>
  )
}

export function Empty({ children }) {
  return <p className="py-6 text-center text-sm text-beige-400">{children}</p>
}
