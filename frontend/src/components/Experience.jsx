import { useEffect, useState } from 'react'
import { Preferences } from '../api'

// New trader vs professional: plain-language view or full detail. Defaults to the saved preference.
export function useDetailed() {
  const [detailed, setDetailed] = useState(null)
  useEffect(() => {
    Preferences.get()
      .then((p) => setDetailed(p.experience_level === 'professional'))
      .catch(() => setDetailed(false))
  }, [])
  return [detailed ?? false, setDetailed]
}

export function ViewToggle({ detailed, onChange }) {
  const btn = (on, text) =>
    `glass rounded-md px-3 py-1 text-xs font-medium ${on ? 'glass-orange' : 'glass-ghost'}`
  return (
    <div className="inline-flex gap-1 rounded-lg border border-white/10 bg-white/[0.03] p-1 backdrop-blur" role="group" aria-label="Detail level">
      <button className={btn(!detailed)} aria-pressed={!detailed} onClick={() => onChange(false)}>
        Simple
      </button>
      <button className={btn(detailed)} aria-pressed={detailed} onClick={() => onChange(true)}>
        Detailed
      </button>
    </div>
  )
}

const TERMS = {
  trend: ['Rising / Stable / Dropping', 'Our trained model looks at the last 20 trading days (about a month) and says whether the price has been going up, staying flat, or going down.'],
  rsi: ['RSI', 'A 0-100 score of how strongly the price moved recently. Above 70: rose fast (may cool off). Below 30: fell fast (may bounce).'],
  macd: ['MACD', 'Compares a fast and a slow average of the price. Above its signal line means momentum is pointing up; below means down.'],
  ema: ['Moving averages (SMA / EMA)', 'The average price over the last N days. A price above its average usually means the trend is up.'],
  volatility: ['Volatility', 'How much the price swings. Higher volatility means bigger ups and downs - more risk.'],
  drawdown: ['Drawdown', 'How far the price fell from a previous high before recovering. A 30% drawdown means it lost 30% of its value from the peak.'],
  var: ['Value at Risk (VaR 95%)', 'On 95 of 100 past days the stock did not lose more than this in one day; on the other 5 it lost more. A history-based yardstick, not a limit.'],
  beta: ['Beta', 'How much the stock has moved when the market index moved. 1.5 means about 50% bigger swings than the market; below 1 means smaller.'],
  pe: ['P/E ratio', 'Share price divided by yearly earnings per share: how many years of current profit you pay for. Higher can mean more expensive.'],
  roe: ['ROE', 'Profit as a % of the shareholders’ money in the company. Higher means the company uses its money well.'],
  debt: ['Debt-to-equity', 'How much the company has borrowed compared with what its owners put in. High numbers mean more financial risk.'],
  stability: ['Financial stability model', 'A trained model that compares the balance sheet with companies that later went bankrupt. It is a warning light, not a rating.'],
}

export function Glossary({ keys = Object.keys(TERMS) }) {
  return (
    <dl className="grid gap-3 sm:grid-cols-2">
      {keys.map((k) => (
        <div key={k} className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
          <dt className="text-sm font-semibold text-orange-300">{TERMS[k][0]}</dt>
          <dd className="mt-0.5 text-sm text-beige-300">{TERMS[k][1]}</dd>
        </div>
      ))}
    </dl>
  )
}
