import { useEffect, useMemo, useRef, useState } from "react";
import Plotly from "plotly.js-dist-min";
import { useApi } from "../hooks";
import { dateTimeOf } from "../format";
import "./risk.css";

const pc = (v, d = 1) => (v == null ? "—" : `${(v * 100).toFixed(d)}%`);
const sg = (v, d = 1) => (v == null ? "—" : `${v > 0 ? "+" : ""}${(v * 100).toFixed(d)}%`);
const day = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "—");
const money = (v) => (v == null ? "—" : Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const AGENT = { technical: "Technical", fundamental: "Fundamental", news: "News" };

const AXIS = { gridcolor: "rgba(28,28,40,0.07)", zeroline: false, linecolor: "#e8e8ed", tickfont: { color: "#7c7e8c" } };

function DrawdownChart({ series }) {
  const ref = useRef(null);
  const [failure, setFailure] = useState("");
  const traces = useMemo(() => [{
    type: "scatter", mode: "lines", name: "Fall from peak", x: series.dates, y: series.drawdown.map((v) => (v == null ? null : v * 100)),
    fill: "tozeroy", line: { color: "#eb5b3c", width: 1.4 }, fillcolor: "rgba(235,91,60,0.15)",
    hovertemplate: "%{y:.1f}%<extra></extra>",
  }], [series]);
  const layout = useMemo(() => ({
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", height: 220, hovermode: "x unified", showlegend: false,
    margin: { l: 8, r: 52, t: 8, b: 28 }, font: { family: "Inter, system-ui, sans-serif", size: 11, color: "#7c7e8c" },
    xaxis: { ...AXIS, type: "date", showgrid: false },
    yaxis: { ...AXIS, side: "right", ticksuffix: "%", rangemode: "tozero", autorange: "reversed" },
  }), []);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    try {
      setFailure("");
      Promise.resolve(Plotly.react(el, traces, layout, { displayModeBar: false, responsive: true })).catch((e) => setFailure(String(e?.message || e)));
    } catch (e) {
      setFailure(String(e?.message || e));
    }
  }, [traces, layout]);
  useEffect(() => {
    const el = ref.current;
    return () => el && Plotly.purge(el);
  }, []);
  return (
    <>
      {failure && <div className="notice notice-warn">The chart could not be drawn: {failure}</div>}
      <div ref={ref} style={{ width: "100%", height: 220 }} />
    </>
  );
}

