import { useEffect, useState } from "react";
import { api } from "../api.js";

const fmt = (n, d = 2) => Number(n).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });

// Scrolling "market watch" strip (NSE-style). Shows only what the backend returned; demo data carries a visible SYNTHETIC badge.
export default function MarketStrip({ market }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    setData(null); setError("");
    api(`/stocks/watch?market=${market}`).then((d) => live && setData(d)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [market]);

  if (error) return <div className="ticker px-4 py-2 text-xs text-slate-200" role="status">Market watch unavailable: {error}</div>;
  if (!data) return <div className="ticker px-4 py-2 text-xs text-slate-300" role="status">Loading market watch…</div>;
  if (!data.items.length) return <div className="ticker px-4 py-2 text-xs text-slate-200" role="status">Market watch unavailable: no symbol could be retrieved from the data provider.</div>;
  const items = [...data.items, ...data.items];           // duplicated so the loop is seamless
  return (
    <section className="ticker" aria-label={`Market watch, ${market}`}>
      <div className="mx-auto flex max-w-7xl items-stretch">
        <div className="flex shrink-0 items-center gap-2 bg-nse-orange px-3 text-xs font-bold uppercase tracking-wide text-white">
          Market watch · {market}
          {data.source?.synthetic && <span className="rounded bg-white/90 px-1.5 py-0.5 text-[10px] text-nse-navy" title={data.source.name}>SYNTHETIC DEMO</span>}
        </div>
        <div className="min-w-0 flex-1 overflow-hidden">
          <div className="ticker-track" aria-hidden={false}>
            {items.map((it, i) => {
              const up = it.change >= 0;
              return (
                <div key={i} className="ticker-item" title={`${it.name} · as of ${it.as_of}`}>
                  <b>{it.ticker}</b><span className="tabular-nums">{fmt(it.price)}</span>
                  <span className={`tabular-nums ${up ? "t-up" : "t-down"}`}>{up ? "▲" : "▼"} {fmt(Math.abs(it.change))} ({up ? "+" : ""}{fmt(it.change_pct)}%)</span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <p className="sr-only">Source: {data.source?.name}. Retrieved {data.source?.retrieved_at}.</p>
    </section>
  );
}
