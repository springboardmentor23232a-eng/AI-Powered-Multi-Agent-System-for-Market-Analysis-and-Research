import { useEffect, useMemo, useRef, useState } from "react";
import Plotly from "plotly.js-dist-min";
import { useApi } from "../hooks";
import { dateTimeOf } from "../format";
import "./technical.css";

const UP = "#00b386";
const DOWN = "#eb5b3c";
const PERIODS = [["6mo", "6M"], ["1y", "1Y"], ["5y", "5Y"]];
const OVERLAYS = [
  ["sma20", "SMA 20", "#7c5cff"], ["sma50", "SMA 50", "#d98a06"], ["sma200", "SMA 200", "#eb5b3c"],
  ["ema12", "EMA 12", "#2b8cff"], ["ema26", "EMA 26", "#8a6d3b"],
];
const SIGNAL_WORD = { bullish: "Bullish", bearish: "Bearish", neutral: "Neutral", unavailable: "Not available", caution: "Caution" };

const n = (v, d = 2) => (v == null ? "—" : Number(v).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }));
const pc = (v, d = 1) => (v == null ? "—" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%`);

const AXIS = { gridcolor: "rgba(28,28,40,0.07)", zeroline: false, linecolor: "#e8e8ed", tickfont: { color: "#7c7e8c" } };
const BASE = {
  paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
  margin: { l: 8, r: 48, t: 8, b: 28 },
  font: { family: "Inter, system-ui, sans-serif", size: 11, color: "#7c7e8c" },
  hovermode: "x unified", showlegend: false,
  xaxis: { ...AXIS, type: "date", showgrid: false, rangeslider: { visible: false } },
};

function Plot({ traces, layout, height }) {
  const ref = useRef(null);
  const [failure, setFailure] = useState("");
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    try {
      setFailure("");
      Promise.resolve(Plotly.react(el, traces, { ...BASE, ...layout, height }, { displayModeBar: false, responsive: true }))
        .catch((e) => setFailure(String(e?.message || e)));
    } catch (e) {
      setFailure(String(e?.message || e));
    }
  }, [traces, layout, height]);
  useEffect(() => {
    const el = ref.current;
    return () => el && Plotly.purge(el);
  }, []);
  return (
    <>
      {failure && <div className="notice notice-warn">The chart could not be drawn: {failure}</div>}
      <div ref={ref} style={{ width: "100%", height }} />
    </>
  );
}

const line = (name, x, y, color, extra = {}) => ({
  type: "scatter", mode: "lines", name, x, y, line: { color, width: 1.6 }, connectgaps: false, ...extra,
});

export default function TechnicalCard({ ticker, market, currency }) {
  const [period, setPeriod] = useState("1y");
  const [nonce, setNonce] = useState(0);
  const [on, setOn] = useState({ sma20: false, sma50: true, sma200: true, ema12: false, ema26: false });
  const res = useApi(`/market/${encodeURIComponent(ticker)}/technical?market=${market}&period=${period}`, nonce);
  const d = res.data;
  const s = d?.series;

  const priceTraces = useMemo(() => {
    if (!s) return [];
    const t = [line("Close", s.dates, s.close, "#1f2233", { line: { color: "#1f2233", width: 2 } })];
    OVERLAYS.forEach(([key, label, color]) => { if (on[key]) t.push(line(label, s.dates, s[key], color)); });
    return t;
  }, [s, on]);
  const priceLayout = useMemo(() => ({
    showlegend: true, legend: { orientation: "h", y: 1.12, x: 0 }, margin: { l: 8, r: 56, t: 24, b: 28 },
    yaxis: { ...AXIS, side: "right", autorange: true },
  }), []);

  const rsiTraces = useMemo(() => (s ? [line("RSI 14", s.dates, s.rsi, "#7c5cff")] : []), [s]);
  const rsiLayout = useMemo(() => ({
    yaxis: { ...AXIS, side: "right", range: [0, 100], tickvals: [0, 30, 50, 70, 100] },
    shapes: [
      { type: "rect", xref: "paper", x0: 0, x1: 1, y0: 70, y1: 100, fillcolor: "rgba(235,91,60,0.06)", line: { width: 0 } },
      { type: "rect", xref: "paper", x0: 0, x1: 1, y0: 0, y1: 30, fillcolor: "rgba(0,179,134,0.06)", line: { width: 0 } },
      { type: "line", xref: "paper", x0: 0, x1: 1, y0: 70, y1: 70, line: { color: DOWN, width: 1, dash: "dot" } },
      { type: "line", xref: "paper", x0: 0, x1: 1, y0: 30, y1: 30, line: { color: UP, width: 1, dash: "dot" } },
    ],
  }), []);

  const macdTraces = useMemo(() => {
    if (!s) return [];
    return [
      { type: "bar", name: "Histogram", x: s.dates, y: s.macd_hist,
        marker: { color: s.macd_hist.map((v) => (v == null ? "rgba(0,0,0,0)" : v >= 0 ? "rgba(0,179,134,0.45)" : "rgba(235,91,60,0.45)")) } },
      line("MACD", s.dates, s.macd, "#2b8cff"),
      line("Signal", s.dates, s.macd_signal, "#d98a06"),
    ];
  }, [s]);
  const macdLayout = useMemo(() => ({
    showlegend: true, legend: { orientation: "h", y: 1.18, x: 0 }, margin: { l: 8, r: 56, t: 22, b: 28 },
    yaxis: { ...AXIS, side: "right", zeroline: true, zerolinecolor: "#c9cbd6" },
  }), []);

  const volTraces = useMemo(() => (s ? [line("20-day", s.dates, s.hv20, "#2b8cff"), line("60-day", s.dates, s.hv60, "#d98a06")] : []), [s]);
  const volLayout = useMemo(() => ({
    showlegend: true, legend: { orientation: "h", y: 1.18, x: 0 }, margin: { l: 8, r: 56, t: 22, b: 28 },
    yaxis: { ...AXIS, side: "right", ticksuffix: "%" },
  }), []);

  const periodControl = (
    <div className="segmented" role="group" aria-label="Time period">
      {PERIODS.map(([v, label]) => (
        <button key={v} className={period === v ? "is-on" : ""} onClick={() => setPeriod(v)}>{label}</button>
      ))}
    </div>
  );
  const head = (sub) => (
    <div className="panel-head">
      <div>
        <h2 className="panel-title">Technical analysis</h2>
        <p className="panel-sub">{sub}</p>
      </div>
      <div className="ta-controls">{periodControl}</div>
    </div>
  );

  if (res.loading) {
    return <section className="panel">{head("Calculating indicators")}<div className="skeleton" style={{ height: 240, borderRadius: 12 }} /></section>;
  }
  if (res.error) {
    return <section className="panel">{head("Not available")}<div className="notice notice-warn">Technical analysis unavailable: {res.error}</div></section>;
  }

  const a = d.assessment;
  const ind = d.indicators;
  const t = d.trend;
  const price = d.price;
  const gap = (m) => (m == null ? "" : `Price is ${Math.abs((price / m - 1) * 100).toFixed(1)}% ${price >= m ? "above" : "below"}`);
  const rsiZone = ind.rsi == null ? "" : ind.rsi >= 70 ? "Overbought zone" : ind.rsi <= 30 ? "Oversold zone" : "Neutral zone";
  const active = d.conditions.filter((c) => c.active);

  return (
    <section className="panel">
      {head(`Daily prices to ${d.as_of} (${d.rows_used} trading days used). Indicators describe history, not the future.`)}

      <div className="ta-verdict-row">
        <span className={`ta-verdict ${a.verdict}`}>{a.label}</span>
        <p className="ta-summary">{a.summary}</p>
      </div>

      <div className="ta-votes">
        {a.votes.map((v) => (
          <div className="ta-vote" key={v.id}>
            <h4><span className={`ta-dot ${v.signal}`} />{v.label}: {SIGNAL_WORD[v.signal]}</h4>
            <p>{v.detail}</p>
          </div>
        ))}
      </div>

      <div className="ta-tiles">
        {[["sma20", "SMA 20"], ["sma50", "SMA 50"], ["sma200", "SMA 200"], ["ema12", "EMA 12"], ["ema26", "EMA 26"]].map(([k, label]) => (
          <div className="ta-tile" key={k}>
            <span className="stat-label">{label}</span>
            <div className="stat-value display">{n(ind[k])}</div>
            <small>{ind[k] == null ? "Not enough history" : gap(ind[k])}</small>
          </div>
        ))}
        <div className="ta-tile">
          <span className="stat-label">RSI (14)</span>
          <div className="stat-value display">{n(ind.rsi, 1)}</div>
          <small>{rsiZone}</small>
        </div>
        <div className="ta-tile">
          <span className="stat-label">MACD (12, 26, 9)</span>
          <div className="stat-value display">{n(ind.macd, 3)}</div>
          <small>Signal {n(ind.macd_signal, 3)}, histogram {n(ind.macd_hist, 3)}</small>
        </div>
        <div className="ta-tile">
          <span className="stat-label">Volatility 20-day</span>
          <div className="stat-value display">{ind.hv20 == null ? "—" : `${(ind.hv20 * 100).toFixed(1)}%`}</div>
          <small>{ind.vol_percentile == null ? "Annualised" : `Higher than ${(ind.vol_percentile * 100).toFixed(0)}% of the past year`}</small>
        </div>
        <div className="ta-tile">
          <span className="stat-label">Volatility 60-day</span>
          <div className="stat-value display">{ind.hv60 == null ? "—" : `${(ind.hv60 * 100).toFixed(1)}%`}</div>
          <small>Annualised</small>
        </div>
      </div>

      <div className="ta-chart-head">
        <h3>Price with moving averages</h3>
        <div className="ta-toggles">
          {OVERLAYS.map(([key, label]) => (
            <button key={key} type="button" className={`chip ${on[key] ? "ta-chip-on" : ""}`}
              onClick={() => setOn({ ...on, [key]: !on[key] })}>{label}</button>
          ))}
        </div>
      </div>
      <Plot traces={priceTraces} layout={priceLayout} height={340} />

      <div className="ta-chart-head"><h3>RSI (14)</h3><span className="hint">Above 70 is overbought, below 30 is oversold.</span></div>
      <Plot traces={rsiTraces} layout={rsiLayout} height={170} />

      <div className="ta-chart-head"><h3>MACD (12, 26, 9)</h3><span className="hint">Bars show MACD minus its signal line.</span></div>
      <Plot traces={macdTraces} layout={macdLayout} height={200} />

      <div className="ta-chart-head"><h3>Historical volatility (annualised)</h3></div>
      <Plot traces={volTraces} layout={volLayout} height={170} />

      <h3 className="fa-sub">Price trend</h3>
      <div className="table-wrap">
        <table className="fin-table">
          <thead>
            <tr><th>1 month</th><th>3 months</th><th>6 months</th><th>1 year</th><th>From 52-week high</th><th>From 52-week low</th><th>Largest fall ({t.window_days} days)</th></tr>
          </thead>
          <tbody>
            <tr>
              {["1m", "3m", "6m", "1y"].map((k) => (
                <td key={k} className={t.returns[k] != null && t.returns[k] < 0 ? "neg" : ""}>{pc(t.returns[k])}</td>
              ))}
              <td>{pc(t.pct_from_high)}</td>
              <td>{pc(t.pct_from_low)}</td>
              <td className="neg">{pc(t.max_drawdown)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p className="hint">52-week range: {n(t.low_52w)} to {n(t.high_52w)} {currency || ""}.</p>

      <h3 className="fa-sub">Technical conditions checked</h3>
      {active.length === 0 ? (
        <p className="hint">None of the {d.conditions.length} predefined conditions is active right now.</p>
      ) : (
        <ul className="ta-cond">
          {active.map((c) => (
            <li key={c.id}>
              <span className={`ta-dot ${c.signal}`} />
              <span>{c.label}<small>{c.detail}</small></span>
            </li>
          ))}
        </ul>
      )}
      <p className="hint">{active.length} of {d.conditions.length} predefined conditions are active.</p>

      {d.data_notes.length > 0 && <div className="notice notice-warn" style={{ marginTop: 8 }}>{d.data_notes.join(" ")}</div>}
      <p className="hint">{d.limitations.join(" ")}</p>
      <p className="hint">
        Source: {d.meta.provider}, retrieved {dateTimeOf(d.meta.retrieved_at)}.{" "}
        <button className="chip" onClick={() => setNonce((x) => x + 1)}>Refresh</button>
      </p>
    </section>
  );
}