export default function RiskCard({ ticker, market, currency }) {
  const [nonce, setNonce] = useState(0);
  const res = useApi(`/market/${encodeURIComponent(ticker)}/risk?market=${market}`, nonce);
  const d = res.data;

  const head = (sub) => (
    <div className="panel-head">
      <div>
        <h2 className="panel-title">Risk analysis</h2>
        <p className="panel-sub">{sub}</p>
      </div>
    </div>
  );

  if (res.loading) {
    return <section className="panel">{head("Measuring risk and checking the other agents")}<div className="skeleton" style={{ height: 220, borderRadius: 12 }} /></section>;
  }
  if (res.error) {
    return <section className="panel">{head("Not available")}<div className="notice notice-warn">Risk analysis unavailable: {res.error}</div></section>;
  }

  const a = d.assessment, rel = d.reliability, v = d.volatility, dd = d.drawdown.all, cur = d.currency || currency;
  const agentsChecked = Object.values(d.inputs).filter((i) => i.status === "ok").length;

  return (
    <section className="panel">
      {head(`Based on past prices to ${d.as_of} and the other three agents. Risk measures describe the past, not the future.`)}

      <div className="rk-badges">
        <span className={`rk-badge ${a.risk_level}`}>Risk level: {a.label}</span>
        <span className={`rk-badge ${rel.level}-rel`}>Reliability of the research: {rel.label} ({rel.score} of 100)</span>
      </div>
      <p className="rk-summary">{a.summary}</p>
      {d.status === "partial" && <div className="notice notice-warn" style={{ marginBottom: 12 }}>One or more agents did not return a report, so parts of this analysis are missing. See the missing information below.</div>}

      <div className="rk-tiles">
        <div className="rk-tile">
          <span className="stat-label">Volatility (1 year)</span>
          <div className="stat-value display">{pc(v.vol_1y)}</div>
          <small>{v.level ? `${v.level[0].toUpperCase()}${v.level.slice(1)}` : "Not enough data"}. 20-day {pc(v.vol_20d)}, 60-day {pc(v.vol_60d)}, annualised.</small>
        </div>
        <div className="rk-tile">
          <span className="stat-label">Maximum drawdown</span>
          <div className="stat-value display rk-down">{pc(dd.value)}</div>
          <small>{dd.peak_date ? `Peak ${day(dd.peak_date)}, low ${day(dd.trough_date)}. ${dd.recovered ? `Back at the peak on ${day(dd.recovered_date)}.` : "Not yet back at that peak."}` : "No fall from a peak in this period."}</small>
        </div>
        <div className="rk-tile">
          <span className="stat-label">Now vs last peak</span>
          <div className="stat-value display">{pc(dd.current)}</div>
          <small>Last 12 months: largest fall {pc(d.drawdown.one_year.value)}.</small>
        </div>
        <div className="rk-tile">
          <span className="stat-label">Bad-day loss (95%)</span>
          <div className="stat-value display">{pc(v.var_95_1d)}</div>
          <small>On 19 days out of 20, the daily loss was smaller than this.</small>
        </div>
        <div className="rk-tile">
          <span className="stat-label">Worst day</span>
          <div className="stat-value display rk-down">{pc(v.worst_day?.value)}</div>
          <small>{day(v.worst_day?.date)}</small>
        </div>
        <div className="rk-tile">
          <span className="stat-label">Worst 21 days</span>
          <div className="stat-value display rk-down">{pc(v.worst_month?.value)}</div>
          <small>Ending {day(v.worst_month?.date)}</small>
        </div>
      </div>

      <h3 className="rk-h">Fall from the previous peak (drawdown, {d.drawdown.years_covered} years)</h3>
      <DrawdownChart series={d.series} />

      <h3 className="rk-h">How the risk level was set ({a.points} of {a.max_points} points)</h3>
      <div className="table-wrap">
        <table className="fin-table">
          <thead><tr><th>Factor</th><th>Value</th><th>Points</th></tr></thead>
          <tbody>
            {a.breakdown.map((b) => <tr key={b.factor}><td>{b.factor}</td><td>{b.value}</td><td>{b.points}</td></tr>)}
          </tbody>
        </table>
      </div>

      <h3 className="rk-h">Conflicting findings across the agents</h3>
      {d.conflicts.length === 0 ? (
        <p className="rk-ok">No conflicts were found between the {agentsChecked} agent{agentsChecked === 1 ? "" : "s"} that returned a report.</p>
      ) : d.conflicts.map((c) => (
        <div className={`rk-conflict ${c.severity}`} key={c.id}>
          <div className="rk-title">{c.title}</div>
          <p className="rk-text">{c.message}</p>
          <div className="rk-tags">
            <span className={`rk-tag`}>{c.severity} severity</span>
            {c.agents.map((g) => <span className="rk-tag agent" key={g}>{AGENT[g] || g}</span>)}
          </div>
          <ul>{c.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </div>
      ))}

      <h3 className="rk-h">Financial and event risks</h3>
      {d.financial_risks.length === 0 ? (
        <p className="rk-ok">{d.inputs.fundamental.status === "ok" ? "No major financial or event risks were found in the available data." : "Financial risks could not be assessed because the fundamental analysis is missing."}</p>
      ) : (
        <ul className="rk-list">
          {d.financial_risks.map((r) => (
            <li className="rk-row" key={r.id}>
              <i className={`rk-dot ${r.severity}`} />
              <div>
                <div className="rk-title">{r.title}</div>
                <p className="rk-text">{r.detail}</p>
                <div className="rk-tags">
                  <span className="rk-tag">{r.severity}</span>
                  <span className="rk-tag agent">{r.kind === "event" ? "From the news" : "From the financial statements"}</span>
                  {r.evidence.map((e, i) => <span className="rk-tag" key={i}>{e}</span>)}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      <h3 className="rk-h">Sector risks{d.sector_risks.sector ? ` (${d.sector_risks.sector})` : ""}</h3>
      {d.sector_risks.items.length > 0 && <ul className="rk-text" style={{ paddingLeft: 18, margin: "0 0 4px" }}>{d.sector_risks.items.map((s, i) => <li key={i}>{s}</li>)}</ul>}
      <p className="hint">{d.sector_risks.note}</p>

      <h3 className="rk-h">Missing or outdated information</h3>
      {d.data_gaps.length === 0 ? (
        <p className="rk-ok">No missing or outdated information was found.</p>
      ) : (
        <ul className="rk-list">
          {d.data_gaps.map((g, i) => (
            <li className="rk-row" key={`${g.id}-${i}`}>
              <i className={`rk-dot ${g.severity}`} />
              <div>
                <div className="rk-text" style={{ marginTop: 0 }}>{g.message}</div>
                <div className="rk-tags">
                  <span className="rk-tag agent">{AGENT[g.agent] || g.agent}</span>
                  {g.points > 0 && <span className="rk-tag">lowers reliability by {g.points}</span>}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}

      {d.scenarios.length > 0 && (
        <>
          <h3 className="rk-h">What-if scenarios</h3>
          <div className="table-wrap">
            <table className="fin-table">
              <thead><tr><th>Scenario</th><th>What is assumed</th><th>Change</th><th>Price {cur ? `(${cur})` : ""}</th><th>How it is worked out</th></tr></thead>
              <tbody>
                {d.scenarios.map((s) => (
                  <tr key={s.id}>
                    <td>{s.name}</td><td>{s.assumption}</td>
                    <td className={s.change < 0 ? "rk-down" : "rk-up"}>{sg(s.change)}</td><td>{money(s.price)}</td><td>{s.how}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="hint">{d.scenario_note}</p>
        </>
      )}

      <h3 className="rk-h">How reliable is the combined research? {rel.label}, {rel.score} of 100</h3>
      <div className="rk-inputs">
        {Object.entries(d.inputs).map(([k, i]) => (
          <span className={`rk-input ${i.status}`} key={k} title={i.detail}>{AGENT[k]} agent: {i.status === "ok" ? "report used" : "not available"}</span>
        ))}
      </div>
      {rel.deductions.length > 0 ? (
        <ul className="rk-text" style={{ paddingLeft: 18, margin: "8px 0 0" }}>
          {rel.deductions.map((x, i) => <li key={i}>{x.reason} (minus {x.points})</li>)}
        </ul>
      ) : <p className="rk-ok" style={{ marginTop: 8 }}>Nothing lowered the score.</p>}

      <h3 className="rk-h">Uncertainty and limitations</h3>
      <p className="hint">{d.limitations.join(" ")}</p>
      <p className="hint">
        Retrieved {dateTimeOf(d.meta.retrieved_at)}.{" "}
        <button className="chip" onClick={() => setNonce((x) => x + 1)}>Refresh</button>
      </p>
    </section>
  );
}
