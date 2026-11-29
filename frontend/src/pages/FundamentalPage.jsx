import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { MARKETS, api } from '../api.js'
import { useData } from '../data.jsx'
import { fmtDate, fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'

export default function FundamentalPage() {
  const { prefs, saved } = useData()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [source, setSource] = useState(null)
  const [list, setList] = useState(null)
  const [ticker, setTicker] = useState(params.get('ticker') || '')
  const [market, setMarket] = useState(params.get('market') || prefs.market)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.marketSource().then(setSource).catch(() => {})
    api.analyses().then(setList).catch((e) => setError(e.message))
  }, [])

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!ticker.trim()) return setError('Enter a ticker symbol to analyse.')
    setBusy(true)
    try {
      const a = await api.analyze({ ticker: ticker.trim(), market })
      navigate(`/dashboard/fundamental/${a.analysis_id}`)
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  const pick = (symbol, m) => { setTicker(symbol); setMarket(m) }
  const sampleHere = source?.symbols?.filter((s) => s.market === market) ?? []
  const savedHere = saved.filter((s) => s.market === market)

  return (
    <Page title="Fundamental analysis" aside={list?.length ? `${list.length} ${list.length === 1 ? 'analysis' : 'analyses'}` : null}>
      <p className="max-w-prose font-serif text-lg leading-relaxed text-mute">
        Enter a company and the agent retrieves its financial statements, works out the main ratios, compares it with its own history and with peers you have collected, and explains what it finds. It describes reported figures and does not give investment advice.
      </p>

      <section className="mt-10">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">Analyse a company</h2>
        <form onSubmit={submit} className="grid gap-4 sm:grid-cols-[1fr_180px_auto] sm:items-end">
          <div>
            <label htmlFor="fa-ticker" className="label">Ticker symbol</label>
            <input id="fa-ticker" className="field" value={ticker} onChange={(e) => setTicker(e.target.value)} placeholder="For example TCS.BO or AAPL" autoComplete="off" />
          </div>
          <div>
            <label htmlFor="fa-market" className="label">Market</label>
            <select id="fa-market" className="field" value={market} onChange={(e) => setMarket(e.target.value)}>
              {MARKETS.map((m) => <option key={m.id} value={m.id}>{m.id}</option>)}
            </select>
          </div>
          <button className="btn-cobalt !py-3" disabled={busy}>{busy ? 'Analysing…' : 'Run analysis'}</button>
        </form>
        <p className="mt-2 text-sm text-mute">The analysis also collects the company's market data, so it appears under Market data as well.</p>

        {error && (
          <p role="alert" className="mt-4 flex items-start gap-2.5 border-l-4 border-loss bg-loss/10 px-4 py-3 text-sm font-medium text-loss">
            <AlertCircle size={18} className="mt-px shrink-0" /> {error}
          </p>
        )}
        {savedHere.length > 0 && (
          <div className="mt-5">
            <p className="mb-2 text-sm font-medium">From your watchlist</p>
            <div className="flex flex-wrap gap-2">{savedHere.map((s) => <button key={s.saved_stock_id} onClick={() => pick(s.ticker, s.market)} className="btn-line btn-sm num">{s.ticker}</button>)}</div>
          </div>
        )}
        {sampleHere.length > 0 && (
          <div className="mt-5">
            <p className="mb-2 text-sm font-medium">Available in the sample dataset for {market}</p>
            <div className="flex flex-wrap gap-2">{sampleHere.map((s) => <button key={s.symbol} onClick={() => pick(s.symbol, s.market)} title={s.name} className="btn-line btn-sm num">{s.symbol}</button>)}</div>
          </div>
        )}
      </section>

      <section className="mt-14">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">Previous analyses</h2>
        {list === null ? <p className="py-4 text-mute">Loading…</p> : list.length === 0 ? (
          <p className="py-4 text-mute">No analyses yet. Choose a company above and select Run analysis.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left">
              <thead className="text-sm text-mute">
                <tr><th className="py-2.5 pr-4 font-medium">Company</th><th className="py-2.5 pr-4 font-medium">Latest fiscal year</th><th className="py-2.5 pr-4 font-medium">Run</th><th className="py-2.5 pr-4 font-medium">Data issues</th><th /></tr>
              </thead>
              <tbody className="divide-y divide-line border-y border-line">
                {list.map((a) => (
                  <tr key={a.analysis_id}>
                    <td className="py-4 pr-4"><p className="font-medium">{a.company_name}</p><p className="num text-sm text-mute">{a.ticker}, {a.market}</p></td>
                    <td className="num whitespace-nowrap py-4 pr-4">Ending {fmtDate(a.fiscal_year)}</td>
                    <td className="num whitespace-nowrap py-4 pr-4 text-sm">{fmtDateTime(a.created_at)}</td>
                    <td className="py-4 pr-4">
                      <span className="inline-flex items-center gap-2 text-sm font-medium"><span className={'h-2 w-2 rounded-full ' + (a.issue_count ? 'bg-amber' : 'bg-gain')} />{a.issue_count ? `${a.issue_count} found` : 'None'}</span>
                    </td>
                    <td className="py-4 text-right"><Link to={`/dashboard/fundamental/${a.analysis_id}`} className="btn-cobalt btn-sm">Open</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </Page>
  )
}
