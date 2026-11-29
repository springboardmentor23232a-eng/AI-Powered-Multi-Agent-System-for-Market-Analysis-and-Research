import { currencyMoney } from '../format.js'

// Revenue and net income side by side for each fiscal year.
export default function YearBars({ years, revenue, income, currency }) {
  const W = 640, H = 240, top = 22, bottom = 30
  const max = Math.max(...years.flatMap((y) => [revenue[y] ?? 0, income[y] ?? 0]), 1)
  const slot = W / years.length
  const bw = Math.min(slot * 0.32, 64)
  const h = (v) => (Math.max(v ?? 0, 0) / max) * (H - top - bottom)
  return (
    <div>
      <div className="mb-2 flex gap-5 text-sm">
        <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm bg-cobalt" /> Revenue</span>
        <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm bg-mark ring-1 ring-ink/30" /> Net income</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Revenue and net income by fiscal year">
        <line x1="0" x2={W} y1={H - bottom} y2={H - bottom} stroke="#0C1030" strokeWidth="1" />
        {years.map((y, i) => {
          const cx = slot * i + slot / 2
          return (
            <g key={y}>
              <rect x={cx - bw - 2} y={H - bottom - h(revenue[y])} width={bw} height={h(revenue[y])} fill="#2430D6" />
              <rect x={cx + 2} y={H - bottom - h(income[y])} width={bw} height={h(income[y])} fill="#FFE14D" stroke="#0C1030" strokeOpacity="0.3" />
              <text x={cx - bw / 2 - 2} y={H - bottom - h(revenue[y]) - 5} textAnchor="middle" fontSize="11" fill="#0C1030">{currencyMoney(revenue[y], currency)}</text>
              <text x={cx + bw / 2 + 2} y={H - bottom - h(income[y]) - 5} textAnchor="middle" fontSize="11" fill="#5B6180">{currencyMoney(income[y], currency)}</text>
              <text x={cx} y={H - 9} textAnchor="middle" fontSize="12" fill="#5B6180">FY {y.slice(0, 4)}</text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
