import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { MARKETS, api } from '../api.js'
import { useData } from '../data.jsx'
import { fmtDate, fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'
import { lvl, lvlColor } from '../components/RiskCharts.jsx'

export default function RiskPage() {
  const { prefs, saved } = useData()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [list, setList] = useState(null)
  const [ticker, setTicker] = useState(params.get('ticker') || '')
  const [market, setMarket] = useState(params.get('market') || prefs.market)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { api.riskList().then(setList).catch((e) => setError(e.message)) }, [])

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!ticker.trim()) return setError('Enter a ticker symbol to analyse.')
    setBusy(true)
    try { const a = await api.analyzeRisk({ ticker: ticker.trim(), market }); navigate(`/dashboard/risk/${a.analysis_id}`) }
    catch (err) { setError(err.message); setBusy(false) }
  }
  const savedHere = saved.filter((s) => s.market === market)

  return (
    <Page title="Risk analysis" aside={list?.length ? `${list.length} ${list.length === 1 ? 'analysis' : 'analyses'}` : null}>
      <p className="max-w-prose font-serif text-lg leading-relaxed text-mute">
        The Risk Agent runs the Fundamental, Technical and News agents on the same stock, then examines historical volatility, maximum drawdown, financial and sector risks and alternative scenarios. It also checks how reliable the combined findings are: it flags where the agents disagree, what information is missing or outdated, and the uncertainty and limitations behind the results.</p>
      <section className="mt-10">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">Assess the risk and reliability for a stock</h2>
        <form onSubmit={submit} className="grid gap-4 sm:grid-cols-[1fr_180px_auto] sm:items-end">
          <div><label htmlFor="r-ticker" className="label">Ticker symbol</label><input id="r-ticker" className="field" value={ticker} onChange={(e) => setTicker(e.target.value)} placeholder="For example AAPL" autoComplete="off" /></div>
          <div><label htmlFor="r-market" className="label">Market</label><select id="r-market" className="field" value={market} onChange={(e) => setMarket(e.target.value)}>{MARKETS.map((m) => <option key={m.id} value={m.id}>{m.id}</option>)}</select></div>
          <button className="btn-cobalt !py-3" disabled={busy}>{busy ? 'Running all agents…' : 'Run analysis'}</button>
        </form>
        <p className="mt-2 text-sm text-mute">This runs three agents plus the risk checks, so it takes longer than a single analysis (about 20 to 60 seconds with live data). Each agent's own analysis is also saved on its page.</p>
        {error && <p role="alert" className="mt-4 flex items-start gap-2.5 border-l-4 border-loss bg-loss/10 px-4 py-3 text-sm font-medium text-loss"><AlertCircle size={18} className="mt-px shrink-0" /> {error}</p>}
        {savedHere.length > 0 && <div className="mt-5"><p className="mb-2 text-sm font-medium">From your watchlist</p><div className="flex flex-wrap gap-2">{savedHere.map((s) => <button key={s.saved_stock_id} onClick={() => { setTicker(s.ticker); setMarket(s.market) }} className="btn-line btn-sm num">{s.ticker}</button>)}</div></div>}
      </section>
      <section className="mt-14">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">Previous analyses</h2>
        {list === null ? <p className="py-4 text-mute">Loading…</p> : list.length === 0 ? <p className="py-4 text-mute">No analyses yet.</p> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[780px] text-left">
            <thead className="text-sm text-mute"><tr><th className="py-2.5 pr-4 font-medium">Company</th><th className="py-2.5 pr-4 font-medium">Prices up to</th><th className="py-2.5 pr-4 font-medium">Run</th><th className="py-2.5 pr-4 font-medium">Risk</th><th className="py-2.5 pr-4 font-medium">Reliability</th><th /></tr></thead>
            <tbody className="divide-y divide-line border-y border-line">{list.map((a) => (
              <tr key={a.analysis_id}>
                <td className="py-4 pr-4"><p className="font-medium">{a.company_name}</p><p className="num text-sm text-mute">{a.ticker}, {a.market}</p></td>
                <td className="num whitespace-nowrap py-4 pr-4">{fmtDate(a.as_of)}</td>
                <td className="num whitespace-nowrap py-4 pr-4 text-sm">{fmtDateTime(a.created_at)}</td>
                <td className="py-4 pr-4"><span className="inline-flex items-center gap-2 text-sm font-medium"><span className="h-2 w-2 rounded-full" style={{ background: lvlColor(lvl(a.risk_score)) }} />{a.verdict} <span className="num text-mute">{a.risk_score}</span></span></td><td className="num py-4 pr-4 text-sm font-medium">{a.reliability_score}/100</td>
                <td className="py-4 text-right"><Link to={`/dashboard/risk/${a.analysis_id}`} className="btn-cobalt btn-sm">Open</Link></td>
              </tr>))}</tbody></table></div>)}
      </section>
    </Page>
  )
}
