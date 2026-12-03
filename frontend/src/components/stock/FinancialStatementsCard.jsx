import { useState } from 'react'

import { formatLarge, formatNumber } from '../../utils/format'
import { Card } from '../ui'
import SourceNote from './SourceNote'

const TABS = [
  { key: 'income_statement', label: 'Income statement' },
  { key: 'balance_sheet', label: 'Balance sheet' },
  { key: 'cash_flow', label: 'Cash flow' },
]

// Per-share values are small numbers; everything else is shown in short form (1.2B).
const PER_SHARE = new Set(['diluted_eps'])

export default function FinancialStatementsCard({ financials }) {
  const [tab, setTab] = useState('income_statement')
  const statement = financials[tab]

  return (
    <Card title="Financial statements" description={`Annual figures in ${financials.currency ?? 'reported currency'}.`}>
      <div role="tablist" className="mb-3 flex gap-1 rounded-lg bg-slate-100 p-1 text-sm">
        {TABS.map((t) => (
          <button key={t.key} role="tab" type="button" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
            className={`flex-1 rounded-md px-3 py-1.5 ${tab === t.key ? 'bg-white font-medium shadow-sm' : 'text-slate-600'}`}>
            {t.label}
          </button>
        ))}
      </div>

      {statement.items.length === 0 ? (
        <p className="text-sm text-slate-500">The provider did not report this statement.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-slate-500">
                <th className="py-2 pr-4 font-medium">Line item</th>
                {statement.periods.map((p) => (
                  <th key={p} className="py-2 pl-4 text-right font-medium">FY {p.slice(0, 4)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {statement.items.map((item) => (
                <tr key={item.key} className="border-b border-slate-100">
                  <td className="py-1.5 pr-4 text-slate-700">{item.label}</td>
                  {item.values.map((v, i) => (
                    <td key={statement.periods[i]} className="py-1.5 pl-4 text-right tabular-nums">
                      {PER_SHARE.has(item.key) ? formatNumber(v) : formatLarge(v)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {financials.missing_items.length > 0 && (
        <p className="mt-3 text-xs text-amber-700">
          Not reported by the provider: {financials.missing_items.join(', ')}.
        </p>
      )}
      <div className="mt-2"><SourceNote source={financials.source} /></div>
    </Card>
  )
}
