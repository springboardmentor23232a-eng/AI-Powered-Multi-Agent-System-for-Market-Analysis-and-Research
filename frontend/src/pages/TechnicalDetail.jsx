import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { fmtDateTime } from '../format.js'
import Page from '../components/Page.jsx'
import { Confusion, Importance, Legend, MacdChart, PriceChart, RocChart, RsiChart, VolChart, VolumeChart } from '../components/TechCharts.jsx'

const TABS = ['Summary', 'Charts', 'Indicators', 'AI model']
const TONE = { positive: 'bg-gain', caution: 'bg-amber', neutral: 'bg-mute' }
const f2 = (v, d = 2) => (v == null ? 'n/a' : Number(v).toFixed(d))
const pc = (v) => (v == null ? 'n/a' : (v * 100).toFixed(1) + '%')

function Stat({ label, value }) {
  return <div className="border-t border-ink pt-2"><p className="text-sm text-mute">{label}</p><p className="num mt-0.5 text-xl font-semibold">{value}</p></div>
}

function Summary({ r }) {
  const L = r.latest
  return (
    <div>
      <div className="mb-8 grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
        <Stat label="Trend" value={r.verdict} /><Stat label="Last close" value={f2(L.close)} /><Stat label="RSI (14)" value={f2(L.rsi14, 0)} /><Stat label="Volatility (annual)" value={pc(L.vol_ann20)} />
        <Stat label="1 month" value={pc(L.ret_1m)} /><Stat label="3 months" value={pc(L.ret_3m)} /><Stat label="52-week high" value={f2(L.high_52w)} /><Stat label="52-week low" value={f2(L.low_52w)} />
      </div>
      <ul className="divide-y divide-line border-y border-line">
        {r.conditions.map((s) => (
          <li key={s.name} className="grid gap-1 py-3 sm:grid-cols-[210px_1fr] sm:gap-4">
            <span className="flex items-center gap-2.5 font-semibold"><span className={'h-2.5 w-2.5 rounded-full ' + TONE[s.tone]} />{s.name}</span><span>{s.text}</span>
          </li>))}
      </ul>
      <div className="mt-10 space-y-9">
        {Object.entries(r.sections).map(([t, lines]) => (
          <section key={t}><h3 className="mb-2 text-xl font-semibold tracking-tight">{t}</h3>
            <div className="max-w-prose space-y-2 font-serif text-[17px] leading-[1.7]">{lines.map((x, i) => <p key={i}>{x}</p>)}</div></section>))}
      </div>
      <p className="mt-10 max-w-prose border-l-4 border-line pl-4 text-sm text-mute">{r.disclaimer}</p>
    </div>
  )
}

function Charts({ r }) {
  const c = r.chart
  const [show, setShow] = useState({ sma20: true, sma50: true, sma200: true, ema12: false, ema26: false, bb_up: false })
  const opts = [['sma20', 'SMA 20'], ['sma50', 'SMA 50'], ['sma200', 'SMA 200'], ['ema12', 'EMA 12'], ['ema26', 'EMA 26'], ['bb_up', 'Bollinger bands']]
  const colors = { sma20: '#2430D6', sma50: '#E08A00', sma200: '#C0392B', ema12: '#2E9E6B', ema26: '#8E44AD', bb_up: '#8A90B0' }
  return (
    <div className="space-y-10">
      <section>
        <h3 className="mb-2 text-lg font-semibold">Price and moving averages</h3>
        <div className="mb-2 flex flex-wrap gap-2">{opts.map(([k, l]) => <button key={k} onClick={() => setShow({ ...show, [k]: !show[k] })} className={'btn-sm ' + (show[k] ? 'btn-cobalt' : 'btn-line')}>{l}</button>)}</div>
        <Legend items={[['#0C1030', 'Close'], ...opts.filter(([k]) => show[k]).map(([k, l]) => [colors[k], l])]} />
        <PriceChart c={c} show={show} />
      </section>
      <section><h3 className="mb-2 text-lg font-semibold">Volume</h3><VolumeChart c={c} /></section>
      <section><h3 className="mb-1 text-lg font-semibold">Relative Strength Index (14)</h3><p className="mb-1 text-sm text-mute">Above 70 (red band) is conventionally overbought, below 30 (green band) oversold.</p><RsiChart c={c} /></section>
      <section><h3 className="mb-1 text-lg font-semibold">MACD</h3><Legend items={[['#2430D6', 'MACD'], ['#E08A00', 'Signal']]} /><MacdChart c={c} /></section>
      <section><h3 className="mb-2 text-lg font-semibold">Historical volatility (20-day, annualised)</h3><VolChart c={c} /></section>
    </div>
  )
}

function Indicators({ r }) {
  const L = r.latest
  const rows = [['Close', L.close], ['SMA 20', L.sma20], ['SMA 50', L.sma50], ['SMA 200', L.sma200], ['EMA 12', L.ema12], ['EMA 26', L.ema26], ['RSI (14)', L.rsi14], ['MACD', L.macd], ['MACD signal', L.macd_signal], ['MACD histogram', L.macd_hist], ['ATR (14)', L.atr14], ['Volatility (annual, 20d)', pc(L.vol_ann20)], ['Return 1 month', pc(L.ret_1m)], ['Return 3 months', pc(L.ret_3m)], ['Return 1 year', pc(L.ret_1y)]]
  return <table className="w-full max-w-lg text-left"><tbody className="divide-y divide-line border-y border-line">{rows.map(([k, v]) => <tr key={k}><td className="py-2.5">{k}</td><td className="num py-2.5 text-right font-medium">{typeof v === 'number' ? f2(v) : v ?? 'n/a'}</td></tr>)}</tbody></table>
}

