export function Card({ title, actions, children, className = '', id }) {
  return (
    <section id={id} className={`rounded-xl border border-ink-700 bg-ink-900/90 shadow-lg shadow-black/40 ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-ink-800 px-5 py-3">
          <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-beige-400"><span className="h-3 w-1 rounded-full bg-orange-500" />{title}</h2>
          {actions}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}

const variants = {
  primary: 'bg-orange-500 font-semibold text-ink-950 hover:bg-orange-400 disabled:bg-orange-500/30 disabled:text-ink-950/60',
  secondary: 'border border-ink-600 bg-ink-900 text-beige-200 hover:bg-ink-800 disabled:text-beige-500',
  danger: 'text-rose-400 hover:bg-rose-500/10',
  ghost: 'text-beige-300 hover:bg-ink-800',
}

export function Button({ variant = 'primary', className = '', ...props }) {
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed ${variants[variant]} ${className}`}
      {...props}
    />
  )
}

export function Field({ label, error, ...props }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-beige-200">{label}</span>
      <input
        className="w-full rounded-lg border border-ink-600 bg-ink-950 px-3 text-beige-50 placeholder:text-beige-500 py-2 text-sm outline-none focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20"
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
        className="w-full rounded-lg border border-ink-600 bg-ink-900 px-3 py-2 text-sm outline-none focus:border-orange-500 focus:ring-2 focus:ring-orange-500/20"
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
      <div className="h-6 w-6 animate-spin rounded-full border-2 border-ink-600 border-t-orange-500" />
    </div>
  )
}

const statusStyles = {
  Pending: 'bg-ink-800 text-beige-300 ring-1 ring-ink-600',
  Processing: 'bg-orange-500/15 text-orange-300 ring-1 ring-orange-500/40',
  Completed: 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30',
  Failed: 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30',
}

export function StatusBadge({ status }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${statusStyles[status] || ''}`}>
      {status === 'Processing' && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-orange-400" />}
      {status}
    </span>
  )
}

export function Empty({ children }) {
  return <p className="py-6 text-center text-sm text-beige-400">{children}</p>
}
