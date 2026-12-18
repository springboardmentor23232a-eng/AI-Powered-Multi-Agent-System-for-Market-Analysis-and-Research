import CompareChart, { LINE_COLORS } from './CompareChart'
import { Card } from './ui'
import { mult, num, pct } from '../format'

// The comparison step's table. Every number is the comparison agent's own output; nothing is ranked and nothing is advice.
const DIGITS = { last_close: 2, rsi: 1, beta: 2, risk_points: 0, risk_conflicts: 0 }

function cell(row, v) {
  if (v == null) return 'n/a'
  if (row.fmt === 'text') return String(v)
  if (row.fmt === 'pct') return pct(v)
  if (row.fmt === 'x') return mult(v)
  return num(v, DIGITS[row.key] ?? (Number.isInteger(v) ? 0 : 2))
}

export default function ComparisonPanel({ cmp, detailed }) {
  const cols = cmp.companies
  const groups = cmp.groups
    .map((g) => ({ ...g, rows: cmp.rows.filter((r) => r.group === g.key && Object.values(r.values).some((v) => v != null)) }))
    .filter((g) => g.rows.length)
  const down = cols.filter((c) => c.status !== 'ok')
  return (
    <Card title={`Comparison: ${cols.map((c) => c.ticker).join(' vs ')}`}>
      <p className="text-sm text-beige-300">
        {cols.length} companies measured over {cmp.period}
        {cmp.as_of ? `, as of ${cmp.as_of}` : ''}. Volatility is measured over 1 year. Differences are shown, not ranked: this is not advice.
      </p>
      {down.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm text-amber-300">
          {down.map((c) => (
            <li key={c.ticker}>
              {c.ticker} is unavailable: {c.reason}. The other companies are still compared.
            </li>
          ))}
        </ul>
      )}

      {cmp.stocks.length > 1 && (
        <div className="mt-4">
          <p className="mb-1 text-xs uppercase tracking-wide text-beige-500">Price, rebased to 100 at the start of the period</p>
          <CompareChart stocks={cmp.stocks} height={340} />
        </div>
      )}

      <div className="mt-4 space-y-5">
        {groups.map((g) => (
          <div key={g.key}>
            <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-beige-400">{g.title}</p>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-white/[0.07] text-left text-xs text-beige-500">
                    <th className="py-1.5 pr-3 font-medium">Measure</th>
                    {cols.map((c, i) => (
                      <th key={c.ticker} className={`px-3 py-1.5 text-right font-medium ${c.status === 'ok' ? '' : 'opacity-60'}`}>
                        <span className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ background: LINE_COLORS[i % LINE_COLORS.length] }} />
                        {c.ticker}
                        {c.status !== 'ok' && <span className="block text-[10px] font-normal text-amber-300">unavailable</span>}
                      </th>
                    ))}
                    {detailed && <th className="py-1.5 pl-3 font-medium">Basis</th>}
                  </tr>
                </thead>
                <tbody>
                  {g.rows.map((r) => (
                    <tr key={r.key} className="border-b border-white/[0.05]">
                      <td className="py-1.5 pr-3 text-beige-200">{r.label}</td>
                      {cols.map((c) => (
                        <td key={c.ticker} className={`px-3 py-1.5 text-right tabular-nums ${r.values[c.ticker] == null ? 'text-beige-500' : 'text-beige-50'}`}>
                          {cell(r, r.values[c.ticker])}
                        </td>
                      ))}
                      {detailed && <td className="py-1.5 pl-3 text-xs text-beige-500">{r.basis}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>

      {cmp.notes.length > 0 && (
        <div className="mt-5">
          <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-beige-400">What the numbers say</p>
          <ul className="list-disc space-y-1 pl-5 text-sm text-beige-200">
            {cmp.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </div>
      )}
      {Object.entries(cmp.risk || {}).some(([, r]) => r.top_risks?.length) && (
        <ul className="mt-3 space-y-1 text-sm text-beige-300">
          {Object.entries(cmp.risk).map(([t, r]) => r.top_risks?.length > 0 && (
            <li key={t}>
              <b className="text-beige-50">{t}</b> · main risks: {r.top_risks.join('; ')}
            </li>
          ))}
        </ul>
      )}
      {detailed && cmp.data_gaps?.length > 0 && (
        <ul className="mt-4 list-disc space-y-1 pl-5 text-xs text-beige-400">
          {cmp.data_gaps.map((g) => (
            <li key={g}>{g}</li>
          ))}
        </ul>
      )}
      <p className="mt-4 text-xs text-beige-500">{cmp.disclaimer}</p>
    </Card>
  )
}