function Model({ r }) {
  const ml = r.ml
  if (!ml?.available) return <p className="text-mute">{ml?.reason || 'The models are not available.'}</p>
  const meta = { trend: { name: 'Trend', yes: 'upward trend', labels: ['not up', 'upward'], q: `Will the indicators show an upward trend in ${ml.horizon_days} trading days?` },
                 volatility: { name: 'Volatility', yes: 'high', labels: ['calm', 'volatile'], q: `Will the next ${ml.horizon_days} days be more volatile than this stock's own 1-year norm?` } }
  return (
    <div className="space-y-12">
      <p className="max-w-prose">Trained on {ml.rows.toLocaleString()} samples from {ml.symbols} S&amp;P 500 stocks ({ml.date_range[0]} to {ml.date_range[1]}), source: {ml.trained_on}. Evaluation is out of time: {ml.split}. Accuracy below is on that unseen later period, next to a naive baseline that always guesses the more common outcome.</p>
      {Object.entries(ml.predictions).map(([k, p]) => {
        const m = meta[k], skill = p.accuracy - p.baseline
        return (
          <section key={k} className="border-t border-ink pt-4">
            <h3 className="text-xl font-semibold tracking-tight">{m.name} model</h3>
            <p className="text-mute">{m.q}</p>
            <div className="mt-4 grid gap-x-6 gap-y-4 sm:grid-cols-5">
              <Stat label={`Probability (${m.yes})`} value={(p.probability * 100).toFixed(0) + '%'} /><Stat label="Test accuracy" value={(p.accuracy * 100).toFixed(1) + '%'} />
              <Stat label="Naive baseline" value={(p.baseline * 100).toFixed(1) + '%'} /><Stat label="ROC AUC" value={p.roc_auc} /><Stat label="F1" value={p.f1} />
            </div>
            <p className={'mt-3 max-w-prose border-l-4 px-4 py-2 text-sm ' + (skill > 0.03 ? 'border-gain bg-gain/10' : 'border-amber bg-amber/10')}>
              {skill > 0.03 ? `This model beats the baseline by ${(skill * 100).toFixed(1)} points on unseen data, so its output carries some information.`
                : 'This model does not clearly beat the naive baseline on unseen data. Short-term price direction is close to unpredictable, so treat this number as informational only.'}
            </p>
            <div className="mt-6 grid gap-8 lg:grid-cols-[260px_auto_1fr]">
              <div><p className="mb-1 text-sm font-medium">ROC curve</p><RocChart roc={p.roc} auc={p.roc_auc} /></div>
              <div><p className="mb-2 text-sm font-medium">Confusion matrix ({p.test_rows.toLocaleString()} test samples)</p><Confusion m={p.confusion} labels={m.labels} /></div>
              <div><p className="mb-2 text-sm font-medium">What the model relies on</p><Importance rows={p.importance} /></div>
            </div>
          </section>)
      })}
    </div>
  )
}

export default function TechnicalDetail() {
  const { id } = useParams()
  const [a, setA] = useState(null)
  const [err, setErr] = useState('')
  const [tab, setTab] = useState(TABS[0])
  useEffect(() => { api.technical(id).then(setA).catch((e) => setErr(e.message)) }, [id])
  if (err) return <Page title="Technical analysis"><p className="text-loss">{err}</p><Link to="/dashboard/technical" className="btn-line mt-4 inline-block">Back</Link></Page>
  if (!a) return <Page title="Technical analysis"><p className="text-mute">Loading…</p></Page>
  const r = a.result
  return (
    <Page title={`${a.company_name} (${a.ticker})`} aside={`Prices up to ${a.as_of}`}>
      <p className="mb-6 text-sm text-mute"><Link to="/dashboard/technical" className="underline">All technical analyses</Link> · {a.market} · {a.source} · run {fmtDateTime(a.created_at)}</p>
      {r.live && <p className="mb-6 border-l-4 border-cobalt bg-cobalt/10 px-4 py-3 text-sm"><b>Live price {r.live.price.toFixed(2)} {r.live.currency || ''}</b>{r.live.previous_close ? ` (${((r.live.price / r.live.previous_close - 1) * 100).toFixed(2)}% vs previous close)` : ''} · {r.live.source} · fetched {fmtDateTime(r.live.fetched_at)}. The indicators below use daily bars up to {r.as_of}.</p>}
      <div role="tablist" className="mb-8 flex flex-wrap gap-1 border-b border-ink">{TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={'px-4 py-2.5 text-sm font-semibold ' + (tab === t ? 'bg-ink text-white' : 'hover:bg-line')}>{t}</button>)}</div>
      {tab === 'Summary' && <Summary r={r} />}{tab === 'Charts' && <Charts r={r} />}{tab === 'Indicators' && <Indicators r={r} />}{tab === 'AI model' && <Model r={r} />}
    </Page>
  )
}
