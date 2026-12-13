import { useState } from "react";
import { useApi } from "../hooks";
import { dateTimeOf } from "../format";
import "./news.css";

const DAYS = [[7, "7D"], [30, "30D"], [90, "90D"]];
const SENTIMENT_WORD = { positive: "Positive", negative: "Negative", neutral: "Neutral", "not scored": "Not scored" };
const SHOW_FIRST = 8;

const day = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "No date");

function Link({ url, children }) {
  return url ? <a href={url} target="_blank" rel="noopener noreferrer">{children}</a> : <span>{children} (no link)</span>;
}

export default function NewsCard({ ticker, market }) {
  const [days, setDays] = useState(30);
  const [nonce, setNonce] = useState(0);
  const [showAll, setShowAll] = useState(false);
  const res = useApi(`/market/${encodeURIComponent(ticker)}/news?market=${market}&days=${days}`, nonce);
  const d = res.data;

  const head = (sub) => (
    <div className="panel-head">
      <div>
        <h2 className="panel-title">News and sentiment</h2>
        <p className="panel-sub">{sub}</p>
      </div>
      <div className="nw-controls">
        <div className="segmented" role="group" aria-label="News period">
          {DAYS.map(([v, label]) => (
            <button key={v} className={days === v ? "is-on" : ""} onClick={() => setDays(v)}>{label}</button>
          ))}
        </div>
      </div>
    </div>
  );

  if (res.loading) {
    return <section className="panel">{head("Collecting recent news")}<div className="skeleton" style={{ height: 200, borderRadius: 12 }} /></section>;
  }
  if (res.error) {
    return <section className="panel">{head("Not available")}<div className="notice notice-warn">News analysis unavailable: {res.error}</div></section>;
  }

  const a = d.assessment;
  const c = a.counts;
  const total = c.total_relevant || 0;
  const pct = (n) => (total ? (n / total) * 100 : 0);
  const items = showAll ? d.items : d.items.slice(0, SHOW_FIRST);
  const noData = d.status === "unavailable" || d.status === "empty";

  return (
    <section className="panel">
      {head(`Last ${d.days} days. Headlines, summaries and links from the sources below. Nothing is generated to fill gaps.`)}

      <div className="nw-verdict-row">
        <span className={`nw-badge ${a.key}`}>{noData ? (d.status === "empty" ? "No news found" : "Unavailable") : a.label}</span>
        <p className="nw-summary">{a.summary}</p>
      </div>

      {!noData && total > 0 && (
        <>
          <div className="nw-bar" aria-label="Share of positive, neutral and negative stories">
            <span style={{ width: `${pct(c.positive)}%`, background: "var(--eq-up)" }} />
            <span style={{ width: `${pct(c.neutral)}%`, background: "#9aa0b4" }} />
            <span style={{ width: `${pct(c.negative)}%`, background: "var(--eq-down)" }} />
          </div>
          <div className="nw-legend">
            <span><i className="nw-dot positive" />Positive {c.positive}</span>
            <span><i className="nw-dot neutral" />Neutral {c.neutral}</span>
            <span><i className="nw-dot negative" />Negative {c.negative}</span>
            <span>{total} {total === 1 ? "story" : "stories"} that name the company</span>
          </div>
        </>
      )}

      <div className="nw-sources">
        {d.sources.map((s) => (
          <span key={s.name} className={`nw-src ${s.status}`} title={s.detail}>
            {s.name}: {s.status === "ok" ? `${s.count} found` : s.status === "failed" ? "could not be reached" : "not available"}
          </span>
        ))}
      </div>

      {d.events.length > 0 && (
        <>
          <h3 className="nw-h">Key corporate events</h3>
          <ul className="nw-list">
            {d.events.map((e, i) => (
              <li className="nw-event" key={`${e.type}-${i}`}>
                <div className="nw-title">
                  <i className={`nw-dot ${e.sentiment}`} style={{ marginTop: 6 }} />
                  <span><strong>{e.label}.</strong> <Link url={e.url}>{e.headline}</Link></span>
                </div>
                <div className="nw-meta">{e.source} · {day(e.published_at)} · {SENTIMENT_WORD[e.sentiment] || e.sentiment}</div>
                {e.summary && e.summary !== e.headline && <p className="nw-text">{e.summary}</p>}
                <div className="nw-tags">
                  {e.source_type === "official" && <span className="nw-tag good">Official filing</span>}
                  {e.confirmed_by_filing && e.source_type === "news" && <span className="nw-tag good">Confirmed by an official filing</span>}
                  {e.sources_count > 1 && <span className="nw-tag">Reported by {e.sources_count} sources</span>}
                  {e.uncertain && <span className="nw-tag warn">Uncertain or unconfirmed</span>}
                </div>
                <p className="nw-why">Why it may matter: {e.why_it_matters}</p>
              </li>
            ))}
          </ul>
        </>
      )}

      {d.conflicts.length > 0 && (
        <>
          <h3 className="nw-h">Conflicting reports</h3>
          {d.conflicts.map((k) => (
            <div className="nw-conflict" key={k.event}>
              <strong>{k.label}.</strong> {k.message}
              <div>Positive: <Link url={k.positive.url}>{k.positive.title}</Link> ({k.positive.publisher}, {day(k.positive.published_at)})</div>
              <div>Negative: <Link url={k.negative.url}>{k.negative.title}</Link> ({k.negative.publisher}, {day(k.negative.published_at)})</div>
            </div>
          ))}
        </>
      )}

      {d.uncertain.length > 0 && (
        <>
          <h3 className="nw-h">Uncertain or unconfirmed information</h3>
          <ul className="nw-list">
            {d.uncertain.map((u, i) => (
              <li className="nw-item" key={i}>
                <div className="nw-title"><i className="nw-dot" style={{ marginTop: 6, background: "var(--eq-warn)" }} />
                  <span><Link url={u.url}>{u.title}</Link></span></div>
                <div className="nw-meta">{u.publisher} · {day(u.published_at)} · {u.reasons.join("; ")}</div>
              </li>
            ))}
          </ul>
        </>
      )}

      {d.announcements.length > 0 && (
        <>
          <h3 className="nw-h">Official announcements</h3>
          <div className="table-wrap">
            <table className="fin-table">
              <thead><tr><th>Type</th><th>What it covers</th><th>Issued by</th><th>Date</th><th>Link</th></tr></thead>
              <tbody>
                {d.announcements.map((f, i) => (
                  <tr key={i}>
                    <td>{f.form}</td><td>{f.summary}</td><td>{f.publisher}</td><td>{day(f.published_at)}</td>
                    <td><Link url={f.url}>Open</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {d.items.length > 0 && (
        <>
          <h3 className="nw-h">All news ({d.items.length})</h3>
          <ul className="nw-list">
            {items.map((n) => (
              <li className="nw-item" key={n.id}>
                <div className="nw-title"><i className={`nw-dot ${n.sentiment.label}`} style={{ marginTop: 6 }} />
                  <span><Link url={n.url}>{n.title}</Link></span></div>
                <div className="nw-meta">
                  {n.publisher} · {day(n.published_at)} · {SENTIMENT_WORD[n.sentiment.label]}
                  {!n.mentions_company && " · does not name the company, not counted"}
                </div>
                {n.summary && <p className="nw-text">{n.summary}</p>}
                <div className="nw-tags">
                  {n.events.map((e) => <span className="nw-tag" key={e}>{e}</span>)}
                  {n.sources_count > 1 && <span className="nw-tag">Also in {n.also_reported_by.join(", ")}</span>}
                  {n.uncertain && <span className="nw-tag warn">Uncertain</span>}
                  {n.sentiment.reasons.length > 0 && <span className="nw-tag" title="Words that decided the sentiment">{n.sentiment.reasons.join(", ")}</span>}
                </div>
              </li>
            ))}
          </ul>
          {d.items.length > SHOW_FIRST && (
            <button className="chip" onClick={() => setShowAll(!showAll)}>{showAll ? "Show fewer" : `Show all ${d.items.length}`}</button>
          )}
        </>
      )}

      {d.data_notes.length > 0 && <div className="notice notice-warn" style={{ marginTop: 12 }}>{d.data_notes.join(" ")}</div>}
      <p className="hint">{d.limitations.join(" ")}</p>
      <p className="hint">
        Retrieved {dateTimeOf(d.meta.retrieved_at)}.{" "}
        <button className="chip" onClick={() => setNonce((x) => x + 1)}>Refresh</button>
      </p>
    </section>
  );
}
