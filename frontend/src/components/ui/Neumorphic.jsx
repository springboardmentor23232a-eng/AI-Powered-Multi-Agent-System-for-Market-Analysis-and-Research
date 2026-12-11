import React from 'react';
import Spinner from './Spinner';

export function NeumorphicCard({ children, className = '', inset = false, ...props }) {
  return (
    <div
      className={`${inset ? 'neu-inset' : 'neu-card'} p-5 animate-neu-enter ${className}`}
      {...props}
    >
      {children}
    </div>
  );
}

export function NeumorphicButton({
  children,
  variant = 'secondary',
  className = '',
  ...props
}) {
  const cls = variant === 'primary' ? 'btn-primary' : 'btn-secondary';
  return (
    <button className={`${cls} ${className}`} {...props}>
      {children}
    </button>
  );
}

export function NeumorphicInput({ className = '', error = false, ...props }) {
  return (
    <input
      className={`input-base ${error ? 'input-error' : ''} ${className}`}
      {...props}
    />
  );
}

export function NeumorphicSelect({ className = '', children, ...props }) {
  return (
    <select className={`input-base cursor-pointer ${className}`} {...props}>
      {children}
    </select>
  );
}

export function NeumorphicSidebar({ children, className = '', ...props }) {
  return (
    <aside
      className={`w-full md:w-64 lg:w-72 bg-[#eef2f7] border-r border-slate-200/80 shadow-[6px_0_18px_rgba(180,192,210,0.35)] flex flex-col justify-between shrink-0 md:sticky md:top-0 md:h-screen z-30 select-none ${className}`}
      {...props}
    >
      {children}
    </aside>
  );
}

export function NeumorphicMetricCard({
  label,
  value,
  delta,
  positive = true,
  icon: Icon,
  className = '',
}) {
  return (
    <NeumorphicCard className={`p-4 flex flex-col justify-between gap-2 ${className}`}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500">{label}</span>
        {Icon && (
          <div className="h-8 w-8 rounded-xl neu-inset flex items-center justify-center text-blue-600">
            <Icon className="h-4 w-4" />
          </div>
        )}
      </div>
      <div className="text-xl font-bold text-slate-900 font-mono tracking-tight">
        {value}
      </div>
      {delta !== undefined && delta !== null && (
        <span
          className={`inline-flex w-fit items-center rounded-full px-2 py-0.5 text-[11px] font-semibold ${
            positive
              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
              : 'bg-red-50 text-red-700 border border-red-200'
          }`}
        >
          {delta}
        </span>
      )}
    </NeumorphicCard>
  );
}

export function NeumorphicTable({ columns = [], children, className = '' }) {
  return (
    <div className={`overflow-x-auto rounded-2xl neu-inset p-1 ${className}`}>
      <table className="w-full text-left text-xs">
        {columns.length > 0 && (
          <thead className="text-[11px] uppercase tracking-wider text-slate-500 border-b border-slate-200/80">
            <tr>
              {columns.map((col, idx) => (
                <th key={idx} className="py-2.5 px-3 font-semibold">
                  {col}
                </th>
              ))}
            </tr>
          </thead>
        )}
        <tbody className="divide-y divide-slate-200/70 text-slate-800">{children}</tbody>
      </table>
    </div>
  );
}

export function NeumorphicModal({ open = true, onClose, title, children, className = '' }) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 backdrop-blur-sm p-4 animate-neu-enter"
      onClick={onClose}
    >
      <div
        className={`neu-card w-full max-w-4xl max-h-[90vh] overflow-y-auto p-6 ${className}`}
        onClick={(e) => e.stopPropagation()}
      >
        {title && <h2 className="text-lg font-bold text-slate-900 mb-4">{title}</h2>}
        {children}
      </div>
    </div>
  );
}

export function NeumorphicTabs({ tabs = [], activeTab, onChange, className = '' }) {
  return (
    <div className={`flex flex-wrap gap-2 p-1.5 rounded-2xl neu-inset ${className}`}>
      {tabs.map((tab) => {
        const active = tab.id === activeTab;
        return (
          <button
            key={tab.id}
            type="button"
            onClick={() => onChange?.(tab.id)}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold transition-all duration-150 ${
              active
                ? 'bg-blue-600 text-white shadow-[3px_3px_8px_rgba(37,99,235,0.3)]'
                : 'text-slate-600 hover:text-slate-900 hover:bg-white/60'
            }`}
          >
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}

export function NeumorphicLoader({ label = 'Loading analytical telemetry...' }) {
  return (
    <div className="neu-card p-8 flex flex-col items-center justify-center gap-3 text-center">
      <Spinner className="h-6 w-6 text-blue-600" />
      <p className="text-xs font-medium text-slate-500">{label}</p>
    </div>
  );
}

export function NeumorphicChartContainer({ title, subtitle, actions, children, className = '' }) {
  return (
    <NeumorphicCard className={`p-5 ${className}`}>
      {(title || subtitle || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4 pb-3 border-b border-slate-200/80">
          <div>
            {title && <h3 className="text-sm font-bold text-slate-900">{title}</h3>}
            {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </NeumorphicCard>
  );
}
