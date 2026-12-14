import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import { MARKETS, api } from '../api.js'
import { useData } from '../data.jsx'
import { fmtDate, fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'
import { toneColor } from '../components/NewsCharts.jsx'

export default function NewsPage() {
  const { prefs, saved } = useData()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [list, setList] = useState(null)
  const [ticker, setTicker] = useState(params.get('ticker') || '')
  const [market, setMarket] = useState(params.get('market') || prefs.market)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { api.newsList().then(setList).catch((e) => setError(e.message)) }, [])

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!ticker.trim()) return setError('Enter a ticker symbol to analyse.')
    setBusy(true)
    try { const a = await api.analyzeNews({ ticker: ticker.trim(), market }); navigate(`/dashboard/news/${a.analysis_id}`) }
    catch (err) { setError(err.message); setBusy(false) }
  }
  const savedHere = saved.filter((s) => s.market === market)

  return (
    <Page title="News and sentiment" aside={list?.length ? `${list.length} ${list.length === 1 ? 'analysis' : 'analyses'}` : null}>
      <p className="max-w-prose font-serif text-lg leading-relaxed text-mute">
        The agent retrieves recent financial news and official company filings from permitted public sources, classifies each story as positive, negative or neutral, picks out earnings, acquisitions and regulatory events, and flags conflicting or unconfirmed reports. Every item keeps its source link and date.
      </p>
      <section className="mt-10">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">Analyse the news for a stock</h2>
        <form onSubmit={submit} className="grid gap-4 sm:grid-cols-[1fr_180px_auto] sm:items-end">
          <div><label htmlFor="n-ticker" className="label">Ticker symbol</label><input id="n-ticker" className="field" value={ticker} onChange={(e) => setTicker(e.target.value)} placeholder="For example AAPL" autoComplete="off" /></div>
          <div><label htmlFor="n-market" className="label">Market</label><select id="n-market" className="field" value={market} onChange={(e) => setMarket(e.target.value)}>{MARKETS.map((m) => <option key={m.id} value={m.id}>{m.id}</option>)}</select></div>
          <button className="btn-cobalt !py-3" disabled={busy}>{busy ? 'Reading the news…' : 'Run analysis'}</button>
        </form>
        <p className="mt-2 text-sm text-mute">Needs an internet connection (SEC EDGAR, Yahoo Finance, Google News). Offline, set NEWS_SOURCE=file and try the ticker DEMO, which reads the synthetic sample in data/news.</p>
        {error && <p role="alert" className="mt-4 flex items-start gap-2.5 border-l-4 border-loss bg-loss/10 px-4 py-3 text-sm font-medium text-loss"><AlertCircle size={18} className="mt-px shrink-0" /> {error}</p>}
        {savedHere.length > 0 && <div className="mt-5"><p className="mb-2 text-sm font-medium">From your watchlist</p><div className="flex flex-wrap gap-2">{savedHere.map((s) => <button key={s.saved_stock_id} onClick={() => { setTicker(s.ticker); setMarket(s.market) }} className="btn-line btn-sm num">{s.ticker}</button>)}</div></div>}
      </section>
      <section className="mt-14">
        <h2 className="mb-3 border-b border-ink pb-2 text-xl font-semibold tracking-tight">Previous analyses</h2>
        {list === null ? <p className="py-4 text-mute">Loading…</p> : list.length === 0 ? <p className="py-4 text-mute">No analyses yet.</p> : (
          <div className="overflow-x-auto"><table className="w-full min-w-[700px] text-left">
            <thead className="text-sm text-mute"><tr><th className="py-2.5 pr-4 font-medium">Company</th><th className="py-2.5 pr-4 font-medium">Newest story</th><th className="py-2.5 pr-4 font-medium">Run</th><th className="py-2.5 pr-4 font-medium">Sentiment</th><th /></tr></thead>
            <tbody className="divide-y divide-line border-y border-line">{list.map((a) => (
              <tr key={a.analysis_id}>
                <td className="py-4 pr-4"><p className="font-medium">{a.company_name}</p><p className="num text-sm text-mute">{a.ticker}, {a.market}</p></td>
                <td className="num whitespace-nowrap py-4 pr-4">{fmtDate(a.as_of)}</td>
                <td className="num whitespace-nowrap py-4 pr-4 text-sm">{fmtDateTime(a.created_at)}</td>
                <td className="py-4 pr-4"><span className="inline-flex items-center gap-2 text-sm font-medium capitalize"><span className="h-2 w-2 rounded-full" style={{ background: toneColor(a.overall_label) }} />{a.overall_label} <span className="num text-mute">{a.overall_score >= 0 ? '+' : ''}{a.overall_score.toFixed(2)}</span></span></td>
                <td className="py-4 text-right"><Link to={`/dashboard/news/${a.analysis_id}`} className="btn-cobalt btn-sm">Open</Link></td>
              </tr>))}</tbody></table></div>)}
      </section>
    </Page>
  )
}
