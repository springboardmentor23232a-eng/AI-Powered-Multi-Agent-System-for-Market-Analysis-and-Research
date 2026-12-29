import { useEffect, useState } from "react";
import { api } from "../api.js";

export default function StartResearch({ options, prefs, onStarted }) {
  const [ticker, setTicker] = useState("");
  const [market, setMarket] = useState(prefs.market);
  const [period, setPeriod] = useState(prefs.analysis_period);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [text, setText] = useState("");
  const [understood, setUnderstood] = useState(null);
  // follow the saved preferences whenever they change
  useEffect(() => { setMarket(prefs.market); setPeriod(prefs.analysis_period); }, [prefs]);

  async function understand() {
    if (!text.trim()) return;
    setUnderstood(null);
    try {
      const r = await api("/research/parse", { method: "POST", body: { text } });
      setUnderstood(r);
      if (r.understood) { setTicker(r.ticker); setMarket(r.market); setPeriod(r.period); }
    } catch (err) { setUnderstood({ understood: false, message: err.message, assumptions: [] }); }
  }

  async function submit(e) {
    e.preventDefault();
    if (!ticker.trim()) return setMsg({ ok: false, text: "Enter a ticker symbol, e.g. AAPL or RELIANCE." });
    setBusy(true); setMsg(null);
    try {
      const t = await api("/research", { method: "POST", body: { ticker: ticker.trim(), market, analysis_period: period } });
      setMsg({ ok: true, text: `Research started for ${t.company_name} (${t.ticker}).` });
      setTicker("");
      onStarted();
    } catch (err) { setMsg({ ok: false, text: err.message }); }
    finally { setBusy(false); }
  }

  return (
    <section className="card">
      <h2 className="section-title mb-3">Start new research</h2>
      <div className="mb-3">
        <label className="label" htmlFor="rs-text">Or describe it in words</label>
        <div className="flex gap-2">
          <input id="rs-text" className="input" placeholder="e.g. analyse Reliance risk over 1 year" value={text}
                 onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); understand(); } }} />
          <button type="button" className="btn-ghost" onClick={understand}>Understand</button>
        </div>
        {understood && (
          <div className={`mt-2 text-sm ${understood.understood ? "text-green-700" : "text-amber-700"}`} role="status">
            <p>{understood.message}</p>
            {understood.assumptions?.map((a, i) => <p key={i} className="text-xs">Assumed: {a}</p>)}
            {understood.understood && <p className="text-xs text-gray-500">The form below is filled in - check it, then press Start research.</p>}
          </div>
        )}
      </div>
      <form onSubmit={submit} className="space-y-3">
        <div>
          <label className="label" htmlFor="rs-ticker">Ticker symbol</label>
          <input id="rs-ticker" className="input" placeholder="e.g. AAPL, TCS" value={ticker} onChange={(e) => setTicker(e.target.value)} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label" htmlFor="rs-market">Market</label>
            <select id="rs-market" className="input" value={market} onChange={(e) => setMarket(e.target.value)}>
              {options.markets.map((m) => <option key={m.code} value={m.code}>{m.code}</option>)}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="rs-period">Period</label>
            <select id="rs-period" className="input" value={period} onChange={(e) => setPeriod(e.target.value)}>
              {options.periods.map((p) => <option key={p.code} value={p.code}>{p.label}</option>)}
            </select>
          </div>
        </div>
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Starting…" : "Start research"}</button>
        {msg && <p className={`text-sm ${msg.ok ? "text-green-700" : "text-red-600"}`} role="status">{msg.text}</p>}
      </form>
    </section>
  );
}
